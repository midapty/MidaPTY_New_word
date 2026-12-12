"""El envío no suma a ninguna cifra de ventas: ni al Inicio, ni a las comisiones y puntos de Socios, ni a la meta de
nómina, ni a la ganancia (envío gratis), ni a Camila; y el interruptor lo devuelve todo a como era."""
from odoo import fields
from odoo.addons.dcasa_pedidos.tests.comun_acciones import AccionesComun
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVentasSinEnvio(AccionesComun, TransactionCase):

    def factura_con_envio(self, envio=5.0):
        orden = self.pedido(carrier=self.domicilio, envio=envio)
        orden.website_id = False
        orden.action_confirm()
        return orden, self.facturar(orden)

    def test_el_envio_queda_aparte_en_la_factura_y_el_pedido(self):
        orden, factura = self.factura_con_envio()
        self.assertAlmostEqual(factura.amount_untaxed, 205.0, places=2)
        self.assertAlmostEqual(factura.dcasa_envio_signed, 5.0, places=2)
        self.assertAlmostEqual(factura._dcasa_neto_sin_envio_signed()[factura.id], 200.0, places=2)
        self.assertAlmostEqual(factura._dcasa_total_sin_envio_signed()[factura.id], 214.0, places=2)
        self.assertAlmostEqual(orden._dcasa_neto_sin_envio_pedido()[orden.id], 200.0, places=2)

    def test_interruptor_apagado_el_envio_cuenta_como_antes(self):
        _orden, factura = self.factura_con_envio()
        self.company.dcasa_ventas_sin_envio = False
        self.assertAlmostEqual(factura._dcasa_neto_sin_envio_signed()[factura.id], 205.0, places=2)
        self.assertAlmostEqual(factura._dcasa_total_sin_envio_signed()[factura.id], 219.0, places=2)

    def test_la_nota_de_credito_del_envio_resta_en_negativo(self):
        _orden, factura = self.factura_con_envio()
        nota = self.nota_de_credito(factura)
        self.assertAlmostEqual(nota.dcasa_envio_signed, -5.0, places=2)
        self.assertAlmostEqual(nota._dcasa_neto_sin_envio_signed()[nota.id], -200.0, places=2)

    def test_el_inicio_no_cuenta_el_envio_y_lo_deja_aparte(self):
        hoy = fields.Date.context_today(self.env.user)
        Tablero = self.env['dcasa.tablero']
        antes = Tablero._medir(hoy, hoy, 'facturado')
        self.factura_con_envio()
        self.env.flush_all()
        despues = Tablero._medir(hoy, hoy, 'facturado')
        self.assertAlmostEqual(despues['sin_itbms'] - antes['sin_itbms'], 200.0, places=2)
        self.assertAlmostEqual(despues['envios'] - antes['envios'], 5.0, places=2)
        self.assertAlmostEqual(despues['con_envio'] - antes['con_envio'], 205.0, places=2)
        self.company.dcasa_ventas_sin_envio = False
        todo = Tablero._medir(hoy, hoy, 'facturado')
        self.assertAlmostEqual(todo['sin_itbms'] - antes['sin_itbms'], 205.0, places=2, msg='apagado: como antes')

    def test_envio_gratis_no_baja_la_ganancia(self):
        """El envío gratis (línea en negativo de la promoción) no se cuenta como «rebaja» de la mercancía."""
        _orden, con = self.factura_con_envio(5.0)
        _orden, gratis = self.factura_con_envio(0.0)
        Tablero = self.env['dcasa.tablero']
        g = Tablero._ganancia_por_documento([con.id, gratis.id])
        self.assertAlmostEqual(g[con.id]['utilidad'], g[gratis.id]['utilidad'], places=2)
        self.assertAlmostEqual(g[con.id]['neta'], 200.0, places=2)

    def test_nomina_meta_y_puntos_de_socios_no_cuentan_el_envio(self):
        from odoo.addons.dcasa_nomina.models import meta_ventas
        _orden, factura = self.factura_con_envio()
        self.assertAlmostEqual(meta_ventas.total_sin_itbms(factura), 200.0, places=2)
        self.company.dcasa_ventas_sin_envio = False
        self.assertAlmostEqual(meta_ventas.total_sin_itbms(factura), 205.0, places=2)
