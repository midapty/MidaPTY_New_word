"""El correo «Recibimos tu pedido» (pedido del dueño, 2026-12-31): a quien compra en la tienda en línea y todavía debe
algo de ese pedido.

**Por qué.** La factura y la bienvenida salen con el PAGO. Quien paga al recibir, retira y paga en la tienda, da un
abono o va a transferir hacía su pedido y no recibía nada. El que paga todo en línea recibe su factura: a ese no le
llega además este correo.

**Cuándo.** Una sola vez por pedido (la llave de la cola es ``pedido:<id>``):

* cuando la TIENDA confirma sola el pedido y queda algo por cobrar (contra entrega, pago en la tienda, abono). Si lo
  confirma una persona del equipo no sale: esa persona ya está hablando con el cliente;
* cuando el cliente escoge transferencia: el pedido queda esperando su pago.

Quien abre Yappy o la tarjeta y no termina NO hizo un pedido: sigue siendo un carrito y no recibe este correo.

**Cómo.** Igual que los demás: aquí solo se escribe una fila en ``dcasa.correo.envio`` (en un savepoint: nunca hace
fallar una compra) y el cron arma el correo. Si para entonces ya se pagó o se canceló, no sale. Sus interruptores: el
general de los correos a clientes y «Avisar que recibimos el pedido», encendido de fábrica.
"""
import logging

from odoo import api, fields, models

from .correo import centavos

_logger = logging.getLogger(__name__)

TIPO = 'pedido'
CONTEXTO_BOTON = 'dcasa_correo_boton'   # el mismo que usa dcasa_choferes para «Ver mi pedido»
BOTON_PEDIDO = 'pedido'


class DcasaCorreoEnvioPedido(models.Model):
    _inherit = 'dcasa.correo.envio'

    tipo = fields.Selection(selection_add=[(TIPO, 'Recibimos tu pedido')], ondelete={TIPO: 'cascade'})

    @api.model
    def _encolar_pedidos(self, ordenes):
        """Deja en la cola el aviso de estos pedidos. **Nunca lanza**: un correo no hace fallar una compra."""
        nuevos = self.browse()
        # Lo pendiente de la compra se guarda FUERA del try: si eso fallara, el error es de la compra, no del aviso.
        self.env.flush_all()
        try:
            with self.env.cr.savepoint(flush=False):
                correo = self.env['dcasa.correo'].sudo()
                if not correo._activo_para_clientes() or not correo._config()['pedido']:
                    return nuevos
                for orden in ordenes.sudo():
                    if not orden._dcasa_correo_pedido_toca() or not correo._destino(orden):
                        continue
                    nuevos |= self.sudo()._crear_si_no_existe({
                        'tipo': TIPO, 'huella': f'{TIPO}:{orden.id}', 'order_id': orden.id,
                        'partner_id': orden.partner_id.commercial_partner_id.id,
                        'saldo_centavos': centavos(orden._dcasa_por_cobrar()),
                    })
                if nuevos:
                    self.env.ref('dcasa_correo.ir_cron_dcasa_correo_cola').sudo()._trigger()
                self.env.flush_all()
        except Exception:  # noqa: BLE001 - un correo nunca hace fallar una compra
            _logger.warning('DCASA_CORREO no se pudo encolar «Recibimos tu pedido»', exc_info=True)
            return self.browse()
        return nuevos

    def _procesar_uno(self):
        self.ensure_one()
        if self.tipo == TIPO:
            return self._procesar_pedido()
        return super()._procesar_uno()

    def _procesar_pedido(self):
        correo = self.env['dcasa.correo']
        if not correo._activo_para_clientes() or not correo._config()['pedido']:
            return self._omitir('apagado', self.env._('Se apagó el aviso «Recibimos tu pedido» antes de enviarlo.'))
        orden = self.order_id.sudo()
        if not orden or not orden._dcasa_correo_pedido_toca():
            return self._omitir('cambio', self.env._('El pedido ya se pagó o se canceló: no hace falta el aviso.'))
        destino = correo._destino(orden)
        if not destino:
            return self._omitir('sin_correo', self.env._(
                'No se envió el aviso: falta el correo de %s o está mal escrito.', orden.partner_id.display_name))
        if correo._acceso_primera_vez(orden.partner_id) in ('pin', 'tienda'):
            # Solo a quien ya puede entrar a Mi cuenta; a los demás, el botón de WhatsApp de siempre.
            orden = orden.with_context(**{CONTEXTO_BOTON: BOTON_PEDIDO})
        mensaje = correo._postear(orden, self.env.ref('dcasa_correo.plantilla_pedido'), destino, tipo=TIPO,
                                  titular=self.env._('Recibimos tu pedido'))
        self.write({'estado': 'enviado', 'message_id': mensaje.id, 'correo': destino.email_normalized,
                    'causa': False, 'motivo': False})
        correo._disparar_cola()
        return True


