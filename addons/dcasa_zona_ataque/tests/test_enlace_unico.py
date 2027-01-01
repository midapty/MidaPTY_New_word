"""El enlace único (``/mi-compra``, docs/ENLACE_UNICO.md): todos mandan el mismo, se confirma la dirección antes de
pagar, el servidor cierra la puerta del pago y al chat no llega ningún dato del cliente."""
from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import SALUDO
from .test_compra_cliente import CompraCase
from .test_envio_ubicacion import EntregaCase


@tagged('post_install', '-at_install')
class TestUnSoloEnlace(CompraCase):
    """1. Con los datos completos también sale ``/mi-compra``: la vendedora, la Zona y Juan mandan el mismo."""

    def test_la_vendedora_con_todo_completo_manda_mi_compra(self):
        r = self.sacar(entrega='retiro')
        self.assertTrue(r['listo'], r['faltan'])
        self.assertIn('/mi-compra/', r['enlace'])
        self.assertFalse(r.get('completa_cliente'), 'no falta nada: la ventana dice «Listo»')
        compra = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', self.orden.id)])
        self.assertEqual(compra._url(), r['enlace'])
        self.assertTrue(self.orden.dcasa_compra_enlace)
        enviado = self.sacar(entrega='retiro', enviar=True)
        self.assertEqual(enviado['enlace'], r['enlace'], 'copiarlo y mandarlo dan el mismo')
        texto = self.ultimo_enviado()
        self.assertIn(r['enlace'], texto)
        self.assertNotIn('/my/orders/', texto)
        self.assertNotIn('Completa aquí los datos que faltan', texto, 'no le falta nada: no se le dice eso')

    def test_apagado_o_confirmada_o_un_agente_siguen_con_el_de_antes(self):
        self.za_ajustes.sudo().cliente_completa_datos = False
        self.assertIn('allow_payment=yes', self.sacar(entrega='retiro')['enlace'])
        self.za_ajustes.sudo().cliente_completa_datos = True
        self.orden.action_confirm()
        r = self.sacar()
        self.assertIn('/my/orders/', r['enlace'], 'una venta confirmada se cobra como siempre')
        faltan = self.env['dcasa.enlace.pago']._faltantes(self.orden)
        self.assertFalse(self.env['dcasa.compra.enlace']._sirve_para(self.orden, self.agente, faltan))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnSoloEnlaceDesdeLaZona(EntregaCase):

    def setUp(self):
        super().setUp()
        self.ajustes.cliente_completa_datos = True

    def test_la_zona_con_todo_completo_manda_mi_compra(self):
        partner, _conv, _lead, caso = self.caso_de_persona('Nayeli Única', '61030191')
        self.completar_datos(partner)
        orden = self.cotizada(caso)
        self.za.za_enviar(caso.id, SALUDO)
        visto = self.za.za_enlace_de_pago(caso.id, orden.id)
        self.assertTrue(visto['listo'], visto['faltan'])
        self.assertIn('/mi-compra/', visto['enlace'])
        r = self.za.za_enlace_de_pago(caso.id, orden.id, enviar=True)
        self.assertTrue(r['enviado'] or r['programado'], r)
        self.assertEqual(r['enlace'], visto['enlace'])
        self.assertIn(visto['enlace'], self.envios()[-1]['texto'])

    def test_enviar_pago_web_de_la_persona_tambien(self):
        partner, _conv, _lead, caso = self.caso_de_persona('Nayeli Web', '61030192')
        self.completar_datos(partner)
        orden = self.cotizada(caso)
        self.za.za_enviar(caso.id, SALUDO)
        r = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertIn('/mi-compra/', r['enlace'])
        self.assertIn('/mi-compra/', self.envios()[-1]['texto'])
