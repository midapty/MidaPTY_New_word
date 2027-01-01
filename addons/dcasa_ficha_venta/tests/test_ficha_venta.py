"""La ficha que vende: todo apagado de fábrica, y cada dato sale de un ajuste o de una cifra real."""
import base64
import io
import random
import re
from datetime import date, datetime
from unittest.mock import patch

from PIL import Image, MpoImagePlugin  # noqa: F401  # registra cómo se guarda la foto doble de algunos celulares

from odoo import Command, http
from odoo.addons.dcasa_ficha_venta.controllers import main as controlador
from odoo.addons.dcasa_ficha_venta.models import resena
from odoo.addons.dcasa_ficha_venta.models.entrega import rango_de_entrega, texto_del_rango
from odoo.addons.dcasa_ficha_venta.models.paquete import mejor_reparto
from odoo.addons.dcasa_ficha_venta.models.resena import limpiar_foto
from odoo.addons.dcasa_impulso.tests.test_impulso import _Base
from odoo.addons.dcasa_mi_cuenta.controllers.main import OPINIONES
from odoo.addons.website_dcasa.tests import test_analitica_navegador as navegador
from odoo.addons.website_dcasa.tests.test_contra_entrega import ContraEntregaComun
from odoo.addons.website_dcasa.tests.test_resenas import ResenasComun
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

INTERRUPTORES = ('paquetes', 'fecha_entrega', 'paga_al_recibir', 'guia_tallas', 'quedan', 'resena_foto')


