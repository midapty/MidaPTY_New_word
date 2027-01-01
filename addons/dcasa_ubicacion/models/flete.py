"""Las dos entregas de la tienda web y el flete hasta la empresa de transporte.

APAGADO DE FÁBRICA. Mientras «Las dos entregas de la tienda web» (``website.dcasa_flete_activo``, Ajustes › Tienda)
esté apagado, la tienda se comporta igual que sin este archivo: no se crea ningún método de entrega, no se frena ningún
pago y no cambia ningún texto. Aquí no hay reglas de negocio de fábrica: el monto del flete, el nombre de la empresa de
transporte, las zonas a las que no se entrega y la hora de corte los escribe Gerencia (de fábrica: 0, sin nombre, sin
zonas y sin hora).

Encendido, el cliente ESCOGE entre dos opciones bien separadas, y el flete nunca reemplaza la entrega a la casa:

* **A. «Te lo llevamos a tu casa»** (la «Entrega a domicilio», ``dcasa_por_cotizar``): la tarifa de la tabla desde la
  tienda hasta el punto. Pide el punto confirmado en el mapa (una dirección escrita no basta: ``marcar_casa``), el
  celular y el correo (``sin_contacto``). Sin precio de la tabla para ese punto (lejos, sin revisar…) no se puede pagar
  (``sin_precio``): no sale en la lista y el paso de entrega dice qué hacer (B si se puede, «Retiro en tienda» o
  WhatsApp). Lo que ya calcularon Juan, Daniel o la Zona, o un envío que puso una persona, se respeta como antes.
* **B. «Lo retiras en una sucursal de <la empresa de transporte>»** (el método ``dcasa_transporte``): el flete
  del ajuste ``website.dcasa_flete_transporte`` para llevarlo de la tienda a la empresa de transporte, que lo
  manda de sucursal a sucursal y NO lo lleva a la casa: el cliente lo retira allá y le paga su parte
  al retirar. Con la casilla obligatoria (``sin_aceptar``). No sale si el carrito lleva un producto de las categorías
  que dice el ajuste (``no_lleva``), si el flete está en 0 (``sin_flete``: sin precio configurado no se cobra un flete
  inventado) ni a una zona sin entrega.
* **Zonas sin entrega** (``website.dcasa_flete_zonas_sin_entrega``, vacío de fábrica): ni A ni B (``sin_entrega``).
  «Retiro en tienda», sin cambios y sin cobro.
* **El servidor lo cierra de verdad** con el mismo motivo en las tres puertas:
  ``delivery.carrier._is_available_for_order`` (la lista del checkout), ``sale.order._check_cart_is_ready_to_be_paid``
  (``/shop/payment/transaction``, Tilopay incluido; y ``/shop/payment`` no enseña las formas de pago) y
  ``payment.transaction.create`` (cualquier pago nuevo de una venta web abierta: el enlace de pago, «Pagar» de Mi
  cuenta). Nunca toca un pago que ya existe.
* **La línea del flete** es la de la entrega de la tienda (``is_delivery``, ``MID-ENTREGA``: «flete y envío» para la
  factura, las comisiones y los envíos por pagar) con la marca ``dcasa_flete_web`` (solo la escribe el servidor).
* **La hora de corte** (``website.dcasa_flete_hora_corte``, de Panamá, nunca UTC; 0 = sin hora de corte): antes de esa
  hora sale el texto «antes»; después, el texto «después» (los dos los escribe Gerencia). Nunca lanza un error.
"""
import logging
import re
import unicodedata

import pytz
from markupsafe import Markup, escape
from psycopg2.extras import Json

from odoo import SUPERUSER_ID, api, fields, models
from odoo.addons.dcasa_base import _nombrar
from odoo.addons.dcasa_envios.models.venta import CAMPOS_DE_LA_PERSONA
from odoo.addons.website_dcasa.models.plazo_entrega import ANCLA_EN_CORREO, PLANTILLA_CONFIRMACION
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

ZONA_PANAMA = 'America/Panama'

# Sin precio de fábrica: el flete lo escribe Gerencia en Ajustes › Tienda en línea. En 0 la opción B no sale.
FLETE_DE_FABRICA = 0.0

# Cómo se nombra a la empresa de transporte mientras Gerencia no escriba su nombre (``website.dcasa_flete_empresa``).
EMPRESA_DE_FABRICA = 'la empresa de transporte'
# En los textos de abajo, ``{empresa}`` se cambia por ese nombre.
MARCA_EMPRESA = '{empresa}'

# La opción B: el método de entrega de la tienda web. El nombre NO empieza por «Retiro»: así Bodega no lo toma por un
# retiro en la tienda (dcasa_barras marca solos los «Retiro…») y sale en «Para despachar», porque sí hay que llevarlo a
# la empresa de transporte.
OPCION_B_NOMBRE = 'Lo retiras en una sucursal de {empresa}'
OPCION_B_LINEA = 'Flete de la tienda a {empresa} (lo retiras en su sucursal)'

# Los textos cortos de la opción B (letra grande, 2 o 3 líneas). Cada uno es un ajuste del sitio (vacío = no sale). Sin
# cifras de lo que cobra la empresa de transporte: el cliente las lee como el precio del envío a su casa.
QUE_DE_FABRICA = 'lo llevamos de la tienda a {empresa}.'
TRANSPORTE_DE_FABRICA = '{empresa} NO lo lleva a tu casa: lo retiras en su sucursal y le pagas su envío al retirar.'
RESUMEN_DE_FABRICA = '{empresa} NO lo lleva a tu casa: lo retiras en su sucursal y le pagas su envío al retirar.'
# La casilla es obligatoria: si el ajuste queda vacío, sale la frase de fábrica (no se puede esconder).
CASILLA_DE_FABRICA = ('Entiendo que {empresa} NO lo lleva a mi casa: lo retiro en su sucursal y le pago su envío al '
                      'retirar.')

# Las cifras en dólares (y los rangos «$5 a $15») y la palabra «NO» en mayúsculas van en negrita.
CIFRA = re.compile(r'\$\s?\d+(?:[.,]\d{1,2})?(?:\s*(?:a|–|-|y)\s*\$\s?\d+(?:[.,]\d{1,2})?)?|\bNO\b')

ESTADOS_ABIERTOS = ('draft', 'sent')

# Por qué una opción no sale en la lista del paso de entrega (``_is_available_for_order``).
NO_SALE_DOMICILIO = ('sin_entrega', 'sin_precio')
NO_SALE_TRANSPORTE = ('sin_entrega', 'no_lleva', 'sin_flete')
# Los motivos que frenan el pago (las tres puertas del servidor).
FRENAN_EL_PAGO = ('sin_entrega', 'marcar_casa', 'sin_precio', 'no_lleva', 'sin_flete')

OPCIONES = {
    'domicilio': 'A domicilio',
    'transporte': 'Retiro en sucursal de {empresa}',
    'retiro': 'Retiro en tienda',
    'mensajeria': 'Mensajería',      # models/mensajeria.py (2026-12-22)
}

