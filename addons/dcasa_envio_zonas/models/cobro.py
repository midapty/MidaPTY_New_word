"""Nadie paga una compra de la tienda web sin un envío puesto y cobrado (docs/ENVIO_POR_PROVINCIA.md).

Se apoya en las puertas de ``dcasa_ubicacion/models/flete.py``: la página de pago (``_dcasa_flete_bloqueo``), el botón
de pagar (``_check_cart_is_ready_to_be_paid``) y cualquier pago nuevo (``payment.transaction.create``: Yappy, Tilopay,
transferencia, contra entrega, un abono, un enlace de pago o Mi cuenta).

Rige con el envío por provincia encendido y, con «No cobrar sin envío», también si después se apaga. No toca lo ya
confirmado (el saldo de un abono), el envío que puso una persona ni el que ya calculó el chat."""
import logging

from odoo import api, fields, models
from odoo.http import request

_logger = logging.getLogger(__name__)

# Lo que escribe quien pone el envío a mano; que solo cambie el vendedor o el estado del pedido no cuenta.
CAMPOS_DEL_PRECIO = {'price_unit', 'product_id', 'product_uom_qty', 'discount'}
MOTIVOS = ('sin_envio', 'sin_cobertura', 'envio_cambio', 'sin_agencia', 'agencia_sin_aceptar')


