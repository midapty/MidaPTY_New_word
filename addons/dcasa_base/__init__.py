import json
import logging

from . import excel_seguro, models
from .menus_de_odoo import MENUS_DE_ODOO, MENUS_OCULTOS, MENUS_RENOMBRADOS, restringir_menus_de_odoo  # noqa: F401

_logger = logging.getLogger(__name__)

DCASA_LANG = 'es_419'
DCASA_TZ = 'America/Panama'
IMPUESTO_VENTA = 'ITBMS 7%'

# Formas de cobro de la tienda: (código, nombre, tipo de diario).
DIARIOS_COBRO = [
    ('EFE', 'Efectivo', 'cash'),
    ('YAPPY', 'Yappy', 'bank'),
    ('TARJ', 'Tarjeta', 'bank'),
]

# Financieras que le prestan al cliente y le pagan a la tienda: formas de pago de clientes en el asistente «Pagar».
# (código, nombre, palabra con que se reconoce una que ya exista). Vacía de fábrica: las financieras de otro negocio
# no se copian; cuando la dueña decida cuáles hay, se agregan aquí y la función ``crear_diarios_financiamiento`` las
# crea.
DIARIOS_FINANCIAMIENTO = []
PARAMETRO_FINANCIAMIENTO = 'dcasa_base.diarios_financiamiento_creados'

def _setup_panama_accounting(env):
    """Plan contable e ITBMS de Panamá (``l10n_pa``) en USD.

    Solo actúa si la empresa aún no tiene asientos contables: sobre una base con
    contabilidad existente no se cambia ni el plan ni la moneda.
    """
    company = env.ref('base.main_company')
    if company.root_id._existing_accounting():
        _configurar_ventas_panama(env)
        return
    if company.chart_template != 'pa':
        env['account.chart.template'].try_loading('pa', company, force_create=True)
    # Panamá factura en dólares; el plan ``pa`` deja la moneda del país (PAB).
    usd = env.ref('base.USD')
    usd.active = True
    previous_currency = company.currency_id
    company.currency_id = usd
    # Las listas de precios creadas mientras la empresa estaba en PAB también
    # pasan a USD (si no, las ventas y facturas saldrían en balboas).
    if previous_currency != usd:
        env['product.pricelist'].with_context(active_test=False).search([
            ('company_id', 'in', [company.id, False]),
            ('currency_id', '=', previous_currency.id),
        ]).currency_id = usd
    _configurar_ventas_panama(env)


def _configurar_ventas_panama(env):
    """ITBMS que se suma al precio y las formas de cobro de la tienda. Se puede repetir.

    Decisión de la dueña (2026-10-01): los precios de la tienda son SIN ITBMS (el Excel dice
    «+ITBMS») y el 7 % se suma encima, como en la factura real INV/2026/00821
    (329.99 + 23.10 = 353.09). El impuesto de venta por defecto es el ITBMS 7 % de
    ``l10n_pa``, que se suma al precio: un producto nuevo nace con él, y la cotización, el
    carrito y la factura muestran subtotal, ITBMS y total. Cada impuesto deja fijado su
    comportamiento de forma explícita.
    """
    company = env.ref('base.main_company')
    Tax = env['account.tax'].with_context(active_test=False)
    impuestos = Tax.search([('company_id', '=', company.id)])
    impuestos.filtered(lambda t: not t.price_include_override).price_include_override = 'tax_excluded'
    company.account_price_include = 'tax_excluded'

    venta = itbms_de_venta(env, company)
    if venta:
        _nombrar(venta, IMPUESTO_VENTA_INCLUIDO if venta.price_include else IMPUESTO_VENTA)
        venta.invoice_label = 'ITBMS 7%'
        if not sin_itbms(env):
            company.account_sale_tax_id = venta

    Journal = env['account.journal'].with_context(active_test=False)
    for codigo, nombre, tipo in DIARIOS_COBRO:
        if not Journal.search_count([('company_id', '=', company.id), ('code', '=', codigo)]):
            Journal.create({'name': nombre, 'code': codigo, 'type': tipo, 'company_id': company.id})
    crear_diarios_financiamiento(env)