# El bloque de la entrega en el correo de confirmación del pedido (como el del plazo de website_dcasa, con su propia
# marca).
BLOQUE_FLETE_EN_CORREO = (
    '<t t-set="dcasa_flete" t-value="object._dcasa_flete_texto_compra()"/>'
    '<t t-if="dcasa_flete"><br/>'
    '<span style="color:#0F1E3D;" t-out="dcasa_flete"/>'
    '<br/></t>\n        ')
MARCA_FLETE_EN_CORREO = '_dcasa_flete_texto_compra'


def con_cifras_en_negrita(texto):
    """``texto`` (escapado) con las cifras en dólares y el «NO» en negrita."""
    return Markup(CIFRA.sub(lambda m: f'<strong>{m.group(0)}</strong>', str(escape(texto or ''))))


def dinero_corto(monto):
    """``$5`` o ``$5.50`` (sin centavos si es entero)."""
    monto = float(monto or 0.0)
    return f'${monto:.0f}' if monto == int(monto) else f'${monto:.2f}'


def _sin_acentos(texto):
    texto = unicodedata.normalize('NFKD', texto or '')
    return ''.join(c for c in texto if not unicodedata.combining(c)).lower()


def palabras_de_zonas(texto):
    """Las zonas sin entrega que escribió Gerencia («Zona Uno, Zona Dos»), sin acentos y en minúscula."""
    return tuple(palabra for palabra in (_sin_acentos(trozo).strip() for trozo in re.split(r'[,;\n]', texto or ''))
                 if palabra)


def nombra_zona(palabras, *textos):
    """¿Alguno de los textos (provincia, distrito, ciudad, zona) nombra una de las ``palabras``?"""
    if not palabras:
        return False
    for texto in textos:
        limpio = _sin_acentos(texto)
        if limpio and any(palabra in limpio for palabra in palabras):
            return True
    return False


def con_mayuscula(texto):
    return texto[:1].upper() + texto[1:]


def flete_en_correo(env):
    """Agrega al correo «Pedido: confirmación» de Odoo, en todos los idiomas, el bloque de la entrega
    (``_dcasa_flete_texto_compra``), justo antes de los documentos del producto (después del plazo de website_dcasa).
    Solo si la plantilla conserva su ancla y todavía no lo tiene: se puede repetir sin cambiar nada; lo que alguien
    reescribió a mano se respeta. Devuelve la plantilla si la cambió (si no, un registro vacío)."""
    vacia = env['mail.template']
    plantilla = env.ref(PLANTILLA_CONFIRMACION, raise_if_not_found=False)
    if not plantilla:
        return vacia
    plantilla.flush_recordset(['body_html'])
    env.cr.execute('SELECT body_html FROM mail_template WHERE id = %s', [plantilla.id])
    cuerpos = env.cr.fetchone()[0] or {}
    nuevos = {}
    for idioma, cuerpo in cuerpos.items():
        texto = cuerpo or ''
        ancla = ANCLA_EN_CORREO.search(texto)
        if ancla and MARCA_FLETE_EN_CORREO not in texto:
            texto = texto[:ancla.start()] + BLOQUE_FLETE_EN_CORREO + texto[ancla.start():]
        nuevos[idioma] = texto
    if nuevos == cuerpos:
        return vacia
    env.cr.execute('UPDATE mail_template SET body_html = %s WHERE id = %s', [Json(nuevos), plantilla.id])
    plantilla.invalidate_recordset(['body_html'])
    return plantilla


def hora_panama(ahora=None):
    """``ahora`` (UTC sin zona, como lo guarda Odoo; por defecto, este momento) en la hora de Panamá."""
    ahora = ahora or fields.Datetime.now()
    return pytz.utc.localize(ahora).astimezone(pytz.timezone(ZONA_PANAMA))


