"""El formulario de contacto del sitio: la etiqueta y el aviso al correo de la tienda (models/contacto_web.py)."""
import ast

from odoo import http
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models import politica
from ..models.contacto_web import ETIQUETA, TOPE_POR_HORA


@tagged('post_install', '-at_install')
class TestContactoWeb(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.email = 'tienda@midapty.example'

    def _mensaje(self, **valores):
        return self.env['crm.lead'].create({
            'name': 'Consulta por un producto', 'contact_name': 'Persona De Prueba', 'phone': '6000-0002',
            'email_from': 'persona@example.com', 'description': 'Hola <b>quiero</b> saber si hay.', **valores})

    def test_etiqueta_y_aviso_al_correo_de_la_tienda(self):
        mensaje = self._mensaje()
        correo = mensaje._dcasa_contacto_del_sitio()
        self.assertEqual(mensaje.tag_ids.mapped('name'), [ETIQUETA])
        self.assertEqual(correo.email_to, 'tienda@midapty.example', 'solo al correo de la tienda')
        self.assertFalse(correo.recipient_ids)
        self.assertEqual(correo.subject, 'Contacto del sitio web: Consulta por un producto')
        self.assertEqual(ast.literal_eval(correo.headers)[politica.CABECERA_CORREO], 'contacto')
        self.assertEqual(correo._dcasa_clase(), 'contacto')
        for dato in ('Persona De Prueba', '6000-0002', 'persona@example.com', 'saber si hay'):
            self.assertIn(dato, correo.body_html)
        # la etiqueta no se repite
        self._mensaje()._dcasa_contacto_del_sitio()
        self.assertEqual(self.env['crm.tag'].search_count([('name', '=', ETIQUETA)]), 1)

    def test_lo_que_escribe_la_persona_no_entra_como_codigo(self):
        mensaje = self._mensaje(name='<script>alert(1)</script>', contact_name='<img src=x onerror=alert(2)>')
        correo = mensaje._dcasa_contacto_del_sitio()
        self.assertNotIn('<script', correo.body_html)
        self.assertNotIn('onerror', correo.body_html.replace('onerror=alert(2)&gt;', ''))
        self.assertNotIn('<img', correo.body_html)

    def test_sin_correo_de_la_empresa_se_guarda_y_no_se_manda(self):
        self.env.company.email = False
        mensaje = self._mensaje()
        self.assertFalse(mensaje._dcasa_contacto_del_sitio())
        self.assertEqual(mensaje.tag_ids.mapped('name'), [ETIQUETA], 'la etiqueta sí queda')

    def test_tope_por_hora(self):
        etiqueta = self.env['crm.lead']._dcasa_etiqueta_contacto_web()
        self.env['crm.lead'].create([{'name': f'Relleno {n}', 'tag_ids': [(4, etiqueta.id)]}
                                     for n in range(TOPE_POR_HORA)])
        mensaje = self._mensaje()
        self.assertFalse(mensaje._dcasa_contacto_del_sitio(), 'pasado el tope no sale el aviso')
        self.assertIn(etiqueta, mensaje.tag_ids, 'pero el mensaje queda guardado y etiquetado')

    def test_el_buzon_de_la_tienda_cuenta_como_del_equipo(self):
        internos = self.env['dcasa.correo']._correos_internos()
        self.assertIn('tienda@midapty.example', internos)
        self.assertEqual(politica.puede_salir('contacto', False, 'produccion', ['tienda@midapty.example'], internos),
                         (True, ''))
        self.assertEqual(politica.puede_salir('contacto', True, 'produccion', ['persona@example.com'], internos),
                         (False, politica.MOTIVO_CONTACTO))


@tagged('post_install', '-at_install')
class TestContactoWebFormulario(HttpCase):

    def test_el_formulario_del_sitio_etiqueta_y_avisa(self):
        self.env.company.email = 'tienda@midapty.example'
        antes = self.env['crm.lead'].search([])
        self.authenticate(None, None)
        respuesta = self.url_open('/website/form/crm.lead', data={
            'name': 'ZZ Consulta del formulario', 'contact_name': 'Persona De Prueba',
            'email_from': 'persona@example.com', 'description': 'Quiero saber del envío.',
            'csrf_token': http.Request.csrf_token(self),
        })
        self.assertEqual(respuesta.status_code, 200)
        nuevo = self.env['crm.lead'].search([]) - antes
        self.assertEqual(len(nuevo), 1, respuesta.text[:300])
        self.assertEqual(nuevo.tag_ids.mapped('name'), [ETIQUETA])
        asunto = 'Contacto del sitio web: ZZ Consulta del formulario'
        aviso = self.env['mail.mail'].sudo().search([('subject', '=', asunto)])
        self.assertEqual(aviso.email_to, 'tienda@midapty.example')
