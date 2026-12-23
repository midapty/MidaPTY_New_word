"""El envío por provincia (docs/ENVIO_POR_PROVINCIA.md). Las tarifas y la empresa de aquí son DE PRUEBA."""
from odoo import Command
from odoo.addons.website_dcasa.tests.test_plazo_entrega import PlazoDatos, PlazoEnLaTienda
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

EMPRESA = 'Mensajería Zeta'


class ZonasDatos(PlazoDatos):

    @classmethod
    def preparar_zonas(cls):
        cls.provincias = {p.name: p for p in cls.env['website']._dcasa_zonas_provincias()}
        cls.Tarifa = cls.env['dcasa.envio.zona.tarifa']
        cls.website.write({'dcasa_zonas_activo': True, 'dcasa_zonas_incluido': 8.0, 'dcasa_zonas_empresa': EMPRESA})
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
        self.assertFalse(nuevo.dcasa_zonas_incluido)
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
        self.website.dcasa_zonas_incluido = 0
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
            'name': 'COMBO DE PRUEBA', 'type': 'combo', 'list_price': 50, 'combo_ids': [Command.set(opciones.ids)]})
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

    def test_sin_provincia_o_sin_tarifa_sigue_por_cotizar(self):
        for cliente in (self.cliente_de(None), self.cliente_de('Colón')):
            orden = self.orden_web(self.domicilio, cliente=cliente)
            self.assertTrue(self.domicilio._dcasa_sale_por_cotizar(orden))
            self.assertFalse(self.linea(orden).dcasa_envio_gratis)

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
        self.assertNotIn(self.agencia, self.orden_web(cliente=cliente)._get_delivery_methods())
        tarifa = self.Tarifa.create({'servicio': 'agencia', 'state_id': self.provincias['Chiriquí'].id,
                                     'distrito': 'David', 'precio': 8.5})
        orden = self.orden_web(self.agencia, cliente=cliente)
        self.assertEqual(self.linea(orden).price_unit, 0.5)
        self.assertEqual(self.linea(orden).name, f'{EMPRESA}: retiro en agencia: Chiriquí')
        self.assertIn(EMPRESA, orden._dcasa_contra_entrega_motivo())
        textos = orden._dcasa_zona_textos(self.agencia, self.domicilio | self.mensajeria | self.agencia)
        self.assertTrue(textos['agencia'] and textos['recomendado'])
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

    def test_la_direccion_pide_la_provincia_solo_encendido(self):
        self.llenar_el_carrito()
        ruta = '/shop/address?address_type=delivery'
        html = self.url_open(ruta).text
        self.assertNotIn('o_dcasa_sin_provincia', html)
        self.assertRegex(html, r'<option value="Barú" label="Chiriquí"')
        self.assertIn('list="dcasa_zona_lugares"', html)
        self.website.dcasa_zonas_activo = False
        self.env.flush_all()
        html = self.url_open(ruta).text
        self.assertIn('o_dcasa_sin_provincia', html)
        self.assertNotIn('dcasa_zona_lugares', html)
