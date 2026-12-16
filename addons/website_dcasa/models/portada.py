"""Portada: el carrusel del hero con productos propios (pedido de la dueña, 2026-11-16; rehecho el 2026-12-12).

* **Carrusel del hero** (``dcasa.portada.diapositiva``): fotos reales del catálogo, una por producto, que cambian rápido
  (de fábrica cada 1 segundo). Qué productos salen y en qué orden se elige en el panel (Sitio web › Carrusel de la
  portada, Gerencia y administradores), sin tocar código; ahí mismo se enciende o se apaga y se cambian los segundos.
  **Con la lista vacía el carrusel se llena solo** (pedido del dueño, 2026-12-16: «el hero con productos»): las
  novedades, es decir los productos publicados con foto más nuevos, primero los que tienen existencias
  (``Website._dcasa_hero_automaticos``). Apagado, o sin ningún producto publicado con foto = el hero de solo texto.
  Cada diapositiva es la foto principal del producto, su nombre de cliente, su
  categoría, su precio real («Desde $X» si sus variantes cuestan distinto) y un enlace a su ficha; solo salen los
  productos que un visitante puede comprar (publicados y a la venta en el sitio) y con foto. Ni ofertas ni precios
  escritos a mano: todo sale del producto.

Las fotos se funden en el marco redondeado del hero, al lado del texto, con flechas, puntos, «Pausar» y deslizar.

La plantilla está en ``views/homepage_templates.xml`` (``hero_carrusel``) y el movimiento en
``static/src/js/portada.js``.
"""
import base64
import io
import logging
import math
import time
from datetime import timedelta

from PIL import Image

from odoo import api, fields, models, tools
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.http import request

_logger = logging.getLogger(__name__)

# Diapositivas que se muestran como mucho: más no se alcanzan a ver y cada una es una foto grande.
MAX_DIAPOSITIVAS = 10
# Anchos de la foto del hero (WebP de /dcasa/img, models/imagen.py) y el ancho con que se pinta.
ANCHOS_HERO = (512, 1024, 1600)
# El marco mide como mucho 31 rem (496 px) en la computadora y todo el ancho en el celular.
TAMANOS_HERO = '(min-width: 992px) 496px, 100vw'

# Cuántas novedades pone el carrusel cuando nadie eligió productos, y entre cuántas (las más nuevas) las busca.
MAX_AUTOMATICAS = 8
CANDIDATAS_AUTOMATICAS = 24

# La selección del hero (qué productos y en qué orden) se guarda en memoria: la clave de la página guardada la pide en
# CADA página pública (website_page._get_cache_key) y no puede costar consultas. Se tira al crear, cambiar o borrar un
# producto en lo que la afecta, al tocar la lista del panel o sus ajustes, y además vence sola cada estos segundos: las
# existencias cambian con cada venta y entrada de mercancía, y no se vigila cada movimiento (el orden «con existencias
# primero» se pone al día en ese plazo como mucho).
SEGUNDOS_SELECCION = 120
# Lo que, al cambiar en un producto, puede cambiar la selección del hero.
CAMPOS_QUE_CAMBIAN_EL_HERO = frozenset({
    'is_published', 'website_published', 'sale_ok', 'active', 'image_1920', 'website_id', 'company_id', 'is_storable',
    'type'})
# Días que un producto cuenta como «novedad» si ningún módulo dice otra cosa (``Website._dcasa_hero_dias_novedad``).
DIAS_NOVEDAD = 30

_MEMO = '_dcasa_hero_carrusel'
_MEMO_FIRMA = '_dcasa_hero_firma'


def _tirar_seleccion(env):
    """Olvida la selección guardada del hero (en este proceso al momento; en los demás, al confirmar)."""
    env.registry.clear_cache()

