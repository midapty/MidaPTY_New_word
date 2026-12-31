"""El envío por provincia (docs/ENVIO_POR_PROVINCIA.md). Las tarifas y la empresa de aquí son DE PRUEBA."""
import base64
import csv
import io
import itertools
from unittest.mock import patch

from odoo import Command
from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoDatos, PlazoEnLaTienda
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from ..models.guias import COLUMNAS, plano

EMPRESA = 'Mensajería Zeta'
TELEFONOS = itertools.count(1)       # un celular, una persona


class ZonasDatos(PlazoDatos):

    @classmethod
    def preparar_zonas(cls):
        cls.provincias = {p.name: p for p in cls.env['website']._dcasa_zonas_provincias()}
        cls.Tarifa = cls.env['dcasa.envio.zona.tarifa']
        cls.env['dcasa.envio.no.vamos'].search([]).active = False      # estas pruebas usan Darién con tarifa
        # Con diferencias a la vista: así se prueba la cuenta. El ajuste de fábrica tiene su propia prueba.
        cls.website.write({'dcasa_zonas_activo': True, 'dcasa_zonas_empresa': EMPRESA,
                           'dcasa_zonas_sin_diferencia': False})
        cls.mueble.product_tmpl_id.dcasa_envio_parte = 8
        metodos = cls.env['delivery.carrier'].search([('dcasa_zona_mensajeria', '=', True)])
        cls.agencia = metodos.filtered('dcasa_zona_agencia')
        cls.mensajeria = metodos - cls.agencia
        for servicio, provincia, distrito, precio in (
                ('propio', 'Panamá', '', 8.0), ('propio', 'Chiriquí', '', 12.0), ('propio', 'Darién', '', 12.0),
                ('mensajeria', 'Chiriquí', '', 9.0), ('mensajeria', 'Chiriquí', 'Barú', 15.0),
                ('mensajeria', 'Panamá', '', 7.0)):
            cls.Tarifa.create({'servicio': servicio, 'state_id': cls.provincias[provincia].id, 'distrito': distrito,
                               'precio': precio})

    def cliente_de(self, provincia, ciudad='Ciudad de prueba'):
        return self.env['res.partner'].create({
            'name': 'Cliente de zona', 'city': ciudad, 'country_id': self.env.ref('base.pa').id,
            'state_id': self.provincias[provincia].id if provincia else False})

    def agencia_de_prueba(self, **valores):
        return self.env['dcasa.envio.agencia'].create({
            'name': 'AGENCIA ZETA', 'state_id': self.provincias['Chiriquí'].id, 'lugar': 'DAVID', 'estado': 'si',
            'direccion': 'Calle de prueba', 'telefono': '000-0000', **valores})

    def linea(self, orden):
        return orden.order_line.filtered('is_delivery')


