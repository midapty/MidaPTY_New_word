"""La revisión adversaria de los botones que mueven dinero: alguien con mala intención (o un error de pantalla) arma el
asistente con datos ajenos o inflados y llama al servidor directo. Nada de esto debe dejar una nota, un reembolso o un
movimiento de bodega."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .comun_acciones import AccionesComun


@tagged('post_install', '-at_install')
class TestAdversarial(AccionesComun, TransactionCase):

    def _nada_quedo(self, *ordenes):
        for orden in ordenes:
            self.assertFalse(self.notas(orden), 'no debía quedar ninguna nota de crédito')
            self.assertFalse(orden.dcasa_reembolso_ids, 'no debía quedar ninguna fila en el libro de reembolsos')

    def test_factura_de_otro_pedido_en_el_asistente_no_reembolsa(self):
        orden1, _f1 = self.facturada(pagada=True)
        orden2, f2 = self.facturada(pagada=True)
        asistente = self.reembolsar(orden1)
        asistente.factura_id = f2
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        self._nada_quedo(orden1, orden2)

    def test_linea_de_otra_factura_en_el_asistente_no_reembolsa(self):
        orden1, _f1 = self.facturada(pagada=True)
        orden2, f2 = self.facturada(pagada=True)
        asistente = self.reembolsar(orden1)
        ajena = f2.invoice_line_ids.filtered(lambda linea: linea.display_type == 'product')[:1]
        self.env['dcasa.pedido.reembolsar.linea'].with_user(self.gerencia).create({
            'wizard_id': asistente.id, 'linea_id': ajena.id, 'cantidad': 1.0})
        for propia in asistente.linea_ids.filtered(lambda linea: linea.linea_id != ajena):
            propia.cantidad = 0.0
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        self._nada_quedo(orden1, orden2)

    def test_cambiar_el_pedido_del_asistente_despues_de_crearlo_no_confunde(self):
        orden1, _f1 = self.facturada(pagada=True)
        orden2, _f2 = self.facturada(pagada=True)
        asistente = self.reembolsar(orden1)
        asistente.order_id = orden2
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        self._nada_quedo(orden1, orden2)

    def test_montos_inflados_en_el_create_no_cambian_nada(self):
        orden, _f = self.facturada(pagada=True)
        asistente = self.asistente(
            'dcasa.pedido.reembolsar', self.gerencia, orden, total_nota=99999.0, dinero=99999.0,
            devolver_stock=False, sin_devolver_ok=True, dinero_cuando='despues')
        asistente.action_confirmar()
        fila = orden.dcasa_reembolso_ids
        self.assertEqual((len(fila), round(fila.monto, 2), round(fila.monto_dinero, 2)), (1, 219.0, 219.0))

    def test_cantidad_inflada_en_una_linea_se_rechaza(self):
        orden, _f = self.facturada(pagada=True)
        asistente = self.reembolsar(orden)
        asistente.linea_ids[:1].cantidad = 50.0
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        self._nada_quedo(orden)

    def test_no_se_puede_escribir_el_libro_de_reembolsos_a_mano(self):
        orden, _f = self.facturada(pagada=True)
        for usuario in (self.gerencia, self.admin, self.caja, self.vendedora):
            with self.assertRaises(Exception):  # noqa: B017 - da igual cuál: lo que importa es que se niegue
                self.env['dcasa.reembolso'].with_user(usuario).create({
                    'order_id': orden.id, 'monto': 10.0, 'monto_dinero': 10.0, 'motivo': 'a mano'})
        self.assertFalse(orden.dcasa_reembolso_ids)

    def test_tras_una_nota_de_credito_hecha_a_mano_solo_se_reembolsa_lo_que_queda(self):
        orden, factura = self.facturada(pagada=True)
        self.nota_de_credito(factura, cantidad=1)           # alguien ya devolvió 1 de las 2 unidades
        resto = orden._dcasa_resto_de(factura)
        self.assertLess(resto, 219.0)
        asistente = self.reembolsar(orden)
        self.assertLessEqual(asistente.total_nota, resto + 0.005)
        asistente.action_confirmar()
        self.assertEqual(orden._dcasa_resto_de(factura), 0.0)
        otro = self.reembolsar(orden)
        self.assertTrue(otro.bloqueo, 'ya no queda nada por reembolsar')
        with self.assertRaises(UserError):
            otro.action_confirmar()

    def test_un_pedido_en_otra_moneda_no_mueve_dinero_desde_los_botones(self):
        euro = self.env.ref('base.EUR')
        euro.active = True
        lista = self.env['product.pricelist'].create({'name': 'Lista en euros', 'currency_id': euro.id})
        orden = self.pedido(cantidad=2)
        orden.pricelist_id = lista
        orden.website_id = False
        orden.action_confirm()
        self.assertEqual(orden.currency_id, euro)
        self.facturar(orden)
        asistente = self.reembolsar(orden)
        self.assertIn('moneda', asistente.bloqueo)
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        self.assertIn('moneda', self.pagar_asistente(orden).bloqueo)
        self._nada_quedo(orden)

    def test_una_vendedora_ajena_al_pedido_no_lo_cancela_si_no_puede_verlo(self):
        """Si las reglas de Odoo no dejan a la otra vendedora ver el pedido, tampoco puede cancelarlo; si lo puede
        ver, cancelar un pedido sin factura ni dinero es cosa de todo el equipo (decisión pendiente de la dueña)."""
        otra = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Otra Vendedora', 'login': 'pedc_otra_vendedora',
            'group_ids': [Command.set([self.env.ref('base.group_user').id,
                                       self.env.ref('dcasa_base.group_vendedora').id])]})
        orden = self.mostrador()
        orden.user_id = self.vendedora
        puede_ver = bool(orden.with_user(otra).sudo(False).has_access('read'))
        if puede_ver:
            self.assertTrue(self.cancelar(otra, orden).order_id)
        else:
            with self.assertRaises(AccessError):
                self.cancelar(otra, orden)
        self.assertEqual(orden.state, 'sale')
