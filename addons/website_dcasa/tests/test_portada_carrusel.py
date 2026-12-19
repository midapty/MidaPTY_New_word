# ruff: noqa: E501  (JavaScript del navegador embebido en texto)
"""Portada: el carrusel del hero con fotos reales (models/portada.py, views/homepage_templates.xml,
static/src/js/portada.js). Lo que se fija aquí:

* El ajuste: «Sitio web › Carrusel de la portada»: interruptor, segundos que dura cada foto (1 de fábrica, de 0,8 a 15) y la
  lista de productos, que se ordena arrastrando; «Elegir por mí» la llena con productos de Belleza, Hogar y Salud.
  Solo Gerencia y los administradores la ven y la cambian.
* Con la lista vacía (o si nada de la lista se puede mostrar) el carrusel pone solo los publicados con foto más nuevos,
  y la etiqueta dice «Novedades» solo si todos son recientes (si no, el nombre del negocio). La selección sale de
  memoria: la clave de la página guardada no busca productos en cada página, y publicar uno la cambia al momento. Apagado, o sin ningún producto publicado con foto = el hero de solo
  texto, sin foto. Ningún «PENDIENTE» frente al cliente. Con productos: el mismo
  hero con el carrusel en el marco de la derecha: una foto por producto con su alt, su categoría, su nombre, su precio real
  («Desde» solo si las variantes cuestan distinto) y su enlace; flechas, puntos y «Pausar» (nacen escondidos: sin
  JavaScript se ve la primera, quieta). La primera foto es la imagen LCP (precargada, «eager», prioridad alta); las demás
  son perezosas y llevan `inert` hasta que les toca.
* El carrusel nace UNA vez con los productos de CARRUSEL_INICIAL (vacío; aquí se prueba con códigos de PRUEBA).
* Con el editor del sitio abierto la portada abre, y un hero guardado con el editor sigue dentro de su condición.
* En Chrome: la foto cambia sola cada segundo, se detiene con «Pausar», con el puntero encima, con foco dentro y con la
  pestaña oculta; con movimiento reducido no avanza solo; las flechas, los puntos y el teclado funcionan; deslizar pasa de
  foto en el celular; nada ensancha la página.
"""
import base64
import contextlib
import io
from types import SimpleNamespace
from unittest.mock import patch

from lxml import html as lhtml
from PIL import Image
from psycopg2 import IntegrityError

from odoo import Command
from odoo.addons.website_dcasa.models import portada as modulo_portada
from odoo.addons.website_dcasa.models.portada import CARRUSEL_INICIAL, PARAM_SEMBRADO
from odoo.addons.website_dcasa.tests.vitrina_apagada import apagar_vitrina
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, HttpCase, tagged
from odoo.tests import common as comun
from odoo.tests.common import ChromeBrowser
from odoo.tools import mute_logger


def _foto(color, ancho=600, alto=800):
    salida = io.BytesIO()
    Image.new('RGB', (ancho, alto), color).save(salida, 'JPEG')
    return base64.b64encode(salida.getvalue())


def _usuario(env, login, *grupos):
    return env['res.users'].with_context(no_reset_password=True).create({
        'name': login.replace('_', ' ').title(), 'login': login, 'password': login,
        'group_ids': [Command.set([env.ref('base.group_user').id, *(env.ref(g).id for g in grupos)])],
    })


def _clases(nodo):
    return set((nodo.get('class') or '').split())


def _id_del_src(src):
    """El id del producto dentro de la URL de su foto (/web/image/product.template/<id>/image_1024/...)."""
    return int(src.split('/image_')[0].rsplit('/', 1)[-1])


