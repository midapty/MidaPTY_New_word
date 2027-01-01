"""El enlace único (``/mi-compra``, docs/ENLACE_UNICO.md): todos mandan el mismo, se confirma la dirección antes de
pagar, el servidor cierra la puerta del pago y al chat no llega ningún dato del cliente."""
import json
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.addons.dcasa_envios.controllers.choferes import reiniciar_limite
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, tagged

from .common import AHORA
from .test_compra_cliente import CompraCase
from .test_comprobante import SALUDO
from .test_envio_conversaciones import CERCA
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


class UnicoCase(CompraCase):

    def a_domicilio(self):
        """Datos completos y a domicilio con su envío sumado: solo falta que diga que va para esa dirección."""
        self.poner('domicilio', lugar_id=self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar'].id)
        compra = self.compra()
        self.env.invalidate_all()
        return compra

    def avisos_del_chat(self):
        return self.env['dcasa.mensaje'].sudo().search([('conversacion_id', '=', self.conv.id),
                                                         ('tipo', '=', 'aviso')]).mapped('texto')

    def pago_en_linea(self, orden=None):
        orden = orden or self.orden
        proveedor = self.env['payment.provider'].sudo().with_context(active_test=False).search(
            [('dcasa_contra_entrega', '=', False)], limit=1)
        metodo = self.env['payment.method'].sudo().with_context(active_test=False).search([], limit=1)
        return self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'amount': orden.amount_total,
            'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id, 'operation': 'online_redirect',
            'sale_order_ids': [Command.set(orden.ids)]})


@tagged('post_install', '-at_install')
class TestEstePedidoVaParaEstaDireccion(UnicoCase):
    """2. «¿Este pedido va para esta dirección?» antes de pagar."""

    def test_a_domicilio_se_pregunta_y_con_el_si_paga(self):
        compra = self.a_domicilio()
        estado = compra._como_lo_ve()
        self.assertEqual(estado['faltan'], ['confirmar'])
        self.assertFalse(estado['puede_pagar'] or estado['directo'])
        self.assertFalse(estado['una_sola_vez'], 'no le falta ningún dato: no se le dice «una sola vez»')
        entrega = estado['entrega']
        self.assertEqual(entrega['como'], 'domicilio')
        self.assertIn('Call•••', entrega['donde'])
        self.assertNotIn('portón', json.dumps(estado, ensure_ascii=False), 'las indicaciones, tapadas')
        self.assertFalse(compra._pagar({'huella': estado['huella']})['ok'])
        r = compra._confirmar_direccion({'casa': 'otra'})
        self.assertFalse(r['ok'])
        self.assertIn('cambió', r['aviso'])
        r = compra._confirmar_direccion({'casa': entrega['huella']})
        self.assertTrue(r['ok'], r)
        self.assertTrue(r['estado']['puede_pagar'], r['estado']['faltan'])
        self.assertTrue(any('confirmó a dónde va' in t for t in self.avisos_del_chat()))
        self.assertTrue(compra._pagar({'huella': r['estado']['huella']})['ok'])

    def test_si_cambia_la_direccion_se_pregunta_otra_vez(self):
        compra = self.a_domicilio()
        compra._confirmar_direccion({'casa': compra._como_lo_ve()['entrega']['huella']})
        self.assertNotIn('confirmar', compra._como_lo_ve()['faltan'])
        for cambio in ({'street2': 'Casa 13, portón verde'}, {'street': 'Calle 9, Barriada Nueva'}):
            self.cliente.sudo().write(cambio)
            self.env.invalidate_all()
            self.assertIn('confirmar', compra._como_lo_ve()['faltan'], cambio)
            compra._confirmar_direccion({'casa': compra._como_lo_ve()['entrega']['huella']})
        self.cliente.sudo()._dcasa_poner_ubicacion(*CERCA, 'pin', confirmada=True)
        self.env.invalidate_all()
        self.assertIn('confirmar', compra._como_lo_ve()['faltan'], 'otro punto en el mapa')

    def test_no_a_otra_abre_el_mapa_y_la_guarda_aparte(self):
        compra = self.a_domicilio()
        r = compra._poner_entrega({'version': compra.version, 'opcion': 'mapa', 'otra': True})
        self.assertTrue(r['ok'], r)
        mapa = self.env['dcasa.ubicacion.enlace']._del_secreto(r['ir'].rsplit('/', 1)[1])
        mapa.with_env(compra.env)._confirmar(*CERCA, 'pin', referencia='Casa 30, de rejas')
        self.env.invalidate_all()
        casa = self.orden.partner_shipping_id
        self.assertNotEqual(casa, self.cliente)
        self.assertEqual((casa.parent_id, casa.dcasa_otra_casa), (self.cliente, True))
        self.assertEqual(self.cliente.street2, 'Casa 12, portón negro', 'la suya no se pisa')
        estado = compra._como_lo_ve()
        self.assertNotIn('confirmar', estado['faltan'], 'la que acaba de marcar ya cuenta como confirmada')
        self.assertTrue(estado['puede_pagar'], estado['faltan'])

    def test_a_retiro_no_se_pregunta(self):
        self.poner('retiro')
        estado = self.compra()._como_lo_ve()
        self.assertEqual((estado['faltan'], estado['entrega']['como']), ([], 'retiro'))
        self.assertTrue(estado['puede_pagar'])

    def test_a_la_agencia_no_se_pregunta_y_dice_a_donde_va(self):
        self.poner('transporte')
        estado = self.compra()._como_lo_ve()
        self.assertEqual(estado['entrega']['como'], 'agencia')
        self.assertNotIn('confirmar', estado['faltan'])
        self.assertIn('sucursal', estado['entrega']['donde'].lower())

    def test_la_decision_de_la_entrega_sigue_siendo_la_de_siempre(self):
        """Marcar la casa pasa por ``Reglas._decidir`` (su candado, sus frenos y el total al día)."""
        self.vaciar(vat='8-765-1234', email='rosa.p@gmail.com', name='Rosa María Prueba')
        compra = self.compra()
        Reglas = type(self.env['dcasa.envio.reglas'])
        with patch.object(Reglas, '_decidir', autospec=True, side_effect=Reglas._decidir) as decidir:
            self.marcar(compra)
        self.assertEqual(decidir.call_args.args[2], 'domicilio')
        self.assertTrue(decidir.call_args.kwargs['forzar'])