def foto(formato='JPEG', lado=2000, **extra):
    salida = io.BytesIO()
    Image.new('RGB', (lado, lado // 2), 'red').save(salida, formato, **extra)
    return salida.getvalue()


class _Tallas(_Base):

    def _producto(self, precio=25.0, tallas=('M', 'L'), **extra):
        atributo = self.env['product.attribute'].create({
            'name': 'Talla de prueba', 'value_ids': [Command.create({'name': talla}) for talla in tallas]})
        return self.env['product.template'].create({
            'name': 'Faja de prueba', 'list_price': precio, 'type': 'consu', 'is_published': True, 'sale_ok': True,
            'taxes_id': [Command.clear()], 'attribute_line_ids': [Command.create({
                'attribute_id': atributo.id, 'value_ids': [Command.set(atributo.value_ids.ids)]})], **extra})

    def _paquete(self, ahorro_2=6.0, ahorro_3=0.0, **extra):
        return self.env['dcasa.impulso.promo'].create({
            'impulso_id': self._ajuste(activo=True, usar_paquetes=True).id, 'tipo': 'paquete', 'alcance': 'todo',
            'ahorro_2': ahorro_2, 'ahorro_3': ahorro_3, **extra})

    def _info(self, variante, cantidad=1):
        return self.make_jsonrpc_request('/website_sale/get_combination_info', {
            'product_template_id': variante.product_tmpl_id.id, 'product_id': variante.id,
            'combination': variante.product_template_attribute_value_ids.ids, 'add_qty': cantidad})


@tagged('post_install', '-at_install')
class TestCuentas(TransactionCase):

    def test_el_reparto_es_el_que_mas_le_conviene_al_cliente(self):
        self.assertEqual(mejor_reparto([25] * 1, 6, 10), (0, 0, 0))
        self.assertEqual(mejor_reparto([25] * 2, 6, 10), (6, 0, 1))
        self.assertEqual(mejor_reparto([25] * 3, 6, 10), (10, 1, 0))
        self.assertEqual(mejor_reparto([25] * 4, 6, 10), (12, 0, 2))
        self.assertEqual(mejor_reparto([25] * 5, 6, 10), (16, 1, 1))
        self.assertEqual(mejor_reparto([25] * 3, 0, 10), (10, 1, 0))
        self.assertEqual(mejor_reparto([25] * 2, 0, 10)[0], 0)

    def test_llevar_mas_nunca_cuesta_menos(self):
        azar = random.Random(7)
        for _vez in range(3000):
            dos, tres = azar.choice((0, azar.randint(1, 30))), azar.choice((0, azar.randint(1, 60)))
            valores = [azar.randint(1, 40) for _unidad in range(azar.randint(0, 8))]

            def costo(unidades, dos=dos, tres=tres):
                return sum(unidades) - mejor_reparto(sorted(unidades, reverse=True), dos, tres)[0]
            nueva = azar.randint(1, 40)
            self.assertGreaterEqual(costo([*valores, nueva]), costo(valores), (dos, tres, valores, nueva))

    def test_la_fecha_cuenta_dias_habiles(self):
        martes = datetime(2026, 12, 22, 10)
        self.assertEqual(rango_de_entrega(martes, 1, 3), (date(2026, 12, 23), date(2026, 12, 25)))
        self.assertEqual(rango_de_entrega(martes, 1, 3, sin_entrega={date(2026, 12, 25)}),
                         (date(2026, 12, 23), date(2026, 12, 28)))
        self.assertEqual(rango_de_entrega(martes, 1, 1, corte=10), (date(2026, 12, 24),) * 2)
        self.assertEqual(rango_de_entrega(martes, 1, 1, corte=11), (date(2026, 12, 23),) * 2)
        sabado = datetime(2026, 12, 26, 9)
        self.assertEqual(rango_de_entrega(sabado, 1, 1), (date(2026, 12, 29),) * 2)
        self.assertEqual(rango_de_entrega(sabado, 1, 1, sabados=True), (date(2026, 12, 28),) * 2)

    def test_la_fecha_se_lee_bien(self):
        self.assertEqual(texto_del_rango(date(2026, 12, 28), date(2026, 12, 28)), 'el lunes 28 de diciembre')
        self.assertEqual(texto_del_rango(date(2026, 12, 28), date(2026, 12, 30)),
                         'entre el lunes 28 y el miércoles 30 de diciembre')
        self.assertEqual(texto_del_rango(date(2026, 12, 30), date(2027, 1, 4)),
                         'entre el miércoles 30 de diciembre y el lunes 4 de enero')

    def test_la_foto_queda_chica_y_sin_datos_de_la_camara(self):
        exif = Image.Exif()
        exif[0x010F] = 'Marca de la cámara'
        exif[0x0112] = 6   # tomada de lado
        limpia = limpiar_foto(foto(exif=exif))
        with Image.open(io.BytesIO(limpia)) as resultado:
            self.assertEqual((resultado.format, resultado.size), ('JPEG', (640, 1280)))
            self.assertFalse(resultado.getexif())
        for mala in (b'', b'<svg onload="x"/>', foto('GIF'), foto()[:500]):
            with self.assertRaises(ValueError):
                limpiar_foto(mala)
        with patch.object(resena, 'PIXELES_MAXIMOS_SIN_REDUCIR', 1000):
            limpiar_foto(foto('MPO', save_all=True, append_images=[Image.new('RGB', (100, 100))]))
            with self.assertRaises(ValueError):
                limpiar_foto(foto(progressive=True))
        for formato in ('PNG', 'WEBP'):
            with self.subTest(formato):
                with Image.open(io.BytesIO(limpiar_foto(foto(formato)))) as resultado:
                    self.assertEqual(resultado.size, (1280, 640))
                with patch.object(resena, 'PIXELES_MAXIMOS_SIN_REDUCIR', 1000), self.assertRaises(ValueError):
                    limpiar_foto(foto(formato))


@tagged('post_install', '-at_install')
class TestAjustes(_Tallas, TransactionCase):

    def test_nace_apagado_y_sin_cifras(self):
        nuevo = self.env['dcasa.impulso'].create({'website_id': self.env['website'].create({'name': 'Otro'}).id})
        for pieza in INTERRUPTORES:
            self.assertFalse(nuevo['usar_' + pieza], pieza)
        self.assertFalse(nuevo.entrega_dias_max or nuevo.paquete_ids or nuevo.entrega_zona)

    def test_apagado_no_hay_nada_aunque_haya_datos(self):
        producto = self._producto()
        self._paquete()
        self.env['dcasa.guia.talla'].create({
            'name': 'Fajas', 'tabla': 'Talla | Cintura\nM | 70', 'producto_ids': [Command.set(producto.ids)]})
        ajuste = self._ajuste(activo=False, entrega_dias_max=3, **{'usar_' + pieza: True for pieza in INTERRUPTORES})
        sitio = self._sitio()
        for apagado in ({'activo': False}, {'activo': True, **{'usar_' + pieza: False for pieza in INTERRUPTORES}}):
            ajuste.write(apagado)
            self.assertFalse(sitio._entrega_estimada())
            self.assertFalse(producto._guia_de_tallas(sitio))
            self.assertFalse(producto._paquete(sitio))
            self.assertFalse(producto._paga_al_recibir(sitio, 25))

    def test_valores_imposibles_no_se_guardan(self):
        for malo in ({'entrega_dias_min': 5, 'entrega_dias_max': 2}, {'entrega_dias_max': 61},
                     {'entrega_hora_corte': 24}, {'quedan_hasta': 0}):
            with self.subTest(malo), self.assertRaises(ValidationError):
                self._ajuste(**malo)
        producto = self._producto(precio=5)
        for malo in ({'ahorro_2': 0}, {'ahorro_2': -1, 'ahorro_3': 5}, {'ahorro_2': 6, 'ahorro_3': 5},
                     {'ahorro_2': 10, 'alcance': 'productos', 'producto_ids': [Command.set(producto.ids)]}):
            with self.subTest(malo), self.assertRaises(ValidationError):
                self._paquete(**malo)

    def test_sin_dias_escritos_no_hay_fecha(self):
        self._ajuste(activo=True, usar_fecha_entrega=True)
        self.assertEqual(self._sitio()._entrega_estimada(), '')

    def test_la_hora_es_la_de_panama(self):
        ajuste = self._ajuste(activo=True, usar_fecha_entrega=True, entrega_dias_min=0, entrega_dias_max=0,
                              entrega_zona='en Ciudad de Panamá')
        ajuste.write({'entrega_dias_max': 1, 'entrega_dias_min': 1})
        # Las 3 a. m. del miércoles en Londres son las 10 p. m. del martes en Panamá.
        self.assertEqual(self._sitio()._entrega_estimada(datetime(2026, 12, 16, 3)),
                         'el miércoles 16 de diciembre en Ciudad de Panamá')

    def test_guia_propia_antes_que_la_de_la_categoria(self):
        padre = self.env['product.public.category'].create({'name': 'Ropa'})
        hija = self.env['product.public.category'].create({'name': 'Fajas', 'parent_id': padre.id})
        producto = self._producto(public_categ_ids=[Command.set(hija.ids)])
        self._ajuste(activo=True, usar_guia_tallas=True)
        Guia = self.env['dcasa.guia.talla']
        general = Guia.create({
            'name': 'Ropa', 'tabla': 'Talla\tCintura\nM\t70', 'categoria_ids': [Command.set(padre.ids)]})
        self.assertEqual(producto._guia_de_tallas(self._sitio()), general)
        self.assertEqual(general._filas(), [['Talla', 'Cintura'], ['M', '70']])
        propia = Guia.create({'name': 'Faja', 'tabla': 'Talla | Cintura\nM | 72', 'sequence': 99,
                              'producto_ids': [Command.set(producto.ids)]})
        self.assertEqual(producto._guia_de_tallas(self._sitio()), propia)
        for mala in ('Talla | Cintura', 'Talla\nM', 'Talla | Cintura\nM | 70 | 90'):
            with self.subTest(mala), self.assertRaises(ValidationError):
                Guia.create({'name': 'Mala', 'tabla': mala})


@tagged('post_install', '-at_install')
class TestPaqueteEnElCarrito(_Tallas, TransactionCase):

    def setUp(self):
        super().setUp()
        self.producto = self._producto()
        self.orden = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Cliente'}).id, 'website_id': self._sitio().id})

    def _sumar(self, variante, cantidad, **extra):
        return self.env['sale.order.line'].create({
            'order_id': self.orden.id, 'product_id': variante.id, 'product_uom_qty': cantidad, **extra})

    def test_tallas_distintas_cuentan_juntas_y_productos_distintos_no(self):
        self._paquete(6, 10)
        m, ele = self.producto.product_variant_ids
        self._sumar(m, 1)
        self.assertEqual(self.orden.amount_untaxed, 25)
        self._sumar(self._producto().product_variant_ids[0], 1)
        self.assertEqual(self.orden.amount_untaxed, 50)
        linea = self._sumar(ele, 1)
        self.assertEqual(self.orden.amount_untaxed, 69)
        self.assertEqual(self.orden.cart_quantity, 3, 'La línea del descuento no cuenta como un producto')
        linea.product_uom_qty = 2
        self.assertEqual(self.orden.amount_untaxed, 90)
        linea.unlink()
        self.assertEqual(self.orden.amount_untaxed, 50)

    def test_el_descuento_lleva_los_impuestos_de_cada_linea(self):
        impuesto = self.env['account.tax'].create({'name': 'ITBMS 7 prueba', 'amount': 7, 'type_tax_use': 'sale'})
        self._paquete(6)
        self._sumar(self.producto.product_variant_ids[0], 2, tax_ids=[Command.set(impuesto.ids)])
        self.assertAlmostEqual(self.orden.amount_total, 44 * 1.07)

    def test_nunca_descuenta_mas_de_lo_que_vale(self):
        self._paquete(6)
        self._sumar(self._producto(precio=2).product_variant_ids[0], 2)
        self.assertEqual(self.orden.amount_untaxed, 4)

    def test_en_un_producto_barato_3_no_cuestan_menos_que_1(self):
        self._paquete(6, 14)
        linea = self._sumar(self._producto(precio=5).product_variant_ids[0], 1)
        self.assertEqual(self.orden._impulso_promos_resumen(), [], 'No anuncia un descuento que no va a entrar')
        for cantidad in (2, 3, 4, 6):
            linea.product_uom_qty = cantidad
            self.assertEqual(self.orden.amount_untaxed, 5 * cantidad)
        # Con $6 sí entra el paquete de 2 y no el de 3, que rebajaría $8 más.
        linea.price_unit = 6
        self.assertEqual(self.orden.amount_untaxed, 6 * 6 - 6 * 3)

    def test_dos_paquetes_para_lo_mismo_vale_el_primero(self):
        self._paquete(0, 10)
        self._paquete(6)
        linea = self._sumar(self.producto.product_variant_ids[0], 2)
        self.assertEqual(self.orden.amount_untaxed, 50)
        linea.product_uom_qty = 3
        self.assertEqual(self.orden.amount_untaxed, 65)

    def test_con_paquete_no_se_promete_lleva_n_paga_m(self):
        paquete = self._paquete(6, 10, alcance='productos', producto_ids=[Command.set(self.producto.ids)])
        self._ajuste(usar_promos=True)
        promo = self.env['dcasa.impulso.promo'].create({
            'impulso_id': paquete.impulso_id.id, 'lleva': 3, 'paga': 2, 'alcance': 'todo'})
        otro = self._producto()
        self.assertFalse(self.producto._impulso_promo(self._sitio()))
        self.assertEqual(otro._impulso_promo(self._sitio()), promo)
        self._sumar(self.producto.product_variant_ids[0], 4)
        self.assertEqual(self.orden.amount_untaxed, 100 - 12)
        self._sumar(otro.product_variant_ids[0], 3)
        self.assertEqual(self.orden.amount_untaxed, 100 - 12 + 50)

    def test_una_unidad_no_entra_a_dos_descuentos(self):
        paquete = self._paquete(6)
        self._ajuste(usar_promos=True)
        self.env['dcasa.impulso.promo'].create({
            'impulso_id': paquete.impulso_id.id, 'lleva': 2, 'paga': 1, 'alcance': 'todo'})
        self._sumar(self.producto.product_variant_ids[0], 2)
        self.assertEqual(self.orden.amount_untaxed, 44)
        self._ajuste(usar_paquetes=False)
        self.orden._impulso_promos_al_dia()
        self.assertEqual(self.orden.amount_untaxed, 25)

    def test_apagado_o_vencido_se_quita(self):
        paquete = self._paquete(6)
        self._sumar(self.producto.product_variant_ids[0], 2)
        self.assertEqual(self.orden.amount_untaxed, 44)
        paquete.hasta = '2020-01-01'
        self.orden._impulso_promos_al_dia()
        self.assertEqual(self.orden.amount_untaxed, 50)

    def test_el_resumen_dice_lo_que_ahorra_y_lo_que_falta(self):
        self._paquete(6, 10)
        self._sumar(self.producto.product_variant_ids[0], 1)
        [fila] = self.orden._impulso_promos_resumen()
        self.assertEqual((fila['paquete'], fila['ahorro'], fila['falta'], fila['falta_producto']),
                         (True, 0, 1, self.producto))
        self.orden.order_line[0].product_uom_qty = 3
        [fila] = self.orden._impulso_promos_resumen()
        self.assertEqual((fila['ahorro'], fila['falta']), (10, 0))

    def test_un_paquete_no_se_anuncia_como_lleva_n_paga_m(self):
        self._paquete(6)
        self._ajuste(usar_promos=True)
        self.assertFalse(self.producto._impulso_promo(self._sitio()))


@tagged('post_install', '-at_install')
class TestPagaAlRecibir(ContraEntregaComun, _Tallas, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def test_solo_si_ese_pago_existe_y_alcanza_a_ese_precio(self):
        self._ajuste(activo=True, usar_paga_al_recibir=True)
        plantilla, sitio = self.producto.product_tmpl_id, self.website
        self.domicilio.write({'is_published': True, 'allow_cash_on_delivery': True})
        self.proveedor.write({'state': 'disabled'})
        self.assertFalse(plantilla._paga_al_recibir(sitio, 100))
        self.proveedor.write({'state': 'enabled', 'is_published': True})
        self.assertTrue(plantilla._paga_al_recibir(sitio, 100))
        self.env['ir.config_parameter'].set_param('website_dcasa.contra_entrega_tope', '80')
        self.assertFalse(plantilla._paga_al_recibir(sitio, 100))
        self.assertTrue(plantilla._paga_al_recibir(sitio, 80))
        self.assertFalse(plantilla._paga_al_recibir(sitio, 80, 85.6), 'El máximo se compara con el impuesto puesto')
        self.env['dcasa.abono.reglas']._guardar_desde_pantalla(True, [(50, 200, 20)], 'prueba')
        self.assertFalse(plantilla._paga_al_recibir(sitio, 80))
        self.assertTrue(plantilla._paga_al_recibir(sitio, 40))
        self.domicilio.is_published = False
        self.assertFalse(plantilla._paga_al_recibir(sitio, 40))

    def test_con_pagar_al_recibir_solo_con_abono_no_se_ofrece(self):
        """Con «Pagar al recibir solo con abono» nadie pide sin pagar nada: la ficha no puede decir «Pides ahora y
        pagas cuando te llega», ni en un precio que la tabla del abono no nombra."""
        self._ajuste(activo=True, usar_paga_al_recibir=True)
        plantilla, sitio = self.producto.product_tmpl_id, self.website
        self.domicilio.write({'is_published': True, 'allow_cash_on_delivery': True})
        self.proveedor.write({'state': 'enabled', 'is_published': True})
        self.assertTrue(plantilla._paga_al_recibir(sitio, 40))
        self.env['ir.config_parameter'].set_param('dcasa_abono_precio.exigido', 'True')
        self.assertFalse(plantilla._paga_al_recibir(sitio, 40))
        self.env['ir.config_parameter'].set_param('dcasa_abono_precio.exigido', False)
        self.assertTrue(plantilla._paga_al_recibir(sitio, 40))


@tagged('post_install', '-at_install')
class TestFichaEnLaTienda(_Tallas, HttpCase):

    _chrome = navegador.TestAnaliticaNavegador._chrome
    _abrir = navegador.TestAnaliticaNavegador._abrir
    _evaluar = navegador.TestAnaliticaNavegador._evaluar

    def setUp(self):
        super().setUp()
        self.producto = self._producto(is_storable=True, allow_out_of_stock_order=True)
        self.m, self.ele = self.producto.product_variant_ids
        ubicacion = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1).lot_stock_id
        self.env['stock.quant']._update_available_quantity(self.m, ubicacion, 3)
        self.env['stock.quant']._update_available_quantity(self.ele, ubicacion, 40)

    def _ficha(self):
        return self.url_open(self.producto.website_url).text

    def test_encendida(self):
        self._paquete(6, 10)
        self.env['dcasa.guia.talla'].create({
            'name': 'Fajas de prueba', 'tabla': 'Talla | Cintura <b>\nM | 70', 'consejo': 'Mide sin apretar.',
            'producto_ids': [Command.set(self.producto.ids)]})
        self._ajuste(usar_fecha_entrega=True, entrega_dias_min=1, entrega_dias_max=3, usar_guia_tallas=True,
                     usar_volumen=False)
        html = self._ficha()
        for texto in ('Entrega estimada:', 'Guía de tallas', 'Cintura &lt;b&gt;', 'Mide sin apretar.',
                      'data-cantidad="3"', 'c/u</small>', 'Agrégalos uno por uno', 'Costo por WhatsApp.'):
            self.assertIn(texto, html)
        self.assertNotIn('Costo y fecha por WhatsApp', html)
        self.assertEqual(self._info(self.ele)['entrega_estimada'], self._sitio()._entrega_estimada())

    def test_los_botones_de_un_producto_barato(self):
        self._paquete(6, 14)
        self.producto.list_price = 5
        self.assertNotIn('data-cantidad="', self._ficha())
        self.producto.list_price = 7
        html = self._ficha()
        self.assertIn('data-cantidad="2"', html)
        self.assertNotIn('data-cantidad="3"', html)

    def test_el_boton_suma_el_paquete_a_la_tarifa_por_cantidad(self):
        self._paquete(6)
        self._ajuste(usar_volumen=True)
        tarifa = self.env['product.pricelist'].create({
            'name': 'Por cantidad', 'selectable': True, 'website_id': self._sitio().id, 'sequence': -1,
            'item_ids': [Command.create({'min_quantity': 3, 'compute_price': 'fixed', 'fixed_price': 20,
                                         'product_tmpl_id': self.producto.id, 'applied_on': '1_product'})]})
        self.url_open(f'/shop/change_pricelist/{tarifa.id}')
        html = self._ficha()
        [boton] = re.findall(r'data-cantidad="3">.*?</button>', html, re.DOTALL)[:1]
        self.assertIn('54.00', boton)

    def test_cada_talla_dice_lo_suyo(self):
        self._ajuste(activo=True, usar_fecha_entrega=True, entrega_dias_min=1, entrega_dias_max=3,
                     usar_paga_al_recibir=True)
        impuesto = self.env['account.tax'].create({'name': 'ITBMS 7 prueba', 'amount': 7, 'type_tax_use': 'sale'})
        self.producto.write({'allow_out_of_stock_order': False, 'taxes_id': [Command.set(impuesto.ids)]})
        self.env['stock.quant']._update_available_quantity(
            self.m, self.env['stock.quant'].search([('product_id', '=', self.m.id)], limit=1).location_id, -3)
        self.ele.product_template_attribute_value_ids.price_extra = 50
        self.env['ir.config_parameter'].set_param('website_dcasa.contra_entrega_tope', '26')
        with patch.object(self.env.registry['website'], '_contra_entrega_encendido', lambda sitio: True):
            self.assertFalse(self._info(self.m)['paga_al_recibir'], '$25 más 7 % pasa de $26')
            self.env['ir.config_parameter'].set_param('website_dcasa.contra_entrega_tope', '27')
            eme, ele = self._info(self.m), self._info(self.ele)
            html = self._ficha()
            with self._chrome() as browser:
                self._abrir(browser, self.producto.website_url)
                visto = self._evaluar(browser, """(async () => {
                    const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
                    const ver = () => ['.o_fv_entrega', '.o_fv_recibir'].map((s) => !document.querySelector(s).hidden);
                    for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) {
                        await esperar(50);
                    }
                    await esperar(1000);
                    const antes = ver();
                    const talla = document.querySelector('.js_variant_change:not(:checked):not(select)');
                    talla.click();
                    await esperar(1500);
                    return [antes, ver()];
                })()""")
        self.assertEqual(visto, [[False, True], [True, False]], 'Al cambiar de talla cambia lo que se promete')
        self.assertEqual((eme['entrega_estimada'], eme['paga_al_recibir']), ('', True))
        self.assertEqual((ele['entrega_estimada'], ele['paga_al_recibir']), (self._sitio()._entrega_estimada(), False))
        self.assertIn('o_fv_recibir', html)

    def test_apagada_la_ficha_no_cambia(self):
        self._paquete(6)
        self._ajuste(activo=False)
        html = self._ficha()
        for texto in ('Entrega estimada', 'Guía de tallas', 'Paga al recibir', 'data-cantidad="2"'):
            self.assertNotIn(texto, html)
        self.assertIn('Costo y fecha por WhatsApp', html)

    def test_quedan_es_el_numero_real_de_esa_talla(self):
        self._ajuste(activo=True, usar_quedan=True, inventario_confiable=False)
        self.assertEqual(self._info(self.m)['dcasa_disponibilidad_texto'], 'Quedan pocas')
        self._ajuste(inventario_confiable=True)
        self.assertEqual(self._info(self.m)['dcasa_disponibilidad_texto'], 'Quedan 3')
        self.assertEqual(self._info(self.ele)['dcasa_disponibilidad_texto'], 'Disponible')
        self._ajuste(quedan_hasta=2)
        self.assertEqual(self._info(self.m)['dcasa_disponibilidad_texto'], 'Quedan pocas')

    def test_carrito(self):
        self._paquete(6)
        self._ajuste(usar_fecha_entrega=True, entrega_dias_min=1, entrega_dias_max=3)
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.producto.id, 'product_id': self.m.id, 'quantity': 1})
        html = self.url_open('/shop/cart').text
        self.assertIn('entra el descuento por paquete', html)
        self.assertIn('Entrega estimada:', html)
        self.make_jsonrpc_request('/shop/cart/add', {
            'product_template_id': self.producto.id, 'product_id': self.ele.id, 'quantity': 1})
        html = self.url_open('/shop/cart').text
        self.assertIn('Por tu paquete ahorras', html)
        self.assertNotIn('entra la promo', html)