@tagged('post_install', '-at_install')
class TestCarruselPortada(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        apagar_vitrina(cls.env)
        cls.website = cls.env.ref('website.default_website')
        cls.Diapositiva = cls.env['dcasa.portada.diapositiva']
        cls.Diapositiva.search([]).unlink()
        base = {'type': 'consu', 'is_storable': False, 'sale_ok': True, 'is_published': True, 'list_price': 45.0}
        Plantilla = cls.env['product.template']
        cls.cremas = Plantilla.browse()   # (productos de PRUEBA)
        for nombre, color in (('CAJA DE PRUEBA UNO', (20, 20, 20)),
                              ('CAJA DE PRUEBA DOS', (230, 150, 170)),
                              ('CAJA DE PRUEBA TRES', (220, 205, 180))):
            cls.cremas |= Plantilla.create({**base, 'name': f'ZZCARRUSEL {nombre}', 'image_1920': _foto(color)})
        cls.sin_publicar = Plantilla.create({**base, 'name': 'ZZCARRUSEL CAJA SIN PUBLICAR', 'is_published': False,
                                             'image_1920': _foto((90, 90, 90))})
        cls.sin_foto = Plantilla.create({**base, 'name': 'ZZCARRUSEL CAJA SIN FOTO'})
        cls.gerente = _usuario(cls.env, 'gerente_carrusel', 'dcasa_base.group_gerencia')
        cls.vendedora = _usuario(cls.env, 'vendedora_carrusel', 'dcasa_base.group_vendedora')
        cls.interno = _usuario(cls.env, 'interno_carrusel')

    def _elegir(self, *productos):
        self.Diapositiva.search([]).unlink()
        for orden, producto in enumerate(productos, start=1):
            self.Diapositiva.create({'website_id': self.website.id, 'product_tmpl_id': producto.id, 'sequence': orden})

    def _portada(self, ruta='/'):
        respuesta = self.url_open(ruta)
        self.assertEqual(respuesta.status_code, 200, respuesta.text[:2000])
        return respuesta.text, lhtml.fromstring(respuesta.text)

    def _sin_publicados(self):
        """Una tienda sin nada publicado (catálogo vacío)."""
        self.env['product.template'].search([('is_published', '=', True)]).write({'is_published': False})

    def _solo_las_cajas(self):
        """En la tienda solo quedan publicadas las tres cajas de prueba (recién creadas): son todas las novedades."""
        self._sin_publicados()
        self.cremas.write({'is_published': True})

    def _envejecer(self, productos, dias=400):
        """Como si esos productos se hubieran creado hace ``dias`` días (la fecha de creación no se escribe por el ORM)."""
        self.env.flush_all()
        self.cr.execute("UPDATE product_template SET create_date = create_date - %s * INTERVAL '1 day' WHERE id IN %s",
                        (dias, tuple(productos.ids)))
        self.env.invalidate_all()
        self.registry.clear_cache()

    def _etiqueta(self, arbol):
        return ' '.join(arbol.xpath('//div[contains(@class, "o_dcasa_hero_texto")]/p[contains(@class, "o_dcasa_kicker")]'
                                    )[0].text_content().split())

    def _ids_de_las_fotos(self, arbol):
        return [_id_del_src(src) for src in self._vitrina(arbol).xpath(
            './/div[contains(@class, "o_dcasa_vitrina_fotos")]/div//img/@src')]

    def _vitrina(self, arbol):
        secciones = arbol.xpath('//section[contains(@class, "o_dcasa_hero_vitrina")]')
        return secciones[0] if secciones else None

    # ------------------------------------------------------------------ el ajuste

    def test_solo_gerencia_y_administradores_eligen_el_carrusel(self):
        Diapositiva = self.Diapositiva.with_user(self.gerente)
        diapositiva = Diapositiva.create({'product_tmpl_id': self.cremas[0].id})
        self.assertEqual(diapositiva.website_id, self.website, 'por defecto, el sitio de siempre')
        diapositiva.sequence = 5
        diapositiva.product_tmpl_id = self.cremas[1]
        self.assertTrue(diapositiva.en_portada)
        diapositiva.unlink()
        admin = self.env.ref('base.user_admin')
        self.Diapositiva.with_user(admin).create({'product_tmpl_id': self.cremas[0].id}).unlink()
        for usuario in (self.vendedora, self.interno):
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(AccessError):
                    self.Diapositiva.with_user(usuario).create({'product_tmpl_id': self.cremas[0].id})
                with self.assertRaises(AccessError):
                    self.Diapositiva.with_user(usuario).search([])
        menu = 'website_dcasa.menu_dcasa_portada_diapositiva'
        def menus(usuario):
            datos = self.env['ir.ui.menu'].with_user(usuario).load_menus(False)
            return {m['xmlid'] for m in datos.values() if isinstance(m, dict) and m.get('xmlid')}
        self.assertIn(menu, menus(self.gerente), 'Gerencia lo encuentra en Sitio web')
        self.assertNotIn(menu, menus(self.vendedora))

    @mute_logger('odoo.sql_db')
    def test_un_producto_va_una_sola_vez_y_la_lista_dice_cual_no_sale(self):
        self._elegir(self.cremas[0], self.sin_publicar, self.sin_foto)
        with self.assertRaises(IntegrityError), self.cr.savepoint():
            self.Diapositiva.create({'website_id': self.website.id, 'product_tmpl_id': self.cremas[0].id})
        por_producto = {d.product_tmpl_id: d.en_portada for d in self.Diapositiva.search([])}
        self.assertEqual(por_producto, {self.cremas[0]: True, self.sin_publicar: False, self.sin_foto: False})

    # ------------------------------------------------------------------ la portada

    TITULAR = 'Date ese gusto hoy'
    SUBTITULO = 'Belleza, hogar y salud para ti y los tuyos. Elige lo que te gusta y agrégalo al carrito.'

    def test_sin_productos_publicados_queda_el_hero_de_solo_texto_con_sus_textos(self):
        """Catálogo vacío: la portada abre igual, con el texto del hero y sin carrusel ni foto que precargar."""
        self.Diapositiva.search([]).unlink()
        self._sin_publicados()
        self.assertEqual(self.website._dcasa_hero_automaticos(), ())
        self.assertEqual(self.website._dcasa_hero_carrusel(), [])
        texto, arbol = self._portada()
        self.assertIsNone(self._vitrina(arbol))
        hero = arbol.xpath('//div[@id="oe_structure_dcasa_hero"]//section[contains(@class, "o_dcasa_hero")]')
        self.assertTrue(hero)
        self.assertNotIn('PENDIENTE', texto, 'nada sin escribir frente al cliente')
        self.assertEqual(' '.join(hero[0].xpath('.//h1')[0].text_content().split()), self.TITULAR)
        self.assertEqual(' '.join(hero[0].xpath('.//p[contains(@class, "o_dcasa_hero_sub")]')[0].text_content().split()),
                         self.SUBTITULO)
        self.assertEqual(self._etiqueta(arbol), self.website.name, 'sin novedades que mostrar, la etiqueta no las anuncia')
        self.assertEqual(hero[0].xpath('.//a[contains(@class, "o_dcasa_btn_hero")]/@href'), ['/shop'])
        self.assertNotIn('hero-bebe', texto, 'sin foto de hero')
        self.assertFalse(arbol.xpath('//div[@id="oe_structure_dcasa_hero"]//img'), 'el hero de solo texto no lleva foto')
        self.assertFalse(arbol.xpath('//head/link[@rel="preload"][@as="image"]'), 'y no hay foto que precargar')

    def test_con_la_lista_vacia_salen_solas_las_novedades(self):
        """De fábrica, sin que nadie configure nada: los publicados con foto, los más nuevos primero, con su nombre, su
        precio real y su enlace. Lo que no está publicado o no tiene foto no sale."""
        self.Diapositiva.search([]).unlink()
        self._solo_las_cajas()
        nuevas = self.cremas[::-1]   # creadas en la misma transacción: desempata el id, el más nuevo primero
        self.assertEqual(self.website._dcasa_hero_automaticos()[:3], tuple(nuevas.ids))
        self.assertTrue(self.website._dcasa_hero_automatico())
        self.assertTrue(self.website._dcasa_hero_novedades(), 'recién creadas: son novedades de verdad')
        self.assertEqual(self.website._dcasa_hero_firma()[0], self.website._dcasa_hero_automaticos(),
                         'las novedades van en la clave de la portada guardada')
        texto, arbol = self._portada()
        vitrina = self._vitrina(arbol)
        self.assertIsNotNone(vitrina, 'sin configurar nada, el hero ya trae productos')
        self.assertNotIn('PENDIENTE', texto)
        self.assertEqual(self._etiqueta(arbol), 'Novedades')
        self.assertEqual(' '.join(vitrina.xpath('.//h1')[0].text_content().split()), self.TITULAR)
        self.assertEqual(vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_escena")]/@aria-label'),
                         ['Novedades de la tienda'])
        ids = self._ids_de_las_fotos(arbol)
        self.assertEqual(ids[:3], nuevas.ids)
        self.assertLessEqual(len(ids), modulo_portada.MAX_AUTOMATICAS)
        self.assertNotIn(self.sin_publicar.id, ids)
        self.assertNotIn(self.sin_foto.id, ids)
        primera = vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_fotos")]/div')[0]
        self.assertEqual(primera.xpath('.//a[contains(@class, "o_dcasa_vitrina_enlace")]/@href'), [nuevas[0].website_url])
        self.assertIn('45', primera.xpath('.//p[contains(@class, "o_dcasa_vitrina_precio")]/strong')[0].text_content())
        self.assertIn('ITBMS', primera.xpath('.//p[contains(@class, "o_dcasa_vitrina_precio")]')[0].text_content())
        self.assertTrue(arbol.xpath('//head/link[@rel="preload"][@as="image"]'), 'la primera foto se precarga')

    def test_la_etiqueta_dice_novedades_solo_si_los_productos_son_recientes(self):
        """Un catálogo cargado hace tiempo no se anuncia como «Novedades»: salen los mismos productos (los más nuevos
        que hay), pero la etiqueta es el nombre del negocio. Basta uno viejo entre los que se muestran."""
        self.Diapositiva.search([]).unlink()
        self._solo_las_cajas()
        self.assertEqual(self._etiqueta(self._portada()[1]), 'Novedades')
        self._envejecer(self.cremas[0], dias=modulo_portada.DIAS_NOVEDAD + 5)
        self.assertTrue(self.website._dcasa_hero_automatico())
        self.assertFalse(self.website._dcasa_hero_novedades())
        ajustes = self._ajustes()
        ajustes.segundos = 2   # otra clave de página guardada: la etiqueta cambia con el tiempo y la página vence sola
        _texto, arbol = self._portada()
        self.assertEqual(self._ids_de_las_fotos(arbol), self.cremas[::-1].ids, 'los productos son los mismos')
        self.assertEqual(self._etiqueta(arbol), self.website.name)
        self.assertEqual(self._vitrina(arbol).xpath('.//div[contains(@class, "o_dcasa_vitrina_escena")]/@aria-label'),
                         ['Productos de la tienda'])

    def test_la_clave_de_la_pagina_guardada_no_busca_productos(self):
        """La firma se pide en CADA página pública: en caliente sale de memoria y no cuesta más que leer los ajustes
        (encendido y segundos: dos consultas). En frío sí busca; y cada cambio que importa la pone al día al momento."""
        self.Diapositiva.search([]).unlink()
        self._ajustes()
        self.env.flush_all()
        fria = self.website._dcasa_hero_firma()
        self.assertEqual(fria[0][:3], tuple(self.cremas[::-1].ids))
        self.env.invalidate_all()
        antes = self.cr.sql_log_count
        self.assertEqual(self.website._dcasa_hero_firma(), fria)
        self.assertLessEqual(self.cr.sql_log_count - antes, 2, 'en caliente: solo los ajustes del carrusel')
        with patch.object(type(self.website), '_dcasa_hero_automaticos', side_effect=AssertionError('no se recalcula')):
            self.assertEqual(self.website._dcasa_hero_firma(), fria)
        # Con lista del panel, igual: sus productos visibles salen de memoria.
        self._elegir(self.cremas[1], self.cremas[0])
        manual = self.website._dcasa_hero_firma()
        self.assertEqual(manual[0], (self.cremas[1].id, self.cremas[0].id))
        self.env.flush_all()
        self.env.invalidate_all()
        antes = self.cr.sql_log_count
        self.assertEqual(self.website._dcasa_hero_firma(), manual)
        self.assertLessEqual(self.cr.sql_log_count - antes, 2)

    def test_publicar_o_quitar_un_producto_cambia_la_clave_al_momento(self):
        self.Diapositiva.search([]).unlink()
        firma = self.website._dcasa_hero_firma()
        nueva = self.env['product.template'].create({
            'name': 'ZZCARRUSEL NOVEDAD DE HOY', 'type': 'consu', 'sale_ok': True, 'is_published': True,
            'list_price': 9.0, 'image_1920': _foto((40, 160, 90))})
        con_nueva = self.website._dcasa_hero_firma()
        self.assertNotEqual(con_nueva, firma, 'publicar un producto nuevo cambia la clave')
        self.assertEqual(con_nueva[0][0], nueva.id)
        nueva.is_published = False
        self.assertEqual(self.website._dcasa_hero_firma(), firma, 'despublicarlo, también')
        nueva.is_published = True
        nueva.image_1920 = False
        self.assertEqual(self.website._dcasa_hero_firma(), firma, 'y quitarle la foto')
        nueva.image_1920 = _foto((40, 160, 90))
        self.assertEqual(self.website._dcasa_hero_firma(), con_nueva)
        nueva.unlink()
        self.assertEqual(self.website._dcasa_hero_firma(), firma)

    def test_la_clave_usa_la_misma_regla_que_lo_que_se_pinta(self):
        """Lista del panel con un producto publicado pero SIN foto: la portada pinta las novedades, y la clave de la
        página guardada también son las novedades (publicar un producto la cambia)."""
        publicado_sin_foto = self.sin_foto
        self.assertTrue(publicado_sin_foto.is_published)
        self._elegir(publicado_sin_foto)
        novedades = self.website._dcasa_hero_automaticos()
        self.assertEqual(self.website._dcasa_hero_seleccion(), (novedades, True))
        self.assertEqual(self.website._dcasa_hero_firma()[0], novedades)
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1]), list(novedades))
        nueva = self.env['product.template'].create({
            'name': 'ZZCARRUSEL OTRA NOVEDAD', 'type': 'consu', 'sale_ok': True, 'is_published': True,
            'list_price': 9.0, 'image_1920': _foto((90, 40, 160))})
        self.assertEqual(self.website._dcasa_hero_firma()[0][0], nueva.id)
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1])[0], nueva.id, 'la portada se refresca')
        # Y al revés: un elegido con foto manda, aunque otro de la lista no la tenga.
        self._elegir(publicado_sin_foto, self.cremas[1])
        self.assertEqual(self.website._dcasa_hero_seleccion(), ((self.cremas[1].id,), False))
        self.assertEqual(self.website._dcasa_hero_firma()[0], (self.cremas[1].id,))
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1]), [self.cremas[1].id])

    def test_las_novedades_son_como_mucho_ocho(self):
        self.Diapositiva.search([]).unlink()
        base = {'type': 'consu', 'is_storable': False, 'sale_ok': True, 'is_published': True, 'list_price': 12.0}
        self.env['product.template'].create([
            {**base, 'name': f'ZZCARRUSEL NOVEDAD {n}', 'image_1920': _foto((n * 20, 90, 120))} for n in range(10)])
        self.assertEqual(len(self.website._dcasa_hero_automaticos()), modulo_portada.MAX_AUTOMATICAS)
        self.assertEqual(len(self._ids_de_las_fotos(self._portada()[1])), modulo_portada.MAX_AUTOMATICAS)

    def test_la_lista_del_panel_manda_sobre_las_novedades(self):
        """Con productos elegidos a mano salen esos y en su orden, no las novedades, y la etiqueta no dice «Novedades»."""
        self._elegir(self.cremas[0], self.cremas[2])
        self.assertFalse(self.website._dcasa_hero_automatico())
        texto, arbol = self._portada()
        self.assertEqual(self._ids_de_las_fotos(arbol), [self.cremas[0].id, self.cremas[2].id])
        self.assertEqual(self._etiqueta(arbol), self.website.name)
        self.assertEqual(self._vitrina(arbol).xpath('.//div[contains(@class, "o_dcasa_vitrina_escena")]/@aria-label'),
                         ['Productos de la tienda'])
        self.assertNotIn('PENDIENTE', texto)

    def test_con_productos_el_hero_es_un_carrusel_de_fotos_con_nombre_y_precio(self):  # noqa: PLR0915  # prueba larga a propósito
        """Una foto por producto, en el orden del panel, con su alt, su nombre, su precio real y su enlace; los mandos
        nacen escondidos (sin JavaScript se ve la primera, quieta) y solo la primera está activa."""
        orden = [self.cremas[2], self.cremas[0], self.cremas[1]]
        self._elegir(orden[0], self.sin_publicar, orden[1], self.sin_foto, orden[2])
        texto, arbol = self._portada()
        vitrina = self._vitrina(arbol)
        self.assertIsNotNone(vitrina, 'con productos elegidos, el hero es el carrusel')
        self.assertFalse(arbol.xpath('//div[@id="oe_structure_dcasa_hero"]'), 'y no el de solo texto')
        self.assertEqual(len(arbol.xpath('//h1')), 1, 'un solo titular en la página')
        self.assertEqual(' '.join(vitrina.xpath('.//h1')[0].text_content().split()), self.TITULAR)
        self.assertNotIn('PENDIENTE', texto)
        self.assertEqual(vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_panel")]//a[contains(@class, "btn-primary")]/@href'),
                         ['/shop'])

        escena = vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_escena")]')[0]
        self.assertEqual((escena.get('role'), escena.get('aria-roledescription')), ('region', 'carrusel'))
        self.assertTrue(escena.get('aria-label'))
        fotos = escena.xpath('.//div[contains(concat(" ", normalize-space(@class), " "), " o_dcasa_vitrina_foto ")]')
        self.assertEqual(len(fotos), len(orden),
                         'una foto por producto que se puede mostrar, sin el sin publicar ni el que no tiene foto')
        self.assertEqual([f.get('style') for f in fotos], ['--i: 0;', '--i: 1;', '--i: 2;'])
        self.assertEqual([f.get('aria-label') for f in fotos], ['1 de 3', '2 de 3', '3 de 3'])
        self.assertTrue(all(f.get('role') == 'group' and f.get('aria-roledescription') == 'diapositiva' for f in fotos))
        self.assertIn('is-activa', _clases(fotos[0]))
        self.assertFalse(any('is-activa' in _clases(f) for f in fotos[1:]), 'sin JavaScript se ve la primera')
        self.assertIsNone(fotos[0].get('inert'))
        self.assertTrue(all(f.get('inert') is not None for f in fotos[1:]), 'las demás no se pueden tocar hasta su turno')
        imagenes = [f.xpath('.//img')[0] for f in fotos]
        self.assertEqual([img.get('alt') for img in imagenes], [p._dcasa_nombre_cliente() for p in orden],
                         'cada foto lleva el nombre de su producto como alt')
        primera, *demas = imagenes
        self.assertEqual((primera.get('loading'), primera.get('fetchpriority')), ('eager', 'high'), 'la imagen LCP')
        self.assertTrue(all(img.get('loading') == 'lazy' for img in demas), 'las demás, perezosas')
        # La foto: WebP del ancho justo (hasta 1600 px) y, de respaldo, la de Odoo.
        fuente = fotos[0].xpath('.//source[@type="image/webp"]')[0].get('srcset')
        self.assertIn(f'/dcasa/img/product.template/{orden[0].id}/image_1920/512.webp', fuente)
        self.assertIn('image_1920', primera.get('srcset'))
        self.assertEqual(primera.get('sizes'), '(min-width: 992px) 496px, 100vw')
        # Nombre, enlace y precio reales (45 de lista; un solo precio, así que sin «Desde»).
        for foto, producto in zip(fotos, orden, strict=False):
            enlace = foto.xpath('.//a[contains(@class, "o_dcasa_vitrina_enlace")]')[0]
            self.assertEqual(enlace.get('href'), producto.website_url)
            self.assertEqual(enlace.text_content().strip(), producto._dcasa_nombre_cliente())
            precio = ' '.join(foto.xpath('.//p[contains(@class, "o_dcasa_vitrina_precio")]')[0].text_content().split())
            self.assertIn('45', precio)
            self.assertNotIn('Desde', precio)
        # Los mandos: nacen escondidos; botón «Pausar» con texto; un punto por foto con nombre; flechas.
        mandos = vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_mandos")]')[0]
        self.assertIsNotNone(mandos.get('hidden'))
        self.assertEqual(mandos.xpath('.//span[contains(@class, "o_dcasa_vitrina_pausa_texto")]')[0].text, 'Pausar')
        puntos = mandos.xpath('.//button[contains(@class, "o_dcasa_vitrina_punto")]')
        self.assertEqual(len(puntos), 3)
        self.assertEqual(puntos[0].get('aria-current'), 'true')
        self.assertTrue(all(pt.get('aria-label') for pt in puntos))
        self.assertEqual(len(mandos.xpath('.//button[contains(@class, "o_dcasa_vitrina_paso")]')), 2)
        self.assertFalse(vitrina.xpath('.//*[contains(@class, "o_dcasa_vitrina_ahorro")]'), 'sin ofertas inventadas')

        precarga = arbol.xpath('//head/link[@rel="preload"][@as="image"]')
        self.assertEqual(len(precarga), 1, 'se precarga solo la primera foto')
        self.assertEqual(precarga[0].get('imagesrcset'), fuente)
        self.assertEqual(precarga[0].get('imagesizes'), primera.get('sizes'))
        self.assertEqual(precarga[0].get('fetchpriority'), 'high')

    def test_desde_solo_si_las_variantes_cuestan_distinto(self):
        atributo = self.env['product.attribute'].create({
            'name': 'ZZCARRUSEL TALLA', 'display_type': 'radio',
            'value_ids': [Command.create({'name': 'S'}), Command.create({'name': 'L'})]})
        producto = self.env['product.template'].create({
            'name': 'ZZCARRUSEL CON VARIANTES', 'type': 'consu', 'sale_ok': True, 'is_published': True, 'list_price': 30.0,
            'image_1920': _foto((10, 80, 120)),
            'attribute_line_ids': [Command.create({'attribute_id': atributo.id, 'value_ids': [Command.set(atributo.value_ids.ids)]})]})
        self.assertEqual(len(producto.product_variant_ids), 2)
        precio = self.website._dcasa_hero_precio(producto)
        self.assertEqual((precio['precio'], precio['desde']), (30.0, False), 'mismo precio en las dos: sin «Desde»')
        producto.attribute_line_ids.product_template_value_ids[1].price_extra = 12.0
        producto.invalidate_recordset()
        precio = self.website._dcasa_hero_precio(producto)
        self.assertEqual((precio['precio'], precio['desde']), (30.0, True), 'la más barata, con «Desde»')
        self._elegir(producto)
        _texto, arbol = self._portada()
        fila = ' '.join(self._vitrina(arbol).xpath('.//p[contains(@class, "o_dcasa_vitrina_precio")]')[0].text_content().split())
        self.assertTrue(fila.startswith('Desde'), fila)
        self.assertIn('30', fila)

    def test_precio_cero_no_se_muestra_si_la_tienda_no_deja_venderlo(self):
        gratis = self.cremas[0]
        gratis.list_price = 0.0
        self.website.prevent_zero_price_sale = True
        self.assertFalse(self.website._dcasa_hero_precio(gratis)['precio'])
        self._elegir(gratis)
        _texto, arbol = self._portada()
        self.assertFalse(self._vitrina(arbol).xpath('.//p[contains(@class, "o_dcasa_vitrina_precio")]'))

    def test_apagado_vuelve_el_hero_de_solo_texto(self):
        self._elegir(*self.cremas)
        self.assertIsNotNone(self._vitrina(self._portada()[1]))
        ajustes = self._ajustes()
        firma = self.website._dcasa_hero_firma()
        ajustes.activo = False
        self.assertNotEqual(self.website._dcasa_hero_firma(), firma, 'encender o apagar va en la clave de la portada guardada')
        texto, arbol = self._portada()
        self.assertIsNone(self._vitrina(arbol))
        self.assertIn(self.TITULAR, texto)
        self.assertNotIn('PENDIENTE', texto)
        self.assertFalse(arbol.xpath('//head/link[@rel="preload"][@as="image"]'))
        ajustes.activo = True
        self.assertIsNotNone(self._vitrina(self._portada()[1]))

    def test_sin_ajustes_ni_productos_la_portada_abre_con_el_hero_de_solo_texto(self):
        self.Diapositiva.search([]).unlink()
        self._sin_publicados()
        self.env['dcasa.portada.ajustes'].sudo().search([]).unlink()
        self.assertTrue(self.website._dcasa_hero_activo())
        self.assertEqual(self.website._dcasa_hero_carrusel(), [])
        texto, arbol = self._portada()
        self.assertIsNone(self._vitrina(arbol))
        self.assertIn('o_dcasa_hero_sin_foto', texto)

    def _foto_grande(self, fondo, ancho=1000, alto=1000):
        return _foto(fondo, ancho, alto)

    def test_elegir_por_mi_llena_la_lista_con_buenas_fotos(self):
        categoria = self.website._dcasa_categoria('belleza')
        base = {'type': 'consu', 'sale_ok': True, 'is_published': True, 'list_price': 10.0,
                'public_categ_ids': [Command.set(categoria.ids)]}
        Plantilla = self.env['product.template']
        buena = Plantilla.create({**base, 'name': 'ZZSUGERIR BUENA', 'image_1920': self._foto_grande((255, 255, 255))})
        chica = Plantilla.create({**base, 'name': 'ZZSUGERIR CHICA', 'image_1920': _foto((255, 255, 255), 600, 700)})
        oscura = Plantilla.create({**base, 'name': 'ZZSUGERIR OSCURA', 'image_1920': self._foto_grande((30, 30, 30))})
        # Solo estos tres compiten: los demás de la tienda se quitan de la vista (la prueba se deshace sola).
        Plantilla.search([('id', 'not in', (buena + chica + oscura).ids)]).write({'is_published': False})
        self.Diapositiva.search([]).unlink()
        ajustes = self._ajustes()
        accion = ajustes.with_user(self.gerente).action_sugerir()
        self.assertEqual(accion['tag'], 'reload')
        elegidos = ajustes.diapositiva_ids.product_tmpl_id
        self.assertIn(buena, elegidos)
        self.assertNotIn(chica, elegidos, 'foto chica: se ve borrosa en el marco')
        self.assertNotIn(oscura, elegidos, 'fondo oscuro: no queda limpio')
        self.assertLessEqual(len(elegidos), 9)
        # No pisa lo que ya hay.
        with self.assertRaises(ValidationError):
            ajustes.action_sugerir()
        # Quien no es Gerencia no puede.
        ajustes.diapositiva_ids.unlink()
        with self.assertRaises(AccessError):
            ajustes.with_user(self.vendedora).action_sugerir()

    def test_el_mismo_hero_con_su_boton_principal(self):
        """Con productos, el hero lleva: el antetítulo en píldora, el titular, el subtítulo y el único botón («Ver el
        catálogo», el principal). Sin la clase del hero de solo texto ni la de la foto oscura, y sin botón de WhatsApp."""
        self._elegir(*self.cremas)
        _texto, arbol = self._portada()
        vitrina = self._vitrina(arbol)
        panel = vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_panel")]')[0]
        self.assertTrue(panel.xpath('.//p[contains(@class, "o_dcasa_kicker_pildora")]'))
        self.assertEqual(panel.xpath('.//a[contains(@class, "btn")]/@href'), ['/shop'], 'un solo botón, al catálogo')
        self.assertFalse(vitrina.xpath('.//*[contains(@class, "o_dcasa_btn_linea") or contains(@class, "o_dcasa_kicker_light")]'))
        self.assertNotIn('o_dcasa_hero ', (vitrina.get('class') or '') + ' ')
        self.assertEqual(len(vitrina.xpath('.//span[contains(@class, "o_dcasa_hero_mancha")]')), 2, 'las manchas suaves')

    def test_la_seccion_de_cine_ya_no_sale(self):
        """La sección «de cine» (dos cintas de fotos por categoría) se quitó: no está en la portada."""
        _texto, arbol = self._portada()
        self.assertFalse(arbol.xpath('//section[contains(@class, "o_dcasa_cine")]'))
        self.assertFalse(hasattr(type(self.website), '_dcasa_cine'))
        self.assertFalse(hasattr(modulo_portada, 'CATEGORIAS_CINE'))

    def test_si_nada_de_la_lista_se_puede_mostrar_salen_las_novedades(self):
        """La portada no se queda sin fotos porque lo elegido dejó de estar publicado: mientras tanto, las novedades."""
        self._solo_las_cajas()
        self._elegir(self.sin_publicar, self.sin_foto)
        _texto, arbol = self._portada()
        self.assertEqual(self._ids_de_las_fotos(arbol)[:3], self.cremas[::-1].ids)
        self.assertEqual(self._etiqueta(arbol), 'Novedades')
        self._sin_publicados()
        _texto, arbol = self._portada()
        self.assertIsNone(self._vitrina(arbol), 'y sin nada publicado, el hero de solo texto')
        self.assertTrue(arbol.xpath('//div[@id="oe_structure_dcasa_hero"]'))

    def test_un_solo_producto_una_foto_quieta(self):
        """Con un solo producto el carrusel es esa foto; el JavaScript no avanza (no hay otra) ni enseña los mandos."""
        self._elegir(self.cremas[1])
        _texto, arbol = self._portada()
        vitrina = self._vitrina(arbol)
        self.assertEqual(len(vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina_fotos")]/div')), 1)
        self.assertEqual(vitrina.xpath('.//div[contains(@class, "o_dcasa_vitrina")]/@data-total')[0], '1')

    def test_el_cambio_se_ve_al_momento(self):
        """Odoo guarda la portada de los visitantes hasta una hora: el carrusel va en la clave de esa memoria."""
        self.Diapositiva.search([]).unlink()
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1])[:3], self.cremas[::-1].ids, 'las novedades')
        self._elegir(self.cremas[0], self.cremas[1])
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1]), self.cremas[:2].ids,
                         'elegir productos se ve sin esperar')
        self._elegir(self.cremas[1], self.cremas[0])
        fotos = self._vitrina(self._portada()[1]).xpath(
            './/div[contains(@class, "o_dcasa_vitrina_fotos")]/div//img/@src')
        self.assertEqual([_id_del_src(f) for f in fotos], [self.cremas[1].id, self.cremas[0].id], 'reordenar, también')
        self.Diapositiva.search([]).unlink()
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1])[:3], self.cremas[::-1].ids,
                         'y vaciar la lista vuelve a las novedades')
        nueva = self.cremas[0].copy({'name': 'ZZCARRUSEL RECIEN PUBLICADA', 'is_published': True,
                                     'image_1920': _foto((10, 120, 200))})
        self.assertEqual(self._ids_de_las_fotos(self._portada()[1])[0], nueva.id, 'publicar una novedad, también')

    # ------------------------------------------------------------------ los segundos de cada foto

    def _ajustes(self, sitio=None):
        """Los ajustes del carrusel del sitio (se crean con el valor de fábrica si faltan)."""
        return self.env['dcasa.portada.ajustes']._dcasa_del_sitio(sitio or self.website, crear=True)

    def _segundos(self, valor, sitio=None):
        self._ajustes(sitio).segundos = valor

    def _tiempo_de_la_portada(self):
        """Lo que la portada le dice al navegador: el estilo del fondo (``--vitrina-tiempo``)."""
        _texto, arbol = self._portada()
        fondo = self._vitrina(arbol).xpath('.//div[contains(concat(" ", @class, " "), " o_dcasa_vitrina ")]')[0]
        return fondo.get('style')

    def test_de_fabrica_cada_foto_dura_1_segundo_y_la_plantilla_lo_dice(self):
        self.env['dcasa.portada.ajustes'].sudo().search([]).unlink()
        self.assertEqual(self.website._dcasa_hero_segundos(), 1.0, 'sin ajustes, 1 segundo por foto')
        self.assertEqual(self.website._dcasa_hero_tiempo(), '1s')
        self.assertEqual(self._ajustes().segundos, 1.0, 'y los ajustes nuevos nacen con 1')
        self._elegir(*self.cremas)
        self.assertEqual(self._tiempo_de_la_portada(), '--vitrina-tiempo: 1s;', 'la plantilla lo escribe en el fondo')

    def test_un_sitio_nuevo_trae_el_segundo_de_fabrica_y_los_sitios_no_se_mezclan(self):
        otro = self.env['website'].create({'name': 'Sitio de prueba del carrusel'})
        self.assertFalse(self.env['dcasa.portada.ajustes'].sudo().search([('website_id', '=', otro.id)]))
        self.assertEqual(otro._dcasa_hero_tiempo(), '1s', 'un sitio nuevo, sin ajustes, trae el 1 de fábrica')
        self._segundos(6)
        self._segundos(9, otro)
        self.assertEqual((self.website._dcasa_hero_tiempo(), otro._dcasa_hero_tiempo()), ('6s', '9s'))
        self.assertNotEqual(self.website._dcasa_hero_firma(), otro._dcasa_hero_firma(), 'cada sitio, su firma')
        self._segundos(2.5)
        self.assertEqual((self.website._dcasa_hero_tiempo(), otro._dcasa_hero_tiempo()), ('2.5s', '9s'))
        with self.assertRaises(IntegrityError), self.cr.savepoint(), mute_logger('odoo.sql_db'):
            self.env['dcasa.portada.ajustes'].sudo().create({'website_id': otro.id})

    def test_la_portada_usa_los_segundos_que_se_eligen(self):
        self._elegir(*self.cremas)
        for valor, texto in ((0.8, '0.8s'), (1, '1s'), (2.5, '2.5s'), (15, '15s')):
            with self.subTest(segundos=valor):
                self._segundos(valor)
                self.assertEqual(self.website._dcasa_hero_tiempo(), texto)
                self.assertEqual(self._tiempo_de_la_portada(), f'--vitrina-tiempo: {texto};')

    def test_los_segundos_van_de_0_8_a_15(self):
        ajustes = self._ajustes()
        for bueno in (0.8, 1, 3, 2.5, 15):
            with self.subTest(bueno=bueno):
                ajustes.segundos = bueno
                self.assertEqual(ajustes.segundos, bueno)
        for malo in (0, 0.5, 0.7, 15.1, 16, 60, -3):
            with self.subTest(malo=malo), self.assertRaises(ValidationError) as error, self.cr.savepoint():
                ajustes.segundos = malo
            self.assertIn('de 0.8 a 15', str(error.exception), 'el mensaje dice los límites en palabras sencillas')
        self.assertEqual(ajustes.segundos, 15.0, 'un valor fuera de rango no se guarda')
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env['dcasa.portada.ajustes'].sudo().create({'website_id': self.website.id, 'segundos': 99})

    def test_valores_raros_por_rpc_dan_un_error_claro(self):
        """Por RPC llega de todo: NaN, infinito, texto, ``None``, listas. Siempre ``ValidationError`` en español."""
        ajustes = self._ajustes()
        ajustes.segundos = 4
        # Con ``write`` y ``create`` (lo que llega por RPC): asignar con ``ajustes.segundos = …`` ya revienta en el ORM
        # antes de llegar al modelo, y por RPC no se puede.
        for raro in (float('nan'), float('inf'), float('-inf'), 1e400, 'abc', '', '3,5', None, False, True, [3],
                     {'a': 1}, '3; background:red', '3s}</style>'):
            with self.subTest(raro=repr(raro)), self.assertRaises(ValidationError) as error, self.cr.savepoint():
                ajustes.write({'segundos': raro})
            self.assertIn('de 0.8 a 15', str(error.exception))
            with self.subTest(raro=repr(raro), via='create'), self.assertRaises(ValidationError), self.cr.savepoint():
                self.env['dcasa.portada.ajustes'].sudo().create({'website_id': self.website.id, 'segundos': raro})
        self.assertEqual(ajustes.segundos, 4.0, 'ninguno se guardó')
        for texto, esperado in (('2.5', 2.5), (' 3 ', 3.0), ('1e1', 10.0)):
            ajustes.write({'segundos': texto})
            self.assertEqual(ajustes.segundos, esperado, f'el texto numérico {texto!r} se acepta como número')

    def test_un_valor_suelto_en_la_base_no_rompe_la_portada(self):
        """Si alguien dejara en la base un valor que no sirve (SQL a mano: fuera de rango o NaN), la portada sigue y usa
        el segundo de fábrica."""
        self._elegir(*self.cremas)
        ajustes = self._ajustes()
        for suelto in ('0', '0.2', '99', '1000000', "'NaN'"):
            with self.subTest(suelto=suelto):
                self.cr.execute(f'UPDATE dcasa_portada_ajustes SET segundos = {suelto} WHERE id = %s', (ajustes.id,))
                ajustes.invalidate_recordset()
                self.assertEqual(self.website._dcasa_hero_tiempo(), '1s')
                self.assertEqual(self._tiempo_de_la_portada(), '--vitrina-tiempo: 1s;')

    def test_cambiar_los_segundos_cambia_la_firma_y_la_portada_guardada(self):
        """Odoo guarda la portada de los visitantes hasta una hora: los segundos van en la clave de esa memoria."""
        self._elegir(*self.cremas)
        self._segundos(3)
        pedido = SimpleNamespace(website=self.website, lang=SimpleNamespace(code='es_419'),
                                 httprequest=SimpleNamespace(path='/'), session=SimpleNamespace(debug=''))
        Pagina = self.env['website.page']
        firma, clave = self.website._dcasa_hero_firma(), Pagina._get_cache_key(pedido)
        self.assertEqual(self._tiempo_de_la_portada(), '--vitrina-tiempo: 3s;', 'la portada ya quedó guardada')
        self._segundos(6)
        self.assertNotEqual(self.website._dcasa_hero_firma(), firma, 'los segundos entran en la firma')
        self.assertNotEqual(Pagina._get_cache_key(pedido), clave, 'y en la clave de la portada guardada')
        self.assertEqual(self._tiempo_de_la_portada(), '--vitrina-tiempo: 6s;', 'el cambio se ve sin esperar la hora')
        self._segundos(3)
        self.assertEqual(self.website._dcasa_hero_firma(), firma, 'y volver al valor de antes, a la misma firma')

    def test_las_diapositivas_quedan_con_los_ajustes_de_su_sitio(self):
        """La lista de la pantalla cuelga de los ajustes del sitio: quien crea una diapositiva solo con el sitio (la
        siembra, las pruebas) la deja igual de bien puesta, y la lista de un sitio no trae las del otro."""
        otro = self.env['website'].create({'name': 'Sitio de prueba del carrusel'})
        self._elegir(self.cremas[0], self.cremas[1])
        propia = self.Diapositiva.create({'website_id': otro.id, 'product_tmpl_id': self.cremas[2].id})
        self.assertEqual(propia.ajustes_id, self._ajustes(otro))
        self.assertEqual(self._ajustes().diapositiva_ids.product_tmpl_id, self.cremas[0] | self.cremas[1])
        self.assertEqual(self._ajustes(otro).diapositiva_ids, propia)
        # Desde la lista del padre llega el padre y no el sitio: el sitio es el del padre, no el «actual».
        nueva = self.Diapositiva.create({'ajustes_id': self._ajustes(otro).id, 'product_tmpl_id': self.sin_publicar.id})
        self.assertEqual(nueva.website_id, otro)

    def test_gerencia_cambia_los_segundos_y_la_lista_desde_su_pantalla_y_nada_mas_del_sitio(self):
        accion = self.env['dcasa.portada.ajustes'].with_user(self.gerente).action_abrir()
        ajustes = self._ajustes()
        self.assertEqual((accion['res_model'], accion['res_id'], accion['view_mode']),
                         ('dcasa.portada.ajustes', ajustes.id, 'form'), 'abre los ajustes del sitio actual')
        # La pantalla: el campo de los segundos arriba y la lista de productos, como la ve Gerencia.
        with Form(ajustes.with_user(self.gerente), view='website_dcasa.view_dcasa_portada_ajustes_form') as pantalla:
            self.assertEqual(pantalla.segundos, 1.0)
            pantalla.segundos = 2.5
            with pantalla.diapositiva_ids.new() as linea:
                linea.product_tmpl_id = self.cremas[0]
        self.assertEqual(ajustes.segundos, 2.5)
        self.assertEqual(ajustes.diapositiva_ids.product_tmpl_id, self.cremas[0])
        self.assertEqual(ajustes.diapositiva_ids.website_id, self.website)
        self.assertEqual(self.website._dcasa_hero_tiempo(), '2.5s')
        # Nada del sitio mismo: Gerencia ya no escribe en `website` (ni siquiera para esto).
        sitio = self.website.with_user(self.gerente)
        self.assertEqual([sitio.has_access(op) for op in ('read', 'write', 'create', 'unlink')],
                         [True, False, False, False])
        for campo, valor in (('name', 'Otro nombre'), ('domain', 'https://otro.example'), ('social_facebook', 'x')):
            with self.subTest(campo=campo), self.assertRaises(AccessError):
                sitio.write({campo: valor})
        with self.assertRaises(AccessError):
            self.env['website'].with_user(self.gerente).create({'name': 'Sitio nuevo'})
        with self.assertRaises(AccessError):
            sitio.unlink()
        # Los ajustes no se borran ni se crean de más: uno por sitio.
        with self.assertRaises(AccessError):
            ajustes.with_user(self.gerente).unlink()
        # Los administradores también cambian los ajustes.
        ajustes.with_user(self.env.ref('base.user_admin')).segundos = 4
        self.assertEqual(ajustes.segundos, 4.0)

    def test_quien_no_es_gerencia_no_cambia_los_segundos(self):
        ajustes = self._ajustes()
        for usuario in (self.vendedora, self.interno):
            with self.subTest(usuario=usuario.login):
                with self.assertRaises(AccessError):
                    ajustes.with_user(usuario).write({'segundos': 2})
                with self.assertRaises(AccessError):
                    ajustes.with_user(usuario).write({'diapositiva_ids': [Command.create(
                        {'product_tmpl_id': self.cremas[0].id})]})
                with self.assertRaises(AccessError):
                    self.env['dcasa.portada.ajustes'].with_user(usuario).search([])
        self.assertEqual(ajustes.segundos, 1.0)
        menu = 'website_dcasa.menu_dcasa_portada_diapositiva'
        accion = self.env.ref('website_dcasa.action_dcasa_portada_carrusel')
        self.assertEqual(self.env.ref(menu).action, accion, 'el menú abre la pantalla con los segundos y la lista')

    def test_con_el_editor_del_sitio_abierto_la_portada_abre(self):
        """Quien tiene el grupo de diseñador recibe las plantillas con las marcas del editor (inherit_branding): ni
        con el carrusel ni sin él la portada puede dar error. Un hero guardado con el editor (una vista que reemplaza
        el bloque por su id) sigue dentro de la condición: sale sin carrusel y no se mezcla con él."""
        # Como lo guarda Odoo: una vista del sitio que hereda la portada que ese sitio dibuja (su copia, si la tiene).
        portada = self.env['website'].with_context(website_id=self.website.id).viewref('website_dcasa.homepage_dcasa')
        self.env['ir.ui.view'].create({
            'name': 'Hero guardado con el editor (prueba)', 'type': 'qweb', 'key': 'prueba_carrusel.hero_guardado',
            'website_id': self.website.id, 'inherit_id': portada.id,
            'arch': """<data><xpath expr="//*[hasclass('oe_structure')][@id='oe_structure_dcasa_hero']" position="replace">
                <div class="oe_structure" id="oe_structure_dcasa_hero"><section class="o_dcasa_hero">
                <h1 class="o_dcasa_display">HERO GUARDADO EN EL EDITOR</h1></section></div></xpath></data>""",
        })
        disenador = _usuario(self.env, 'disenador_carrusel', 'website.group_website_designer')
        self.authenticate(disenador.login, disenador.login)
        for ruta in ('/', '/?enable_editor=1'):
            with self.subTest(ruta=ruta, carrusel=False):
                self.Diapositiva.search([]).unlink()
                self._ajustes().activo = False   # encendido y con la lista vacía saldrían las novedades
                texto, arbol = self._portada(ruta)
                self.assertIn('data-oe-model', texto, 'la página trae las marcas del editor')
                self.assertIn('HERO GUARDADO EN EL EDITOR', texto)
                self.assertIsNone(self._vitrina(arbol))
            with self.subTest(ruta=ruta, carrusel=True):
                self._ajustes().activo = True
                self._elegir(*self.cremas)
                texto, arbol = self._portada(ruta)
                self.assertIsNotNone(self._vitrina(arbol))
                self.assertNotIn('HERO GUARDADO EN EL EDITOR', texto)
                self.assertEqual(len(arbol.xpath('//div[contains(@class, "o_dcasa_vitrina_fotos")]/div')), 3)

    # ------------------------------------------------------------------ nace con los productos de CARRUSEL_INICIAL

    # Códigos públicos de PRUEBA con que se parchea CARRUSEL_INICIAL (en la base de Tommalo va vacío).
    CODIGOS_DE_PRUEBA = ('MP-TTTT22', 'MP-TTTT33', 'MP-TTTT44', 'MP-TTTT55', 'MP-TTTT66', 'MP-TTTT77')

    def _crema_con_codigo(self, codigo):
        """Una crema publicada, con foto, con el código público ``codigo`` (el código solo se da al crear)."""
        return self.env['product.template'].create({
            'name': f'ZZCARRUSEL CREMA {codigo}', 'sale_ok': True, 'is_published': True, 'list_price': 199.99,
            'image_1920': _foto((120, 110, 100)), 'dcasa_codigo_publico': codigo})

    def test_de_fabrica_el_carrusel_inicial_va_vacio(self):
        self.assertEqual(CARRUSEL_INICIAL, ())

    def test_nace_una_vez_con_los_productos_iniciales_y_se_salta_lo_que_no_existe(self):
        Param = self.env['ir.config_parameter'].sudo()
        self.assertTrue(Param.get_param(PARAM_SEMBRADO), 'al instalar ya se intentó (en esta base no hay esas cremas)')
        # Tres de las seis existen, creadas en otro orden; las demás no: se saltan sin error.
        quinta, primera, cuarta = (self._crema_con_codigo(self.CODIGOS_DE_PRUEBA[i]) for i in (4, 0, 3))
        self.Diapositiva.search([]).unlink()
        Param.set_param(PARAM_SEMBRADO, False)
        with patch.object(modulo_portada, 'CARRUSEL_INICIAL', self.CODIGOS_DE_PRUEBA):
            self.assertEqual(self.Diapositiva._dcasa_sembrar(), 3)
        diapositivas = self.Diapositiva.search([('website_id', '=', self.website.id)])
        self.assertEqual(list(diapositivas.mapped('product_tmpl_id')), [primera, cuarta, quinta],
                         'en el orden de CARRUSEL_INICIAL')
        self.assertTrue(Param.get_param(PARAM_SEMBRADO))
        fotos = self._vitrina(self._portada()[1]).xpath(
            './/div[contains(@class, "o_dcasa_vitrina_fotos")]/div//img/@src')
        self.assertEqual([_id_del_src(f) for f in fotos], [primera.id, cuarta.id, quinta.id])
        # Desde ahí la lista es de Gerencia: si la vacía (o la cambia), una actualización no la vuelve a llenar.
        diapositivas.unlink()
        with patch.object(modulo_portada, 'CARRUSEL_INICIAL', self.CODIGOS_DE_PRUEBA):
            self.assertEqual(self.Diapositiva._dcasa_sembrar(), 0)
        self.assertFalse(self.Diapositiva.search_count([]))
        self.assertTrue(self.website._dcasa_hero_automatico(), 'vacía: salen las novedades, no se vuelve a sembrar')

    def test_no_pisa_una_lista_que_ya_tiene_productos(self):
        self._crema_con_codigo(self.CODIGOS_DE_PRUEBA[0])
        self._elegir(self.cremas[2])
        self.env['ir.config_parameter'].sudo().set_param(PARAM_SEMBRADO, False)
        with patch.object(modulo_portada, 'CARRUSEL_INICIAL', self.CODIGOS_DE_PRUEBA):
            self.assertEqual(self.Diapositiva._dcasa_sembrar(), 0)
        self.assertEqual(self.Diapositiva.search([]).product_tmpl_id, self.cremas[2])

    def test_sin_ningun_producto_inicial_la_lista_queda_vacia_y_salen_las_novedades(self):
        self.Diapositiva.search([]).unlink()
        self.env['ir.config_parameter'].sudo().set_param(PARAM_SEMBRADO, False)
        self.assertEqual(self.Diapositiva._dcasa_sembrar(), 0)
        self.assertFalse(self.Diapositiva.search([]))
        self.assertTrue(self.website._dcasa_hero_automatico())

    # ------------------------------------------------------------------ en Chrome

    @contextlib.contextmanager
    def _chrome(self, ancho, alto, movil=False, reducido=False):
        if comun.websocket is None:
            self.skipTest('websocket-client module is not installed')
        self.browser_size = f'{ancho}x{alto}'
        browser = ChromeBrowser(self, headless=True)
        with self.allow_requests(browser=browser), contextlib.ExitStack() as atexit:
            atexit.callback(self._wait_remaining_requests)
            atexit.enter_context(browser.cleanup)
            self.authenticate(None, None, browser=browser)
            self.cr.flush()
            self.cr.clear()
            browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                'width': ancho, 'height': alto, 'deviceScaleFactor': 2 if movil else 1, 'mobile': movil})
            if movil:
                browser._websocket_request('Emulation.setTouchEmulationEnabled', params={'enabled': True})
            browser._websocket_request('Emulation.setEmulatedMedia', params={
                'features': [{'name': 'prefers-reduced-motion', 'value': 'reduce' if reducido else 'no-preference'}]})
            yield browser

    def _en_chrome(self, codigo, ancho=1440, alto=900, movil=False, reducido=False):
        with self._chrome(ancho, alto, movil, reducido) as browser:
            browser.navigate_to(self.base_url() + '/', wait_stop=True)
            res = browser._websocket_request('Runtime.evaluate', params={
                'expression': PRUEBA_JS % codigo, 'awaitPromise': True, 'returnByValue': True}, timeout=120)
            self.assertFalse(browser.had_failure, 'console.error en la página')
        self.assertFalse(res.get('exceptionDetails'), f'JavaScript falló: {res}')
        return res['result']['value']

    def test_en_la_computadora_cambia_solo_cada_segundo_y_se_detiene_como_debe(self):
        self._elegir(*self.cremas)
        r = self._en_chrome(PASOS_COMPUTADORA)
        self.assertTrue(r['mandosVisibles'], 'con JavaScript los mandos aparecen')
        self.assertEqual(r['tiempo'], '1s')
        self.assertTrue(r['cambioSolo'], 'la foto cambia sola')
        self.assertLess(r['msCambio'], 2300, 'con 1 segundo por foto, cambia en menos de 2,3 s')
        self.assertEqual(r['visiblesAlAsentarse'], 1, 'tras el fundido se ve una sola foto')
        self.assertEqual(r['inertQuedan'], r['total'] - 1, 'solo la foto a la vista se puede tocar')
        self.assertTrue(r['fotoCabe'], 'la foto cabe entera en su marco')
        self.assertEqual(r['radioMarco'], '24px')
        self.assertTrue(r['textoAlLado'], 'el texto va a la izquierda del carrusel')
        self.assertTrue(r['nadaEnsancha'])
        # «Pausar» (visible, con texto) detiene; «Reanudar» sigue.
        self.assertEqual(r['textoPausa'], 'Pausar')
        self.assertEqual(r['textoReanudar'], 'Reanudar')
        self.assertFalse(r['cambioEnPausa'], 'pausado no cambia de foto')
        self.assertEqual(r['liveEnPausa'], 'polite', 'pausado, el lector de pantalla sí anuncia cada foto')
        self.assertEqual(r['liveCorriendo'], 'off', 'corriendo solo, no')
        self.assertTrue(r['cambioTrasReanudar'])
        # El puntero encima, el foco dentro y la pestaña oculta también detienen; al irse, sigue.
        for motivo in ('puntero', 'foco', 'oculta'):
            self.assertFalse(r[f'cambioCon_{motivo}'], f'con {motivo} no cambia')
            self.assertTrue(r[f'cambioSin_{motivo}'], f'sin {motivo} sigue')

    def test_con_los_segundos_que_elige_gerencia_el_ritmo_cambia(self):
        self._segundos(4)
        self._elegir(*self.cremas)
        r = self._en_chrome(PASOS_RITMO)
        self.assertEqual(r['tiempo'], '4s')
        self.assertFalse(r['cambioAntes'], 'con 4 segundos por foto no cambia a los 2,5 s')
        self.assertTrue(r['cambioDespues'], 'pero sí antes de 6,5 s')

    def test_los_mandos_pasan_de_foto_y_marcan_donde_vas(self):
        self._elegir(*self.cremas)
        r = self._en_chrome(PASOS_MANDOS)
        self.assertEqual(r['trasSiguiente'], 1)
        self.assertEqual(r['trasAnterior'], 0)
        self.assertEqual(r['trasAnteriorDesdeCero'], 2, 'da la vuelta')
        self.assertEqual(r['trasPunto'], 1)
        self.assertEqual(r['puntoActual'], 1, 'el punto marca la foto que se ve (aria-current)')
        self.assertEqual(r['trasTeclado'], 2)
        self.assertEqual(r['inertQuedan'], 2)

    def test_con_movimiento_reducido_no_avanza_solo(self):
        self._elegir(*self.cremas)
        r = self._en_chrome(PASOS_REDUCIDO, reducido=True)
        self.assertEqual(r['trasEsperar'], 0, 'la foto no cambia sola')
        self.assertEqual(r['textoPausa'], 'Reanudar', 'el botón dice que está detenido')
        self.assertEqual(r['trasFlecha'], 1, 'pero las flechas la pasan')
        self.assertEqual(r['transicion'], '0s', 'sin fundido')
        self.assertTrue(r['nadaEnsancha'])

    def test_en_el_telefono_el_texto_va_arriba_se_desliza_y_nada_ensancha(self):
        self._elegir(*self.cremas)
        r = self._en_chrome(PASOS_TELEFONO, ancho=390, alto=844, movil=True)
        self.assertTrue(r['textoArriba'], 'en el celular el texto va arriba y el carrusel debajo')
        self.assertTrue(r['botonVisible'], 'el botón del catálogo se ve sin bajar')
        self.assertEqual(r['trasDeslizarIzquierda'], 1, 'deslizar a la izquierda pasa a la siguiente')
        self.assertEqual(r['trasDeslizarDerecha'], 0, 'a la derecha, a la anterior')
        self.assertEqual(r['trasDeslizarVertical'], 0, 'de arriba abajo no cambia: es desplazar la página')
        self.assertTrue(r['pausaVisible'], 'el botón Pausar se ve en el celular')
        self.assertTrue(r['nadaEnsancha'])


