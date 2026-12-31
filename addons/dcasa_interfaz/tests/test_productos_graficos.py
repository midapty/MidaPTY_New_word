"""«Productos en gráficos» (pedido del dueño, 2026-12-31): las cifras de las tablas de Estadísticas, en barras."""
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.safe_eval import safe_eval

from ..models import productos_graficos
from .test_inicio_por_rol import VentasCommon


@tagged('post_install', '-at_install')
class TestProductosGraficos(VentasCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Producto = cls.env['product.product']
        cls.estrella = Producto.create({
            'name': 'Lámpara gráfica estrella', 'list_price': 200.0, 'standard_price': 120.0, 'is_storable': True})
        cls.segunda = Producto.create({
            'name': 'Mesa gráfica segunda', 'list_price': 90.0, 'standard_price': 100.0, 'is_storable': True})
        cls.quieta = Producto.create({
            'name': 'Silla gráfica quieta', 'list_price': 50.0, 'standard_price': 40.0, 'is_storable': True})
        almacen = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1)
        for producto, cuantas in ((cls.estrella, 50.0), (cls.segunda, 50.0), (cls.quieta, 4.0)):
            cls.env['stock.quant']._update_available_quantity(producto, almacen.lot_stock_id, cuantas)

    def _datos(self, vista, periodo=None, usuario=None):
        return self.env['dcasa.tablero'].with_user(usuario or self.gerencia).productos_en_graficos(vista, periodo)

    def _fila(self, datos, producto):
        return next((f for f in datos['filas'] if f['id'] == producto.id), None)

    def test_los_dominios_son_los_de_las_tablas(self):
        """La pantalla y la tabla cuentan lo mismo: el dominio de cada vista es el de su acción."""
        for xmlid, dominio in (('accion_mas_vendido', productos_graficos.DOMINIO_VENDIDO),
                               ('accion_mejor_margen', productos_graficos.DOMINIO_MARGEN)):
            accion = self.env.ref(f'dcasa_interfaz.{xmlid}')
            self.assertEqual([tuple(t) for t in safe_eval(accion.domain)], dominio, xmlid)

    def test_el_menu_abre_los_graficos_y_cada_entrada_su_vista(self):
        for menu, vista in (('menu_estadisticas_mas_vendido', 'vendido'), ('menu_estadisticas_margen', 'margen'),
                            ('menu_estadisticas_sin_movimiento', 'quieto')):
            accion = self.env.ref(f'dcasa_interfaz.{menu}').action
            self.assertEqual(accion._name, 'ir.actions.client', menu)
            self.assertEqual(accion.tag, 'dcasa_productos_graficos')
            self.assertEqual(accion.params, {'vista': vista})

    def test_lo_mas_vendido_da_lo_mismo_que_la_tabla(self):
        self.facturar(self.pedido(producto=self.estrella, cantidad=3))
        self.facturar(self.pedido(producto=self.segunda, cantidad=1))
        self.pedido(producto=self.estrella, cantidad=9, confirmar=False)   # una cotización no cuenta
        datos = self._datos('vendido')
        self.assertEqual((datos['vista'], datos['periodo']), ('vendido', 'este_mes'))
        self.assertEqual(datos['tabla'], 'dcasa_interfaz.accion_mas_vendido')
        accion = self.env.ref('dcasa_interfaz.accion_mas_vendido')
        desde = self.env['dcasa.tablero']._desde_del_periodo('este_mes')
        grupos = self.env['sale.order.line'].with_user(self.gerencia)._read_group(
            safe_eval(accion.domain) + [('dcasa_fecha_venta', '>=', desde)], ['product_id'],
            ['product_uom_qty:sum', 'price_subtotal:sum'])
        self.assertAlmostEqual(datos['total']['unidades'], sum(g[1] for g in grupos), places=2)
        self.assertAlmostEqual(datos['total']['vendido'], sum(g[2] for g in grupos), places=2)
        self.assertEqual(datos['total']['productos'], len(grupos))
        estrella, segunda = self._fila(datos, self.estrella), self._fila(datos, self.segunda)
        self.assertEqual(estrella['unidades'], 3)
        self.assertEqual(estrella['medida'], 3)
        self.assertEqual(segunda['unidades'], 1)
        medidas = [f['medida'] for f in datos['filas']]
        self.assertEqual(medidas, sorted(medidas, reverse=True), 'de mayor a menor')
        self.assertLessEqual(len(datos['filas']), productos_graficos.FILAS_A_LA_VISTA)

    def test_lo_que_mas_deja_marca_en_rojo_lo_que_pierde(self):
        self.facturar(self.pedido(producto=self.estrella, cantidad=2))
        perdida = self.pedido(producto=self.segunda, cantidad=1)
        self.facturar(perdida)
        datos = self._datos('margen')
        self.assertEqual(datos['periodo'], 'ultimos_90')
        estrella, segunda = self._fila(datos, self.estrella), self._fila(datos, self.segunda)
        self.assertFalse(estrella['negativo'])
        self.assertAlmostEqual(segunda['ganancia'], perdida.order_line.price_subtotal - 100.0, places=2)
        self.assertTrue(segunda['negativo'], 'se vendió por debajo del costo')
        self.assertAlmostEqual(segunda['medida'], abs(segunda['ganancia']), places=2)
        accion = self.env.ref('dcasa_interfaz.accion_mejor_margen')
        desde = self.env['dcasa.tablero']._desde_del_periodo('ultimos_90')
        total = self.env['sale.order.line'].with_user(self.gerencia)._read_group(
            safe_eval(accion.domain) + [('dcasa_fecha_venta', '>=', desde)], [],
            ['dcasa_utilidad:sum', 'dcasa_venta_neta:sum'])[0]
        self.assertAlmostEqual(datos['total']['ganancia'], total[0], places=2)
        self.assertAlmostEqual(datos['total']['vendido'], total[1], places=2)
        self.assertAlmostEqual(datos['total']['de_cada_cien'], round(total[0] / total[1] * 100, 2), places=2)

    def test_lo_que_no_se_mueve_es_la_misma_lista_con_su_dinero_parado(self):
        self.pedido(producto=self.estrella)   # una venta confirmada: sí se mueve
        datos = self._datos('quieto')
        self.assertEqual(datos['periodo'], '90')
        self.assertEqual([p['clave'] for p in datos['periodos']], ['30', '90', '180'])
        accion = self.env['product.product'].with_user(self.gerencia).dcasa_accion_sin_movimiento(90)
        productos = self.env['product.product'].with_user(self.gerencia).search(accion['domain'])
        self.assertEqual(datos['total']['productos'], len(productos))
        self.assertIn(self.quieta, productos)
        self.assertNotIn(self.estrella, productos)
        self.assertAlmostEqual(datos['total']['parado'],
                               sum(p.qty_available * p.standard_price for p in productos.sudo()), places=2)
        self.assertGreaterEqual(datos['total']['con_existencias'], datos['total']['productos'])
        if len(productos) <= productos_graficos.FILAS_A_LA_VISTA:
            quieta = self._fila(datos, self.quieta)
            self.assertEqual((quieta['unidades'], quieta['parado']), (4.0, 160.0))
            self.assertIsNone(self._fila(datos, self.estrella))

    def test_un_periodo_o_una_vista_que_no_existe_cae_al_de_fabrica(self):
        self.assertEqual(self._datos('vendido', 'siempre')['periodo'], 'este_mes')
        self.assertEqual(self._datos('quieto', '7')['periodo'], '90')
        self.assertEqual(self._datos('quieto', 'ultimos_30')['periodo'], '90')
        self.assertEqual(self._datos('otra')['vista'], 'vendido')
        self.assertEqual(self._datos('margen', 'semana')['periodo'], 'semana')
        self.assertEqual(self._datos('quieto', '180')['total']['dias'], 180)

    def test_es_solo_de_gerencia(self):
        for vista in productos_graficos.VISTAS:
            with self.subTest(vista=vista), self.assertRaises(AccessError):
                self._datos(vista, usuario=self.vendedora)

    def test_la_pantalla_solo_usa_fichas_de_color(self):
        """Ni un color fijo en la hoja: así la noche y la marca de cada negocio salen solas."""
        with open(file_path('dcasa_interfaz/static/src/scss/zzz_productos_graficos.scss'), encoding='utf-8') as hoja:
            scss = hoja.read()
        self.assertNotRegex(scss, r'#[0-9A-Fa-f]{3,8}\b|rgb\(')
        self.assertIn('var(--dc-oro)', scss)
