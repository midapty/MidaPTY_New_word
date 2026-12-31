"""Cero D'CASA visible: el nombre del negocio sale de UNA sola fuente (la empresa y el sitio) y nada del molde se ve.

Se crea un negocio de prueba llamado «Zeta» (empresa, sitio y nombre público de Juan) y se pintan la factura, las
condiciones de abono, los correos de un pedido y la portada. En todos: «Zeta» aparece, y no aparece el nombre del
molde («D'CASA», «DCASA») ni «Baby Caleb». Si algún día un nombre vuelve a escribirse a mano en una plantilla o en un
texto, aquí se nota (CLAUDE.md, «Cero D'CASA visible»).

Los documentos y correos viven en otros módulos: esta prueba corre cuando están instalados (en la suite completa y en
CI lo están) y lo avisa con una omisión si falta alguno, nunca pasa en silencio.
"""
import re
from unittest import SkipTest

from lxml import html as lxml_html

from odoo.addons.dcasa_base.negocio import nombre_del_negocio, poner_nombre_del_negocio
from odoo.modules.registry import Registry
from odoo.tests import HttpCase, TransactionCase, get_db_name, tagged

try:
    from odoo.addons.dcasa_invoice.tests.documentos import DocumentosDePrueba
except ImportError:   # dcasa_invoice no está en el addons-path: la prueba de documentos se omite
    DocumentosDePrueba = TransactionCase

NEGOCIO = 'Zeta'
# El nombre del molde se arma en pedazos: este archivo no lo lleva escrito de corrido.
_D = 'D'
_T = 'To'   # el nombre provisional anterior de la tienda: tampoco debe verse en nada que lea un cliente
# «D'CASA», «DCASA», «dcasapty» y «Baby Caleb». No cuenta lo técnico (dcasa_base, o_dcasa_x, /dcasa/):
# por eso no puede ir pegado a una letra, un guion bajo, una barra o un punto por delante.
AJENO = re.compile(
    r"(?<![\w/.-])" + _D + r"['’´`&#;39]{0,6}\s?casa(?:pty)?(?!\w)|baby\s?caleb|babycaleb|" + _T + r"mmalo",
    re.IGNORECASE)
ATRIBUTOS_VISIBLES = ('alt', 'title', 'content', 'placeholder', 'aria-label', 'value', 'href')


def visible(texto):
    """Lo que alguien puede leer en un HTML: el texto, y los atributos que se ven o se comparten (título, descripción,
    og:, enlaces de WhatsApp). Sin scripts ni estilos: ahí viven los nombres técnicos."""
    if not texto:
        return ''
    arbol = lxml_html.document_fromstring(texto)
    for sobra in arbol.xpath('//script[not(@type="application/ld+json")] | //style'):
        sobra.drop_tree()
    partes = [arbol.text_content()]
    for elemento in arbol.iter():
        if not isinstance(elemento.tag, str):
            continue
        for atributo in ATRIBUTOS_VISIBLES:
            valor = elemento.get(atributo)
            if valor and not valor.startswith('data:'):
                partes.append(valor)
        if elemento.tag == 'script':   # JSON-LD: lo leen Google y las redes
            partes.append(elemento.text or '')
    return ' '.join(partes)


class PonerNombre:
    """Lo común: ponerle «Zeta» a la empresa, al sitio y a Juan, como lo hace el arranque con NEGOCIO_NOMBRE."""

    def poner_zeta(self):
        env = self.env
        env.company.write({'name': NEGOCIO})
        if 'website' in env:
            env['website'].search([]).write({'name': NEGOCIO})
        if 'dcasa.juan.ajustes' in env:
            env['dcasa.juan.ajustes'].search([]).write({'nombre_publico': NEGOCIO})

    def afirmar_zeta(self, html, donde):
        texto = visible(html) if html.lstrip().startswith(('<', '﻿<')) else html
        ajeno = [texto[max(0, m.start() - 40):m.end() + 40] for m in AJENO.finditer(texto)]
        self.assertFalse(ajeno, f'{donde}: sale el nombre del molde: {ajeno[:3]}')
        self.assertIn(NEGOCIO, texto, f'{donde}: no dice el nombre del negocio ({NEGOCIO})')


