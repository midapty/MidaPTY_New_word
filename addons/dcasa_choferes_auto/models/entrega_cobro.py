"""El cobro contra entrega dentro del viaje del chofer: ni se entrega sin cobrar, ni se devuelve lo ya cobrado.

La misma regla para los dos lugares donde el chofer trabaja (el panel ``/choferes`` y el enlace ``/repartidor``), porque
los dos pasan por ``_marcar`` y ``_dejar``:

* **«Entregado»** de un pedido contra entrega solo pasa cuando el servidor ve el dinero: el efectivo anotado, o Yappy o
  tarjeta confirmados por la pasarela, o el pago que registró Caja. Si falta, le dice cuánto.
* **«No estaba», «Se devolvió» o «Dejar»** no pasan con dinero de ese pedido en la mano del chofer o un cobro abierto:
  primero lo resuelve la tienda.
* **A mano desde el panel**: solo Caja, Gerencia o un administrador marcan «Entregado» algo sin cobrar (si de verdad
  pasó), y queda escrito en la venta cuánto falta.

El monto lo calcula siempre el servidor (``dcasa.transportista._falta_cobrar``). Todo se decide con el pedido tomado
(``_dcasa_cobro_tomar``), el mismo candado de anotar efectivo y de abrir un cobro.
"""

from odoo import api, models
from odoo.addons.dcasa_cobro_entrega.models import ajustes as ajustes_cobro
from odoo.addons.website_dcasa.models.transportista import es_de_caja
from odoo.exceptions import AccessError, UserError

from .chofer import moneda_txt