PARAMETRO_SIN_ITBMS = 'dcasa_base.sin_itbms'
PARAMETRO_ITBMS_GUARDADO = 'dcasa_base.itbms_guardado'
PARAMETRO_ITBMS_INCLUIDO = 'dcasa_base.itbms_incluido'
PARAMETRO_ITBMS_A_MANO = 'dcasa_base.itbms_a_mano'
IMPUESTO_VENTA_INCLUIDO = 'ITBMS 7% incluido'

# Las tres maneras de llevar el ITBMS (Ajustes › Tienda en línea › «ITBMS», o DCASA_COBRA_ITBMS en docker/negocio.env).
ITBMS_NO, ITBMS_SUMADO, ITBMS_INCLUIDO = 'no', 'sumado', 'incluido'
MODOS_ITBMS = (ITBMS_NO, ITBMS_SUMADO, ITBMS_INCLUIDO)


def modo_itbms(env):
    """Cómo lleva el ITBMS este negocio: ``no`` (no se cobra), ``sumado`` (el 7 % se suma al pagar) o ``incluido`` (el
    precio que se ve ya lo trae adentro)."""
    if sin_itbms(env):
        return ITBMS_NO
    incluido = env['ir.config_parameter'].sudo().get_param(PARAMETRO_ITBMS_INCLUIDO) == '1'
    return ITBMS_INCLUIDO if incluido else ITBMS_SUMADO


def suma_itbms(env):
    """¿El 7 % se suma encima del precio que se ve? Es cuando los textos dicen «+ ITBMS»."""
    return modo_itbms(env) == ITBMS_SUMADO


def poner_itbms(env, modo, a_mano=False):
    """Pasa el negocio a uno de los tres ``MODOS_ITBMS``. Los precios de la lista NO se tocan en ninguno: en ``sumado``
    un producto de $100.00 se paga a $107.00; en ``incluido`` se paga a $100.00 y la factura dice $93.46 + $6.54.

    ``a_mano``: lo eligió una persona en Ajustes; desde ahí el arranque no lo cambia (``poner_itbms_de_fabrica``). Un
    producto exento sigue exento. Las cotizaciones hechas a mano y las facturas no cambian; los carritos abiertos de la
    tienda sí se recalculan. Se puede repetir."""
    if modo not in MODOS_ITBMS:
        raise ValueError(f'No conozco esa manera de llevar el ITBMS: «{modo}».')
    ICP = env['ir.config_parameter'].sudo()
    if modo == ITBMS_NO:
        aplicar_sin_itbms(env)
    else:
        volver_a_cobrar_itbms(env)
        _pasar_productos_de_itbms(env, incluido=modo == ITBMS_INCLUIDO)
    ICP.set_param(PARAMETRO_ITBMS_INCLUIDO, '1' if modo == ITBMS_INCLUIDO else False)
    if a_mano:
        ICP.set_param(PARAMETRO_ITBMS_A_MANO, '1')
    mostrar_precios_segun_itbms(env)
    _recalcular_carritos(env)
    _logger.info('ITBMS: el negocio queda en «%s»%s.', modo, ' (elegido a mano)' if a_mano else '')


def poner_itbms_de_fabrica(env, modo):
    """Lo que corre el arranque con el valor de la imagen. Si una persona ya lo eligió en Ajustes, manda ella.
    Devuelve el modo en que queda."""
    if env['ir.config_parameter'].sudo().get_param(PARAMETRO_ITBMS_A_MANO) != '1':
        poner_itbms(env, modo)
    return modo_itbms(env)


def mostrar_precios_segun_itbms(env):
    """La tienda enseña el precio de la lista: con el ITBMS adentro si va incluido y sin él si se suma."""
    if 'website' in env and 'show_line_subtotals_tax_selection' in env['website']._fields:
        env['website'].sudo().search([]).show_line_subtotals_tax_selection = (
            'tax_included' if modo_itbms(env) == ITBMS_INCLUIDO else 'tax_excluded')