@tagged('post_install', '-at_install')
class TestOpinionConFoto(ResenasComun, _Base, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_resenas()

    def setUp(self):
        super().setUp()
        self._ajuste(activo=True, usar_resena_foto=True)

    def _enviar(self, contenido):
        self.authenticate('op_lucia', 'op-lucia-123')
        return self.url_open(OPINIONES, data={
            'csrf_token': http.Request.csrf_token(self), 'producto_id': self.jabon.product_tmpl_id.id, 'estrellas': '5',
            'texto': 'Muy bueno'}, files={'foto': ('foto.jpg', contenido, 'image/jpeg')})

    def _mias(self):
        return self.env['dcasa.resena'].search([('partner_id', '=', self.lucia.id)])

    def test_el_cliente_la_sube_con_su_opinion(self):
        self.authenticate('op_lucia', 'op-lucia-123')
        self.assertIn('id="mc_foto_', self.url_open(OPINIONES).text)
        self.assertIn('tu opinión no se envió', self._enviar(b'no es una foto').text)
        self.assertFalse(self._mias())
        self._enviar(foto())
        mia = self._mias()
        self.assertEqual((mia.texto, mia.estado), ('Muy bueno', 'pendiente'))
        with Image.open(io.BytesIO(base64.b64decode(mia.foto))) as guardada:
            self.assertEqual(guardada.size, (1280, 640))

    def test_la_foto_de_quien_no_compro_ni_se_abre(self):
        self.opinar()
        with patch.object(controlador, 'limpiar_foto') as abrir:
            self._enviar(foto())
        abrir.assert_not_called()

    def test_apagada_no_se_pide_ni_se_guarda(self):
        self._ajuste(usar_resena_foto=False)
        self._enviar(foto())
        self.assertFalse(self._mias().foto)
        self.assertNotIn('id="mc_foto_', self.url_open(OPINIONES).text)

    def test_la_foto_sale_solo_con_la_opinion_aprobada(self):
        self.opinar()._poner_foto(foto())
        mia = self._mias()
        ruta = f'/opinion/foto/{mia.id}'
        self.assertEqual(self.url_open(ruta).status_code, 404)
        self.assertNotIn(ruta, self.url_open(self.jabon.website_url).text)
        mia.with_user(self.gerente).action_aprobar()
        self.assertIn(ruta, self.url_open(self.jabon.website_url).text)
        respuesta = self.url_open(ruta)
        self.assertEqual(respuesta.headers['Content-Type'], 'image/jpeg')
        self.assertEqual(respuesta.content, base64.b64decode(mia.foto))
        mia.with_user(self.gerente).action_foto()
        self.assertEqual(self.url_open(ruta).status_code, 404)
        with self.assertRaises(AccessError):
            mia.with_user(self.vendedora).action_foto()
        mia.with_user(self.gerente).action_foto()
        self._ajuste(usar_resena_foto=False)
        self.assertEqual(self.url_open(ruta).status_code, 404)
