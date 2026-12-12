"""Lo que el sistema de choferes le cuenta a «Salieron / Devueltos» de Bodega: quién la llevó y si dijo «se devolvió».

Solo lee ``dcasa.chofer.entrega`` (con ``sudo``: Bodega no lee choferes; de aquí sale el nombre y un sí o no, sin
teléfono ni dirección). No mueve inventario: la mercancía vuelve al stock con «Devolver al stock» de Bodega."""
from odoo import api, models


class DcasaBodegaChoferes(models.AbstractModel):
    _inherit = 'dcasa.bodega'

    @api.model
    def _datos_de_chofer(self, entregas):
        datos = super()._datos_de_chofer(entregas)
        viajes = self.env['dcasa.chofer.entrega'].sudo().search([('picking_id', 'in', entregas.ids)])
        for viaje in viajes:
            datos[viaje.picking_id.id] = {
                'chofer': viaje.chofer_id.name or '',
                'estado': viaje.estado,
                'devuelta': viaje.estado == 'devuelta',
            }
        return datos