# El esqueleto de cada prueba en Chrome: espera a que la página esté lista y corre los pasos (%s).
PRUEBA_JS = r"""(async () => {
    const esperar = (ms) => new Promise((ok) => setTimeout(ok, ms));
    for (let i = 0; i < 300 && document.body.getAttribute('is-ready') !== 'true'; i++) { await esperar(50); }
    await esperar(400);
    const vitrina = document.querySelector('.o_dcasa_vitrina');
    const escena = vitrina.querySelector('.o_dcasa_vitrina_escena');
    const fotos = () => [...vitrina.querySelectorAll('.o_dcasa_vitrina_foto')];
    const actual = () => fotos().findIndex((f) => f.classList.contains('is-activa'));
    const pausa = vitrina.querySelector('.o_dcasa_vitrina_pausa');
    const textoPausa = () => pausa.querySelector('.o_dcasa_vitrina_pausa_texto').textContent;
    const pila = vitrina.querySelector('.o_dcasa_vitrina_fotos');
    const clic = (el) => el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    // ¿Cambia la foto dentro de `ms`? (verdadero y cuánto tardó, o falso)
    const cambia = async (ms) => {
        const antes = actual();
        const t0 = performance.now();
        while (actual() === antes && performance.now() - t0 < ms) { await esperar(25); }
        return actual() !== antes ? Math.round(performance.now() - t0) : false;
    };
    const r = { total: fotos().length, nadaEnsancha: document.documentElement.scrollWidth <= window.innerWidth };
    %s
    return r;
})()"""