@tagged('post_install', '-at_install')
class TestSeLlenaUnaSolaVez(UnicoCase):
    """3. Cuando pide datos: «Esto se llena una sola vez»."""

    def test_solo_cuando_pide_datos(self):
        self.vaciar()
        compra = self.compra()
        self.assertTrue(compra._como_lo_ve()['una_sola_vez'])
        self.completa(compra)
        self.assertFalse(compra._como_lo_ve()['una_sola_vez'])

    def test_sin_celular_en_su_ficha_la_pagina_igual_abre(self):
        compra = self.a_domicilio()
        compra.partner_id.sudo().phone = False
        self.assertIn('valor', compra._como_lo_ve()['datos']['celular'])


@tagged('post_install', '-at_install')
class TestLaPuertaDelServidor(UnicoCase):
    """4. El servidor decide si se abre un pago: la página, el portal, ``/transaction`` y el pago que nace."""

    def test_sin_la_direccion_confirmada_ningun_camino_abre_el_pago(self):
        compra = self.a_domicilio()
        orden = self.orden
        # Lista para cobrarse completa, como la deja el enlace de pago: aun así no ofrece pagar.
        orden.sudo().write({'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0})
        porque = orden._dcasa_compra_por_que_no_paga()
        self.assertIn('confirma a dónde va', porque)
        self.assertIn('No se te cobró nada', porque)
        self.assertFalse(orden._has_to_be_paid())
        self.assertEqual(orden._dcasa_enlace_puede_abrir_pago(), porque)
        with self.assertRaisesRegex(ValidationError, 'confirma a dónde va'), self.env.cr.savepoint():
            self.pago_en_linea()
        compra._confirmar_direccion({'casa': compra._como_lo_ve()['entrega']['huella']})
        self.assertIsNone(orden._dcasa_compra_por_que_no_paga())
        self.assertTrue(compra._pagar({'huella': compra._huella_del_pedido()})['ok'])
        self.assertTrue(orden._has_to_be_paid())
        self.assertTrue(self.pago_en_linea())

    def test_solo_para_las_cotizaciones_con_el_enlace_unico(self):
        self.poner('domicilio', lugar_id=self.env['dcasa.ubicacion'].sudo()._zona(*CERCA)['lugar'].id)
        self.assertIsNone(self.orden._dcasa_compra_por_que_no_paga(), 'sin el enlace único, como siempre')
        self.compra()
        self.assertTrue(self.orden._dcasa_compra_por_que_no_paga())
        self.za_ajustes.sudo().cliente_completa_datos = False
        self.assertIsNone(self.orden._dcasa_compra_por_que_no_paga(), 'apagado, como siempre')

    def test_nunca_frena_un_pago_que_ya_empezo(self):
        compra = self.a_domicilio()
        compra._confirmar_direccion({'casa': compra._como_lo_ve()['entrega']['huella']})
        self.assertTrue(compra._pagar({'huella': compra._huella_del_pedido()})['ok'])
        primero = self.pago_en_linea()
        primero.state = 'pending'
        self.orden.sudo().dcasa_compra_donde = 'otra'   # algo cambió después de que empezó a pagar
        self.env.invalidate_all()
        self.assertIsNone(self.orden._dcasa_compra_por_que_no_paga())
        self.assertTrue(self.pago_en_linea(), 'no se frena ni se cambia el que ya empezó')

    def test_faltan_datos_tambien_frena(self):
        self.vaciar()
        self.compra()
        self.assertIn('completa tus datos', self.orden._dcasa_compra_por_que_no_paga())
        self.assertFalse(self.orden._has_to_be_paid())


@tagged('post_install', '-at_install')
class TestAlChatSoloQueCompleto(UnicoCase):
    """6. Al hilo del chat no llega ni el nombre, ni el documento, ni el correo: eso queda en la nota del pedido."""

    def test_el_chat_solo_dice_que_completo_sus_datos(self):
        self.vaciar()
        compra = self.compra()
        self.completa(compra)
        avisos = ' '.join(self.avisos_del_chat())
        self.assertIn('completó sus datos', avisos)
        for privado in ('Rosa María Prueba', '8-765-1234', 'rosa.prueba@gmail.com'):
            self.assertNotIn(privado, avisos)
        notas = ' '.join(self.orden.message_ids.mapped('body'))
        for dato in ('Rosa María Prueba', '8-765-1234', 'rosa.prueba@gmail.com'):
            self.assertIn(dato, notas, 'el detalle, en la nota interna del pedido')


@tagged('post_install', '-at_install')
class TestPrecioDelEnvioPuestoAMano(UnicoCase):
    """7. Marca su casa por primera vez y el envío lo había puesto una persona: el precio se queda y sale la tarea."""

    def test_el_precio_se_queda_y_sale_la_tarea(self):
        self.vaciar(vat='8-765-1234', email='rosa.p@gmail.com', name='Rosa María Prueba')
        self.orden.set_delivery_line(self.env['sale.order'].sudo()._dcasa_envio_transportista(), 35.0)
        compra = self.compra()
        total = self.orden.amount_total
        self.marcar(compra)
        self.assertEqual(self.orden.amount_total, total, 'el precio que puso la persona se queda')
        self.assertTrue(self.tareas().filtered(lambda t: t.summary == 'Revisar el precio del envío'))
        estado = compra._como_lo_ve()
        self.assertTrue(estado['puede_pagar'], estado['faltan'])
        self.assertIsNone(self.orden._dcasa_compra_por_que_no_paga(), 'no frena el pago')


@tagged('post_install', '-at_install')
class TestLaPuertaPorHttp(UnicoCase, HttpCase):
    """4. La misma puerta en la página del pedido (también con ``payment_amount``) y en ``/transaction``; 3. el aviso
    «Esto se llena una sola vez» en la página; 2. la acción «confirmar»."""

    def setUp(self):
        super().setUp()
        reiniciar_limite()
        self.addCleanup(reiniciar_limite)

    def transaccion(self):
        proveedor = self.env['payment.provider'].sudo().search([('code', '=', 'none')], limit=1)
        return self.url_open(
            f'/my/orders/{self.orden.id}/transaction',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'id': 1, 'params': {
                'access_token': self.orden.access_token, 'provider_id': proveedor.id, 'payment_method_id': 0,
                'token_id': None, 'amount': self.orden.amount_total, 'flow': 'redirect',
                'tokenization_requested': False, 'landing_route': self.orden.get_portal_url()}}),
            headers={'Content-Type': 'application/json'}).json()

    def post(self, compra, accion, cuerpo):
        return self.url_open(f'{compra._ruta()}/{accion}', data=json.dumps(cuerpo),
                             headers={'Content-Type': 'application/json'}).json()

    def test_el_portal_y_transaction_no_abren_el_pago_sin_confirmar(self):
        compra = self.a_domicilio()
        self.orden.sudo().write({'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0})
        self.orden._portal_ensure_token()
        self.env.flush_all()
        ruta = self.orden.get_portal_url(query_string=f'&allow_payment=yes&payment_amount={self.orden.amount_total}')
        self.assertNotIn('o_sale_portal_paynow', self.url_open(ruta).text)
        error = json.dumps(self.transaccion().get('error', {}), ensure_ascii=False)
        self.assertIn('confirma a dónde va', error)
        huella = self.post(compra, 'estado', {})['estado']['entrega']['huella']
        r = self.post(compra, 'confirmar', {'casa': huella})
        self.assertTrue(r['ok'], r)
        self.assertTrue(r['estado']['puede_pagar'])
        self.assertIn('o_sale_portal_paynow', self.url_open(ruta).text)

    def test_la_pagina_dice_que_se_llena_una_sola_vez(self):
        self.vaciar()
        compra = self.compra()
        self.env.flush_all()
        html = self.url_open(compra._ruta()).text
        self.assertIn('Esto se llena una sola vez', html)
        self.assertIn('¿Este pedido va para esta dirección?', html)
        self.assertTrue(self.post(compra, 'estado', {})['estado']['una_sola_vez'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestNoVamosDentroDeLaPagina(EntregaCase):
    """5. A un lugar sin cobertura: se le explica en su página, con la opción de otra dirección, y no paga."""

    def setUp(self):
        super().setUp()
        if 'dcasa.envio.zona.tarifa' not in self.env:
            self.skipTest('La tabla de envío por provincia es de dcasa_envio_zonas (no instalado en esta base).')
        self.ajustes.cliente_completa_datos = True

    def test_se_explica_y_ofrece_otra_direccion(self):
        partner, _c, _l, caso = self.caso_de_persona('Nayeli Lejana', '61030193')
        orden = self.con_envio_escrito(caso)
        self.completar_datos(partner)
        provincia = self.env['website']._dcasa_zonas_provincias()[:1]
        partner.sudo().write({'state_id': provincia.id, 'city': 'La Chorrera'})
        self.za.za_enviar(caso.id, SALUDO)
        r = self.za.za_enlace_de_pago(caso.id, orden.id)   # hasta aquí sí llegábamos
        self.assertIn('/mi-compra/', r['enlace'])
        compra = self.env['dcasa.compra.enlace'].sudo().search([('orden_id', '=', orden.id)])
        # La tabla cambia después: ese lugar queda «Sin cobertura».
        self.env['dcasa.envio.zona.tarifa'].create({'servicio': 'propio', 'state_id': provincia.id,
                                                    'distrito': 'La Chorrera', 'precio': 0, 'estado': 'no'})
        orden.sudo()._dcasa_zona_sitio_que_rige().write({'dcasa_zonas_activo': True, 'dcasa_flete_activo': False,
                                                         'dcasa_envio_gratis': False})
        self.env.invalidate_all()
        estado = compra._como_lo_ve()
        self.assertIn('no_vamos', estado['faltan'])
        self.assertIn('La Chorrera', estado['entrega']['vetado'])
        self.assertFalse(estado['puede_pagar'])
        self.assertIn('no hacemos envíos a', orden._dcasa_compra_por_que_no_paga())
        self.assertIn('otra dirección', orden._dcasa_compra_por_que_no_paga())
        otra = compra._poner_entrega({'version': compra.version, 'opcion': 'mapa', 'otra': True})
        self.assertTrue(otra['ok'] and otra['ir'].startswith('/u/'), otra)
