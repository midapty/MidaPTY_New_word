"""La etiqueta de disponibilidad se ve al abrir la ficha en el celular, sin bajar y sin que la tape la barra fija de
«Agregar al carrito» (ajuste del lote 1 de la web, 2026-11-13): va en la misma línea del precio, a la derecha de
«+ ITBMS». Medido en Chrome como teléfono, con un nombre de tres líneas y una foto cuadrada (el peor caso del
catálogo), en los tres estados y en tres teléfonos comunes."""
import base64
import io

from PIL import Image

from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.tests import tagged

# Ancho × alto de pantalla (CSS): Android común, iPhone 12-15 y iPhone Pro Max.
# Las insignias de la marca Tommalo: [fondo, letra, punto]. «Disponible», verde claro con letra oscura y el punto
# verde; «Quedan pocas», el gris de relleno con letra oscura; «Agotado», fondo oscuro con letra clara (provisionales).
COLORES = {
    'disponible': ['rgba(201, 162, 39, 0.3)', 'rgb(15, 30, 61)', 'rgb(83, 115, 92)'],
    'pocas': ['rgb(243, 227, 166)', 'rgb(15, 30, 61)', 'rgb(15, 30, 61)'],
    'agotado': ['rgb(15, 30, 61)', 'rgb(255, 255, 255)', 'rgb(255, 255, 255)'],
}
TELEFONOS = ((360, 800), (390, 844), (430, 932))

MEDIR = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 200 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        await esperar(300);
        window.scrollTo(0, 0);
        const insignia = document.querySelector('.o_dcasa_disponibilidad');
        const e = insignia.getBoundingClientRect();
        const ei = getComputedStyle(insignia);
        const colores = [ei.backgroundColor, ei.color,
                         getComputedStyle(insignia.querySelector('.o_dcasa_disponibilidad_punto')).backgroundColor];
        const precio = document.querySelector('.product_price').getBoundingClientRect();
        const cta = document.querySelector('#o_wsale_cta_wrapper');
        const fija = getComputedStyle(cta).position === 'fixed';
        return {
            pantalla: [innerWidth, innerHeight], pagina: document.documentElement.scrollWidth, colores,
            etiqueta: [e.top, e.bottom, e.left, e.right], precio: [precio.top, precio.bottom, precio.right],
            barra: fija ? cta.getBoundingClientRect().top : innerHeight, barraAlto: cta.getBoundingClientRect().height,
        };
    })()
"""


def _foto():
    salida = io.BytesIO()
    Image.new('RGB', (1200, 1200), (205, 205, 210)).save(salida, 'JPEG')
    return base64.b64encode(salida.getvalue())


@tagged('post_install', '-at_install')
class TestDisponibilidadALaVistaEnElCelular(ChromeMovilCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        base = {'type': 'consu', 'is_storable': True, 'sale_ok': True, 'is_published': True,
                'allow_out_of_stock_order': True, 'list_price': 238.99, 'image_1920': _foto(),
                'public_categ_ids': [(6, 0, cls.env.ref('website_dcasa.public_category_hogar').ids)]}
        nombre = 'LÁMPARA DE PRUEBA DE MESA CON PANTALLA DE TELA A CUADROS GRIS'
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id
        cls.productos = {}
        for estado, cantidad in (('disponible', 12), ('pocas', 3), ('agotado', 0)):
            producto = cls.env['product.template'].create({**base, 'name': f'{nombre} {estado.upper()}'})
            if cantidad:
                cls.env['stock.quant']._update_available_quantity(producto.product_variant_id, ubicacion, cantidad)
            cls.productos[estado] = producto

    def test_se_ve_al_abrir_la_ficha_en_la_linea_del_precio(self):
        for ancho, alto in TELEFONOS:
            for estado, producto in self.productos.items():
                with self.subTest(telefono=f'{ancho}x{alto}', estado=estado), self._chrome_movil(ancho) as browser:
                    browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                        'width': ancho, 'height': alto, 'deviceScaleFactor': 2, 'mobile': True})
                    browser.navigate_to(self.base_url() + producto.website_url, wait_stop=True)
                    self.assertTrue(browser._wait_ready())
                    m = self._evaluar(browser, MEDIR)
                    arriba, abajo, izquierda, derecha = m['etiqueta']
                    self.assertLessEqual(m['pagina'], ancho)
                    self.assertGreaterEqual(arriba, 0)
                    self.assertLessEqual(derecha, ancho, 'entera de ancho')
                    self.assertLessEqual(abajo, m['barra'], 'no la tapa la barra fija de «Agregar al carrito»')
                    self.assertLess(m['barraAlto'], 90, 'la barra fija en una sola fila')
                    centro_etiqueta, centro_precio = (arriba + abajo) / 2, (m['precio'][0] + m['precio'][1]) / 2
                    if (ancho, estado) == (360, 'pocas'):
                        # El único caso que no cabe al lado (pantalla de 360 px y el texto más largo, con la letra
                        # de la marca): baja justo debajo del precio, pegada, y sigue a la vista sin deslizar.
                        self.assertGreaterEqual(arriba, m['precio'][1], 'debajo del precio, sin montarse')
                        self.assertLessEqual(arriba - m['precio'][1], 16, 'pegada al precio')
                    else:
                        self.assertAlmostEqual(centro_etiqueta, centro_precio, delta=12, msg='en la línea del precio')
                        self.assertGreater(izquierda, m['precio'][2], 'a la derecha del precio y de «+ ITBMS»')
                    # Las insignias de Tommalo (fondo, letra, punto); nada del amarillo de la plantilla de origen.
                    self.assertEqual(m['colores'], COLORES[estado], estado)
                    self.assertNotIn('rgb(254, 208, 15)', m['colores'])
