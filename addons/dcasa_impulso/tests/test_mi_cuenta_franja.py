"""La franja «Oferta del día» de Mi cuenta, medida en Chrome: el cuadro «Ingresa a tu cuenta» (que sube sobre la
cabecera) no la tapa, ni en el celular ni en la computadora (falla vista el 1 de enero de 2027)."""
from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.tests import tagged

from .test_impulso import _Base

MEDIR = """
    (async () => {
        const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
        for (let i = 0; i < 100 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
        await esperar(300);
        const franja = document.querySelector('.o_impulso_mi_cuenta_ofertas .o_impulso_franja');
        const cuadro = document.querySelector('.o_dcasa_mc_entrar_google .o_dcasa_mc_login');
        if (!franja || !cuadro) { return { franja: !!franja, cuadro: !!cuadro }; }
        const f = franja.getBoundingClientRect(), c = cuadro.getBoundingClientRect();
        const boton = franja.querySelector('a.btn').getBoundingClientRect();
        const arriba = document.elementFromPoint(boton.left + boton.width / 2, boton.top + boton.height / 2);
        return { franja: true, cuadro: true, franjaAbajo: Math.round(f.bottom), cuadroArriba: Math.round(c.top),
                 franjaArriba: Math.round(f.top),
                 cabeceraAbajo: Math.round(document.querySelector('header').getBoundingClientRect().bottom),
                 botonLibre: !!arriba && franja.contains(arriba) };
    })()
"""


@tagged('post_install', '-at_install')
class TestFranjaDeMiCuentaSinTapar(_Base, ChromeMovilCase):

    def setUp(self):
        super().setUp()
        Proveedor = self.env['auth.oauth.provider'] if 'auth.oauth.provider' in self.env else None
        if Proveedor is None or not hasattr(Proveedor, '_dcasa_google_listo'):
            self.skipTest('El cuadro «Ingresa a tu cuenta» es de dcasa_google, que no está instalado')
        # Entrar con Google listo (datos de mentira): así sale el cuadro que sube sobre la cabecera.
        Proveedor._dcasa_google().write({'enabled': True, 'client_id': 'prueba.apps.example',
                                         'dcasa_client_secret': 'secreto-de-prueba'})
        # Listas de precios encendidas y la tarifa a la vista del sitio: sin eso no hay oferta del día de verdad.
        lista = self.env.ref('product.group_product_pricelist')
        for grupo in ('base.group_user', 'base.group_portal', 'base.group_public'):
            self.env.ref(grupo).write({'implied_ids': [(4, lista.id)]})
        sitio = self._sitio()
        self.env['product.template']._dcasa_campana_tarifas(sitio).write({'website_id': sitio.id, 'selectable': True})
        producto = self.env['product.template'].create({
            'name': 'Diaria Franja', 'list_price': 20.0, 'is_published': True, 'sale_ok': True})
        ajuste = self._ajuste(activo=True, usar_tarjetas=True, usar_oferta_diaria=True, usar_mi_cuenta=True,
                              oferta_diaria_pct=10, oferta_diaria_producto_ids=[(6, 0, producto.ids)])
        ajuste._oferta_diaria_sincronizar()

    def _medir(self, ancho):
        with self._chrome_movil(ancho) as browser:
            browser.navigate_to(self.base_url() + '/mi-cuenta', wait_stop=True)
            self.assertTrue(browser._wait_ready(), '/mi-cuenta no terminó de cargar')
            return self._evaluar(browser, MEDIR)

    def _franja_entera(self, ancho):
        medida = self._medir(ancho)
        self.assertTrue(medida['franja'], f'{ancho} px: la franja «Oferta del día» tiene que salir ({medida})')
        self.assertTrue(medida['cuadro'], f'{ancho} px: el cuadro «Ingresa a tu cuenta» tiene que salir ({medida})')
        self.assertGreaterEqual(medida['cuadroArriba'], medida['franjaAbajo'],
                                f'{ancho} px: el cuadro de ingreso queda debajo de la franja, no encima ({medida})')
        self.assertGreaterEqual(medida['franjaArriba'], medida['cabeceraAbajo'],
                                f'{ancho} px: la franja no se mete debajo del menú ({medida})')
        self.assertTrue(medida['botonLibre'], f'{ancho} px: «Ver la oferta» se puede tocar ({medida})')

    def test_en_el_celular_el_cuadro_de_ingreso_no_tapa_la_oferta_del_dia(self):
        self._franja_entera(390)

    def test_en_la_computadora_el_cuadro_de_ingreso_no_tapa_la_oferta_del_dia(self):
        self._franja_entera(1280)