@tagged('post_install', '-at_install')
class TestZonasApagado(PlazoDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()

    def test_de_fabrica_apagado_y_sin_cifras(self):
        nuevo = self.env['website'].create({'name': 'Sitio sin zonas'})
        self.assertFalse(nuevo.dcasa_zonas_activo)
        self.assertEqual((nuevo.dcasa_zonas_modo, nuevo.dcasa_zonas_absorbe, nuevo.dcasa_zonas_margen),
                         ('incluido', 2, 30), 'los dos topes son los que dijo el dueño')
        self.assertFalse(self.env['product.template'].search_count([('dcasa_envio_parte', '!=', 0)]))
        self.assertFalse(self.env['dcasa.envio.zona.tarifa'].search_count([]))
        self.assertFalse(self.env['delivery.carrier'].with_context(active_test=False).search_count(
            [('dcasa_zona_mensajeria', '=', True)]))

    def test_con_tarifas_pero_apagado_nada_cambia(self):
        provincia = self.env['website']._dcasa_zonas_provincias()[0]
        self.env['dcasa.envio.zona.tarifa'].create({'servicio': 'propio', 'state_id': provincia.id, 'precio': 12.0})
        cliente = self.env['res.partner'].create({'name': 'Cliente', 'state_id': provincia.id})
        orden = self.orden_web(self.domicilio, cliente=cliente)
        self.assertTrue(self.domicilio._dcasa_sale_por_cotizar(orden))
        self.assertEqual(orden.order_line.filtered('is_delivery').price_unit, 0)
        self.assertFalse(self.env.ref('base.pa').state_required)


@tagged('post_install', '-at_install')
class TestZonas(ZonasDatos, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()
        cls.preparar_zonas()

    def test_encender_y_apagar(self):
        pais = self.env.ref('base.pa')
        self.assertTrue(pais.state_required)
        self.assertEqual(len(pais.state_ids), 14)
        self.assertEqual((len(self.mensajeria), len(self.agencia)), (1, 1))
        self.website.dcasa_zonas_activo = False
        self.assertFalse(pais.state_required)
        self.website.dcasa_zonas_activo = True
        self.assertEqual(self.env['delivery.carrier'].search_count([('dcasa_zona_mensajeria', '=', True)]), 2)
        self.assertEqual(len(pais.state_ids), 14)

    def test_la_hora_de_corte_solo_con_el_motorizado_y_sin_viaje(self):
        orden = self.orden_web(self.domicilio, cliente=self.cliente_de('Panamá'))
        metodos = self.domicilio | self.mensajeria
        self.assertFalse(orden._dcasa_zona_textos(self.domicilio, metodos)['corte'])
        for hora, dicho in ((15, 'antes de las 3:00 p. m.'), (12, '12:00 p. m.'), (9, '9:00 a. m.')):
            self.website.dcasa_zonas_corte = hora
            self.assertIn(dicho, orden._dcasa_zona_textos(self.domicilio, metodos)['corte'])
        self.assertFalse(orden._dcasa_zona_textos(self.mensajeria, metodos)['corte'])
        self.Tarifa.search([('servicio', '=', 'propio')]).viaje = True
        self.assertFalse(orden._dcasa_zona_textos(self.domicilio, metodos)['corte'])
        with self.assertRaises(ValidationError):
            self.website.dcasa_zonas_corte = 24

    def test_lo_que_ya_trae_el_precio_no_se_cobra_dos_veces(self):
        ciudad = self.orden_web(self.domicilio, cliente=self.cliente_de('Panamá'))
        self.assertEqual(self.linea(ciudad).price_unit, 0)
        self.assertTrue(self.linea(ciudad).dcasa_envio_gratis)
        self.assertFalse(self.domicilio._dcasa_sale_por_cotizar(ciudad))
        interior = self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí'))
        self.assertEqual(self.linea(interior).price_unit, 4)
        self.assertFalse(self.linea(interior).dcasa_envio_gratis)
        self.assertEqual(self.linea(interior).name, 'Entrega a domicilio: Chiriquí')

    def test_dos_unidades_traen_dos_veces_el_envio(self):
        orden = self.orden_web(cliente=self.cliente_de('Chiriquí'))
        orden.order_line.product_uom_qty = 2
        orden._set_delivery_method(self.domicilio)
        self.assertEqual(self.linea(orden).price_unit, 0)

    def test_sin_descuento_se_cobra_la_tarifa_completa(self):
        self.mueble.product_tmpl_id.dcasa_envio_parte = 0
        orden = self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí'))
        self.assertEqual(self.linea(orden).price_unit, 12)

    def test_un_regalo_o_un_servicio_no_traen_envio(self):
        orden = self.orden_web(cliente=self.cliente_de('Chiriquí'))
        servicio = self.env['product.product'].create(
            {'name': 'SERVICIO DE PRUEBA', 'type': 'service', 'list_price': 5})
        orden.order_line = [Command.create({'product_id': servicio.id, 'product_uom_qty': 3}),
                            Command.create({'product_id': self.mueble.id, 'price_unit': 0})]
        self.assertEqual(orden._dcasa_zona_incluido(), 8)

    def test_un_combo_trae_un_solo_envio_y_una_linea_barata_no_descuenta_de_mas(self):
        orden = self.orden_web(cliente=self.cliente_de('Chiriquí'))
        orden.order_line.price_unit = 3
        self.assertEqual(orden._dcasa_zona_incluido(), 3)
        opciones = self.env['product.combo'].create([{
            'name': f'Parte {n}', 'combo_item_ids': [Command.create({'product_id': self.mueble.id})]} for n in (1, 2)])
        combo = self.env['product.product'].create({
            'name': 'COMBO DE PRUEBA', 'type': 'combo', 'list_price': 50, 'dcasa_envio_parte': 8,
            'combo_ids': [Command.set(opciones.ids)]})
        padre = self.env['sale.order.line'].create({
            'order_id': orden.id, 'product_id': combo.id, 'product_uom_qty': 1, 'price_unit': 0})
        self.env['sale.order.line'].create([{
            'order_id': orden.id, 'product_id': self.mueble.id, 'product_uom_qty': 1, 'linked_line_id': padre.id,
            'combo_item_id': opcion.combo_item_ids.id, 'price_unit': 25} for opcion in opciones])
        self.assertEqual(orden._dcasa_zona_incluido(), 3 + 8)

    def test_el_distrito_manda_sobre_la_provincia(self):
        baru = self.orden_web(self.mensajeria, cliente=self.cliente_de('Chiriquí', 'BARU'))
        self.assertEqual(self.linea(baru).price_unit, 7)
        david = self.orden_web(self.mensajeria, cliente=self.cliente_de('Chiriquí', 'David'))
        self.assertEqual(self.linea(david).price_unit, 1)
        self.assertEqual(self.linea(david).name, f'{EMPRESA}: Chiriquí')

    def test_la_mensajeria_solo_sale_con_tarifa(self):
        self.assertIn(self.mensajeria, self.orden_web(cliente=self.cliente_de('Chiriquí'))._get_delivery_methods())
        self.assertNotIn(self.mensajeria, self.orden_web(cliente=self.cliente_de('Darién'))._get_delivery_methods())
        self.assertNotIn(self.mensajeria, self.orden_web(cliente=self.cliente_de(None))._get_delivery_methods())

    def test_sin_provincia_se_ve_por_cotizar_y_sin_tarifa_no_se_ofrece(self):
        orden = self.orden_web(self.domicilio, cliente=self.cliente_de(None))
        self.assertTrue(self.domicilio._dcasa_sale_por_cotizar(orden))
        self.assertFalse(self.linea(orden).dcasa_envio_gratis)
        self.assertIn(self.domicilio, orden._get_delivery_methods())
        self.assertNotIn(self.domicilio, self.orden_web(cliente=self.cliente_de('Colón'))._get_delivery_methods())

    def test_se_marca_solo_la_mas_economica(self):
        metodos = self.domicilio | self.mensajeria
        orden = self.orden_web(cliente=self.cliente_de('Chiriquí'))
        self.assertTrue(orden._dcasa_zona_textos(self.mensajeria, metodos)['recomendado'])
        self.assertFalse(orden._dcasa_zona_textos(self.domicilio, metodos)['recomendado'])
        # En la ciudad las dos quedan en $0: ninguna es más económica para el cliente.
        orden = self.orden_web(cliente=self.cliente_de('Panamá'))
        self.assertEqual(orden._dcasa_zona_textos(self.domicilio, metodos)['cuenta'],
                         'El envío a Panamá ya va en el precio de tus productos.')
        self.assertFalse(any(orden._dcasa_zona_textos(m, metodos)['recomendado'] for m in metodos))
        # Con una sola opción no hay con qué comparar.
        orden = self.orden_web(cliente=self.cliente_de('Darién'))
        self.assertFalse(orden._dcasa_zona_textos(self.domicilio, metodos)['recomendado'])

    def test_la_mensajeria_se_paga_antes_y_no_es_un_retiro(self):
        orden = self.orden_web(self.mensajeria, cliente=self.cliente_de('Panamá'))
        self.assertIn(EMPRESA, orden._dcasa_contra_entrega_motivo())
        self.assertEqual(self.linea(orden).price_unit, 0)
        self.assertFalse(self.linea(orden)._dcasa_es_retiro())

    def test_no_se_paga_un_envio_que_ya_no_es_el_de_su_provincia(self):
        cliente = self.cliente_de('Panamá')
        orden = self.orden_web(self.domicilio, cliente=cliente)
        orden._check_cart_is_ready_to_be_paid()
        cliente.state_id = self.provincias['Chiriquí']
        with self.assertRaisesRegex(ValidationError, 'envío cambió'):
            orden._check_cart_is_ready_to_be_paid()
        orden._set_delivery_method(self.domicilio)
        orden._check_cart_is_ready_to_be_paid()

    def test_no_rige_con_el_envio_gratis_ni_en_un_pedido_a_mano(self):
        a_mano = self.orden_web(self.domicilio, web=False, cliente=self.cliente_de('Chiriquí'))
        self.assertEqual(self.linea(a_mano).price_unit, 0)
        self.website.dcasa_envio_gratis = True
        orden = self.orden_web(self.domicilio, cliente=self.cliente_de('Chiriquí'))
        self.assertEqual(self.linea(orden).price_unit, 0)
        self.assertNotIn(self.mensajeria, orden._get_delivery_methods())

    def test_pegar_una_lista(self):
        gerencia = new_test_user(self.env, login='ger_zonas', groups='base.group_user,dcasa_base.group_gerencia')
        Cargar = self.env['dcasa.envio.zona.cargar'].with_user(gerencia)
        Cargar.create({'servicio': 'mensajeria',
                       'texto': 'chiriqui; baru; $16.50\nChiriquí\tDavid\t9,25\n\nLos Santos; 10'}).action_cargar()
        buscar = self.Tarifa._buscar
        self.assertEqual(buscar('mensajeria', 'colon', self.provincias['Chiriquí'], 'Barú').precio, 16.5)
        self.assertEqual(buscar('mensajeria', 'colon', self.provincias['Chiriquí'], 'David').precio, 9.25)
        self.assertEqual(buscar('mensajeria', 'colon', self.provincias['Los Santos'], 'Macaracas').precio, 10)
        self.assertEqual(buscar('mensajeria', 'colon', self.provincias['Panamá']).precio, 7, 'lo que no vino se queda')

    def test_una_lista_con_un_renglon_malo_no_carga_nada(self):
        antes = self.Tarifa.search_count([])
        for malo in ('Narnia; 5', 'Colón; gratis', 'Colón; 0', 'Colón; 5\nColon; 6', 'Colón'):
            with self.subTest(malo=malo), self.assertRaises(UserError):
                self.env['dcasa.envio.zona.cargar'].create(
                    {'servicio': 'propio', 'texto': f'Herrera; 9\n{malo}'}).action_cargar()
        self.assertEqual(self.Tarifa.search_count([]), antes)

    def test_un_lugar_por_confirmar_o_sin_cobertura_no_se_ofrece(self):
        self.env['dcasa.envio.zona.cargar'].create({'servicio': 'mensajeria', 'texto': (
            'Chiriquí; Volcán; 14; por confirmar\nChiriquí; Brenon; sin cobertura\nChiriquí; Tolé; ; Sin cobertura')
        }).action_cargar()
        for lugar in ('Volcan', 'BRENÓN', 'Tolé'):
            # Tampoco toma la tarifa de la provincia, que sí se ofrece.
            orden = self.orden_web(cliente=self.cliente_de('Chiriquí', lugar))
            self.assertNotIn(self.mensajeria, orden._get_delivery_methods(), lugar)
        self.Tarifa.search([('distrito', '=', 'Volcán')]).estado = 'si'
        orden = self.orden_web(self.mensajeria, cliente=self.cliente_de('Chiriquí', 'Volcan'))
        self.assertEqual(self.linea(orden).price_unit, 6)
        self.assertEqual(self.Tarifa._lugares_de_mensajeria('colon'), [('Barú', 'Chiriquí'), ('Volcán', 'Chiriquí')])
        with self.assertRaises(UserError):
            self.env['dcasa.envio.zona.cargar'].create(
                {'servicio': 'mensajeria', 'texto': 'Colón; Portobelo; ; por confirmar'}).action_cargar()

    def test_el_retiro_en_agencia_lleva_su_propia_tarifa(self):
        cliente = self.cliente_de('Chiriquí', 'David')
        tarifa = self.Tarifa.create({'servicio': 'agencia', 'state_id': self.provincias['Chiriquí'].id,
                                     'distrito': 'David', 'precio': 8.5})
        # Con tarifa pero sin una agencia que se muestre, no hay dónde retirar.
        agencia = self.agencia_de_prueba(estado='confirmar')
        self.assertNotIn(self.agencia, self.orden_web(cliente=cliente)._get_delivery_methods())
        agencia.estado = 'si'
        orden = self.orden_web(self.agencia, cliente=cliente)
        self.assertEqual(self.linea(orden).price_unit, 0.5)
        self.assertEqual(self.linea(orden).name, f'{EMPRESA}: retiro en agencia (AGENCIA ZETA)')
        self.assertIn(EMPRESA, orden._dcasa_contra_entrega_motivo())
        textos = orden._dcasa_zona_textos(self.agencia, self.domicilio | self.mensajeria | self.agencia)
        self.assertTrue(textos['recomendado'])
        self.assertEqual(textos['agencia']['donde'], 'AGENCIA ZETA, Calle de prueba, tel. 000-0000')
        self.assertFalse(textos['agencia']['opciones'])
        tarifa.estado = 'confirmar'
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()

    def test_el_lugar_mas_preciso_manda_y_un_punto_de_otra_provincia_no_cuenta(self):
        self.Tarifa.create([{'servicio': 'mensajeria', 'state_id': self.provincias['Chiriquí'].id, 'distrito': lugar,
                             'precio': precio} for lugar, precio in (('Boquete', 10), ('Caldera', 13))])
        cliente = self.cliente_de('Chiriquí', 'Boquete')
        cliente.write({'dcasa_provincia': 'Chiriquí', 'dcasa_distrito': 'Barú', 'dcasa_corregimiento': 'Caldera'})
        self.assertEqual(self.linea(self.orden_web(self.mensajeria, cliente=cliente)).price_unit, 5)
        cliente.dcasa_provincia = 'Panamá'
        self.assertEqual(self.linea(self.orden_web(self.mensajeria, cliente=cliente)).price_unit, 2)

    def test_el_origen_escoge_las_tarifas_y_guarda_las_del_otro(self):
        self.assertEqual(self.website.dcasa_zonas_origen, 'colon')
        for origen, precio in (('colon', 10), ('panama', 14)):
            self.env['dcasa.envio.zona.cargar'].create(
                {'servicio': 'mensajeria', 'origen': origen, 'texto': f'Chiriquí; David; {precio}'}).action_cargar()
        cliente = self.cliente_de('Chiriquí', 'David')
        orden = self.orden_web(self.mensajeria, cliente=cliente)
        self.assertEqual(self.linea(orden).price_unit, 2)
        self.website.dcasa_zonas_origen = 'panama'
        with self.assertRaises(ValidationError):
            orden._check_cart_is_ready_to_be_paid()
        self.assertEqual(self.linea(self.orden_web(self.mensajeria, cliente=cliente)).price_unit, 6)
        self.assertEqual(self.Tarifa.search_count([('distrito', '=', 'David')]), 2)
        # El reparto propio no depende del origen de la mensajería.
        self.assertEqual(self.linea(self.orden_web(self.domicilio, cliente=cliente)).price_unit, 4)

    def test_solo_gerencia_cambia_las_tarifas(self):
        vendedora = new_test_user(self.env, login='vend_zonas', groups='base.group_user,sales_team.group_sale_salesman')
        with self.assertRaises(AccessError):
            self.Tarifa.with_user(vendedora).search([], limit=1).write({'precio': 1})
        with self.assertRaises(AccessError):
            self.env['dcasa.envio.zona.cargar'].with_user(vendedora).create({'servicio': 'propio', 'texto': 'x'})


@tagged('post_install', '-at_install')
class TestMensajeria(ZonasDatos, TransactionCase):
    """El cargo por gestión, las agencias, el recaudo y el archivo de guías."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_plazo()
        cls.preparar_zonas()
        cls.Tarifa.create({'servicio': 'mensajeria', 'state_id': cls.provincias['Chiriquí'].id, 'distrito': 'David',
                           'precio': 9})

    def test_el_cargo_por_gestion_va_dentro_del_envio_y_solo_en_la_mensajeria(self):
        nuevo = self.env['website'].create({'name': 'Sitio de fábrica'})
        self.assertFalse(nuevo.dcasa_zonas_cargo or nuevo.dcasa_zonas_recaudo)
        self.website.dcasa_zonas_cargo = 2.5
        cliente = self.cliente_de('Chiriquí', 'David')
        orden = self.orden_web(self.mensajeria, cliente=cliente)
        self.assertEqual(self.linea(orden).price_unit, 3.5)
        self.assertIn('$11.50', orden._dcasa_zona_textos(self.mensajeria, self.mensajeria)['cuenta'])
        self.assertEqual(self.linea(self.orden_web(self.domicilio, cliente=cliente)).price_unit, 4)
        with self.assertRaises(ValidationError):
            self.website.dcasa_zonas_cargo = -1

    def test_una_agencia_sin_direccion_o_telefono_no_se_muestra(self):
        for falta in ('direccion', 'telefono'):
            with self.subTest(falta=falta), self.assertRaises(ValidationError), self.env.cr.savepoint():
                self.agencia_de_prueba(**{falta: False})
        with self.assertRaises(ValidationError):
            self.agencia_de_prueba(tipo='agente', recaudo=True)

    def excel(self, *filas):
        from openpyxl import Workbook  # noqa: PLC0415
        libro = Workbook()
        for fila in filas:
            libro.active.append(fila)
        salida = io.BytesIO()
        libro.save(salida)
        return base64.b64encode(salida.getvalue())

    def test_cargar_las_agencias_desde_excel(self):
        titulos = ('Agencia', 'Tipo', 'Provincia', 'Lugar', 'Dirección', 'Teléfono', 'Horario', '¿Acepta recaudo?',
                   'Estado')
        Cargar = self.env['dcasa.envio.agencia.cargar']
        Cargar.create({'archivo': self.excel(
            titulos, ('A1', 'Agencia propia', 'Chiriqui', 'DAVID', 'Calle 1', '111', '', 'Sí', 'Se muestra'),
            ('A2', 'Agente autorizado', 'Colón', 'COLON', None, None, None, 'No', 'Por confirmar'))}).action_cargar()
        agencias = self.env['dcasa.envio.agencia'].search([], order='name')
        self.assertEqual(agencias.mapped('estado'), ['si', 'confirmar'])
        self.assertEqual(agencias.mapped('recaudo'), [True, False])
        Cargar.create({'archivo': self.excel(
            titulos, ('A1', 'Agencia propia', 'Chiriqui', 'DAVID', 'Calle 2', '111', '', 'Sí', 'Se muestra'))
        }).action_cargar()
        self.assertEqual(agencias.mapped('direccion'), ['Calle 2', False])
        for malo in (self.excel(titulos[:3]), base64.b64encode(b'no es un excel'), self.excel(
                titulos, ('A3', 'Agencia propia', 'Narnia', 'X', '', '', '', '', 'Se muestra'))):
            with self.assertRaises(UserError):
                Cargar.create({'archivo': malo}).action_cargar()
        self.assertEqual(self.env['dcasa.envio.agencia'].search_count([]), 2)

    def test_el_recaudo_esta_apagado_y_nunca_vale_en_una_agencia(self):
        self.assertFalse(self.mensajeria.allow_cash_on_delivery)
        orden = self.orden_web(self.mensajeria, cliente=self.cliente_de('Chiriquí', 'David'))
        self.assertIn(EMPRESA, orden._dcasa_contra_entrega_motivo())
        self.website.dcasa_zonas_recaudo = True
        self.assertTrue(self.mensajeria.allow_cash_on_delivery)
        self.assertFalse(self.agencia.allow_cash_on_delivery)
        self.assertTrue(orden._dcasa_carrier_cobra_al_entregar())
        self.assertNotIn(EMPRESA, orden._dcasa_contra_entrega_motivo())
        self.assertFalse(orden._dcasa_zona_textos(self.mensajeria, self.mensajeria)['pago_antes'])
        orden.carrier_id = self.agencia
        self.assertIn(EMPRESA, orden._dcasa_contra_entrega_motivo())
        self.website.dcasa_zonas_recaudo = False
        self.assertFalse(self.mensajeria.allow_cash_on_delivery)

    # --- El archivo de guías ------------------------------------------------------------------------------------------

    def entrega(self, contra_entrega=False, metodo=None, pagado=True, aprobada=False):
        cliente = self.cliente_de('Chiriquí', 'David')
        numero = next(TELEFONOS)
        cliente.write({'name': 'Núñez; José', 'phone': f'+507 000-{numero:04d}', 'street': '=Calle "Uno"\nCasa 2',
                       'email': f'zeta{numero}@example.com'})
        orden = self.orden_web(metodo or self.mensajeria, cliente=cliente)
        orden.action_confirm()
        if contra_entrega:
            orden._dcasa_ce_escribir(dcasa_contra_entrega=True)
        elif pagado:
            factura = orden._create_invoices()
            factura.action_post()
            self.env['account.payment.register'].with_context(
                active_model='account.move', active_ids=factura.ids).create({})._create_payments()
        if aprobada:
            orden.picking_ids.action_dcasa_aprobar_guia()
        return orden.picking_ids

    def archivo(self, entregas, usuario=None):
        return self.env['dcasa.envio.guias'].with_user(usuario or self.env.user).with_context(
            active_model='stock.picking', active_ids=entregas.ids).create({})

    def test_el_archivo_lleva_las_columnas_del_panel(self):
        self.assertEqual(len(COLUMNAS), 28)
        bodega = new_test_user(self.env, login='bodega_guias', groups='base.group_user,stock.group_stock_user')
        entrega = self.entrega(aprobada=True)
        archivo = self.archivo(entrega, bodega)
        self.assertTrue(archivo.linea_ids.incluir, archivo.linea_ids.aviso)
        with self.assertRaisesRegex(UserError, 'peso'):
            archivo.action_crear()
        archivo.linea_ids.kilos = 1.5
        archivo.action_crear()
        texto = base64.b64decode(archivo.archivo).decode('ascii')
        titulos, fila = csv.reader(io.StringIO(texto), delimiter=';')
        self.assertEqual(titulos, COLUMNAS)
        fila = dict(zip(titulos, fila, strict=True))
        esperado = {'FACTURA': entrega.sale_id.name, 'NOMBRE': 'Nunez, Jose', 'DIRECCION': 'Calle Uno Casa 2',
                    'CORREGIMIENTO': 'DAVID', 'PROVINCIA': 'CHIRIQUI', 'KILOS': '1.50', 'PIEZAS': '1', 'ALTO': '',
                    'TELEFONO': entrega.partner_id.phone.replace('+', ''), 'RECAUDAR': '0.00', 'OP': ''}
        self.assertEqual({k: fila[k] for k in esperado}, esperado)
        mercancia = entrega.sale_id.amount_total - self.linea(entrega.sale_id).price_total
        self.assertEqual(float(fila['VALOR DECLARADO']), mercancia)
        # Ya salió: no se marca sola otra vez.
        self.assertTrue(entrega.dcasa_guia_archivo)
        otra = self.archivo(entrega).linea_ids
        self.assertFalse(otra.incluir)
        self.assertIn('Ya salió', otra.aviso)

    def test_dos_personas_no_sacan_la_misma_guia(self):
        entrega = self.entrega(aprobada=True)
        uno, dos = self.archivo(entrega), self.archivo(entrega)
        (uno | dos).linea_ids.kilos = 1
        uno.action_crear()
        with self.assertRaisesRegex(UserError, 'Ya salió'):
            dos.action_crear()

    def test_lo_que_no_puede_ir_en_el_archivo(self):
        con_guia = self.entrega(aprobada=True)
        con_guia.dcasa_guia = 'Z-1'
        sin_lugar = self.entrega(aprobada=True)
        sin_lugar.partner_id.city = 'Otro sitio'
        casos = {'reparto propio': (self.entrega(metodo=self.domicilio), 'no va con'),
                 'sin aprobar': (self.entrega(), 'Gerencia'), 'sin pagar': (self.entrega(pagado=False), 'falta cobrar'),
                 'contra entrega': (self.entrega(contra_entrega=True), 'recaudo'), 'con guía': (con_guia, 'Z-1')}
        self.Tarifa.search([('state_id', '=', self.provincias['Chiriquí'].id), ('distrito', '=', False)]).unlink()
        casos['sin lugar'] = (sin_lugar, 'lugar')
        for caso, (entrega, motivo) in casos.items():
            with self.subTest(caso=caso):
                archivo = self.archivo(entrega)
                self.assertFalse(archivo.linea_ids.incluir)
                self.assertIn(motivo, archivo.linea_ids.aviso)
                archivo.linea_ids.write({'incluir': True, 'kilos': 1})      # aunque alguien la marque a mano
                with self.assertRaises(UserError):
                    archivo.action_crear()
                self.assertFalse(entrega.dcasa_guia_archivo)

    def test_con_el_recaudo_encendido_el_archivo_lleva_lo_que_se_cobra(self):
        self.website.dcasa_zonas_recaudo = True
        entrega = self.entrega(contra_entrega=True, aprobada=True)
        fila = self.archivo(entrega).linea_ids._fila()
        self.assertEqual(float(fila['RECAUDAR']), entrega.sale_id.amount_total)

    # --- Un solo responsable y nada sin aprobar -----------------------------------------------------------------------

    def test_solo_gerencia_aprueba_y_queda_quien_y_cuando(self):
        entrega = self.entrega()
        self.assertEqual((entrega.dcasa_lo_lleva, entrega.sale_id.dcasa_lo_lleva), (EMPRESA, EMPRESA))
        bodega = new_test_user(self.env, login='bodega_aprueba', groups='base.group_user,stock.group_stock_user')
        with self.assertRaises(AccessError):
            entrega.with_user(bodega).action_dcasa_aprobar_guia()
        for valores in ({'dcasa_guia_aprobada_el': '2026-01-01'}, {'dcasa_guia_archivo': False}):
            with self.assertRaises(UserError):
                entrega.write(valores)
        with self.assertRaisesRegex(UserError, 'no está aprobada'):
            entrega.dcasa_guia = 'Z-9'
        with self.assertRaisesRegex(UserError, 'no puede salir'):
            entrega._action_done()
        gerencia = new_test_user(self.env, login='ger_aprueba', groups='base.group_user,dcasa_base.group_gerencia')
        entrega.with_user(gerencia).action_dcasa_aprobar_guia()
        self.assertEqual(entrega.dcasa_guia_aprobada_por, gerencia)
        self.assertTrue(entrega.dcasa_guia_aprobada_el)
        self.assertIn(gerencia.name, entrega.message_ids[0].body)

    def test_aprobado_no_cambia_de_manos_hasta_quitar_la_aprobacion(self):
        entrega = self.entrega(aprobada=True)
        orden = entrega.sale_id
        for registro in (orden, entrega):
            with self.assertRaisesRegex(UserError, 'quita la aprobación'):
                registro.carrier_id = self.domicilio
        repartidor = self.env['dcasa.transportista'].create({'name': 'Repartidor Zeta', 'tipo': 'propio'})
        with self.assertRaisesRegex(UserError, 'no se le asigna'):
            entrega.dcasa_transportista_id = repartidor
        entrega.dcasa_guia = 'Z-2'
        with self.assertRaisesRegex(UserError, 'anula primero'):
            entrega.action_dcasa_quitar_aprobacion()
        entrega.dcasa_guia = False
        entrega.action_dcasa_quitar_aprobacion()
        self.assertFalse(entrega.dcasa_guia_aprobada_el or entrega.dcasa_guia_aprobada_por)
        orden.carrier_id = self.domicilio
        self.assertEqual(orden.dcasa_lo_lleva, 'Nuestro reparto')

    def test_lo_de_la_mensajeria_no_es_de_un_chofer_ni_al_reves(self):
        if 'dcasa.chofer.entrega' not in self.env:
            self.skipTest('dcasa_choferes no está instalado')
        Entrega = self.env['dcasa.chofer.entrega']
        de_mensajeria, de_la_tienda = self.entrega(), self.entrega(metodo=self.domicilio)
        with self.assertRaisesRegex(UserError, 'no se le da a un chofer'):
            Entrega.create({'picking_id': de_mensajeria.id, 'order_id': de_mensajeria.sale_id.id,
                            'company_id': de_mensajeria.company_id.id})
        self.assertNotIn(de_mensajeria, Entrega._salidas_listas())
        Entrega._crear_de(de_la_tienda)
        de_la_tienda.sale_id.carrier_id = self.mensajeria
        de_la_tienda.carrier_id = self.mensajeria
        with self.assertRaisesRegex(UserError, 'chofer'):
            de_la_tienda.action_dcasa_aprobar_guia()

    def test_revisar_las_guias_del_panel(self):
        una, otra, sin_aprobar = self.entrega(aprobada=True), self.entrega(aprobada=True), self.entrega()
        revisar = self.env['dcasa.envio.guias.revisar'].create({'texto': (
            f'G1; {una.sale_id.name}\nG2\nG3; {sin_aprobar.sale_id.name}\nG1\n')})
        revisar.action_revisar()
        self.assertEqual((una.dcasa_guia, otra.dcasa_guia, sin_aprobar.dcasa_guia), ('G1', False, False))
        sin_pedido, no_cuadran, sin_guia, anotadas = revisar.resultado.split('\n\n')
        self.assertIn('- G2', sin_pedido)
        self.assertIn('G3', no_cuadran)
        self.assertIn(otra.origin, sin_guia)
        self.assertNotIn(una.origin, sin_guia)
        self.assertIn('G1', anotadas)

    # --- Envío incluido o aparte --------------------------------------------------------------------------------------

    def test_ir_y_volver_no_suma_ni_resta_dos_veces(self):
        producto = self.mueble.product_tmpl_id
        precio = producto.list_price
        for _vez in range(2):
            producto._dcasa_envio_cambiar_modo('aparte')
        self.assertEqual((producto.list_price, producto.dcasa_envio_quitado), (precio - 8, 8))
        self.assertEqual(producto._dcasa_envio_en_el_precio(), 0)
        # Gerencia sube el precio y cambia la parte en el medio: al volver se suma lo que de verdad se quitó.
        producto.write({'list_price': precio - 5, 'dcasa_envio_parte': 6})
        for _vez in range(2):
            producto._dcasa_envio_cambiar_modo('incluido')
        self.assertEqual((producto.list_price, producto.dcasa_envio_quitado), (precio + 3, 0))
        self.assertEqual(producto._dcasa_envio_en_el_precio(), 6)

    def test_el_interruptor_cambia_carritos_y_no_pedidos(self):
        cliente = self.cliente_de('Chiriquí', 'David')
        carrito = self.orden_web(self.mensajeria, cliente=cliente)
        hecho = self.orden_web(self.mensajeria, cliente=self.cliente_de('Chiriquí', 'David'))
        hecho.action_confirm()
        a_mano = self.orden_web(web=False, cliente=cliente)
        precio, total = self.mueble.list_price, hecho.amount_total
        linea = carrito.order_line - self.linea(carrito)
        asistente = self.env['dcasa.envio.modo'].create({})
        asistente.action_aparte()
        self.assertEqual(self.website.dcasa_zonas_modo, 'aparte')
        self.assertEqual((linea.price_unit, linea.dcasa_envio_parte), (precio - 8, 0))
        with self.assertRaises(ValidationError):
            carrito._check_cart_is_ready_to_be_paid()       # el envío viejo ya no vale: vuelve al paso de entrega
        carrito._set_delivery_method(self.mensajeria)
        self.assertEqual(self.linea(carrito).price_unit, 9)
        self.assertEqual((hecho.amount_total, hecho.dcasa_envio_incluido), (total, 8))
        self.assertEqual((a_mano.order_line.price_unit, a_mano.order_line.dcasa_envio_parte), (precio, 8))
        asistente.action_incluido()
        carrito._set_delivery_method(self.mensajeria)
        self.assertEqual((linea.price_unit, linea.dcasa_envio_parte), (precio, 8))
        self.assertEqual(self.linea(carrito).price_unit, 1)

    def test_un_producto_con_otro_precio_a_mano_no_se_mueve(self):
        producto = self.mueble.product_tmpl_id
        precio = producto.list_price
        lista = self.env['product.pricelist'].create({'name': 'Lista fija', 'item_ids': [Command.create({
            'applied_on': '1_product', 'product_tmpl_id': producto.id, 'compute_price': 'fixed', 'fixed_price': 20})]})
        asistente = self.env['dcasa.envio.modo'].create({})
        asistente.action_aparte()
        self.assertEqual((producto.list_price, producto._dcasa_envio_en_el_precio()), (precio, 8))
        self.assertIn(producto.name, asistente.resultado)
        lista.item_ids.unlink()
        asistente.action_aparte()
        self.assertEqual(producto.list_price, precio - 8)

    def test_anotar_la_parte_no_cambia_precios_y_alcanza_a_los_carritos(self):
        producto = self.mueble.product_tmpl_id
        producto.write({'dcasa_envio_parte': 0, 'is_published': True, 'sale_ok': True})
        barato = self.env['product.template'].create({'name': 'BARATO', 'list_price': 5, 'is_published': True})
        carrito = self.orden_web(cliente=self.cliente_de('Chiriquí', 'David'))
        self.assertEqual(carrito.order_line.dcasa_envio_parte, 0)
        precio = producto.list_price
        asistente = self.env['dcasa.envio.modo'].create({'parte': 8})
        asistente.action_anotar()
        self.assertEqual((producto.list_price, producto.dcasa_envio_parte), (precio, 8))
        self.assertEqual(carrito.order_line.dcasa_envio_parte, 8)
        self.assertFalse(barato.dcasa_envio_parte)
        self.assertIn('BARATO', asistente.resultado)

    def test_solo_gerencia_mueve_los_precios_y_nadie_escribe_lo_quitado(self):
        producto = self.mueble.product_tmpl_id
        with self.assertRaises(AccessError):
            producto.dcasa_envio_quitado = 3
        with self.assertRaises(ValidationError):
            producto.dcasa_envio_parte = producto.list_price
        vendedora = new_test_user(self.env, login='vend_modo',
                                  groups='base.group_user,sales_team.group_sale_salesman')
        with self.assertRaises(AccessError):
            producto.with_user(vendedora).dcasa_envio_parte = 2
        with self.assertRaises(AccessError):
            producto.with_user(vendedora)._dcasa_envio_cambiar_modo('aparte')
        with self.assertRaises(AccessError):
            self.env['dcasa.envio.modo'].with_user(vendedora).create({})

    def test_la_tienda_pone_una_diferencia_pequena_si_queda_margen(self):
        cliente = self.cliente_de('Chiriquí', 'David')
        self.mueble.list_price = 40

        def paga(metodo):
            return self.orden_web(cliente=cliente)._dcasa_zona_precio(metodo)['paga']

        self.mueble.standard_price = 0
        self.assertEqual(paga(self.mensajeria), 1, 'sin costo no se sabe el margen')
        self.mueble.standard_price = 19         # 40 - 19 - 9 = 12, justo el 30 %
        self.assertEqual((paga(self.mensajeria), paga(self.domicilio)), (0, 4), 'una diferencia de 4 pasa el tope')
        self.mueble.standard_price = 19.01
        self.assertEqual(paga(self.mensajeria), 1)
        self.mueble.standard_price = 10
        self.website.dcasa_zonas_absorbe = 0
        self.assertEqual(paga(self.mensajeria), 1)
        self.website.dcasa_zonas_absorbe_propio = 4
        self.assertEqual(paga(self.domicilio), 0)
        self.mueble.product_tmpl_id._dcasa_envio_cambiar_modo('aparte')
        self.website.write({'dcasa_zonas_absorbe': 20, 'dcasa_zonas_absorbe_propio': 20})
        self.assertEqual(paga(self.mensajeria), 9, 'con el envío aparte, el cliente paga la tarifa')

    def test_los_dias_de_cada_opcion(self):
        orden = self.orden_web(cliente=self.cliente_de('Chiriquí', 'David'))
        self.assertFalse(orden._dcasa_zona_textos(self.mensajeria, self.mensajeria)['dias'])
        self.env['dcasa.envio.zona.cargar'].create({
            'servicio': 'mensajeria', 'texto': 'Chiriquí; David; 9; 3 días\nChiriquí; Boquete; 9; 1 día; por confirmar'
        }).action_cargar()
        self.assertIn('3 días', orden._dcasa_zona_textos(self.mensajeria, self.mensajeria)['dias'])
        boquete = self.Tarifa.search([('distrito', '=', 'Boquete')])
        self.assertEqual((boquete.dias, boquete.estado), (1, 'confirmar'))

    # --- La venta y el envío, por separado ----------------------------------------------------------------------------

    def test_la_venta_y_el_envio_por_separado(self):
        orden = self.entrega().sale_id
        producto = orden.order_line.filtered(lambda ln: not ln.is_delivery).price_subtotal
        self.assertEqual(orden.dcasa_envio_incluido, 8)
        self.assertEqual(orden.dcasa_venta_producto, producto - 8)
        self.assertEqual(orden.dcasa_envio_cobrado, self.linea(orden).price_subtotal)
        self.assertFalse(orden.dcasa_envio_costo_anotado or orden.dcasa_envio_resultado)
        total = orden.amount_total
        orden.dcasa_envio_costo = 6.5
        self.assertTrue(orden.dcasa_envio_costo_anotado)
        self.assertEqual(orden.dcasa_envio_resultado, 8 + orden.dcasa_envio_cobrado - 6.5)
        self.mueble.product_tmpl_id.dcasa_envio_parte = 3
        self.assertEqual((orden.dcasa_envio_incluido, orden.amount_total), (8, total), 'lo ya vendido no cambia')
        with self.assertRaises(ValidationError):
            orden.dcasa_envio_costo = -1
        vendedora = new_test_user(self.env, login='vend_partes',
                                  groups='base.group_user,sales_team.group_sale_salesman')
        with self.assertRaises(AccessError):
            orden.with_user(vendedora).read(['dcasa_envio_costo'])

    def test_el_envio_gratis_ganado_lo_cumple_el_reparto_propio(self):
        cliente = self.cliente_de('Chiriquí', 'David')
        orden = self.orden_web(cliente=cliente)
        with patch.object(type(orden), '_dcasa_envio_gratis_activo', lambda self: True):
            orden._set_delivery_method(self.domicilio)
            self.assertEqual(self.linea(orden).price_unit, 0)
            self.assertIn('envío gratis', orden._dcasa_zona_textos(self.domicilio, self.domicilio)['cuenta'])
            self.assertEqual(orden._dcasa_zona_precio(self.mensajeria)['paga'], 1)

    def test_una_celda_no_rompe_el_archivo_ni_es_una_formula(self):
        self.assertEqual(plano(' =HOY();\n"x" ñandú'), 'HOY(),x nandu'.replace(',x', ', x'))
        self.assertEqual(plano(None), '')


@tagged('post_install', '-at_install')
class TestZonasEnLaTienda(ZonasDatos, PlazoEnLaTienda, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_pago()
        self.preparar_tienda()
        self.preparar_zonas()

    def test_el_paso_de_entrega(self):
        self.cliente.write({'state_id': self.provincias['Chiriquí'].id, 'city': 'David'})
        orden = self.llenar_el_carrito()
        self.elegir_entrega(self.mensajeria)
        self.assertEqual(self.linea(orden).price_unit, 1)
        html = self.url_open('/shop/checkout').text
        self.assertEqual(html.count('Recomendado: el más económico'), 1)
        self.assertIn(EMPRESA, html)
        self.assertIn('Envío a Chiriquí: $12. Tus productos ya traen $8 para el envío.', html)
        self.assertNotIn('o_dcasa_por_cotizar', html)

    def test_la_tienda_no_dice_que_el_envio_se_cotiza_por_whatsapp(self):
        ficha = self.mueble.product_tmpl_id.website_url
        self.assertIn('El precio ya trae el envío. Si a tu provincia', self.url_open(ficha).text)
        self.assertNotIn('Se cotiza por WhatsApp', self.url_open('/').text)
        self.env['dcasa.envio.modo'].create({}).action_aparte()
        self.env.flush_all()
        self.assertIn('Escoges quién te lo lleva', self.url_open(ficha).text)
        self.website.dcasa_zonas_activo = False
        self.env.flush_all()
        self.assertIn('Costo y fecha por WhatsApp.', self.url_open(ficha).text)

    def test_la_direccion_pide_la_provincia_solo_encendido(self):
        self.llenar_el_carrito()
        ruta = '/shop/address?address_type=delivery'
        html = self.url_open(ruta).text
        self.assertNotIn('o_dcasa_sin_provincia', html)
        self.assertRegex(html, r'<option value="Barú" label="Chiriquí"')
        self.assertIn('list="dcasa_zona_lugares"', html)
        self.assertRegex(html, r'<label class="[^"]*label-optional[^"]*" for="o_zip"')
        self.website.dcasa_zonas_activo = False
        self.env.flush_all()
        html = self.url_open(ruta).text
        self.assertIn('o_dcasa_sin_provincia', html)
        self.assertNotIn('dcasa_zona_lugares', html)


@tagged('post_install', '-at_install')
class TestZonasPagoEnUnaPagina(ZonasDatos, PlazoEnLaTienda, HttpCase):

    def setUp(self):
        super().setUp()
        self.preparar_pago()
        self.preparar_tienda()
        self.preparar_zonas()
        ajuste = self.env['dcasa.impulso'].search([('website_id', '=', self.website.id)]) \
            or self.env['dcasa.impulso'].create({'website_id': self.website.id})
        ajuste.write({'activo': True, 'usar_pago_una_pagina': True, 'usar_envio_carrito': True})

    def test_sin_provincia_no_se_dice_un_precio_y_con_ella_si(self):
        self.cliente.state_id = False
        orden = self.llenar_el_carrito()
        self.assertTrue(orden._cierre_envio_espera_direccion())
        self.env.flush_all()
        html = self.url_open('/shop/cart').text
        self.env.invalidate_all()
        self.assertIn('Lo ves al poner tu dirección', html)
        self.assertFalse(orden.carrier_id)
        self.cliente.write({'state_id': self.provincias['Chiriquí'].id, 'city': 'David'})
        self.cliente._dcasa_poner_escrita(referencia='Casa verde')
        self.assertFalse(orden._cierre_envio_espera_direccion())
        self.env.flush_all()
        respuesta = self.url_open('/shop/checkout')
        self.env.invalidate_all()
        self.assertTrue(respuesta.url.endswith('/shop/payment'), respuesta.url)
        self.assertIn(EMPRESA, respuesta.text)
        self.assertIn('Envío a Chiriquí', respuesta.text)
        self.assertTrue(orden.carrier_id)
        self.assertIn(f'data-total="{orden.amount_total:.2f}"', respuesta.text)
