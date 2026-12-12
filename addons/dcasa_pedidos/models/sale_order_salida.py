"""«Salió / Devuelto» en el pedido: lo que dicen sus entregas (marca ``dcasa_salida`` de ``stock.picking``) y el viaje.

Solo lectura. Todo sale de lo que ya guardan Odoo (las devoluciones de stock) y ``dcasa_choferes`` (el viaje del chofer:
cuándo lo tomó y si dijo «se devolvió»); aquí no se inventa ningún dato. No hay botón: «Devolver al stock» desde el
pedido es de otro paquete; Bodega lo hace desde su panel."""
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_salida = fields.Selection(
        [('salio', 'Salió'), ('devuelto_parcial', 'Devuelto en parte'), ('devuelto', 'Devuelto')],
        string='Salió / Devuelto', compute='_compute_dcasa_salida', store=True, index='btree_not_null',
        readonly=True,
        help='Salió: ya se entregó de la tienda (al menos una salida hecha). Devuelto: lo entregado volvió al stock, '
             'en parte o todo. Vacío si todavía no salió nada.')
    dcasa_salio_el = fields.Datetime(
        'Salió de la tienda el', compute='_compute_dcasa_salida', store=True, readonly=True,
        help='Cuándo se hizo la última salida de bodega de este pedido.')
    dcasa_devuelta_por_chofer = fields.Boolean(
        'El chofer lo devolvió', compute='_compute_dcasa_salida', store=True, index=True, readonly=True,
        help='El chofer marcó «se devolvió» y la mercancía todavía no volvió al stock (falta recibirla en Bodega).')

    @api.depends('picking_ids.dcasa_salida', 'picking_ids.date_done', 'dcasa_chofer_entrega_ids.estado')
    def _compute_dcasa_salida(self):
        for orden in self:
            salidas = orden.sudo().picking_ids.filtered('dcasa_salida')
            estados = set(salidas.mapped('dcasa_salida'))
            if not salidas:
                orden.dcasa_salida = False
            elif estados == {'devuelto'}:
                orden.dcasa_salida = 'devuelto'
            elif estados == {'salio'}:
                orden.dcasa_salida = 'salio'
            else:
                orden.dcasa_salida = 'devuelto_parcial'
            fechas = [fecha for fecha in salidas.mapped('date_done') if fecha]
            orden.dcasa_salio_el = max(fechas) if fechas else False
            orden.dcasa_devuelta_por_chofer = orden.dcasa_salida != 'devuelto' and any(
                viaje.estado == 'devuelta' for viaje in orden.sudo().dcasa_chofer_entrega_ids)