PASOS_COMPUTADORA = """
    const caja = pila.getBoundingClientRect();
    const panel = vitrina.querySelector('.o_dcasa_vitrina_panel .o_dcasa_hero_texto').getBoundingClientRect();
    const imagen = fotos()[0].querySelector('.o_dcasa_vitrina_imagen').getBoundingClientRect();
    r.mandosVisibles = !vitrina.querySelector('.o_dcasa_vitrina_mandos').hidden && pausa.getBoundingClientRect().height > 0;
    r.tiempo = getComputedStyle(vitrina).getPropertyValue('--vitrina-tiempo').trim();
    r.radioMarco = getComputedStyle(pila).borderTopLeftRadius;
    r.textoAlLado = panel.right <= caja.left + 1;
    r.fotoCabe = imagen.left >= caja.left - 1 && imagen.right <= caja.right + 1 && imagen.top >= caja.top - 1 && imagen.bottom <= caja.bottom + 1;
    const ms = await cambia(4000);
    r.cambioSolo = ms !== false;
    r.msCambio = ms === false ? 99999 : ms;
    await esperar(800);
    r.visiblesAlAsentarse = fotos().filter((f) => parseFloat(getComputedStyle(f).opacity) > 0.01).length;
    r.inertQuedan = fotos().filter((f) => f.hasAttribute('inert')).length;
    r.liveCorriendo = pila.getAttribute('aria-live');
    // Pausar y reanudar con el botón.
    r.textoPausa = textoPausa();
    clic(pausa);
    await esperar(50);
    r.textoReanudar = textoPausa();
    r.liveEnPausa = pila.getAttribute('aria-live');
    r.cambioEnPausa = (await cambia(2300)) !== false;
    clic(pausa);
    r.cambioTrasReanudar = (await cambia(3000)) !== false;
    // Puntero (de ratón) encima, foco dentro y pestaña oculta.
    const pasos = {
        puntero: [() => escena.dispatchEvent(new PointerEvent('pointerenter', { pointerType: 'mouse' })),
                  () => escena.dispatchEvent(new PointerEvent('pointerleave', { pointerType: 'mouse' }))],
        foco: [() => escena.dispatchEvent(new FocusEvent('focusin', { bubbles: true })),
               () => escena.dispatchEvent(new FocusEvent('focusout', { bubbles: true, relatedTarget: document.body }))],
        oculta: [() => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => true });
                         document.dispatchEvent(new Event('visibilitychange')); },
                 () => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }],
    };
    for (const [motivo, [poner, quitar]] of Object.entries(pasos)) {
        poner();
        await esperar(1300);   // deja pasar un cambio que ya estuviera programado
        r['cambioCon_' + motivo] = (await cambia(2300)) !== false;
        quitar();
        r['cambioSin_' + motivo] = (await cambia(3000)) !== false;
    }
"""

