"""Las pantallas «Reembolsar» y «Devolver al stock» guardan como lo hace el navegador: solo mandan los campos que se
ven en la lista. Si la lógica dependiera de un campo que la lista no trae, el botón fallaría con «Falta el valor
requerido» (así pasó con ``linea_id`` y ``move_id``). ``Form`` de Odoo imita al navegador."""
from odoo.tests import Form, TransactionCase, tagged

from .comun_acciones import AccionesComun


@tagged('post_install', '-at_install')
class TestPantallaLineas(AccionesComun, TransactionCase):

    def _form(self, modelo, usuario, orden):
        return Form(self.env[modelo].with_user(usuario).with_context(default_order_id=orden.id))

    def test_reembolsar_guarda_con_lo_que_manda_el_navegador(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        with self._form('dcasa.pedido.reembolsar', self.gerencia, orden) as pantalla:
            pantalla.motivo = 'Prueba de pantalla'
            self.assertTrue(pantalla.linea_ids._records, 'la pantalla trae las líneas de la factura')
        asistente = pantalla.save()
        self.assertTrue(asistente.linea_ids)
        for linea in asistente.linea_ids:
            self.assertTrue(linea.linea_id, 'cada línea sabe de qué línea de la factura viene')
            self.assertEqual(linea.producto_id, linea.linea_id.product_id)

    def test_devolver_guarda_con_lo_que_manda_el_navegador(self):
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        with self._form('dcasa.pedido.devolver', self.vendedora, orden) as pantalla:
            pantalla.motivo = 'Prueba de pantalla'
            self.assertTrue(pantalla.linea_ids._records, 'la pantalla trae los productos que salieron')
        asistente = pantalla.save()
        self.assertTrue(asistente.linea_ids)
        for linea in asistente.linea_ids:
            self.assertTrue(linea.move_id)
        asistente.action_confirmar()
        self.assertEqual(orden.dcasa_estado_simple, 'devuelto')
