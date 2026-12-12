"""Marca «devuelto» ligada a la entrega (y por ella, al pedido): Salió, Devuelto en parte o Devuelto.

Solo se lee de lo que Odoo ya guarda (los movimientos de la devolución, ``returned_move_ids``): nadie la escribe a mano.
Una salida a un cliente que todavía no se hizo no tiene marca; las devoluciones mismas tampoco."""
from odoo import api, fields, models

EPSILON = 0.0001


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    dcasa_salida = fields.Selection(
        [('salio', 'Salió'), ('devuelto_parcial', 'Devuelto en parte'), ('devuelto', 'Devuelto')],
        string='Salió / Devuelto', compute='_compute_dcasa_salida', store=True, index='btree_not_null', readonly=True,
        help='Salió: la entrega a un cliente ya se hizo. Devuelto: lo entregado ya volvió al stock (con una devolución '
             'de Odoo hecha), en parte o todo. Se calcula solo.')

    @api.depends('state', 'picking_type_code', 'return_id', 'location_dest_id.usage',
                 'move_ids.state', 'move_ids.quantity', 'move_ids.returned_move_ids.state',
                 'move_ids.returned_move_ids.quantity')
    def _compute_dcasa_salida(self):
        for entrega in self:
            if entrega.state != 'done' or entrega.picking_type_code != 'outgoing' or entrega.return_id \
                    or entrega.location_dest_id.usage != 'customer':
                entrega.dcasa_salida = False
                continue
            hechos = entrega.move_ids.filtered(lambda m: m.state == 'done')
            salio = sum(hechos.mapped('quantity'))
            devuelto = sum(m.quantity for m in hechos.returned_move_ids if m.state == 'done')
            if salio > EPSILON and devuelto >= salio - EPSILON:
                entrega.dcasa_salida = 'devuelto'
            elif devuelto > EPSILON:
                entrega.dcasa_salida = 'devuelto_parcial'
            else:
                entrega.dcasa_salida = 'salio'
