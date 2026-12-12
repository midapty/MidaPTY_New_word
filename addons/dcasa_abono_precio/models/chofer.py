"""El chofer y el pedido con abono: UN solo gancho.

``dcasa.chofer.entrega._pedido_liberado_por_pago`` (dcasa_choferes) dice hoy «solo pagado completo». Aquí se le suma un caso:
abono recibido + saldo contra entrega + una persona ya confirmó el pedido con el cliente
(``sale.order._dcasa_abono_libera_al_chofer``). Nada más cambia en el módulo de choferes.
"""
from odoo import api, models


class DcasaChoferEntrega(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    @api.model
    def _pedido_liberado_por_pago(self, pedido, pago):
        return super()._pedido_liberado_por_pago(pedido, pago) or bool(
            pedido and pedido.sudo()._dcasa_abono_libera_al_chofer())