# Cuánto dura cada foto del hero (la dueña, 2026-12-12: «cambio muy rápido, alrededor de 1 segundo, configurable»).
# De fábrica 1 s; Gerencia lo cambia en el panel, entre el mínimo y el máximo (más corto que 0,8 s ya no se alcanza a
# ver la foto; más largo que 15 s ya no se siente vivo). Se guarda en ``dcasa.portada.ajustes`` (uno por sitio), no en
# ``website``: así Gerencia no necesita escribir en el sitio.
SEGUNDOS_HERO_FABRICA = 1.0
SEGUNDOS_HERO_MINIMO = 0.8
SEGUNDOS_HERO_MAXIMO = 15.0
# Anchos de la foto del hero y cuántas diapositivas llena «Elegir por mí».
SUGERIDAS = 9
SUGERIDA_LADO_MINIMO = 800   # px del lado corto de la foto grande: menos se ve borrosa en el marco
# Productos con que nace el carrusel, por su código público («MP-…», el que sale en la ficha), en este orden. Vacío
# en la base de Tommalo: Gerencia elige y ordena los suyos en Sitio web › Carrusel de la portada. Nace UNA sola vez
# (``_dcasa_sembrar``); lo que no exista en la base se salta.
CARRUSEL_INICIAL = ()
# Ya se sembró (fecha): no se vuelve a hacer aunque Gerencia vacíe la lista después.
PARAM_SEMBRADO = 'website_dcasa.carrusel_sembrado'


class DcasaPortadaDiapositiva(models.Model):
    _name = 'dcasa.portada.diapositiva'
    _description = 'Producto del carrusel de la portada'
    _order = 'sequence, id'

    sequence = fields.Integer('Orden', default=10)
    website_id = fields.Many2one('website', 'Sitio', required=True, ondelete='cascade', index=True,
                                 default=lambda self: self.env['website'].get_current_website())
    # Los ajustes de su sitio (los segundos de cada foto): es el padre con que la pantalla «Carrusel de la portada»
    # arma su lista editable. Se deduce del sitio, así que quien crea una diapositiva solo con ``website_id`` (la
    # siembra, las pruebas) queda igual de bien puesta.
    ajustes_id = fields.Many2one('dcasa.portada.ajustes', 'Ajustes del sitio', compute='_compute_ajustes_id',
                                 store=True, readonly=False, ondelete='cascade', index=True)
    product_tmpl_id = fields.Many2one(
        'product.template', 'Producto', required=True, ondelete='cascade', index=True,
        domain="[('sale_ok', '=', True), ('is_published', '=', True)]",
        help='Su foto principal, su nombre y un botón a su ficha salen en la portada.')
    default_code = fields.Char('Referencia', related='product_tmpl_id.default_code')
    imagen = fields.Image('Foto', related='product_tmpl_id.image_128')
    is_published = fields.Boolean('Publicado', related='product_tmpl_id.is_published')
    en_portada = fields.Boolean(
        'Sale en la portada', compute='_compute_en_portada',
        help='Solo salen los productos publicados y a la venta en el sitio, con foto.')

    _producto_unico = models.Constraint('unique(website_id, product_tmpl_id)', 'Ese producto ya está en el carrusel.')

    @api.depends('website_id')
    def _compute_ajustes_id(self):
        Ajustes = self.env['dcasa.portada.ajustes']
        for diapositiva in self:
            sitio = diapositiva.website_id
            if sitio and diapositiva.ajustes_id.website_id != sitio:
                diapositiva.ajustes_id = Ajustes._dcasa_del_sitio(sitio, crear=True)

    @api.constrains('ajustes_id', 'website_id')
    def _check_ajustes_del_sitio(self):
        for diapositiva in self:
            if diapositiva.ajustes_id and diapositiva.ajustes_id.website_id != diapositiva.website_id:
                raise ValidationError(self.env._('La diapositiva tiene que ser del mismo sitio que sus ajustes.'))

    @api.model_create_multi
    def create(self, vals_list):
        # Desde la lista de la pantalla del carrusel llega ``ajustes_id`` (su padre) y no el sitio: el sitio es el de
        # esos ajustes, no el «actual» que pondría el valor por defecto.
        if any(vals.get('ajustes_id') and not vals.get('website_id') for vals in vals_list):
            # Antes de mirar los ajustes con sudo: quien no puede crear no debe poder distinguir si un id existe.
            self.check_access('create')
        for vals in vals_list:
            if vals.get('ajustes_id') and not vals.get('website_id'):
                vals['website_id'] = self.env['dcasa.portada.ajustes'].sudo().browse(vals['ajustes_id']).website_id.id
        diapositivas = super().create(vals_list)
        _tirar_seleccion(self.env)
        return diapositivas

    # La selección guardada se tira DESPUÉS de que el ACL dejó pasar (``super``): quien no tiene permiso no vacía nada.
    def write(self, vals):
        hecho = super().write(vals)
        _tirar_seleccion(self.env)
        return hecho

    def unlink(self):
        hecho = super().unlink()
        _tirar_seleccion(self.env)
        return hecho

    @api.model
    def _dcasa_sembrar(self):
        """El carrusel nace con los productos de ``CARRUSEL_INICIAL`` (vacío en Tommalo), una sola vez.

        Corre al instalar y en cada actualización del módulo (data/portada_data.xml), pero solo hace algo la primera
        vez: deja la marca ``PARAM_SEMBRADO`` y desde ahí la lista es de Gerencia (cambiarla, reordenarla o vaciarla
        para volver al hero de siempre). Solo llena la lista de un sitio que la tenga vacía; los códigos que no existen
        se saltan sin error. Devuelve cuántas diapositivas creó.
        """
        Param = self.env['ir.config_parameter'].sudo()
        if Param.get_param(PARAM_SEMBRADO):
            return 0
        Diapositiva = self.sudo()
        Producto = self.env['product.template'].sudo()
        productos = []
        for codigo in CARRUSEL_INICIAL:
            producto = Producto.search([('dcasa_codigo_publico', '=', codigo)], limit=1)
            if producto and producto not in productos:
                productos.append(producto)
        creadas = 0
        for sitio in self.env['website'].sudo().search([]):
            if Diapositiva.search_count([('website_id', '=', sitio.id)], limit=1):
                continue
            for orden, producto in enumerate(productos, start=1):
                Diapositiva.create({'website_id': sitio.id, 'product_tmpl_id': producto.id, 'sequence': orden * 10})
                creadas += 1
        Param.set_param(PARAM_SEMBRADO, fields.Datetime.to_string(fields.Datetime.now()))
        _logger.info("Portada: carrusel sembrado con %s diapositiva(s) (%s de %s productos encontrados).",
                     creadas, len(productos), len(CARRUSEL_INICIAL))
        return creadas

    @api.depends('product_tmpl_id.is_published', 'product_tmpl_id.sale_ok', 'product_tmpl_id.image_128',
                 'product_tmpl_id.active')
    def _compute_en_portada(self):
        for diapositiva in self:
            producto = diapositiva.product_tmpl_id
            diapositiva.en_portada = bool(producto and producto.active and producto.sale_ok and producto.is_published
                                          and producto.image_128)