def _pasar_productos_de_itbms(env, incluido):
    """La empresa y cada producto con ITBMS pasan al impuesto de la misma tasa que va incluido (o que se suma)."""
    company = env.ref('base.main_company')
    gemelos = {}

    def pasar(impuestos):
        for impuesto in _con_tasa(impuestos).filtered(lambda t: t.price_include != incluido):
            if impuesto not in gemelos:
                gemelos[impuesto] = _gemelo_de_itbms(env, impuesto, incluido)
            impuestos = impuestos - impuesto | gemelos[impuesto]
        return impuestos

    if company.account_sale_tax_id:
        company.account_sale_tax_id = pasar(company.account_sale_tax_id)
    for plantilla in env['product.template'].sudo().with_context(active_test=False).search([('taxes_id', '!=', False)]):
        nuevos = pasar(plantilla.taxes_id)
        if nuevos != plantilla.taxes_id:
            plantilla.taxes_id = [(6, 0, nuevos.ids)]


def _gemelo_de_itbms(env, impuesto, incluido):
    """El impuesto de venta de la misma empresa y tasa que va incluido en el precio (o que se suma). Se crea si falta y
    se desarchiva si estaba guardado."""
    gemelo = env['account.tax'].sudo().with_context(active_test=False).search([
        ('company_id', '=', impuesto.company_id.id), ('type_tax_use', '=', 'sale'),
        ('amount_type', '=', impuesto.amount_type), ('amount', '=', impuesto.amount),
        ('price_include', '=', incluido)], order='active desc, id', limit=1)
    if gemelo:
        if not gemelo.active:
            gemelo.active = True
        return gemelo.with_context(active_test=True)
    nombre = impuesto.name
    if impuesto.amount == 7.0:
        nombre = IMPUESTO_VENTA_INCLUIDO if incluido else IMPUESTO_VENTA
    elif incluido:
        nombre = f'{nombre} incluido'
    nuevo = impuesto.sudo().copy({
        'name': nombre, 'price_include_override': 'tax_included' if incluido else 'tax_excluded'})
    _nombrar(nuevo, nombre)
    return nuevo


def sin_itbms(env):
    """¿Este negocio NO cobra ITBMS? Lo fija el arranque con ``DCASA_COBRA_ITBMS=0``."""
    return env['ir.config_parameter'].sudo().get_param(PARAMETRO_SIN_ITBMS) == '1'


def aplicar_sin_itbms(env):
    """Para un negocio que no cobra ITBMS: la empresa sin impuesto de venta por defecto y los productos sin ITBMS.

    Los precios de la lista son los finales: la tienda, el carrito, las cotizaciones, Juan y las facturas dejan de sumar
    el 7 % y de decir «+ ITBMS» (todos lo muestran solo si el producto lleva el impuesto). Un producto nuevo nace sin
    impuesto, también los que carga Brian. Los carritos abiertos de la tienda se vuelven a calcular.

    Solo quita impuestos de VENTA con tasa (el ITBMS); los de compra y uno de venta en 0 % se quedan. Las facturas ya
    publicadas y las cotizaciones hechas a mano no cambian. Guarda qué impuesto llevaba cada producto y cuáles no
    llevaban ninguno, para que ``volver_a_cobrar_itbms`` lo deje como estaba. Se puede repetir: lo corre el arranque una
    vez por versión. Devuelve cuántos productos perdieron el impuesto.
    """
    ICP = env['ir.config_parameter'].sudo()
    company = env.ref('base.main_company')
    Plantilla = env['product.template'].sudo().with_context(active_test=False)
    primera_vez = not sin_itbms(env)
    guardado = {'empresa': False, 'productos': {}, 'exentos': []} if primera_vez else _itbms_guardado(env)
    if company.account_sale_tax_id:
        guardado['empresa'] = company.account_sale_tax_id.id
    if primera_vez:
        guardado['exentos'] = [p.id for p in Plantilla.search([]) if not _con_tasa(p.taxes_id)]
    ICP.set_param(PARAMETRO_SIN_ITBMS, '1')
    company.account_sale_tax_id = False
    cambiados = 0
    for plantilla in Plantilla.search([('taxes_id', '!=', False)]):
        quitar = _con_tasa(plantilla.taxes_id)
        if quitar:
            guardado['productos'][str(plantilla.id)] = quitar.ids
            plantilla.taxes_id = [(3, impuesto.id) for impuesto in quitar]
            cambiados += 1
    ICP.set_param(PARAMETRO_ITBMS_GUARDADO, json.dumps(guardado))
    _recalcular_carritos(env)
    _logger.info('Sin ITBMS: la empresa sin impuesto de venta por defecto y %s productos sin ITBMS.', cambiados)
    return cambiados


