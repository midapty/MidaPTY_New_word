"""El chofer anota desde su enlace el efectivo que cobró (``/repartidor/<secreto>``).

El monto lo decide SIEMPRE el servidor (lo que falta por cobrar del pedido: lo que se debía cobrar menos lo que el
libro ya tiene anotado); el chofer solo toca «Anoté el efectivo». Pasa por el mismo ``_registrar`` de Caja (mismas
reglas: nada de cobrar dos veces con un cobro de Yappy o tarjeta abierto) y por el mismo candado del pedido, así dos
toques seguidos o un cobro a la vez no duplican nada. El libro no se edita ni se borra: si el chofer se equivocó, Caja
lo corrige con un asiento contrario.
"""

from odoo import SUPERUSER_ID, api, models
from odoo.exceptions import UserError


class EfectivoMovimientoAuto(models.Model):
    _inherit = 'dcasa.efectivo.movimiento'

    @api.model
    def _anotar_del_chofer(self, salida, chofer):
        """Anota lo que falta por cobrar del pedido de ``salida``. Devuelve el monto anotado (0 si ya estaba todo)."""
        salida = salida.sudo()
        orden = salida.sale_id
        if not orden or not orden.dcasa_contra_entrega or orden.state != 'sale':
            raise UserError(self.env._('Solo se anota efectivo de un pedido contra entrega.'))
        viaje = self.env['dcasa.chofer.entrega'].sudo().search([('picking_id', '=', salida.id)], limit=1)
        if salida.dcasa_transportista_id != chofer.sudo().transportista_id or (
            viaje and (viaje.chofer_id != chofer or viaje.estado not in ('tomada', 'entregada'))
        ):
            raise UserError(self.env._('Este pedido ya no lo llevas tú: no se anotó nada. Llama a la tienda.'))
        orden._dcasa_cobro_tomar()  # el mismo candado de los cobros: el segundo toque ve lo que hizo el primero
        salida.invalidate_recordset()
        faltante = orden.currency_id.round(orden._dcasa_debia_en_efectivo() - orden._dcasa_efectivo_en_libro())
        if faltante <= 0:
            return 0.0
        self.with_user(SUPERUSER_ID)._registrar(
            salida, 'cobrado', faltante, self.env._('Lo anotó el chofer %s desde su enlace.', chofer.name)
        )
        return faltante