PASOS_RITMO = """
    r.tiempo = getComputedStyle(vitrina).getPropertyValue('--vitrina-tiempo').trim();
    const t0 = performance.now();
    const antes = actual();
    await esperar(2500 - (performance.now() - t0));
    r.cambioAntes = actual() !== antes;
    await esperar(4000);
    r.cambioDespues = actual() !== antes;
"""

PASOS_MANDOS = """
    clic(pausa);   // quieto, para contar
    await esperar(100);
    const siguiente = vitrina.querySelector('.o_dcasa_vitrina_paso[data-vitrina="1"]');
    const anterior = vitrina.querySelector('.o_dcasa_vitrina_paso[data-vitrina="-1"]');
    const alcanza = async (n) => { for (let i = 0; i < 40 && actual() !== n; i++) { await esperar(25); } return actual(); };
    const empezar = actual();
    clic(siguiente); r.trasSiguiente = await alcanza((empezar + 1) % 3);
    clic(anterior); r.trasAnterior = await alcanza(empezar);
    clic(anterior); r.trasAnteriorDesdeCero = await alcanza((empezar + 2) % 3);
    clic(vitrina.querySelectorAll('.o_dcasa_vitrina_punto')[1]); r.trasPunto = await alcanza(1);
    r.puntoActual = [...vitrina.querySelectorAll('.o_dcasa_vitrina_punto')].findIndex((p) => p.getAttribute('aria-current') === 'true');
    escena.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }));
    r.trasTeclado = await alcanza(2);
    r.inertQuedan = fotos().filter((f) => f.hasAttribute('inert')).length;
"""