class DcasaPortadaAjustes(models.Model):
    """Los ajustes del carrusel de la portada de un sitio: si se muestra y los segundos que dura cada foto.

    Uno por sitio (``website_id`` único). Gerencia y los administradores lo cambian en «Sitio web › Carrusel de la
    portada», que es este formulario con la lista de productos debajo. Va en un modelo propio y no en ``website`` a
    propósito (revisión independiente, 2026-11-19): escribir en el sitio le abría a Gerencia, como superusuario, las
    acciones de servidor del sitio que Odoo deja sin grupo. Sin registro, o con un valor suelto en la base que no sirva,
    la portada usa los ``SEGUNDOS_HERO_FABRICA`` (``Website._dcasa_hero_segundos``).
    """
    _name = 'dcasa.portada.ajustes'
    _description = 'Ajustes del carrusel de la portada'
    _order = 'website_id'

    website_id = fields.Many2one('website', 'Sitio', required=True, ondelete='cascade', index=True,
                                 default=lambda self: self.env['website'].get_current_website())
    activo = fields.Boolean(
        'Mostrar el carrusel', default=True,
        help='Apagado, la portada muestra solo el texto, sin fotos de productos.')
    segundos = fields.Float(
        'Segundos que dura cada foto', default=SEGUNDOS_HERO_FABRICA, digits=(4, 1), required=True,
        help='Cuánto se queda cada foto de la portada antes de pasar a la siguiente (de 0,8 a 15 segundos; de fábrica '
             '1). El paso de una foto a otra se ajusta solo a este tiempo.')
    diapositiva_ids = fields.One2many('dcasa.portada.diapositiva', 'ajustes_id', 'Productos del carrusel',
                                      help='Qué productos salen en la portada y en qué orden. Vacío = la portada '
                                           'pone sola las novedades de la tienda.')

    _sitio_unico = models.Constraint('unique(website_id)', 'Cada sitio tiene un solo juego de ajustes del carrusel.')

    @api.depends('website_id')
    def _compute_display_name(self):
        """El título de la pestaña y de las migas: «Carrusel de la portada», no el nombre técnico del modelo."""
        for ajustes in self:
            ajustes.display_name = self.env._('Carrusel de la portada')

    @api.model
    def _dcasa_normalizar_segundos(self, valor):
        """Los segundos como número entre el mínimo y el máximo, o ``ValidationError`` en palabras sencillas.

        Por RPC llega de todo: texto, ``None``, NaN, infinito, números enormes. Se revisa ANTES de que el ORM intente
        convertirlo (que daría ``ValueError`` u ``OverflowError``), y con el redondeo a un decimal que ya hace el campo.
        """
        error = ValidationError(self.env._(
            'Los segundos que dura cada foto van de %(minimo)s a %(maximo)s. Escribe un número en ese rango.',
            minimo=f'{SEGUNDOS_HERO_MINIMO:g}', maximo=f'{SEGUNDOS_HERO_MAXIMO:g}'))
        if isinstance(valor, bool) or valor is None or isinstance(valor, (list, dict, tuple, set)):
            raise error
        try:
            numero = float(valor)
        except (TypeError, ValueError, OverflowError):
            raise error from None
        if not math.isfinite(numero) or not SEGUNDOS_HERO_MINIMO <= round(numero, 1) <= SEGUNDOS_HERO_MAXIMO:
            raise error
        return round(numero, 1)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'segundos' in vals:
                vals['segundos'] = self._dcasa_normalizar_segundos(vals['segundos'])
        ajustes = super().create(vals_list)
        _tirar_seleccion(self.env)
        return ajustes

    def unlink(self):
        hecho = super().unlink()
        _tirar_seleccion(self.env)
        return hecho

    def write(self, vals):
        if 'website_id' in vals and any(ajustes.website_id.id != vals['website_id'] for ajustes in self):
            # Las diapositivas cuelgan de sus ajustes y deben ser del mismo sitio: mover los ajustes de sitio dejaría
            # diapositivas de un sitio colgando de los ajustes de otro. Para otro sitio se crean ajustes nuevos.
            raise ValidationError(self.env._(
                'Los ajustes del carrusel no se pasan a otro sitio: cada sitio tiene los suyos.'))
        if 'segundos' in vals:
            vals = {**vals, 'segundos': self._dcasa_normalizar_segundos(vals['segundos'])}
        hecho = super().write(vals)
        _tirar_seleccion(self.env)
        return hecho

    @api.constrains('segundos')
    def _check_segundos(self):
        for ajustes in self:
            valor = ajustes.segundos
            if not math.isfinite(valor) or not SEGUNDOS_HERO_MINIMO <= valor <= SEGUNDOS_HERO_MAXIMO:
                raise ValidationError(self.env._(
                    'Los segundos que dura cada foto van de %(minimo)s a %(maximo)s.',
                    minimo=f'{SEGUNDOS_HERO_MINIMO:g}', maximo=f'{SEGUNDOS_HERO_MAXIMO:g}'))

    @api.model
    def _dcasa_del_sitio(self, sitio, crear=False):
        """Los ajustes de ``sitio`` (vacíos si no hay y no se pide crearlos). Siempre en sudo: lo usa la portada pública
        y la siembra, y lo que se lee o crea aquí son solo los segundos del sitio que se pide."""
        Ajustes = self.sudo()
        ajustes = Ajustes.search([('website_id', '=', sitio.id)], limit=1)
        if not ajustes and crear:
            ajustes = Ajustes.create({'website_id': sitio.id})
        return ajustes

    @api.model
    def _dcasa_foto_limpia(self, producto):
        """¿La foto principal sirve para el carrusel? Grande (lado corto de 800 px o más) y de fondo limpio (casi todo
        el borde claro y liso). Mira solo el encabezado de la foto grande y los bordes de la miniatura: no decodifica la
        foto
        completa."""
        original = producto.with_context(bin_size=False).image_1920
        chica = producto.with_context(bin_size=False).image_128
        if not (original and chica):
            return False
        try:
            with Image.open(io.BytesIO(base64.b64decode(original))) as foto:
                ancho, alto = foto.size
            if min(ancho, alto) < SUGERIDA_LADO_MINIMO:
                return False
            with Image.open(io.BytesIO(base64.b64decode(chica))) as miniatura:
                rgb = miniatura.convert('RGB')
        except (OSError, ValueError):
            return False
        w, h = rgb.size
        pixeles = rgb.load()
        borde = [pixeles[x, y] for x in range(w) for y in (0, 1, h - 2, h - 1)]
        borde += [pixeles[x, y] for y in range(h) for x in (0, 1, w - 2, w - 1)]
        claros = sum(1 for px in borde if min(px) >= 235)
        return claros / len(borde) >= 0.9

    def action_sugerir(self):
        """«Elegir por mí»: llena la lista con productos publicados de las tres categorías (Belleza, Hogar y Salud,
        alternadas), con la foto grande y de fondo limpio, en el orden de la tienda. Solo si la lista está vacía: no
        pisa
        lo que Gerencia eligió. Recarga la pantalla para mostrar la lista."""
        self.ensure_one()
        self.check_access('write')
        sitio = self.website_id
        if self.diapositiva_ids:
            raise ValidationError(self.env._('La lista ya tiene productos. Quítalos primero si quieres que elija '
                'por ti.'))
        Producto = self.env['product.template'].sudo()
        por_categoria = []
        for clave in ('belleza', 'hogar', 'salud'):
            categoria = sitio._dcasa_categoria(clave)
            if not categoria:
                continue
            dominio = Domain.AND([sitio._dcasa_dominio_publicado(), [('public_categ_ids', 'child_of',
                categoria.sudo().id)]])
            elegidos = []
            for producto in Producto.search(dominio, order='website_sequence asc, id desc', limit=60):
                if self._dcasa_foto_limpia(producto):
                    elegidos.append(producto)
                if len(elegidos) == SUGERIDAS:
                    break
            por_categoria.append(elegidos)
        puestos = []
        for ronda in range(SUGERIDAS):
            for lista in por_categoria:
                if ronda < len(lista) and len(puestos) < SUGERIDAS and lista[ronda] not in puestos:
                    puestos.append(lista[ronda])
        for orden, producto in enumerate(puestos, start=1):
            self.env['dcasa.portada.diapositiva'].sudo().create({
                'ajustes_id': self.id, 'website_id': sitio.id, 'product_tmpl_id': producto.id, 'sequence': orden * 10})
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    @api.model
    def action_abrir(self):
        """El menú «Carrusel de la portada»: abre los ajustes del sitio actual (los crea con el valor de fábrica si
        faltan): los segundos arriba y la lista de productos debajo."""
        sitio = self.env['website'].get_current_website()
        ajustes = self.search([('website_id', '=', sitio.id)], limit=1) or self.create({'website_id': sitio.id})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Carrusel de la portada'),
            'res_model': self._name,
            'res_id': ajustes.id,
            'view_mode': 'form',
            'views': [(self.env.ref('website_dcasa.view_dcasa_portada_ajustes_form').id, 'form')],
            'target': 'current',
        }