class DcasaCorreoPedido(models.AbstractModel):
    _inherit = 'dcasa.correo'

    @api.model
    def _boton(self, registro):
        """«Ver mi pedido» cuando lo pide el contexto (que solo escoge el botón: nunca trae una dirección)."""
        if (self.env.context.get(CONTEXTO_BOTON) == BOTON_PEDIDO and registro is not None
                and getattr(registro, '_name', '') == 'sale.order' and registro):
            enlaces = self._enlaces()
            url = f"{enlaces['compras']}/{registro[:1].id}" if enlaces.get('compras') else enlaces['cuenta']
            return {'texto': self.env._('Ver mi pedido'), 'url': url}
        return super()._boton(registro)


class SaleOrderPedidoRecibido(models.Model):
    _inherit = 'sale.order'

    def _dcasa_correo_espera_transferencia(self):
        """¿El cliente escogió transferencia y el pedido espera su pago?"""
        self.ensure_one()
        return self.state in ('draft', 'sent') and bool(self.transaction_ids.filtered(
            lambda tx: tx.state == 'pending' and tx.provider_code == 'custom'
            and tx.provider_id.custom_mode == 'wire_transfer'))

    def _dcasa_correo_pedido_toca(self):
        """¿A este pedido le toca «Recibimos tu pedido»? De la tienda en línea, hecho, y con algo por cobrar."""
        self.ensure_one()
        return bool(self.website_id and (self.state == 'sale' or self._dcasa_correo_espera_transferencia())
                    and self._dcasa_por_cobrar() > 0)

    def _action_confirm(self):
        resultado = super()._action_confirm()
        if self._dcasa_la_confirmo_la_tienda():
            self.env['dcasa.correo.envio']._encolar_pedidos(self)
        return resultado

    def _dcasa_correo_pedido_valores(self):
        """Lo que lee la plantilla. Las cifras son las del pedido (``_dcasa_por_cobrar``: la misma que ve el chofer) y
        el plazo, el que escribió la dueña (vacío = no se promete nada)."""
        self.ensure_one()
        correo = self.env['dcasa.correo']
        orden = self.sudo()
        falta = orden._dcasa_por_cobrar()
        pagado = orden._dcasa_ya_cobrado()
        en_tienda = bool(orden.transaction_ids.filtered(
            lambda tx: tx.state == 'pending' and tx.provider_code == 'custom'
            and tx.provider_id.custom_mode == 'cash_on_delivery'))
        if orden.dcasa_contra_entrega:
            como = 'recibir'
        elif orden._dcasa_correo_espera_transferencia():
            como = 'transferencia'
        else:
            como = 'tienda' if en_tienda else 'antes'
        lineas = orden.order_line.filtered(
            lambda linea: not linea.display_type and not linea.is_delivery and linea.product_uom_qty > 0
            and linea.price_unit >= 0)
        return {
            'nombre': correo._primer_nombre(orden.partner_id),
            'numero': orden.name or '',
            'productos': [{'nombre': linea.product_id._dcasa_nombre_cliente() or linea.name or '',
                           'cantidad': f'{linea.product_uom_qty:g}'} for linea in lineas],
            'total': correo._monto(orden.amount_total, orden.currency_id),
            'pagado': correo._monto(pagado, orden.currency_id) if pagado > 0 else '',
            'falta': correo._monto(falta, orden.currency_id),
            'como': como,
            'por_confirmar': orden.dcasa_contra_entrega_por_confirmar,
            'plazo': orden._dcasa_plazo_entrega_texto(),
        }


class PaymentTransactionPedidoRecibido(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        resultado = super()._post_process()
        esperan = self.sudo().filtered(lambda tx: tx.state == 'pending').sale_order_ids.filtered(
            lambda orden: orden._dcasa_correo_espera_transferencia())
        if esperan:
            self.env['dcasa.correo.envio']._encolar_pedidos(esperan)
        return resultado