@tagged('post_install', '-at_install')
class TestNombreDeUnaSolaFuente(PonerNombre, TransactionCase):
    """``NEGOCIO_NOMBRE`` → empresa, sitio y Ajustes de Juan; todo lo demás lo LEE."""

    def test_se_lee_del_sitio_y_si_no_hay_de_la_empresa(self):
        self.env.company.name = NEGOCIO
        if 'website' in self.env:
            self.assertEqual(nombre_del_negocio(self.env, self.env['website'].browse()), NEGOCIO)   # sin sitio
            sitio = self.env['website'].search([], limit=1)
            sitio.name = 'Eta'
            self.assertEqual(nombre_del_negocio(self.env, sitio), 'Eta')
            self.assertEqual(sitio._dcasa_marca(), 'Eta')

    def test_el_arranque_escribe_el_nombre_donde_toca_y_no_pisa_lo_que_edito_una_persona(self):
        env = self.env
        env['ir.config_parameter'].sudo().set_param('dcasa_base.negocio_nombre', '')
        env.company.name = 'My Company'
        if 'dcasa.juan.ajustes' in env:
            ajustes = env['dcasa.juan.ajustes'].search([], limit=1)
            ajustes.nombre_publico = 'La Tienda de Doña Luz'   # editado a mano: no se pisa
        poner_nombre_del_negocio(env, NEGOCIO)
        self.assertEqual(env.company.name, NEGOCIO)
        if 'dcasa.juan.ajustes' in env:
            self.assertEqual(ajustes.nombre_publico, 'La Tienda de Doña Luz')
        # Idempotente, y un cambio posterior del nombre de imagen sí lo reemplaza (lo puso este mismo paso).
        poner_nombre_del_negocio(env, NEGOCIO)
        poner_nombre_del_negocio(env, 'Eta')
        self.assertEqual(env.company.name, 'Eta')
        env.company.name = 'Nombre editado por la dueña'
        poner_nombre_del_negocio(env, 'Theta')
        self.assertEqual(env.company.name, 'Nombre editado por la dueña')

    def test_el_nombre_de_juan_y_sus_saludos_salen_de_la_empresa(self):
        if 'dcasa.juan.ajustes' not in self.env:
            self.skipTest('dcasa_conversaciones no está instalado')
        self.poner_zeta()
        valor = self.env['dcasa.juan.ajustes'].default_get(['nombre_publico'])['nombre_publico']
        self.assertEqual(valor, NEGOCIO)

    def test_los_textos_guardados_al_instalar_pasan_al_nombre_real(self):
        """La instalación guarda textos con «Mi negocio» y el arranque pone el nombre después: la bienvenida de Juan, la
        marca del catálogo para Meta y lo que Google lee de la portada y de Contacto no pueden quedarse con el viejo."""
        env = self.env
        if ('dcasa.juan.ajustes' not in env or 'product.feed' not in env
                or 'dcasa_marca' not in env['product.feed']._fields):
            self.skipTest('Faltan dcasa_conversaciones o dcasa_meta_catalogo')
        fabrica = 'Mi negocio'
        ajustes = env['dcasa.juan.ajustes'].search([], limit=1)
        feed = env.ref('dcasa_meta_catalogo.feed_meta_principal')
        paginas = env['website.page'].search([('url', 'in', ['/', '/contactus'])])
        env.company.name = fabrica
        env['website'].search([]).write({'name': fabrica})
        ajustes.write({'nombre_publico': fabrica,
                       'mensaje_bienvenida': f'Buenas, un gusto atenderle. Somos {fabrica}.'})
        feed.dcasa_marca = fabrica
        env['website']._dcasa_seo_portada()
        env['website']._dcasa_seo_paginas()
        env['ir.config_parameter'].sudo().set_param('dcasa_base.negocio_nombre', '')
        poner_nombre_del_negocio(env, NEGOCIO)
        self.assertEqual(ajustes.mensaje_bienvenida, f'Buenas, un gusto atenderle. Somos {NEGOCIO}.')
        self.assertEqual(feed.dcasa_marca, NEGOCIO)
        self.assertEqual(set(paginas.mapped('url')), {'/', '/contactus'})
        for pagina in paginas:
            for idioma, _nombre in env['res.lang'].get_installed():
                vista = pagina.with_context(lang=idioma)
                for campo in ('website_meta_title', 'website_meta_description'):
                    self.assertNotIn(fabrica, vista[campo] or '', f'{pagina.url} {idioma} {campo}')
        self.assertIn(NEGOCIO, paginas.filtered(lambda p: p.url == '/contactus')[0].website_meta_title)
        # Lo que escribió una persona no se toca.
        ajustes.mensaje_bienvenida = 'Hola, soy tu tienda.'
        feed.dcasa_marca = 'Mi marca'
        poner_nombre_del_negocio(env, NEGOCIO)
        self.assertEqual(ajustes.mensaje_bienvenida, 'Hola, soy tu tienda.')
        self.assertEqual(feed.dcasa_marca, 'Mi marca')

    def test_la_bienvenida_se_corrige_al_actualizar_una_base_ya_instalada(self):
        """En una base donde el nombre ya se puso, el arranque no repite ese paso: lo corrige la actualización."""
        if 'dcasa.juan.ajustes' not in self.env:
            self.skipTest('dcasa_conversaciones no está instalado')
        ajustes = self.env['dcasa.juan.ajustes'].search([], limit=1)
        ajustes.write({'nombre_publico': NEGOCIO,
                       'mensaje_bienvenida': 'Buenas, un gusto atenderle. Somos Mi negocio.'})
        self.env['dcasa.juan.ajustes']._dcasa_saludo_con_el_nombre_real()
        self.assertEqual(ajustes.mensaje_bienvenida, f'Buenas, un gusto atenderle. Somos {NEGOCIO}.')