class DcasaChoferEntregaCobro(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    def _falta_cobrar(self):
        """Lo que falta cobrarle al cliente de este viaje (0 si no es contra entrega)."""
        self.ensure_one()
        return self.env['dcasa.transportista']._falta_cobrar(self.sudo().picking_id)

    def _exigir_cobrado(self):
        self.ensure_one()
        orden = self.sudo().order_id
        if not orden.dcasa_contra_entrega:
            return
        orden._dcasa_cobro_tomar()
        if orden._dcasa_cobro_en_curso():
            raise UserError(
                self.env._(
                    'Hay un cobro con Yappy o tarjeta que todavía no dice PAGADO. No entregues: espera a que lo diga '
                    'o llama a la tienda.'
                )
            )
        falta = self._falta_cobrar()
        if falta > 0:
            raise UserError(
                self.env._(
                    'Falta cobrar %(monto)s. Cobra primero (efectivo, Yappy o tarjeta) y después marca «Entregado». '
                    'Si el cliente ya le pagó a la tienda, llama para que lo registren.',
                    monto=orden._dcasa_monto_txt(falta),
                )
            )

    def _exigir_sin_cobro_del_cliente(self):
        """No se cierra como «no entregado» ni se deja un viaje cuyo dinero ya se cobró (o se está cobrando)."""
        self.ensure_one()
        orden = self.sudo().order_id
        if not orden.dcasa_contra_entrega:
            return
        orden._dcasa_cobro_tomar()
        # Solo el dinero de ESTA salida: en un pedido que va en dos viajes, lo que cobró el otro chofer no lo frena.
        salida = self.sudo().picking_id
        if orden._dcasa_cobro_abiertos().filtered(lambda c: c.picking_id == salida):
            raise UserError(
                self.env._('Hay un cobro con Yappy o tarjeta abierto: cancélalo o espera a que termine y vuelve.')
            )
        pagado = self.env['dcasa.cobro.entrega'].sudo().search_count(
            [('order_id', '=', orden.id), ('picking_id', '=', salida.id), ('estado', '=', 'pagado')], limit=1
        )
        if pagado or salida._dcasa_efectivo_vivo():
            raise UserError(
                self.env._(
                    'Este pedido ya está cobrado. Si no lo entregaste, llama a la tienda: primero hay que resolver '
                    'ese dinero.'
                )
            )

    def _marcar(self, chofer, resultado, nota='', foto=None):
        self.ensure_one()
        if self.sudo().estado == 'tomada':
            if resultado == 'entregada':
                self._exigir_cobrado()
            else:
                self._exigir_sin_cobro_del_cliente()
        return super()._marcar(chofer, resultado, nota, foto)

    def _dejar(self, chofer, motivo=''):
        self.ensure_one()
        if self.sudo().estado == 'tomada':
            self._exigir_sin_cobro_del_cliente()
        return super()._dejar(chofer, motivo)

    def _marcar_a_mano(self, nota='', usuario=None):
        self.ensure_one()
        orden = self.sudo().order_id
        if orden.dcasa_contra_entrega:
            orden._dcasa_cobro_tomar()
        falta = self._falta_cobrar()
        if falta > 0 and not (self.env.su or es_de_caja(self.env.user)):
            raise UserError(
                self.env._(
                    'Falta cobrar %(monto)s de este pedido: que Caja o Gerencia registre el pago primero.',
                    monto=orden._dcasa_monto_txt(falta),
                )
            )
        resultado = super()._marcar_a_mano(nota, usuario=usuario)
        if falta > 0:
            self._anotar_en_la_venta(
                self.env._('Ojo: se marcó «Entregado» sin cobrar'),
                (usuario or self.env.user).name,
                self.env._('Falta cobrar %s.', orden._dcasa_monto_txt(falta)),
            )
        return resultado

    # ------------------------------------------------------------------------
    # Lo que ve en su panel
    # ------------------------------------------------------------------------

    def _vista_tomada(self):
        """Suma ``cobro`` a lo que ve el chofer que lo lleva: cuánto cobrar y cómo. Solo en un pedido contra entrega
        (en los demás no ve ningún monto, como siempre)."""
        datos = super()._vista_tomada()
        cobro = self._cobro_del_viaje()
        if cobro:
            datos['cobro'] = cobro
        return datos

    def _cobro_del_viaje(self):
        self.ensure_one()
        entrega = self.sudo()
        orden = entrega.order_id
        if not orden.dcasa_contra_entrega or orden.state != 'sale':
            return None
        falta = entrega._falta_cobrar()
        en_curso, con_dinero = orden._dcasa_cobro_en_curso(), orden._dcasa_cobro_con_dinero()
        transportista = entrega.picking_id.dcasa_transportista_id
        suyo = bool(transportista) and transportista == entrega.chofer_id.transportista_id
        enlace = self.env['dcasa.ubicacion.entrega'].sudo()._de_la_venta(orden, crear=False)
        electronico = bool(suyo and falta > 0 and enlace and enlace._abierta() and ajustes_cobro.activo(self.env)
                           and (en_curso or any(orden._dcasa_cobro_metodos().values())))
        return {
            'falta': falta,
            'falta_txt': orden._dcasa_monto_txt(falta) if falta > 0 else '',
            'en_curso': en_curso,
            'efectivo': bool(suyo and falta > 0 and not en_curso and not con_dinero),
            'pagina': f'/entrega/{enlace.token}' if electronico else '',
        }

    @api.model
    def _anotar_efectivo_del_viaje(self, entrega, chofer, visto):
        """El botón «Sí, recibí…» del panel. ``visto`` es el monto que decía su pantalla: si ya no es ese, no se anota
        nada (la página se actualiza y lo vuelve a leer). Devuelve lo anotado."""
        orden = entrega.sudo().order_id
        orden._dcasa_cobro_tomar()
        falta = entrega._falta_cobrar()
        if falta <= 0:
            return 0.0
        if visto != f'{falta:.2f}':
            raise UserError(
                self.env._('El monto cambió: ahora hay que cobrar %s. Míralo otra vez.', orden._dcasa_monto_txt(falta))
            )
        return self.env['dcasa.efectivo.movimiento'].sudo()._anotar_del_chofer(entrega.picking_id, chofer)


class SaleOrderCobroDelViaje(models.Model):
    _inherit = 'sale.order'

    def _dcasa_falta_del_cliente(self):
        """Lo que el cliente de un pedido contra entrega todavía no ha pagado, ni a la tienda ni al chofer."""
        self.ensure_one()
        if not self.dcasa_contra_entrega:
            return 0.0
        falta = self._dcasa_debia_en_efectivo() - self._dcasa_efectivo_en_libro()
        return falta if self.currency_id.compare_amounts(falta, 0) > 0 else 0.0

    def _dcasa_cobro_salida_de(self, transportista):
        """Un chofer con ficha solo cobra el viaje que lleva o que ya entregó: lo que marcó «no estaba», devolvió o dejó
        ya no es suyo, aunque la salida conserve su nombre."""
        salida = super()._dcasa_cobro_salida_de(transportista)
        viaje = self.env['dcasa.chofer.entrega'].sudo().search([('picking_id', '=', salida.id)], limit=1)
        if viaje and (viaje.estado not in ('tomada', 'entregada')
                      or viaje.chofer_id.transportista_id != transportista):
            return salida.browse()
        return salida


class EnvioPorPagarCobrado(models.Model):
    _inherit = 'dcasa.envio.por.pagar'

    def _pagar(self, chofer=None):
        """El envío se le paga al chofer con el dinero del cliente: si el pedido contra entrega sigue sin cobrar, solo
        Gerencia puede decidir pagarlo igual."""
        self.ensure_one()
        orden = self.sudo().orden_id
        if self.sudo().estado == 'por_pagar' and orden.dcasa_contra_entrega and not (
            self.env.su or self.env.user._dcasa_es_gerencia()
        ):
            orden._dcasa_cobro_tomar()
            falta = orden._dcasa_falta_del_cliente()
            if falta:
                raise AccessError(
                    self.env._(
                        'Todavía falta cobrarle %(falta)s al cliente de %(pedido)s. Registra ese pago primero; si hay '
                        'que pagarle al chofer de todos modos, lo hace Gerencia.',
                        falta=moneda_txt(self.env, falta),
                        pedido=orden.name,
                    )
                )
        return super()._pagar(chofer=chofer)