class Website(models.Model):
    _inherit = 'website'

    @api.model
    def _dcasa_flete_en_correo(self):
        """Al instalar o actualizar (data/flete_data.xml): el bloque de la entrega en el correo de confirmación (con
        las dos entregas apagadas no escribe nada en el correo)."""
        return flete_en_correo(self.env)

    dcasa_flete_activo = fields.Boolean(
        'Las dos entregas de la tienda web', default=False,
        help='Apagado (de fábrica): la tienda web entrega como siempre. Encendido: el cliente escoge entre «Te lo '
             'llevamos a tu casa» (el precio de la tabla de envíos; solo se paga con la casa marcada en el mapa) y '
             '«Lo retiras en una sucursal de la empresa de transporte» (el flete de abajo, con su casilla '
             'obligatoria). El servidor no deja pagar una entrega a la que le falte algo.')
    dcasa_flete_transporte = fields.Float(
        'Flete de la tienda a la empresa de transporte (USD)', digits=(10, 2), default=FLETE_DE_FABRICA,
        help='Lo que paga en la tienda web quien elige retirar en una sucursal de la empresa de transporte: llevar su '
             'pedido desde la tienda hasta esa empresa, que no lo lleva a la casa: el cliente lo retira en su '
             'sucursal y le paga su parte al retirar. En 0 esa opción no sale. Nunca reemplaza la entrega a domicilio.')
    dcasa_flete_empresa = fields.Char(
        'Nombre de la empresa de transporte',
        help='Como lo lee el cliente en la opción, los textos, el correo y el comprobante. Vacío: «la empresa de '
             'transporte».')
    dcasa_flete_zonas_sin_entrega = fields.Char(
        'Zonas a las que no se entrega',
        help='Provincias, distritos o ciudades separados por comas. Si la dirección del cliente nombra una, no sale la '
             'entrega a domicilio ni la de la empresa de transporte (queda «Retiro en tienda»). Vacío: se entrega en '
             'todas. Se compara por coincidencia de texto (sin tildes ni mayúsculas) con la provincia, el distrito y '
             'la ciudad: escribe nombres completos; un nombre corto puede coincidir con otros lugares.')
    dcasa_flete_hora_corte = fields.Integer(
        'Hora de corte del despacho (0 a 23, hora de Panamá)', default=0,
        help='Antes de esa hora sale el texto «antes de la hora de corte»; desde esa hora, el de «después». 0 = sin '
             'hora de corte: no sale ninguno.')
    dcasa_flete_texto_que = fields.Char(
        'Empresa de transporte: qué cubre', default=QUE_DE_FABRICA, translate=False,
        help='Va después del monto («$…: …»), en el paso de entrega. Vacío = no sale. «{empresa}» se cambia por el '
             'nombre de la empresa de transporte.')
    dcasa_flete_texto_transporte = fields.Char(
        'Empresa de transporte: no lo lleva a la casa', default=TRANSPORTE_DE_FABRICA,
        help='En el paso de entrega; el «NO» y las cifras salen en negrita. Vacío = no sale. No pongas aquí lo que '
             'cobra la empresa de transporte: se lee como nuestro precio.')
    dcasa_flete_texto_antes = fields.Char(
        'Antes de la hora de corte (las dos entregas)',
        help='En el paso de entrega, bajo «Te lo llevamos a tu casa» y bajo la empresa de transporte, si todavía no '
             'es la hora de corte (hora de Panamá). Vacío = no sale.')
    dcasa_flete_texto_despues = fields.Char(
        'Después de la hora de corte (las dos entregas)',
        help='En el paso de entrega, bajo «Te lo llevamos a tu casa» y bajo la empresa de transporte, si ya pasó la '
             'hora de corte (hora de Panamá). Vacío = no sale.')
    dcasa_flete_texto_casilla = fields.Char(
        'Empresa de transporte: casilla obligatoria', default=CASILLA_DE_FABRICA,
        help='La casilla que el cliente marca antes de pagar. Es obligatoria: vacía, sale la frase de fábrica.')
    dcasa_flete_texto_resumen = fields.Char(
        'Empresa de transporte: pago, confirmación y correo', default=RESUMEN_DE_FABRICA,
        help='Segunda línea del recuadro del pago, la confirmación y el correo (la primera dice la opción y el flete). '
             'Vacío = no sale.')
    dcasa_transporte_categ_excluidas_ids = fields.Many2many(
        'product.public.category', 'dcasa_transporte_categ_excluida_rel', 'website_id', 'categ_id',
        string='La empresa de transporte no lleva estas categorías',
        help='Si el carrito lleva un producto de estas categorías de la tienda (o de sus subcategorías), la opción de '
             'la empresa de transporte no sale. Vacío: lleva todo.')

    def _dcasa_textos_del_punto(self, con_lugares):
        """Lo que dice el mapa de un punto sin zona o sin precio. ``con_lugares``: ¿hay tabla de lugares cargada? Sin
        ella nunca hay zona, y «Fuera de nuestra lista» se leería como que ahí no llegamos."""
        return {'sin_zona': self.env._('Fuera de nuestra lista') if con_lugares else self.env._('Ubicación marcada'),
                'sin_precio': self.env._('Envío: te lo confirmamos')}

    def _dcasa_flete_monto(self):
        self.ensure_one()
        return max(self.dcasa_flete_transporte or 0.0, 0.0)

    def _dcasa_envio_gratis_activo(self):
        # Con «Las dos entregas de la tienda web» el envío se cobra: el envío gratis no rige (ni se anuncia).
        return super()._dcasa_envio_gratis_activo() and not self.sudo().dcasa_flete_activo

    def _dcasa_flete_empresa(self):
        """El nombre de la empresa de transporte como lo lee el cliente (nunca vacío)."""
        self.ensure_one()
        return (self.dcasa_flete_empresa or '').strip() or EMPRESA_DE_FABRICA

    def _dcasa_flete_con_empresa(self, texto, mayuscula=True):
        """``texto`` con ``{empresa}`` cambiado por el nombre de la empresa de transporte."""
        self.ensure_one()
        texto = (texto or '').replace(MARCA_EMPRESA, self._dcasa_flete_empresa())
        return con_mayuscula(texto) if mayuscula else texto

    def _dcasa_flete_texto(self, campo):
        """El texto del ajuste ``campo``, limpio (``''`` si está vacío: no sale); la casilla, nunca vacía."""
        self.ensure_one()
        texto = (self[campo] or '').strip()
        if not texto and campo == 'dcasa_flete_texto_casilla':
            texto = CASILLA_DE_FABRICA
        # «$5: lo llevamos…» sigue al monto: ese no empieza con mayúscula.
        return self._dcasa_flete_con_empresa(texto, mayuscula=campo != 'dcasa_flete_texto_que')

    def _dcasa_flete_hora_corte(self):
        """La hora de corte (1 a 23) o 0 si Gerencia no la puso."""
        self.ensure_one()
        hora = self.dcasa_flete_hora_corte or 0
        return hora if 0 < hora < 24 else 0

    def _dcasa_flete_texto_de_la_hora(self, ahora=None):
        """El texto de «antes» o «después» de la hora de corte que toca ahora, o ``''`` (sin hora de corte)."""
        self.ensure_one()
        corte = self._dcasa_flete_hora_corte()
        if not corte:
            return ''
        campo = 'dcasa_flete_texto_antes' if hora_panama(ahora).hour < corte else 'dcasa_flete_texto_despues'
        return self._dcasa_flete_texto(campo)

    @api.model
    def _dcasa_transporte_preparar(self):
        """Al instalar o actualizar (data/flete_data.xml): si algún sitio tiene las dos entregas encendidas, el método
        de la empresa de transporte (solo si no existe: lo que Gerencia cambió en él se respeta). Con todo apagado no
        crea nada. Se puede repetir sin cambiar nada. Devuelve el método (o vacío)."""
        Carrier = self.env['delivery.carrier']
        if not self.sudo().search_count([('dcasa_flete_activo', '=', True)], limit=1):
            return Carrier
        return Carrier._dcasa_transporte_crear()


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_flete_activo = fields.Boolean(related='website_id.dcasa_flete_activo', readonly=False)
    dcasa_flete_transporte = fields.Float(related='website_id.dcasa_flete_transporte', readonly=False)
    dcasa_flete_empresa = fields.Char(related='website_id.dcasa_flete_empresa', readonly=False)
    dcasa_flete_zonas_sin_entrega = fields.Char(related='website_id.dcasa_flete_zonas_sin_entrega', readonly=False)
    dcasa_flete_hora_corte = fields.Integer(related='website_id.dcasa_flete_hora_corte', readonly=False)
    dcasa_flete_texto_que = fields.Char(related='website_id.dcasa_flete_texto_que', readonly=False)
    dcasa_flete_texto_transporte = fields.Char(related='website_id.dcasa_flete_texto_transporte', readonly=False)
    dcasa_flete_texto_antes = fields.Char(related='website_id.dcasa_flete_texto_antes', readonly=False)
    dcasa_flete_texto_despues = fields.Char(related='website_id.dcasa_flete_texto_despues', readonly=False)
    dcasa_flete_texto_casilla = fields.Char(related='website_id.dcasa_flete_texto_casilla', readonly=False)
    dcasa_flete_texto_resumen = fields.Char(related='website_id.dcasa_flete_texto_resumen', readonly=False)
    dcasa_transporte_categ_excluidas_ids = fields.Many2many(
        related='website_id.dcasa_transporte_categ_excluidas_ids', readonly=False)

    def set_values(self):
        resultado = super().set_values()
        if self.dcasa_flete_activo:
            # Al encender las dos entregas en Ajustes se crea (una sola vez) el método de la empresa de transporte. Si
            # alguien las enciende por otro camino, lo crea la siguiente actualización (``_dcasa_transporte_preparar``).
            self.env['delivery.carrier']._dcasa_transporte_crear()
        return resultado


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    dcasa_transporte = fields.Boolean(
        'Retiro en una sucursal de la empresa de transporte',
        help='La opción B de la tienda web: cobra el flete de la tienda a la empresa de transporte (Ajustes › Sitio '
             'web) y el cliente retira su pedido en la sucursal de esa empresa, donde le paga su envío. No lo lleva a '
             'la casa. Solo sale con «Las dos entregas de la tienda web» encendido.')

    @api.model
    @api.private
    def _dcasa_producto_entrega(self):
        """El producto de la entrega de la tienda (``MID-ENTREGA``), uno solo para todos los métodos."""
        Producto = self.env['product.product'].sudo().with_context(active_test=False)
        return Producto.search([('default_code', '=', 'MID-ENTREGA')], limit=1) or Producto.create({
            'name': 'Entrega', 'default_code': 'MID-ENTREGA', 'type': 'service', 'list_price': 0,
            'sale_ok': False, 'purchase_ok': False, 'taxes_id': [(5, 0, 0)]})

    @api.model
    def _dcasa_transporte_crear(self):
        """El método de la empresa de transporte (opción B), creado una sola vez: publicado, de precio fijo (el precio
        lo pone el ajuste del sitio), con el producto de la entrega de la tienda (``MID-ENTREGA``) y después de la
        entrega a domicilio. Si ya existe (aunque esté archivado o despublicado), no se toca."""
        Carrier = self.sudo().with_context(active_test=False)
        metodo = Carrier.search([('dcasa_transporte', '=', True)], limit=1)
        if metodo:
            return metodo
        producto = self._dcasa_producto_entrega()
        domicilio = Carrier.search([('dcasa_por_cotizar', '=', True)], order='sequence desc, id desc', limit=1)
        nombre = OPCION_B_NOMBRE.replace(MARCA_EMPRESA, EMPRESA_DE_FABRICA)
        valores = {'name': nombre, 'delivery_type': 'fixed', 'fixed_price': 0, 'product_id': producto.id,
                   'dcasa_transporte': True, 'is_published': True, 'allow_cash_on_delivery': True,
                   'sequence': (domicilio.sequence + 1) if domicilio else 3}
        if 'dcasa_es_retiro' in Carrier._fields:
            valores['dcasa_es_retiro'] = False      # Bodega: «Para despachar» (se lleva a la empresa de transporte)
        metodo = Carrier.create(valores)
        _nombrar(metodo, nombre)
        return metodo

    def _dcasa_es_domicilio(self):
        # La empresa de transporte no lo lleva a la casa: no lleva la frase del plazo a domicilio (website_dcasa) ni
        # se coordina como una entrega a la casa.
        if self.dcasa_transporte:
            return False
        return super()._dcasa_es_domicilio()

    def _is_available_for_order(self, order):
        disponible = super()._is_available_for_order(order)
        if disponible and self.dcasa_transporte and not self._dcasa_flete_sitio(order).dcasa_flete_activo:
            return False        # con las dos entregas apagadas, la opción B no existe para nadie
        if disponible and (self.dcasa_por_cotizar or self.dcasa_transporte):
            try:
                estado = order._dcasa_flete_estado(self)
                if estado in (NO_SALE_TRANSPORTE if self.dcasa_transporte else NO_SALE_DOMICILIO):
                    return False
            except Exception:  # noqa: BLE001 - nunca tumba el checkout: sigue como antes
                _logger.warning('Entrega web: no se pudo revisar el método %s.', self.id, exc_info=True)
        return disponible

    def _dcasa_flete_sitio(self, order):
        """El sitio cuyos ajustes mandan: el de la compra web; en el panel, el sitio actual."""
        return order.sudo().website_id or self.env['website'].sudo().get_current_website()

    def fixed_rate_shipment(self, order):
        resultado = super().fixed_rate_shipment(order)
        if resultado.get('success') and self.dcasa_transporte:
            # Opción B: el flete de la tienda a la empresa de transporte (el ajuste del sitio).
            sitio = self._dcasa_flete_sitio(order)
            resultado = dict(resultado, price=sitio._dcasa_flete_monto() if sitio else 0.0)
        return resultado


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    dcasa_flete_web = fields.Boolean(
        'Flete de la tienda web', readonly=True, copy=False,
        help='El flete de la tienda a la empresa de transporte que puso la tienda web (opción «Lo retiras en una '
             'sucursal…»). Lo pone el sistema; si una persona le cambia el precio, pasa a ser de ella.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self._dcasa_es_el_servidor():
            vals_list = [dict(vals, dcasa_flete_web=False) if vals.get('dcasa_flete_web') else vals
                         for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self._dcasa_es_el_servidor():
            if vals.get('dcasa_flete_web'):
                vals = {campo: valor for campo, valor in vals.items() if campo != 'dcasa_flete_web'}
            # La marca se quita en una escritura APARTE y solo donde está: sumarla a ``vals`` rompía la vigilancia del
            # carrito de dcasa_base, que solo deja pasar sin huella el precio que repone el servidor si ``vals`` trae
            # nada más que precios (``PRECIO_SOLO``).
            con_flete = self.filtered('dcasa_flete_web') if CAMPOS_DE_LA_PERSONA & set(vals) else self.browse()
            if con_flete:
                super(SaleOrderLine, con_flete).write({'dcasa_flete_web': False})
        return super().write(vals)

    def _dcasa_envio_de_persona(self):
        """¿Esta línea de envío la puso (o la tocó por última vez) una persona del equipo? Una usuaria interna que no
        es el sistema: lo que hace el cliente en la tienda queda a nombre del visitante o de su usuario del portal, y
        lo que hace el servidor, a nombre del sistema. Vale también con $0 (un envío de cortesía)."""
        self.ensure_one()
        linea = self.sudo()
        if not linea.is_delivery or linea.display_type or linea.dcasa_flete_web or linea._dcasa_envio_del_sistema():
            return False
        quien = linea.write_uid
        return bool(quien and quien.id != SUPERUSER_ID and not quien.share)

    def _dcasa_envio_ajeno(self):
        # El flete que puso la tienda no es «de una persona», ni el «por cotizar» en $0 que pone la entrega a domicilio
        # de la tienda web sin precio de la tabla (así Juan y Daniel pueden sumar su envío calculado encima). El envío
        # en $0 que puso una persona del equipo (de cortesía) sí es de ella.
        if not super()._dcasa_envio_ajeno() or self.dcasa_flete_web:
            return False
        orden = self.order_id
        if not orden._dcasa_flete_activo() or self._dcasa_envio_de_persona():
            return True         # con las dos entregas apagadas, como siempre
        return not (orden.website_id and orden.state in ESTADOS_ABIERTOS and self.is_delivery and not self.price_unit
                    and orden.carrier_id.dcasa_por_cotizar)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_flete_aceptado = fields.Datetime(
        'Aceptó retirar en la empresa de transporte', readonly=True, copy=False,
        help='Cuándo marcó el cliente, en la tienda web, la casilla «Entiendo que … NO lo lleva a mi casa…». Sin '
             'marcarla no se puede pagar la opción de la empresa de transporte.')
    dcasa_entrega_opcion = fields.Char(
        'Entrega', compute='_compute_dcasa_entrega_opcion',
        help='Lo que escogió el cliente: a domicilio, retiro en sucursal de la empresa de transporte o retiro en '
             'tienda.')

    @api.depends('carrier_id', 'order_line.dcasa_envio_lugar_id')
    def _compute_dcasa_entrega_opcion(self):
        for orden in self:
            # Solo con las dos entregas encendidas en el sitio (apagado de fábrica: la orden se ve como siempre).
            sitio = orden._dcasa_flete_sitio_de_textos()
            encendido = bool(sitio and sitio.dcasa_flete_activo)
            orden.dcasa_entrega_opcion = (encendido and orden._dcasa_entrega_opcion_texto()) or False

    # ------------------------------------------------------------------ el interruptor y los ajustes
    def _dcasa_flete_activo(self):
        """¿Esta compra es de un sitio con «Las dos entregas de la tienda web» encendido? Apagado (de fábrica), nada de
        este archivo cambia la compra."""
        self.ensure_one()
        return bool(self.sudo().website_id.dcasa_flete_activo)

    def _dcasa_flete_sitio_de_textos(self):
        """El sitio de donde salen el nombre de la empresa de transporte y los textos (el de la compra o el actual)."""
        self.ensure_one()
        return self.sudo().website_id or self.env['website'].sudo().get_current_website()

    def _dcasa_flete_con_empresa(self, texto):
        sitio = self._dcasa_flete_sitio_de_textos()
        return sitio._dcasa_flete_con_empresa(texto) if sitio else con_mayuscula(
            texto.replace(MARCA_EMPRESA, EMPRESA_DE_FABRICA))

    def _dcasa_entrega_opcion_texto(self, opcion=None):
        """«A domicilio», «Retiro en sucursal de <la empresa>», «Retiro en tienda» o ``''``."""
        self.ensure_one()
        texto = OPCIONES.get(opcion if opcion is not None else self._dcasa_entrega_opcion())
        return self._dcasa_flete_con_empresa(texto) if texto else ''

    # ------------------------------------------------------------------ qué escogió
    def _dcasa_entrega_opcion(self):
        """``'domicilio'``, ``'transporte'``, ``'mensajeria'``, ``'retiro'`` o ``''`` (sin método ni envío)."""
        self.ensure_one()
        orden = self.sudo()
        carrier = orden.carrier_id
        if carrier.dcasa_transporte:
            return 'transporte'
        if carrier.dcasa_mensajeria:
            return 'mensajeria'
        if carrier.dcasa_por_cotizar:
            return 'domicilio'
        if carrier:
            return 'domicilio' if carrier._dcasa_es_domicilio() else 'retiro'
        return 'domicilio' if any(orden.order_line.mapped('dcasa_envio_lugar_id')) else ''

    def _dcasa_entrega_como(self):
        # Mi cuenta (dcasa_mi_cuenta): la opción en palabras del cliente, no el nombre interno del método.
        texto = self._dcasa_entrega_opcion_texto() if self._dcasa_flete_activo() else ''
        return texto or super()._dcasa_entrega_como()

    # ------------------------------------------------------------------ cuándo
    def _dcasa_destino_sin_entrega(self):
        """¿La dirección de entrega nombra una de las zonas a las que el sitio no entrega (Ajustes › Tienda)? Sin
        zonas escritas (de fábrica) o con las dos entregas apagadas, nunca."""
        self.ensure_one()
        if not self._dcasa_flete_activo():
            return False
        palabras = palabras_de_zonas(self.sudo().website_id.dcasa_flete_zonas_sin_entrega)
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        if not palabras or not destino:
            return False
        lugar = destino.dcasa_ubic_lugar_id
        if nombra_zona(palabras, destino.dcasa_provincia, destino.dcasa_distrito, destino.city,
                       destino.state_id.name, lugar.prov, lugar.dist):
            return True
        # El lugar del envío que sumó Juan/Daniel/la Zona con la tabla (el que escribió en el chat) también cuenta.
        return any(nombra_zona(palabras, sumado.prov, sumado.dist)
                   for sumado in self.sudo().order_line.dcasa_envio_lugar_id)

    def _dcasa_flete_envio_calculado(self):
        """La línea del envío ya calculado con la tabla que sumó Juan, Daniel o la Zona (``_dcasa_envio_poner``: con su
        lugar y su precio) mientras valgan las reglas con que se sumó (``_dcasa_envio_sumado_vale``),
        o vacía. Ese envío YA se calcula: la tienda lo respeta. Nunca lanza un error."""
        self.ensure_one()
        orden = self.sudo()
        vacia = orden.env['sale.order.line']
        try:
            lineas = orden.order_line.filtered(lambda ln: ln.dcasa_envio_lugar_id and not ln.display_type)
            if len(lineas) != 1 or not lineas._dcasa_envio_a_domicilio_del_sistema():
                return vacia
            # El envío que puso el punto de la dirección (``_dcasa_marcar_envio_por_ubicacion``) tiene el lugar de ese
            # punto: ese lo manda el punto, no es el que se sumó en el chat.
            destino = (orden.partner_shipping_id or orden.partner_id).sudo()
            if destino.dcasa_ubic_lugar_id and destino.dcasa_ubic_lugar_id == lineas.dcasa_envio_lugar_id:
                return vacia
            if not orden._dcasa_envio_sumado_en_el_carrito() or not orden._dcasa_envio_sumado_vale():
                return vacia
            return lineas
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo revisar el envío calculado del pedido %s.', orden.id,
                            exc_info=True)
            return vacia

    def _dcasa_flete_conservar_envio(self, carrier):
        """¿Al volver a poner la entrega a domicilio ``carrier`` (el checkout, ``/shop/payment``) se deja el envío
        calculado que ya tiene? Solo en el carrito, con la misma entrega, sin un punto con precio (ese manda) y fuera
        de una zona sin entrega. Con las dos entregas apagadas, nunca (la tienda sigue como siempre)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ESTADOS_ABIERTOS or orden.locked or not orden._dcasa_flete_activo():
            return False
        if not carrier or not carrier.dcasa_por_cotizar or orden.carrier_id != carrier:
            return False
        if orden._dcasa_envio_por_ubicacion() or orden._dcasa_destino_sin_entrega():
            return False
        return bool(orden._dcasa_flete_envio_calculado())

    def _dcasa_flete_estado(self, carrier=None, ignorar=None):
        """Qué pasa con la entrega ``carrier`` (por defecto, la del pedido) en esta compra web:

        * ``''``: nada que frenar (las dos entregas apagadas, no es de la tienda web, no hay qué entregar, «Retiro en
          tienda», la tabla da precio para su punto, Juan/Daniel/la Zona ya calcularon el envío o una persona puso
          uno con precio);
        * A domicilio: ``'marcar_casa'`` (sin el punto confirmado en el mapa) o ``'sin_precio'`` (punto sin precio de
          la tabla: no se puede pagar a domicilio; nunca se cambia por el flete);
        * la empresa de transporte: ``'flete'`` (se cobra el flete del ajuste), ``'no_lleva'`` (el carrito lleva lo
          que esa empresa no lleva) o ``'sin_flete'`` (el flete en 0);
        * ``'sin_entrega'``: la dirección es de una zona sin entrega (ni a domicilio ni por la empresa de transporte).

        ``ignorar``: la línea de la entrega que Odoo acaba de poner y todavía no se marcó."""
        self.ensure_one()
        orden = self.sudo()
        carrier = carrier if carrier is not None else orden.carrier_id
        if not orden._dcasa_flete_activo() or not carrier \
                or not (carrier.dcasa_por_cotizar or carrier.dcasa_transporte):
            return ''
        if not orden._has_deliverable_products():
            return ''
        if orden._dcasa_destino_sin_entrega():
            return 'sin_entrega'
        if carrier.dcasa_transporte:
            if orden._dcasa_transporte_no_lleva():
                return 'no_lleva'
            return 'flete' if orden._dcasa_flete_monto() > 0 else 'sin_flete'
        lineas = orden.order_line - ignorar if ignorar else orden.order_line
        if orden._dcasa_envio_por_ubicacion():
            return ''
        # El envío que Juan/Daniel/la Zona ya calcularon con la tabla.
        if orden._dcasa_flete_envio_calculado() - (ignorar or orden.env['sale.order.line']):
            return ''
        # Un envío que puso una persona del equipo: con precio o de cortesía ($0), la venta la atiende ella.
        if any(linea._dcasa_envio_de_persona() or (linea._dcasa_envio_ajeno() and linea.price_unit > 0)
               for linea in lineas):
            return ''
        if orden._dcasa_debe_marcar_casa():
            return 'marcar_casa'
        return 'sin_precio'

    def _dcasa_debe_marcar_casa(self):
        """¿La dirección de entrega todavía no tiene la casa marcada y confirmada en el mapa? A domicilio se exige
        (la dirección escrita no basta), en cualquier provincia."""
        self.ensure_one()
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        return not (destino and destino.dcasa_ubic_confirmada and destino._dcasa_ubic_punto())

    def _dcasa_transporte_no_lleva(self):
        """¿El carrito lleva algo que la empresa de transporte no lleva? Cualquier producto de las categorías de la
        tienda que dice Ajustes › Tienda en línea (o de sus subcategorías). Sin categorías (de fábrica), nada."""
        self.ensure_one()
        orden = self.sudo()
        excluidas = orden.website_id.dcasa_transporte_categ_excluidas_ids
        if not excluidas:
            return False
        lineas = orden.order_line.filtered(lambda ln: not ln.display_type and not ln.is_delivery and ln.product_id)
        ids = {str(categoria.id) for categoria in excluidas}
        for categoria in lineas.product_id.product_tmpl_id.public_categ_ids:
            if ids & set((categoria.parent_path or '').strip('/').split('/')):
                return True
        return False

    def _dcasa_flete_monto(self):
        self.ensure_one()
        return self.sudo().website_id._dcasa_flete_monto() if self.website_id else 0.0

    def _dcasa_flete_linea(self):
        """La línea del flete que puso la tienda (o vacía)."""
        self.ensure_one()
        return self.order_line.filtered('dcasa_flete_web')[-1:]

    def _dcasa_falta_contacto(self):
        """¿Falta el celular o el correo de quien compra? (Las dos entregas los piden: el chofer y la empresa de
        transporte llaman, y ahí le llega su comprobante.)"""
        self.ensure_one()
        orden = self.sudo()
        comprador = orden.partner_id
        destino = orden.partner_shipping_id or comprador
        return not ((destino.phone or comprador.phone) and (comprador.email or destino.email))

    def _dcasa_flete_bloqueo(self):
        """Por qué NO se puede abrir un pago de esta compra web, o ``''``: los motivos de ``_dcasa_flete_estado`` que
        frenan (``sin_entrega``, ``marcar_casa``, ``sin_precio``, ``no_lleva``, ``sin_flete``), ``sin_contacto`` (sin
        celular o correo), ``falta_flete`` (la empresa de transporte sin la línea del flete: un carrito o un enlace de
        pago de antes) o ``sin_aceptar`` (la casilla). Solo cotizaciones abiertas: una venta confirmada no se toca. Con
        las dos entregas apagadas (de fábrica), siempre ``''``: no se frena ningún pago."""
        self.ensure_one()
        orden = self.sudo()
        if orden.state not in ESTADOS_ABIERTOS or not orden._dcasa_flete_activo():
            return ''
        if orden._dcasa_flete_atendida_por_persona():
            return ''           # la atiende una vendedora (puso el envío a mano, aunque sea $0): no se le exige nada
        estado = orden._dcasa_flete_estado()
        if estado in FRENAN_EL_PAGO:
            return estado
        carrier = orden.carrier_id
        if not orden.website_id or not (carrier.dcasa_por_cotizar or carrier.dcasa_transporte) \
                or not orden._has_deliverable_products():
            return ''
        if orden._dcasa_falta_contacto():
            return 'sin_contacto'
        if estado == 'flete':
            envio = orden.order_line.filtered(
                lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id and not ln.display_type)
            if orden.currency_id.compare_amounts(sum(envio.mapped('price_unit')), 0) <= 0:
                return 'falta_flete'
            # Un carrito de antes de que Gerencia cambiara el monto: el flete se vuelve a sumar en el paso de entrega.
            del_flete = orden._dcasa_flete_linea()
            if del_flete and orden.currency_id.compare_amounts(del_flete.price_unit, orden._dcasa_flete_monto()):
                return 'falta_flete'
            if not orden.dcasa_flete_aceptado:
                return 'sin_aceptar'        # la casilla obligatoria del paso de entrega
        return ''

    def _dcasa_flete_atendida_por_persona(self):
        """¿Una persona del equipo puso el envío de esta compra web (con precio o de cortesía)? Entonces la venta la
        atiende ella (el enlace de pago, Mi cuenta, un abono): las reglas del paso de entrega no la frenan."""
        self.ensure_one()
        return any(linea._dcasa_envio_de_persona() for linea in self.sudo().order_line)

    def _dcasa_url_editar_casa(self):
        """«Marcar mi casa en el mapa» / «Corregir mi casa» del paso de entrega: el formulario de la dirección de
        entrega de esta compra, o ``''`` (una visita que todavía no dio su dirección)."""
        self.ensure_one()
        orden = self.sudo()
        destino = orden.partner_shipping_id
        if not destino or destino == orden.website_id.user_id.partner_id:
            return ''
        return f'/shop/address?partner_id={destino.id}&address_type=delivery'

    def _dcasa_transporte_metodo(self):
        """El método de la empresa de transporte publicado (o vacío)."""
        return self.env['delivery.carrier'].sudo().search(
            [('dcasa_transporte', '=', True), ('is_published', '=', True)], order='sequence, id', limit=1)

    def _dcasa_transporte_disponible(self):
        """¿Esta compra puede escoger retirar en la empresa de transporte? Nunca lanza un error."""
        try:
            self.ensure_one()
            metodo = self._dcasa_transporte_metodo()
            return bool(metodo) and metodo._is_available_for_order(self)
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo revisar la empresa de transporte.', exc_info=True)
            return False

    def _dcasa_flete_bloqueo_de_la_tienda(self):
        """Para el aviso del paso de entrega: ``sin_entrega`` o ``sin_precio`` si «Te lo llevamos a tu casa» no se puede
        escoger en esta compra (y por eso no sale en la lista); si no, ``''``. Nunca lanza un error."""
        try:
            self.ensure_one()
            if self.state not in ESTADOS_ABIERTOS:
                return ''
            domicilio = self.env['delivery.carrier'].sudo().search(
                [('dcasa_por_cotizar', '=', True), ('is_published', '=', True)], order='sequence, id', limit=1)
            estado = self._dcasa_flete_estado(domicilio) if domicilio else ''
            return estado if estado in NO_SALE_DOMICILIO else ''
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo revisar el aviso de la entrega.', exc_info=True)
            return ''

    def _dcasa_flete_nombre_opcion(self):
        """«Lo retiras en una sucursal de <la empresa de transporte>»: el nombre de la opción B para el cliente."""
        self.ensure_one()
        return self._dcasa_flete_con_empresa(OPCION_B_NOMBRE)

    def _dcasa_flete_mensaje(self, motivo, fuera_del_checkout=False):
        """Lo que lee el cliente cuando no se puede pagar (en palabras sencillas, con salida). ``fuera_del_checkout``:
        el pago se abre desde un enlace de pago, Mi cuenta o un abono, donde no hay «paso de entrega» al que volver."""
        if fuera_del_checkout:
            falta = {
                'sin_entrega': self.env._('por ahora no hacemos entregas en tu zona'),
                'sin_precio': self.env._('todavía no tenemos el precio del envío hasta tu casa'),
                'marcar_casa': self.env._('falta marcar tu casa en el mapa'),
                'no_lleva': self.env._('la entrega escogida no lleva algo de tu pedido'),
                'sin_flete': self.env._('la entrega escogida no está disponible'),
                'sin_contacto': self.env._('faltan tu celular y tu correo'),
                'sin_aceptar': self.env._('falta que aceptes las condiciones de la entrega escogida'),
                'falta_flete': self.env._('falta sumar el flete'),
            }.get(motivo) or self.env._('falta completar la entrega')
            return self.env._('Este pedido todavía no se puede pagar: %s. Escríbenos por WhatsApp y lo resolvemos '
                              'contigo.', falta)
        if motivo == 'sin_entrega':
            return self.env._('Por ahora no hacemos entregas en tu zona. Puedes elegir «Retiro en tienda» o '
                              'escribirnos por WhatsApp.')
        if motivo == 'sin_precio':
            if self._dcasa_transporte_disponible():
                return self.env._('No llegamos a domicilio hasta tu casa. Elige «%s», «Retiro en tienda» o '
                                  'escríbenos por WhatsApp.', self._dcasa_flete_nombre_opcion())
            return self.env._('No llegamos a domicilio hasta tu casa. Elige «Retiro en tienda» o escríbenos por '
                              'WhatsApp.')
        if motivo == 'marcar_casa':
            return self.env._('Para llevártelo a tu casa, marca tu casa en el mapa y toca «Sí, aceptar». También '
                              'puedes elegir otra opción de entrega.')
        if motivo == 'no_lleva':
            return self.env._('Esa opción no lleva algo de tu carrito. Elige «Te lo llevamos a tu casa», «Retiro en '
                              'tienda» o escríbenos por WhatsApp.')
        if motivo == 'sin_contacto':
            return self.env._('Para la entrega necesitamos tu celular y tu correo. Vuelve a tu dirección y '
                              'escríbelos.')
        if motivo == 'sin_aceptar':
            sitio = self._dcasa_flete_sitio_de_textos()
            casilla = sitio._dcasa_flete_texto('dcasa_flete_texto_casilla') if sitio \
                else self._dcasa_flete_con_empresa(CASILLA_DE_FABRICA)
            return self.env._('Para «%(opcion)s», vuelve al paso de entrega y marca la casilla «%(casilla)s», o '
                              'elige otra opción.', opcion=self._dcasa_flete_nombre_opcion(), casilla=casilla)
        if motivo == 'falta_flete':
            return self.env._('A tu pedido le falta el flete. Vuelve al paso de entrega para que se sume, elige '
                              '«Retiro en tienda» o escríbenos por WhatsApp.')
        return self.env._('Por ahora no podemos mandarlo así. Elige «Retiro en tienda» o escríbenos por WhatsApp y te '
                          'ayudamos.')

    def _dcasa_flete_exigir(self, fuera_del_checkout=False):
        """Levanta un error con el mensaje para el cliente si no se puede pagar (ver ``_dcasa_flete_bloqueo``)."""
        for orden in self:
            motivo = orden._dcasa_flete_bloqueo()
            if motivo:
                raise ValidationError(orden._dcasa_flete_mensaje(motivo, fuera_del_checkout))

    def _check_cart_is_ready_to_be_paid(self):
        resultado = super()._check_cart_is_ready_to_be_paid()
        self._dcasa_flete_exigir()
        return resultado

    def _get_preferred_delivery_method(self, available_delivery_methods):
        # La empresa de transporte se escoge, nunca llega sola. Si Odoo cambia el método
        # porque el de antes ya no sale, prefiere cualquier otro (el primero es «Retiro en tienda»).
        metodo = super()._get_preferred_delivery_method(available_delivery_methods)
        if metodo and metodo.dcasa_transporte and self.carrier_id != metodo:
            otros = (available_delivery_methods or metodo.browse()).filtered(lambda m: not m.dcasa_transporte)
            if otros:
                return otros[0]
        return metodo

    def _dcasa_flete_marcar(self):
        """La línea de la entrega que acaba de poner Odoo con el precio del flete queda como el flete de la empresa de
        transporte (con su nombre y su marca). Solo en el carrito y si de verdad le toca el flete."""
        self.ensure_one()
        orden = self.sudo()
        if not orden.carrier_id.dcasa_transporte:
            return
        linea = orden.order_line.filtered(lambda ln: ln.is_delivery and not ln.dcasa_promocion_envio_id)[-1:]
        if not linea or linea.dcasa_envio_lugar_id or orden._dcasa_flete_estado(ignorar=linea) != 'flete':
            return
        if orden.currency_id.compare_amounts(linea.price_unit, orden._dcasa_flete_monto()):
            return
        nombre = orden._dcasa_flete_con_empresa(OPCION_B_LINEA)
        if linea.dcasa_flete_web and linea.name == nombre:
            return
        linea.write({'name': nombre, 'dcasa_flete_web': True})

    # ------------------------------------------------------------------ textos
    def _dcasa_flete_cobra(self, carrier=None):
        """¿Esta compra web va (o iría, con ``carrier``) por la empresa de transporte con el flete? Para los textos."""
        self.ensure_one()
        carrier = carrier if carrier is not None else self.carrier_id
        if not carrier.dcasa_transporte:
            return False
        if self._dcasa_flete_linea():
            return True
        return self._dcasa_flete_estado(carrier) == 'flete'

    def _dcasa_flete_despacho_texto(self, ahora=None, carrier=None):
        """La línea de cuándo sale hacia la empresa de transporte (hora de Panamá): solo en el carrito, solo la que
        aplica ahora (los textos de «antes» y «después» de la hora de corte, ajustes del sitio), o ``''`` (sin hora de
        corte, de fábrica). Nunca lanza un error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden._dcasa_flete_activo() or orden.state not in ESTADOS_ABIERTOS \
                    or not orden._dcasa_flete_cobra(carrier):
                return ''
            return orden.website_id._dcasa_flete_texto_de_la_hora(ahora)
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('Entrega web: no se pudo armar el texto de despacho.', exc_info=True)
            return ''

    def _dcasa_domicilio_despacho_texto(self, ahora=None, carrier=None):
        """La misma línea de la hora de corte bajo «Te lo llevamos a tu casa», en lugar de la frase general del plazo.
        Solo en el carrito web, con las dos entregas encendidas y la entrega a domicilio (``carrier`` o la elegida), o
        ``''`` (sin hora de corte sigue saliendo la frase del plazo). Nunca lanza un error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            carrier = carrier if carrier is not None else orden.carrier_id
            if not orden._dcasa_flete_activo() or orden.state not in ESTADOS_ABIERTOS \
                    or not carrier.dcasa_por_cotizar:
                return ''
            return orden.website_id._dcasa_flete_texto_de_la_hora(ahora)
        except Exception:  # noqa: BLE001 - nunca tumba una compra, un pago ni un correo
            _logger.warning('Entrega web: no se pudo armar el texto de despacho a domicilio.', exc_info=True)
            return ''

    def _dcasa_flete_textos(self, ahora=None, carrier=None):
        """Las líneas cortas bajo la opción de la empresa de transporte en el paso de entrega (``carrier``: cada
        opción de la lista aunque no esté elegida), o ``{}``: ``{'monto', 'que', 'transporte', 'despacho', 'casilla'}``
        (``que`` y ``transporte`` con las cifras y el «NO» en negrita; vacías si su ajuste está vacío). Nunca lanza un
        error."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden._dcasa_flete_activo() or not orden._dcasa_flete_cobra(carrier):
                return {}
            sitio = orden.website_id
            monto = orden._dcasa_flete_monto()
            que = sitio._dcasa_flete_texto('dcasa_flete_texto_que')
            return {
                'monto': monto,
                'que': con_cifras_en_negrita(f'{dinero_corto(monto)}: {que}') if que else '',
                'transporte': con_cifras_en_negrita(sitio._dcasa_flete_texto('dcasa_flete_texto_transporte')),
                'despacho': orden._dcasa_flete_despacho_texto(ahora, carrier),
                'casilla': sitio._dcasa_flete_texto('dcasa_flete_texto_casilla'),
            }
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudieron armar los textos del checkout.', exc_info=True)
            return {}

    def _dcasa_flete_texto_compra(self, con_titulo=True):
        """El recuadro del pago, la confirmación y el correo de confirmación con la opción escogida, o ``''``:

        * la empresa de transporte: «Entrega: Retiro en sucursal de …. Flete $…: lo llevamos de la tienda a ….» y el
          ajuste del resumen («… NO lo lleva a tu casa…»);
        * a domicilio: «Entrega: A domicilio (te lo llevamos a tu casa).».

        Con «Retiro en tienda», fuera de la tienda web o con las dos entregas apagadas, nada. ``con_titulo=False`` (el
        pago y la confirmación, donde la opción va de título): sin la línea «Entrega: …». Nunca lanza un error (sale en
        el correo)."""
        try:
            self.ensure_one()
            orden = self.sudo()
            if not orden._dcasa_flete_activo() or not orden._has_deliverable_products():
                return ''
            opcion = orden._dcasa_entrega_opcion()
            if opcion == 'transporte':
                linea = orden._dcasa_flete_linea()
                monto = linea.price_total if linea else orden._dcasa_flete_monto()
                lineas = [self.env._('Entrega: %s.', orden._dcasa_entrega_opcion_texto('transporte')),
                          self.env._('Flete %(monto)s: lo llevamos de la tienda a %(empresa)s.',
                                     monto=dinero_corto(monto), empresa=orden.website_id._dcasa_flete_empresa())]
                resumen = orden.website_id._dcasa_flete_texto('dcasa_flete_texto_resumen')
                if resumen:
                    lineas.append(resumen)
            elif opcion == 'domicilio':
                lineas = [self.env._('Entrega: %s (te lo llevamos a tu casa).', OPCIONES['domicilio'])]
            else:
                return ''
            if not con_titulo:
                lineas = lineas[1:] or [self.env._('Te lo llevamos a tu casa.')]
            return Markup('<br/>').join(con_cifras_en_negrita(linea) for linea in lineas)
        except Exception:  # noqa: BLE001
            _logger.warning('Entrega web: no se pudo armar el texto de la compra.', exc_info=True)
            return ''

    def _dcasa_flete_titulo_compra(self):
        """El título del recuadro del pago y la confirmación: la opción escogida («A domicilio», «Retiro en sucursal
        de …») o ``''``."""
        try:
            self.ensure_one()
            opcion = self._dcasa_entrega_opcion() if self._dcasa_flete_activo() else ''
            return self._dcasa_entrega_opcion_texto(opcion) if opcion in ('domicilio', 'transporte') else ''
        except Exception:  # noqa: BLE001
            return ''

    # ------------------------------------------------------------------ la casilla, el comprobante y WhatsApp
    def _dcasa_pide_casilla(self):
        """¿Alguna entrega de esta compra web lleva una casilla obligatoria? (La completa dcasa_envio_zonas.)"""
        return self._dcasa_flete_activo()

    def _dcasa_flete_aceptar(self, aceptado):
        """El cliente marca (o desmarca) la casilla de la empresa de transporte en el paso de entrega: se guarda con
        fecha y hora. Solo en el carrito."""
        for orden in self.sudo():
            if orden.state in ESTADOS_ABIERTOS and not orden.locked:
                orden.dcasa_flete_aceptado = fields.Datetime.now() if aceptado else False

    def _dcasa_datos(self, proforma=False):
        # El comprobante (el PDF del pedido, dcasa_invoice): con las dos entregas encendidas, la opción de entrega de la
        # compra web; y, ya pagada en línea, cuánto se pagó y, con flete, que va pagado dentro de ese total. Solo datos
        # más en su columna.
        datos = super()._dcasa_datos(proforma)
        try:
            if self._dcasa_flete_activo() and self._has_deliverable_products():
                opcion = self._dcasa_entrega_opcion_texto()
                if opcion:
                    datos.append((self.env._('Entrega'), opcion))
            if not proforma and self._dcasa_pagada_en_la_web():
                pagos = self.sudo().transaction_ids.filtered(lambda tx: tx.state == 'done' and tx.operation != 'refund')
                texto = dinero_corto(sum(pagos.mapped('amount')))
                flete_linea = self._dcasa_flete_linea()
                if flete_linea:
                    texto += self.env._(' (incluye el flete de %s)', dinero_corto(flete_linea.price_total))
                datos.append((self.env._('Pagado'), texto))
        except Exception:  # noqa: BLE001 - el PDF sale igual sin este dato
            _logger.warning('Entrega web: no se pudo poner la entrega o el pago en el comprobante.', exc_info=True)
        return datos

    def _dcasa_coordinar_con_transportista(self):
        # «Coordinar mi entrega por WhatsApp» (website_dcasa): con la empresa de transporte, el mensaje lo dice.
        return super()._dcasa_coordinar_con_transportista() or self._dcasa_entrega_opcion() == 'transporte'


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        transacciones = super().create(vals_list)
        # Cualquier pago nuevo de una venta web abierta (el checkout, Tilopay, el enlace de pago, «Pagar» de Mi cuenta):
        # si la entrega escogida no se puede pagar (ver ``_dcasa_flete_bloqueo``), no se abre. Un pago que ya existía
        # no se toca. Con las dos entregas apagadas (de fábrica) no frena nada.
        # En el checkout ya lo frenó antes ``_check_cart_is_ready_to_be_paid`` con el mensaje del paso de entrega: aquí
        # llega lo que se paga por fuera, y el mensaje no manda a un paso que ahí no existe.
        for transaccion in transacciones:
            if transaccion.operation == 'refund':
                continue
            transaccion.sale_order_ids.sudo()._dcasa_flete_exigir(fuera_del_checkout=True)
        return transacciones
