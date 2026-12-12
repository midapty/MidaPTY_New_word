"""«Salieron / Devueltos» de Bodega con el viaje del chofer: quién la llevó y «se devolvió» → falta recibirla."""
from odoo.tests import tagged

from .common import ChoferesComun


@tagged('post_install', '-at_install')
class TestBodegaSalidasChofer(ChoferesComun):

    def test_el_chofer_que_devolvio_se_ve_por_recibir_y_al_devolver_al_stock_deja_de_serlo(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        salida = self.entrega_envio
        for movimiento in salida.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
            movimiento.picked = True
        salida.button_validate()
        entrega._marcar(self.luis, 'devuelta', nota='Nadie recibió el pedido')

        def tarjeta():
            salidas = self.Bodega.with_user(self.bodeguero).salidas()['entregas']
            return next(t for t in salidas if t['id'] == salida.id)
        t = tarjeta()
        self.assertEqual((t['chofer'], t['por_recibir'], t['salida']), ('Luis Inventado', True, 'salio'))
        self.Bodega.with_user(self.bodeguero).devolver(
            salida.id, [{'id': m.id, 'cantidad': m.quantity} for m in salida.move_ids])
        t = tarjeta()
        self.assertEqual((t['por_recibir'], t['salida']), (False, 'devuelto'))

    def test_sin_viaje_no_hay_chofer(self):
        salida = self.entrega_retiro
        for movimiento in salida.move_ids:
            movimiento.quantity = movimiento.product_uom_qty
            movimiento.picked = True
        salida.button_validate()
        salidas = self.Bodega.with_user(self.bodeguero).salidas()['entregas']
        t = next(t for t in salidas if t['id'] == salida.id)
        self.assertEqual((t['chofer'], t['por_recibir']), ('', False))