class Website(models.Model):
    _inherit = 'website'

    def _dcasa_hero_segundos(self, ajustes=None):
        """Los segundos de cada foto del hero: los de los ajustes del sitio o, si no hay ajustes o el valor no sirve
        (no es un número finito, o está fuera de rango: solo cabe en la base por SQL a mano), los de fábrica."""
        self.ensure_one()
        if ajustes is None:
            ajustes = self.env['dcasa.portada.ajustes']._dcasa_del_sitio(self)
        valor = ajustes.segundos if ajustes else SEGUNDOS_HERO_FABRICA
        if not math.isfinite(valor) or not SEGUNDOS_HERO_MINIMO <= valor <= SEGUNDOS_HERO_MAXIMO:
            return SEGUNDOS_HERO_FABRICA
        return valor

    def _dcasa_hero_tiempo(self):
        """El tiempo para la plantilla, tal cual lo lee el CSS y el JavaScript (``--vitrina-tiempo: 3s``)."""
        return f'{self._dcasa_hero_segundos():g}s'

    def _dcasa_hero_activo(self, ajustes=None):
        """¿Está encendido el carrusel? Sin ajustes guardados, sí (de fábrica); sin productos en la lista no hay nada
        que mostrar de todos modos."""
        self.ensure_one()
        if ajustes is None:
            ajustes = self.env['dcasa.portada.ajustes']._dcasa_del_sitio(self)
        return bool(ajustes.activo) if ajustes else True

    def _dcasa_hero_ids(self):
        """Los productos del carrusel de este sitio, en el orden del panel (sin mirar si se pueden mostrar)."""
        self.ensure_one()
        return tuple(self.env['dcasa.portada.diapositiva'].sudo().search(
            [('website_id', '=', self.id)]).mapped('product_tmpl_id').ids)

    def _dcasa_hero_con_existencias(self, productos):
        """De ``productos``, los que se pueden entregar hoy. Aquí no se sabe de inventario (este módulo no depende de
        él): todos. ``dcasa_catalogo`` lo cambia por la misma regla de la ficha (lo que no dice «Agotado»)."""
        return productos

    def _dcasa_hero_automaticos(self):
        """Las novedades que el carrusel pone solo cuando nadie eligió productos en el panel: productos que un
        visitante puede comprar (publicados y a la venta en el sitio) y con foto, los más nuevos primero. Entre las
        ``CANDIDATAS_AUTOMATICAS`` más nuevas van primero las que tienen existencias y después las demás (si ninguna
        tiene, salen igual: la ficha ya dice «Agotado»); como mucho ``MAX_AUTOMATICAS``. El orden es estable: fecha de
        creación y, a igual fecha, el id. Nada se inventa: nombre, foto y precio salen del producto.

        Esto es el cálculo (una búsqueda y las existencias de las candidatas); la portada y la clave de la página
        guardada lo piden por ``_dcasa_hero_seleccion``, que lo guarda en memoria."""
        self.ensure_one()
        dominio = Domain.AND([self._dcasa_dominio_publicado(), [('image_1920', '!=', False)]])
        candidatas = self.env['product.template'].search(dominio, order='create_date desc, id desc',
                                                         limit=CANDIDATAS_AUTOMATICAS)
        con = self._dcasa_hero_con_existencias(candidatas)
        return tuple((con + (candidatas - con))[:MAX_AUTOMATICAS].ids)

    def _dcasa_hero_visibles(self, ids):
        """De los productos ``ids``, los que la portada puede pintar (publicados, a la venta en el sitio y con foto),
        en el mismo orden."""
        if not ids:
            return ()
        visibles = set(self.env['product.template'].search(Domain.AND([
            self._dcasa_dominio_publicado(), [('id', 'in', list(ids)), ('image_1920', '!=', False)]])).ids)
        return tuple(i for i in ids if i in visibles)

    @tools.ormcache('self.id', 'tramo')
    def _dcasa_hero_seleccion_guardada(self, tramo):
        """``(ids, automatico)`` de un carrusel encendido; ``tramo`` (el reloj partido en ``SEGUNDOS_SELECCION``) solo
        hace que lo guardado venza solo."""
        ids = self._dcasa_hero_visibles(self._dcasa_hero_ids())[:MAX_DIAPOSITIVAS]
        if ids:
            return ids, False
        ids = self._dcasa_hero_automaticos()
        return ids, bool(ids)

    def _dcasa_hero_seleccion(self, ajustes=None):
        """Qué productos pinta el hero y en qué orden, y si son las novedades elegidas solas: ``(ids, automatico)``.

        * Apagado: nada.
        * Con productos elegidos en el panel que se puedan pintar (publicados, a la venta y con foto): esos, en su
          orden (``automatico`` falso).
        * Con la lista vacía, o si ninguno de los elegidos se puede pintar: las novedades (``_dcasa_hero_automaticos``;
          ``automatico`` verdadero). Sin ningún producto publicado con foto, nada.

        Es UNA sola regla para lo que se pinta y para la clave de la página guardada, y sale de memoria
        (``SEGUNDOS_SELECCION``)."""
        self.ensure_one()
        if not self._dcasa_hero_activo(ajustes):
            return (), False
        return self._dcasa_hero_seleccion_guardada(int(time.time() // SEGUNDOS_SELECCION))

    def _dcasa_hero_firma(self):
        """Lo que define el carrusel de este sitio (productos, orden, segundos por foto y si está encendido): va en la
        clave de la caché de la portada, así cambiar cualquiera se ve al momento. Los productos son los que de verdad
        se pintan (``_dcasa_hero_seleccion``): con la lista del panel vacía, las novedades, y publicar uno nuevo también
        se ve al momento. Se pide en cada página pública: no busca productos (salen de memoria) y en una misma petición
        se calcula una vez."""
        self.ensure_one()
        memo = getattr(request, _MEMO_FIRMA, None) if request else None
        if memo is not None and self.id in memo:
            return memo[self.id]
        # Los ajustes se leen una sola vez: encendido y segundos salen del mismo registro.
        ajustes = self.env['dcasa.portada.ajustes']._dcasa_del_sitio(self)
        firma = (self._dcasa_hero_seleccion(ajustes)[0], self._dcasa_hero_segundos(ajustes),
                 self._dcasa_hero_activo(ajustes))
        if request:
            if memo is None:
                memo = {}
                setattr(request, _MEMO_FIRMA, memo)
            memo[self.id] = firma
        return firma

    def _dcasa_hero_dias_novedad(self):
        """Cuántos días cuenta un producto como «nuevo». ``dcasa_impulso`` pone los de su ajuste («Días que un producto
        cuenta como nuevo»): la etiqueta del hero y su sección «Nuevos» dicen lo mismo."""
        return DIAS_NOVEDAD

    def _dcasa_hero_son_novedades(self, productos):
        """¿Todos estos productos son de verdad recientes? Solo entonces el hero los anuncia como «Novedades» (un
        catálogo viejo, o cargado de una vez hace meses, no es novedad aunque sea lo más nuevo que hay)."""
        if not productos:
            return False
        desde = fields.Datetime.now() - timedelta(days=self._dcasa_hero_dias_novedad())
        return all(fecha and fecha >= desde for fecha in productos.sudo().mapped('create_date'))

    def _dcasa_hero_precio(self, producto):
        """El precio real del producto para el visitante: ``{'precio', 'moneda', 'desde'}``.

        Es lo que cobra la tarifa del visitante por su variante más barata; ``desde`` es verdadero solo si sus variantes
        cuestan distinto («Desde $X»). Un precio cero que la tienda no deja vender no se muestra (``precio`` falso).
        """
        self.ensure_one()
        variantes = producto.sudo().product_variant_ids
        con_tarifa = bool(request) and hasattr(request, 'pricelist')
        if con_tarifa:
            precios = [v._get_combination_info_variant()['price'] for v in variantes]
            moneda = request.pricelist.currency_id or self.currency_id
        else:
            precios = variantes.mapped('lst_price')
            moneda = self.currency_id
        if not precios:
            return {'precio': 0.0, 'moneda': moneda, 'desde': False}
        minimo = min(precios)
        if not minimo and self.prevent_zero_price_sale:
            return {'precio': 0.0, 'moneda': moneda, 'desde': False}
        return {'precio': minimo, 'moneda': moneda, 'desde': len({round(p, 4) for p in precios}) > 1}

    def _dcasa_hero_extra(self, producto, precio):
        """Gancho para otros módulos: datos reales de más de una diapositiva (p. ej. el ahorro de ``dcasa_impulso``).
        ``precio`` es lo que devuelve ``_dcasa_hero_precio``."""
        return {}

    def _dcasa_hero_diapositivas(self, ids, tope):
        """Las diapositivas de los productos ``ids``, en ese orden y como mucho ``tope``; se saltan los que no se
        pueden mostrar (sin publicar, fuera de la venta en el sitio, archivados o sin foto)."""
        diapositivas = []
        if not ids:
            return diapositivas
        for producto in self.env['product.template'].browse(self._dcasa_hero_visibles(ids)):
            # La foto grande: WebP del ancho justo (/dcasa/img) y, de respaldo, el JPEG/PNG de Odoo a 512-1920 px.
            webp = self._dcasa_img_srcset(producto, ANCHOS_HERO)
            if not (webp or producto.with_context(bin_size=True).image_1920):
                continue
            categoria = producto.public_categ_ids[:1]
            precio = self._dcasa_hero_precio(producto)
            diapositivas.append({
                'producto': producto,
                'nombre': producto._dcasa_nombre_cliente(),
                'url': producto.website_url,
                'categoria': categoria.name if categoria else '',
                'categoria_url': f'/shop/category/{self.env["ir.http"]._slug(categoria)}' if categoria else '',
                **precio,
                'extra': self._dcasa_hero_extra(producto, precio),
                'srcset': webp,
                'srcset_respaldo': ', '.join(
                    f'{self.image_url(producto, f"image_{ancho}")} {ancho}w' for ancho in (512, 1024, 1920)),
                'sizes': TAMANOS_HERO,
                'src': self.image_url(producto, 'image_1024'),
            })
            if len(diapositivas) == tope:
                break
        return diapositivas

    def _dcasa_hero_armado(self):
        """``(diapositivas, automatico, novedades)`` del hero, con los productos de ``_dcasa_hero_seleccion``. La
        precarga de la cabecera y la portada lo piden en la misma petición: se calcula una vez.

        ``automatico``: nadie eligió (o nada de lo elegido se puede pintar) y salen solos los más nuevos.
        ``novedades``: además son de verdad recientes (``_dcasa_hero_son_novedades``): solo entonces la etiqueta del
        hero dice «Novedades»; si no, dice el nombre del negocio.
        """
        self.ensure_one()
        memo = getattr(request, _MEMO, None) if request else None
        if memo is not None and self.id in memo:
            return memo[self.id]
        ids, automatico = self._dcasa_hero_seleccion()
        diapositivas = self._dcasa_hero_diapositivas(ids, MAX_DIAPOSITIVAS)
        automatico = automatico and bool(diapositivas)
        novedades = automatico and self._dcasa_hero_son_novedades(
            self.env['product.template'].browse([d['producto'].id for d in diapositivas]))
        if request:
            if memo is None:
                memo = {}
                setattr(request, _MEMO, memo)
            memo[self.id] = (diapositivas, automatico, novedades)
        return diapositivas, automatico, novedades

    def _dcasa_hero_carrusel(self):
        """Diapositivas del hero: el producto, su nombre de cliente, su ficha, su precio real y su foto grande
        (``srcset`` en WebP, ``srcset_respaldo`` y ``src`` de Odoo). Vacío = el hero de solo texto."""
        return self._dcasa_hero_armado()[0]

    def _dcasa_hero_automatico(self):
        """¿Las diapositivas de hoy se eligieron solas (nadie eligió productos en el panel)?"""
        return self._dcasa_hero_armado()[1]

    def _dcasa_hero_novedades(self):
        """¿El hero puede decir «Novedades»? Solo si sus productos se eligieron solos y todos son recientes."""
        return self._dcasa_hero_armado()[2]


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    # La selección del hero vive en memoria (``Website._dcasa_hero_seleccion``): publicar, despublicar, archivar,
    # borrar un producto o cambiarle la foto la tira, así la portada lo refleja al momento.
    @api.model_create_multi
    def create(self, vals_list):
        productos = super().create(vals_list)
        if any(producto.is_published for producto in productos):
            _tirar_seleccion(self.env)
        return productos

    def write(self, vals):
        # Después de ``super``: quien no tiene permiso de escribir o borrar productos no vacía nada.
        hecho = super().write(vals)
        if CAMPOS_QUE_CAMBIAN_EL_HERO.intersection(vals):
            _tirar_seleccion(self.env)
        return hecho

    def unlink(self):
        habia_publicados = any(self.sudo().mapped('is_published'))
        hecho = super().unlink()
        if habia_publicados:
            _tirar_seleccion(self.env)
        return hecho
