"""El libro del efectivo NO se toca; solo se le agrega una puerta más: Caja no puede anotar efectivo cobrado de un
pedido
que tiene un cobro con Yappy o tarjeta abierto, pagado o esperando revisión (sería cobrar dos veces). Lo cobrado por
Yappy o tarjeta tampoco entra al libro ni a «pendiente de rendir»: ese dinero no pasa por las manos del chofer."""
from odoo import api, models
from odoo.exceptions import UserError


class EfectivoMovimiento(models.Model):
    _inherit = 'dcasa.efectivo.movimiento'

    @api.model
    def _registrar(self, entrega, tipo, monto, motivo=None):
        if tipo == 'cobrado':
            self._exigir_caja()
            orden = entrega.sudo().sale_id
            if orden:
                # El mismo candado con que se abre un cobro: uno de los dos gana, el otro ve lo que hizo.
                orden._dcasa_cobro_tomar()
                if orden._dcasa_cobro_en_curso() or orden._dcasa_cobro_con_dinero():
                    raise UserError(self.env._(
                        'El pedido %s tiene un cobro con Yappy o tarjeta abierto o pagado: anotar además efectivo '
                        'sería cobrar dos veces. Mira el cobro en el pedido (pestaña «Cobros del chofer»).',
                        orden.name))
        return super()._registrar(entrega, tipo, monto, motivo)

    def action_corregir(self, motivo=None):
        """Corregir un cobrado toma el pedido: si a la vez el chofer marca «Entregado», uno ve lo que hizo el otro."""
        self._exigir_caja()
        self.sudo().order_id._dcasa_cobro_tomar()
        return super().action_corregir(motivo)