def volver_a_cobrar_itbms(env):
    """Lo contrario de ``aplicar_sin_itbms``: el arranque lo corre al volver a ``DCASA_COBRA_ITBMS=1``.

    Cada producto recupera el impuesto que llevaba; uno creado mientras estuvo apagado recibe el de la empresa; los que
    ya no llevaban ITBMS antes de apagarlo siguen sin él. Los precios no cambian: el 7 % se suma encima. Si el negocio
    ya lo cobra no hace nada. Devuelve cuántos productos lo recuperaron.
    """
    if not sin_itbms(env):
        return 0
    ICP = env['ir.config_parameter'].sudo()
    company = env.ref('base.main_company')
    guardado = _itbms_guardado(env)
    Tax = env['account.tax'].sudo()
    de_la_empresa = Tax.browse(guardado['empresa'] or []).exists() or Tax.search([
        ('company_id', '=', company.id), ('type_tax_use', '=', 'sale'), ('amount_type', '=', 'percent'),
        ('amount', '=', 7.0), ('price_include', '=', False)], order='id', limit=1)
    if not de_la_empresa:
        raise ValueError('No encuentro el ITBMS de venta de la empresa: no se vuelve a cobrar.')
    company.account_sale_tax_id = de_la_empresa
    exentos = set(guardado['exentos'])
    cambiados = 0
    for plantilla in env['product.template'].sudo().with_context(active_test=False).search([]):
        if plantilla.id in exentos or _con_tasa(plantilla.taxes_id):
            continue
        suyos = Tax.browse(guardado['productos'].get(str(plantilla.id), [])).exists()
        if not suyos and plantilla.taxes_id:
            continue            # nació con el apagado y alguien le puso a mano un impuesto en 0 %: se respeta
        plantilla.taxes_id = [(4, impuesto.id) for impuesto in suyos or de_la_empresa]
        cambiados += 1
    ICP.set_param(PARAMETRO_SIN_ITBMS, False)
    ICP.set_param(PARAMETRO_ITBMS_GUARDADO, False)
    _recalcular_carritos(env)
    _logger.info('Con ITBMS otra vez: %s productos vuelven a sumar el 7 %%.', cambiados)
    return cambiados


def _con_tasa(impuestos):
    """Los impuestos de venta que cobran algo (el ITBMS), no los de compra ni los de 0 %."""
    return impuestos.filtered(lambda t: t.type_tax_use == 'sale' and t.amount)


def _itbms_guardado(env):
    try:
        datos = json.loads(env['ir.config_parameter'].sudo().get_param(PARAMETRO_ITBMS_GUARDADO) or '{}')
    except ValueError:
        datos = {}
    return {'empresa': datos.get('empresa') or False, 'productos': datos.get('productos') or {},
            'exentos': datos.get('exentos') or []}


def _recalcular_carritos(env):
    """Los carritos abiertos de la tienda (borradores con sitio web) toman el impuesto que hoy lleva cada producto."""
    if 'website_id' not in env['sale.order']._fields:
        return
    carritos = env['sale.order'].sudo().search([('state', '=', 'draft'), ('website_id', '!=', False)])
    if '_dcasa_pago_en_curso' in dir(carritos):
        # Con un pago a medias el total ya se le mandó a la pasarela: cambiarlo dejaría un cobro que no cuadra.
        carritos = carritos.filtered(lambda orden: not orden._dcasa_pago_en_curso())
    for carrito in carritos:
        # Uno que falle no deja a toda la tienda sin el cambio: se recalcula al abrir el pago.
        try:
            with env.cr.savepoint():
                carrito._recompute_taxes()
        except Exception:  # noqa: BLE001
            _logger.exception('ITBMS: no se pudo recalcular el carrito %s.', carrito.name)


