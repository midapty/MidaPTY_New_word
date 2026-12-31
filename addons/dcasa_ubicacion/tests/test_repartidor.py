"""La página del repartidor (``/repartidor/<secreto>``): cada enlace ve SUS entregas y nada más."""
from datetime import timedelta

from odoo import fields
from odoo.addons.website_dcasa.models.contra_entrega import monto_como_en_la_tienda
from odoo.addons.website_dcasa.tests import test_contra_entrega as base
from odoo.tests import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestRepartidor(base.ContraEntregaComun, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()
        Transportista = cls.env['dcasa.transportista']
        cls.uno = Transportista.create({'name': 'Repartidor Uno', 'tipo': 'externo'})
        cls.dos = Transportista.create({'name': 'Repartidor Dos', 'tipo': 'externo'})

    def asignar(self, transportista, confirmar=True):
        orden = self.pedido_confirmado()
        self.salida(orden).dcasa_transportista_id = transportista
        if confirmar:
            orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.env.flush_all()
        return orden

    def abrir(self, transportista):
        return self.url_open(f'/repartidor/{transportista.sudo().token}')

    def test_cada_enlace_ve_solo_sus_entregas_y_lo_minimo(self):
        mia = self.asignar(self.uno)
        ajena = self.asignar(self.dos)
        pagina = self.abrir(self.uno)
        self.assertEqual(pagina.status_code, 200)
        self.assertIn(mia.name, pagina.text)
        self.assertNotIn(ajena.name, pagina.text, 'no ve entregas de otro')
        self.assertIn('Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 219, self.env.company.currency_id),
            pagina.text)
        self.assertIn('Casa verde', pagina.text)
        for prohibido in ('37.77', '37,77', '100.00', 'Crema de prueba', 'standard_price', 'Precio para revendedores',
                          'Repartidor Dos'):
            self.assertNotIn(prohibido, pagina.text)
        self.assertIn('noindex', pagina.headers['X-Robots-Tag'])
        self.assertEqual(pagina.headers['Cache-Control'], 'no-store')
        otra = self.abrir(self.dos)
        self.assertIn(ajena.name, otra.text)
        self.assertNotIn(mia.name, otra.text)

    def test_guardada_en_el_celular_sale_con_el_icono_de_la_marca(self):
        """Sin apple-touch-icon el iPhone inventa el ícono (una letra o una foto de la página)."""
        texto = self.abrir(self.uno).text
        self.assertEqual(texto.count('rel="apple-touch-icon"'), 1)
        self.assertIn('href="/dcasa_base/static/img/icono/apple-touch-icon.png"', texto)
        self.assertIn('href="/dcasa_base/static/img/icono/logo-512.png"', texto)
        self.assertIn('<meta name="theme-color" content="#0F1E3D"/>', texto)
        for plantilla in ('dcasa_ubicacion.cabeza', 'dcasa_envios.choferes_pagina'):
            with self.subTest(plantilla):
                arch = self.env.ref(plantilla).get_combined_arch()
                self.assertEqual(arch.count('t-call="dcasa_base.icono_inicio"'), 1)

    def test_sin_confirmar_o_ya_entregada_no_sale(self):
        sin_confirmar = self.asignar(self.uno, confirmar=False)
        self.assertNotIn(sin_confirmar.name, self.abrir(self.uno).text)
        sin_confirmar.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.env.flush_all()
        self.assertIn(sin_confirmar.name, self.abrir(self.uno).text)
        self.salida(sin_confirmar).sudo().write({'state': 'done'})
        self.env.flush_all()
        self.assertNotIn(sin_confirmar.name, self.abrir(self.uno).text)

    def test_un_secreto_malo_viejo_o_archivado_da_404(self):
        for token in ('x' * 24, 'corto', 'y' * 70):
            self.assertEqual(self.url_open(f'/repartidor/{token}').status_code, 404)
        viejo = self.uno.sudo().token
        self.uno.sudo().action_nuevo_enlace()
        self.env.flush_all()
        self.assertEqual(self.url_open(f'/repartidor/{viejo}').status_code, 404, 'el enlace viejo ya no sirve')
        self.assertEqual(self.abrir(self.uno).status_code, 200)
        self.dos.active = False
        self.env.flush_all()
        self.assertEqual(self.abrir(self.dos).status_code, 404)

    def test_abrir_la_pagina_no_escribe_en_la_entrega_del_chofer(self):
        orden = self.asignar(self.uno)
        entrega = self.env['dcasa.ubicacion.entrega'].sudo().search([('order_id', '=', orden.id)])
        self.assertTrue(entrega)
        # Vigencia a medias (antes un GET la alargaba) y, en otra, cerrada (antes un GET rotaba su secreto).
        vence = fields.Datetime.now() + timedelta(days=1)
        entrega.write({'vence': vence})
        self.env.flush_all()
        self.assertIn(orden.name, self.abrir(self.uno).text)
        entrega.invalidate_recordset()
        self.assertEqual(entrega.vence, vence, 'un GET no alarga la vigencia')
        cerrada = self.asignar(self.uno)
        otra = self.env['dcasa.ubicacion.entrega'].sudo().search([('order_id', '=', cerrada.id)])
        token = otra.token
        cerrada.sudo().date_order = fields.Datetime.now() - timedelta(days=400)   # pasó el tope: página cerrada
        otra.write({'vence': fields.Datetime.now() - timedelta(days=1)})
        self.assertFalse(otra._abierta())
        self.env.flush_all()
        pagina = self.abrir(self.uno)
        self.assertIn(cerrada.name, pagina.text)
        self.assertNotIn(f'/entrega/{token}', pagina.text, 'una página cerrada no se ofrece')
        otra.invalidate_recordset()
        self.assertEqual(otra.token, token, 'un GET no cambia el secreto de la página del chofer')