class Website(models.Model):
    _inherit = 'website'

    dcasa_envio_exigido = fields.Boolean(
        'No cobrar sin envío', default=False,
        help='La tienda no deja pagar, con ninguna forma de pago, una compra sin un envío con precio (o gratis). Se '
             'enciende solo al encender el envío por provincia y se queda encendido si se apaga.')

    def write(self, vals):
        if vals.get('dcasa_zonas_activo') and 'dcasa_envio_exigido' not in vals:
            vals = dict(vals, dcasa_envio_exigido=True)
        return super().write(vals)

    def _dcasa_textos_del_punto(self, con_lugares):
        textos = super()._dcasa_textos_del_punto(con_lugares)
        if self._dcasa_zonas_rige():
            # El precio sale de la provincia y el lugar que escribe, no del punto: no es que ahí no lleguemos.
            textos.update(sin_zona=self.env._('Ubicación marcada'),
                          sin_precio=self.env._('El costo del envío lo ves al escoger la entrega'))
        elif self.sudo().dcasa_envio_exigido:
            textos['sin_precio'] = self.env._('Todavía no tenemos el precio del envío a este punto')
        return textos


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_envio_a_mano = fields.Boolean(
        'Envío puesto por una persona', readonly=True, copy=False,
        help='Alguien del equipo le puso el precio a este envío desde el panel o el chat (vale también en $0, de '
             'cortesía): la tienda lo respeta. Lo marca el sistema.')

    @api.model
    def _dcasa_lo_pone_una_persona(self):
        """¿Escribe alguien del equipo, y no la tienda web? Comprar en la tienda con un usuario del equipo no cuenta, ni
        un agente."""
        usuario = self.env.user
        return not (request and getattr(request, 'is_frontend', False)) and not usuario.share \
            and not usuario._is_superuser() and not usuario._brian_es_agente()

    @api.model_create_multi
    def create(self, vals_list):
        # La marca no se manda desde afuera: sale de quién escribe el precio.
        lineas = super().create([{c: v for c, v in vals.items() if c != 'dcasa_envio_a_mano'} for vals in vals_list])
        # ``exists``: una promoción de envío repetida se borra sola al crearse o al cambiar otra línea.
        envios = lineas.exists().filtered('is_delivery')
        if envios and self._dcasa_lo_pone_una_persona():
            envios.dcasa_envio_a_mano = True
        return lineas

    def write(self, vals):
        if vals.get('dcasa_envio_a_mano') and not self._dcasa_lo_pone_una_persona():
            vals = {campo: valor for campo, valor in vals.items() if campo != 'dcasa_envio_a_mano'}
        resultado = super().write(vals)
        if CAMPOS_DEL_PRECIO & set(vals) and 'dcasa_envio_a_mano' not in vals:
            persona = None
            for linea in self.exists().filtered('is_delivery'):
                persona = self._dcasa_lo_pone_una_persona() if persona is None else persona
                if linea.dcasa_envio_a_mano != persona:
                    linea.dcasa_envio_a_mano = persona
        return resultado


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_envio_lineas(self):
        return self.sudo().order_line.filtered(
            lambda ln: ln.is_delivery and not ln.display_type and not ln.dcasa_promocion_envio_id)

    def _dcasa_envio_ya_resuelto(self):
        """¿El envío lo puso una persona (o decidió cobrar sin él), o ya lo calculó el chat con la tabla de lugares? No
        se mira quién escribió la línea por última vez: Odoo la toca también al asignar un vendedor."""
        self.ensure_one()
        orden = self.sudo()
        if 'dcasa_envio_aparte_visto' in orden._fields and orden.dcasa_envio_aparte_visto:
            return True
        return any(ln.dcasa_envio_a_mano or (ln.dcasa_envio_lugar_id and ln.price_unit > 0)
                   for ln in orden._dcasa_envio_lineas())

    def _dcasa_envio_que_falta(self):
        """El motivo por el que a esta compra le falta su envío, o ``''``."""
        self.ensure_one()
        orden = self.sudo()
        if orden._dcasa_envio_ya_resuelto():
            return ''
        carrier = orden.carrier_id
        if not carrier:
            return 'sin_envio'
        lineas = orden._dcasa_envio_lineas()
        cobrado = sum(lineas.mapped('price_unit'))
        zona = orden._dcasa_zona_precio(carrier)
        if zona:
            # Lo que la tienda pondría ahora, con las reglas del método (por ejemplo, gratis desde cierto monto).
            hoy = carrier.rate_shipment(orden)
            if not lineas or not hoy.get('success') or orden.currency_id.compare_amounts(cobrado, hoy['price']):
                return 'envio_cambio'
            if carrier.dcasa_zona_agencia:
                agencia = orden._dcasa_zona_agencia()
                if not agencia:
                    return 'sin_agencia'
                if agencia.name not in (lineas[-1:].name or ''):
                    return 'envio_cambio'       # la línea nombra la de otro lugar
                return '' if orden.dcasa_flete_aceptado else 'agencia_sin_aceptar'
            return ''
        if carrier.dcasa_zona_mensajeria:
            return 'sin_cobertura'
        if carrier._dcasa_sale_por_cotizar(orden) and orden.currency_id.compare_amounts(cobrado, 0) <= 0:
            return 'sin_cobertura'
        return ''

    def _dcasa_zona_sitio_que_rige(self):
        """El sitio cuyo envío por provincia vale para esta venta: el suyo o, para una venta de la Zona o de una
        vendedora (sin sitio), el primero de su empresa."""
        self.ensure_one()
        orden = self.sudo()
        Sitio = self.env['website'].sudo()
        return orden.website_id or Sitio.search([('company_id', '=', orden.company_id.id)], limit=1) \
            or Sitio.search([], limit=1)

    def _dcasa_zona_servicio_de_la_venta(self):
        """Quién lleva esta venta, para la tabla por provincia: ``propio`` (a domicilio), ``mensajeria`` o ``''``
        (retiro en la tienda, retiro en agencia, sucursal de transporte o sin decirlo)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.carrier_id.dcasa_zona_agencia:
            return ''
        opcion = orden._dcasa_entrega_opcion()
        if not opcion and 'dcasa_za_a_domicilio' in orden._fields and orden.dcasa_za_a_domicilio:
            opcion = 'domicilio'        # la Zona dijo «va a domicilio» y el envío se suma después
        return {'domicilio': 'propio', 'mensajeria': 'mensajeria'}.get(opcion, '')

    def _dcasa_zona_sin_cobertura(self):
        """Si esta venta va a domicilio o por mensajería a un lugar marcado «Sin cobertura» en la tabla de envío por
        provincia, el nombre de ese lugar; si no, ``''``. Con el envío por provincia apagado, siempre ``''``. Un lugar
        que no está en la tabla no cuenta: solo el que la tabla dice que no (pedido de la dueña, 2026-12-30)."""
        self.ensure_one()
        orden = self.sudo()
        sitio = orden._dcasa_zona_sitio_que_rige()
        servicio = orden._dcasa_zona_servicio_de_la_venta()
        if not servicio or not sitio._dcasa_zonas_rige():
            return ''
        provincia, lugares = orden._dcasa_zona_destino()
        tarifa = self.env['dcasa.envio.zona.tarifa']._buscar(
            servicio, sitio.dcasa_zonas_origen, provincia, *lugares, todas=True)
        if tarifa.estado != 'no':
            return ''
        return ', '.join(parte for parte in (tarifa.distrito, tarifa.state_id.name) if parte)

    def _dcasa_flete_bloqueo(self):
        motivo = super()._dcasa_flete_bloqueo()
        orden = self.sudo()
        if not motivo and not orden.website_id and orden.state in ('draft', 'sent') \
                and orden._has_deliverable_products() and orden._dcasa_zona_sin_cobertura():
            # Una venta de la Zona o de una vendedora (enlace de pago, Brian) a un lugar «Sin cobertura»: freno firme,
            # ni una persona lo salta (la tienda web ya lo frena abajo con sus propias reglas).
            return 'sin_cobertura'
        sitio = orden._dcasa_zona_sitio()
        rige = sitio.dcasa_envio_exigido or sitio._dcasa_zonas_rige()
        if motivo or not rige or orden.state not in ('draft', 'sent') or not orden._has_deliverable_products():
            return motivo
        if orden._dcasa_flete_activo():
            return '' if orden.carrier_id else 'sin_envio'      # lo demás lo revisan las dos entregas
        falta = orden._dcasa_envio_que_falta()
        # Una venta del chat que siguió una persona sin decir la entrega se cobra como siempre: el enlace de Juan ya no
        # deja pagar sin ella (``chat.py``).
        return '' if falta == 'sin_envio' and not orden.website_id else falta

    def _dcasa_flete_mensaje(self, motivo, fuera_del_checkout=False):
        if motivo not in MOTIVOS:
            return super()._dcasa_flete_mensaje(motivo, fuera_del_checkout)
        if fuera_del_checkout:
            falta = {
                'sin_envio': self.env._('falta escoger la entrega'),
                'sin_cobertura': self.env._('todavía no tenemos envío a tu lugar'),
                'envio_cambio': self.env._('el precio del envío cambió'),
                'sin_agencia': self.env._('falta escoger la agencia donde lo retiras'),
                'agencia_sin_aceptar': self.env._('falta que aceptes que lo retiras tú en la agencia'),
            }[motivo]
            return self.env._('Este pedido todavía no se puede pagar: %s. Escríbenos por WhatsApp y lo resolvemos '
                              'contigo.', falta)
        if motivo == 'sin_cobertura' or (motivo == 'sin_envio' and self._dcasa_zona_nadie_llega(
                self._get_delivery_methods())):
            return self.env._('Todavía no tenemos envío a tu lugar. Revisa que tu provincia y tu ciudad estén bien '
                              'escritas, o escríbenos por WhatsApp y te ayudamos.')
        return {
            'sin_envio': self.env._('Escoge cómo quieres recibir tu pedido para ver el costo del envío y pagar.'),
            'envio_cambio': self.env._('El precio del envío cambió. Vuelve al paso de entrega para verlo y seguir con '
                                       'tu compra.'),
            'sin_agencia': self.env._('Vuelve al paso de entrega y escoge en qué agencia lo vas a retirar.'),
            'agencia_sin_aceptar': self.env._('Vuelve al paso de entrega y marca la casilla «%s», o escoge otra '
                                              'entrega.', self._dcasa_zona_casilla()),
        }[motivo]

    def _check_cart_is_ready_to_be_paid(self):
        # Primero esto: dice qué falta en palabras del cliente; el aviso de Odoo es genérico.
        for orden in self:
            orden._dcasa_flete_exigir()
        return super()._check_cart_is_ready_to_be_paid()

    def _has_to_be_paid(self):
        # Mi cuenta y el enlace de pago no ofrecen un «Pagar» que se va a rechazar.
        return super()._has_to_be_paid() and self._dcasa_flete_bloqueo() not in MOTIVOS

    def _has_to_be_signed(self):
        # Firmar confirmaría la venta sin pasar por el pago.
        return super()._has_to_be_signed() and self._dcasa_flete_bloqueo() not in MOTIVOS

    def _dcasa_pide_casilla(self):
        return super()._dcasa_pide_casilla() or self.sudo().website_id._dcasa_zonas_rige()

    def _action_confirm(self):
        # Lo comprado se queda con su agencia, aunque mañana abran otra en ese lugar.
        for orden in self.sudo().filtered(lambda o: o.carrier_id.dcasa_zona_agencia and not o.dcasa_zona_agencia_id):
            orden.dcasa_zona_agencia_id = orden._dcasa_zona_agencia()
        return super()._action_confirm()

    def _dcasa_avisar_envio_sin_cobrar(self):
        """Se abrió el pago y después cambió la dirección: el dinero ya entró, así que no se rechaza; alguien decide."""
        self.ensure_one()
        texto = self.env._('%s se pagó, pero el envío no corresponde a su dirección: revísalo antes de despachar',
                           self.name)
        self.message_post(body=texto, subtype_xmlid='mail.mt_note')
        self._dcasa_avisar_viaje(texto, nota='')


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _post_process(self):
        # Se mira antes: al confirmarse la venta ya no se le exige nada.
        pagadas = self.sudo().filtered(lambda t: t.state == 'done' and t.operation != 'refund').sale_order_ids
        revisar = pagadas.filtered(lambda o: o._dcasa_flete_bloqueo() in MOTIVOS)
        resultado = super()._post_process()
        for orden in revisar:
            try:
                with self.env.cr.savepoint():
                    orden._dcasa_avisar_envio_sin_cobrar()
            except Exception:  # noqa: BLE001 - un aviso nunca hace fallar un pago
                _logger.warning('Envío: no se pudo avisar del pedido %s.', orden.id, exc_info=True)
        return resultado