def crear_diarios_financiamiento(env):
    """Las financieras de ``DIARIOS_FINANCIAMIENTO`` como formas de pago de clientes (diarios de banco, activos, con
    cobro manual).

    Una sola vez por base (``dcasa_base.diarios_financiamiento_creados``): si después alguien los archiva o los borra,
    no vuelven. Sin pisar lo que exista: si ya hay un diario con ese código o con ese nombre (alguien lo creó a mano),
    se deja como está. Corre al instalar y en la migración 19.0.1.9.0. Devuelve los diarios que creó.
    """
    icp = env['ir.config_parameter'].sudo()
    Journal = env['account.journal'].sudo().with_context(active_test=False)
    if icp.get_param(PARAMETRO_FINANCIAMIENTO):
        return Journal.browse()
    company = env.ref('base.main_company')
    creados = Journal.browse()
    for codigo, nombre, palabra in DIARIOS_FINANCIAMIENTO:
        if Journal.search_count([('company_id', '=', company.id),
                                 '|', ('code', '=ilike', codigo), ('name', 'ilike', palabra)], limit=1):
            continue
        creados |= Journal.create({'name': nombre, 'code': codigo, 'type': 'bank', 'company_id': company.id})
    icp.set_param(PARAMETRO_FINANCIAMIENTO, '1')
    if creados:
        _logger.info("Formas de pago nuevas: %s (la contadora revisa su cuenta contable).",
                     ', '.join(creados.mapped('name')))
    return creados


def itbms_de_venta(env, company):
    """El ITBMS de venta que lleva un producto nuevo. Si el negocio eligió el ITBMS incluido en el precio
    (``poner_itbms``), el incluido; si no, el que se suma al precio.

    Es el impuesto de venta por defecto de la empresa; si una base anterior aún tiene por
    defecto el «ITBMS 7% incluido», devuelve su gemelo que se suma (el de ``l10n_pa``).
    """
    base = company.account_sale_tax_id
    if not base or not base.price_include or modo_itbms(env) == ITBMS_INCLUIDO:
        return base
    return env['account.tax'].search([
        ('company_id', '=', company.id), ('type_tax_use', '=', 'sale'),
        ('amount_type', '=', base.amount_type), ('amount', '=', base.amount),
        ('price_include', '=', False),
    ], order='id', limit=1) or base.copy({'name': IMPUESTO_VENTA, 'price_include_override': 'tax_excluded'})


def archivar_itbms_incluido(env, company):
    """Archiva el «ITBMS 7% incluido» de versiones anteriores si ya nadie lo usa.

    Sigue en uso si es el de la empresa por defecto, si lo tiene algún producto (también
    archivado) o si está en una cotización o factura en borrador. Las facturas publicadas
    lo conservan: archivarlo no cambia su historia. Devuelve los que siguen en uso.
    """
    Tax = env['account.tax']
    incluidos = Tax.search([
        ('company_id', '=', company.id), ('type_tax_use', '=', 'sale'),
        ('price_include_override', '=', 'tax_included'),
    ])
    en_uso = Tax
    for impuesto in incluidos:
        usado = (
            impuesto == company.account_sale_tax_id
            or env['product.template'].with_context(active_test=False).search_count(
                [('taxes_id', 'in', impuesto.ids)], limit=1)
            or env['sale.order.line'].search_count(
                [('tax_ids', 'in', impuesto.ids), ('state', 'in', ('draft', 'sent'))], limit=1)
            or env['account.move.line'].search_count(
                [('tax_ids', 'in', impuesto.ids), ('parent_state', '=', 'draft')], limit=1)
        )
        if usado:
            en_uso |= impuesto
        else:
            impuesto.active = False
    if en_uso:
        _logger.warning('ITBMS incluido aún en uso, no se archiva: %s', ', '.join(en_uso.mapped('name')))
    return en_uso