PASOS_REDUCIDO = """
    await esperar(3500);
    r.trasEsperar = actual();
    r.textoPausa = textoPausa();
    r.transicion = getComputedStyle(fotos()[0]).transitionDuration.split(',')[0].trim();
    clic(vitrina.querySelector('.o_dcasa_vitrina_paso[data-vitrina="1"]'));
    for (let i = 0; i < 40 && actual() !== 1; i++) { await esperar(25); }
    r.trasFlecha = actual();
"""

PASOS_TELEFONO = """
    const panel = vitrina.querySelector('.o_dcasa_vitrina_panel').getBoundingClientRect();
    const caja = pila.getBoundingClientRect();
    r.textoArriba = panel.bottom <= caja.top + 1;
    r.botonVisible = document.querySelector('.o_dcasa_hero_vitrina .btn-primary').getBoundingClientRect().bottom < window.innerHeight;
    r.pausaVisible = pausa.getBoundingClientRect().height > 0 && pausa.getBoundingClientRect().width > 0;
    clic(pausa);   // quieto, para contar
    await esperar(100);
    const y = caja.top + caja.height / 2;
    const deslizar = async (x0, x1, y1) => {
        const comun = { bubbles: true, cancelable: true, pointerType: 'touch', isPrimary: true, pointerId: 7 };
        escena.dispatchEvent(new PointerEvent('pointerdown', { ...comun, clientX: x0, clientY: y }));
        escena.dispatchEvent(new PointerEvent('pointerup', { ...comun, clientX: x1, clientY: y1 }));
        await esperar(200);
        return actual();
    };
    r.trasDeslizarIzquierda = await deslizar(caja.left + 280, caja.left + 80, y);
    r.trasDeslizarDerecha = await deslizar(caja.left + 80, caja.left + 280, y);
    r.trasDeslizarVertical = await deslizar(caja.left + 150, caja.left + 150, y + 200);
"""