@tagged('post_install', '-at_install')
class TestCeroDcasaDocumentos(PonerNombre, DocumentosDePrueba):
    """La factura, las condiciones de abono y los correos de un pedido, con el negocio de prueba «Zeta»."""

    @classmethod
    def setUpClass(cls):
        registro = Registry(get_db_name())
        if DocumentosDePrueba is TransactionCase or 'dcasa.correo' not in registro:
            raise SkipTest('Faltan dcasa_invoice, dcasa_abonos o dcasa_correo: no hay documentos que revisar')
        super().setUpClass()
        if not cls.env.ref('dcasa_abonos.action_report_condiciones_abono', raise_if_not_found=False):
            raise SkipTest('Falta dcasa_abonos')

    def setUp(self):
        super().setUp()
        self.poner_zeta()

    def _informe(self, informe, registros):
        contenido, _tipo = self.env['ir.actions.report']._render_qweb_html(informe, registros.ids)
        return contenido.decode()

    def test_la_factura_dice_zeta_y_nada_del_molde(self):
        factura = self.factura_completa()
        self.afirmar_zeta(self._informe('account.report_invoice_with_payments', factura), 'factura')

    def test_las_condiciones_de_abono_dicen_zeta_y_nada_del_molde(self):
        # La tienda NO instala condiciones (las escribe la dueña): sin ellas la hoja no se imprime.
        # Aquí van unas de prueba.
        self.env.company.dcasa_abono_condiciones = 'Condición de prueba uno.\nCondición de prueba dos.'
        factura = self.factura_completa()
        self.afirmar_zeta(
            self._informe('dcasa_abonos.action_report_condiciones_abono', factura), 'condiciones de abono')

    def test_los_correos_de_un_pedido_dicen_zeta_y_nada_del_molde(self):
        pedido = self.cotizacion(confirmar=True)
        correos = ('dcasa_correo.plantilla_cotizacion', 'dcasa_correo.plantilla_factura',
                   'dcasa_correo.plantilla_recordatorio_abono', 'dcasa_correo.plantilla_bienvenida',
                   'dcasa_correo.plantilla_pedido')
        vistos = 0
        for xmlid in correos:
            plantilla = self.env.ref(xmlid)
            registro = pedido if plantilla.model == 'sale.order' else (
                pedido.partner_id if plantilla.model == 'res.partner' else None)
            if registro is None:
                continue
            for campo in ('subject', 'body_html'):
                valor = str(plantilla._render_field(campo, registro.ids, compute_lang=True)[registro.id] or '')
                ajeno = AJENO.findall(visible(valor) if campo == 'body_html' else valor)
                self.assertFalse(ajeno, f'{xmlid}.{campo}: sale el nombre del molde: {ajeno[:3]}')
                vistos += 1
        self.assertGreaterEqual(vistos, 5, 'no se pintó ningún correo de pedido')
        cuerpo = str(self.env.ref('dcasa_correo.plantilla_cotizacion')._render_field(
            'body_html', pedido.ids, compute_lang=True)[pedido.id])
        self.assertIn(NEGOCIO, visible(cuerpo) + str(self.env.ref('dcasa_correo.plantilla_cotizacion')._render_field(
            'subject', pedido.ids)[pedido.id]), 'el correo del pedido no dice el nombre del negocio')


@tagged('post_install', '-at_install')
class TestCeroDcasaPortada(PonerNombre, HttpCase):
    """La portada que ve un visitante, con el negocio de prueba «Zeta»."""

    def test_la_portada_dice_zeta_y_nada_del_molde(self):
        if 'website' not in self.env:
            self.skipTest('El módulo del sitio no está instalado')
        self.poner_zeta()
        self.env.flush_all()
        respuesta = self.url_open('/')
        self.assertEqual(respuesta.status_code, 200)
        self.afirmar_zeta(respuesta.text, 'portada')