def _nombrar(registro, nombre):
    """El mismo nombre en todos los idiomas instalados (si no, cada idioma ve otro)."""
    registro.name = nombre
    idiomas = [codigo for codigo, _n in registro.env['res.lang'].get_installed()]
    registro.update_field_translations('name', dict.fromkeys(idiomas, nombre))


def _configurar_interfaz(env):
    """Odoo en español de Panamá, al grano: lo que la tienda usa y nada más. Se puede repetir.

    - Usuarios internos en español y hora de Panamá, con las traducciones cargadas.
    - Descuentos en la cotización y precios por tamaño (variantes) a la vista.
    - Al entrar se abre Ventas, no el chat.
    - Menús de Odoo que la tienda no usa (chat, calendario, tableros…) solo para el administrador técnico.
    - El almacén con el nombre de la tienda.
    """
    if env['res.lang']._activate_lang(DCASA_LANG):
        env['ir.module.module'].search([('state', '=', 'installed')])._update_translations([DCASA_LANG])
    env['ir.default'].set('res.partner', 'tz', DCASA_TZ)
    usuarios = env['res.users'].with_context(active_test=False).search([('share', '=', False)])
    usuarios.filtered(lambda u: u.lang != DCASA_LANG).lang = DCASA_LANG
    usuarios.filtered(lambda u: not u.tz).tz = DCASA_TZ
    ventas = env.ref('sale.action_quotations_with_onboarding', raise_if_not_found=False)
    if ventas:
        usuarios.filtered(lambda u: not u.action_id).action_id = ventas.id

    empleados = env.ref('base.group_user')
    for xmlid in ('sale.group_discount_per_so_line', 'product.group_product_variant'):
        grupo = env.ref(xmlid, raise_if_not_found=False)
        if grupo and grupo not in empleados.implied_ids:
            empleados.implied_ids = [(4, grupo.id)]

    restringir_menus_de_odoo(env)

    # Se venden camas, no cuartos de cama: cantidades enteras en ventas, compras e inventario.
    unidades = env.ref('uom.decimal_product_uom', raise_if_not_found=False)
    if unidades:
        unidades.digits = 0
    _formato_panama(env)

    company = env.ref('base.main_company')
    almacen = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
    if almacen and almacen.name in ('My Company', 'YourCompany'):
        almacen.name = company.name


def _formato_panama(env):
    """Números como en Panamá: $1,070.50 (punto decimal, coma de miles).

    El es_419 de Odoo trae coma decimal («$ 1.070,50»), que en Panamá se lee mal.
    """
    lang = env['res.lang'].with_context(active_test=False).search([('code', '=', DCASA_LANG)], limit=1)
    if lang:
        lang.write({'decimal_point': '.', 'thousands_sep': ','})


def _dcasa_base_post_init(env):
    """Deja la empresa lista para facturar en Panamá."""
    # Al instalar ``account`` en una base nueva, Odoo difiere la carga del plan
    # contable hasta el final de la carga del registro (``_register_hook``) y
    # cargaría el plan genérico encima del nuestro. Nos colgamos de ese mismo
    # punto para que el plan de Panamá sea el último en aplicarse.
    if hasattr(env.registry, '_auto_install_template'):
        env.registry._auto_install_template = _setup_panama_accounting
    else:
        _setup_panama_accounting(env)

    # Adjuntos en base de datos: el contenedor en Cloudflare no tiene disco persistente.
    icp = env['ir.config_parameter'].sudo()
    if icp.get_param('ir_attachment.location') != 'db':
        icp.set_param('ir_attachment.location', 'db')
        env['ir.attachment'].force_storage()

    # Español por defecto: facturas y monto en letras en español.
    if env['res.lang']._activate_lang(DCASA_LANG):
        env.ref('base.main_company').partner_id.lang = DCASA_LANG
        env['ir.default'].set('res.partner', 'lang', DCASA_LANG)
    _formato_panama(env)
    _configurar_interfaz(env)
    # Los productos que otros módulos crearon antes de que existiera el campo (p. ej. «Entrega estándar» de
    # delivery) también reciben su código público; los demás lo reciben al crearse.
    env['product.template']._dcasa_rellenar_codigos_publicos()
