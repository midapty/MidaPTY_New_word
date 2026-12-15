"""Ajustes de la tienda de impulso: un registro por sitio, TODO apagado de fábrica.

El interruptor general (``activo``) manda sobre todo: apagado, el sitio se ve exactamente como sin este módulo. Cada
componente tiene el suyo. Los textos que escribe la dueña (anuncios, banners) son suyos; los números (precios, ahorros,
fechas de fin, estrellas) nunca se escriben aquí: salen del sistema (models/website.py).
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# Componentes con interruptor propio: clave -> (campo, etiqueta). Las pruebas recorren esta lista.
COMPONENTES = {
    'anuncios': 'usar_anuncios',
    'portada': 'usar_portada',
    'banners': 'usar_banners',
    'chips': 'usar_chips',
    'relampago': 'usar_relampago',
    'mas_vendidos': 'usar_mas_vendidos',
    'nuevos': 'usar_nuevos',
    'combos': 'usar_combos',
    'tarjetas': 'usar_tarjetas',
    'ficha': 'usar_ficha',
    'volumen': 'usar_volumen',
    'compra_rapida': 'usar_compra_rapida',
    'upsell_ficha': 'usar_upsell_ficha',
    'stock_bajo': 'usar_stock_bajo',
    'barra_movil': 'usar_barra_movil',
    'upsell_carrito': 'usar_upsell_carrito',
    'resumen_carrito': 'usar_resumen_carrito',
    'envio_gratis': 'usar_envio_gratis',
    # Urgencia (diciembre 2026): todo apagado de fábrica, uno por pieza.
    'oferta_diaria': 'usar_oferta_diaria',
    'insignias': 'usar_insignias',
    'vende_rapido': 'usar_vende_rapido',
    'promos': 'usar_promos',
    'popup_salida': 'usar_popup_salida',
    'recordatorio': 'usar_recordatorio',
    'postcompra': 'usar_postcompra',
    'mi_cuenta': 'usar_mi_cuenta',
}


class DcasaImpulso(models.Model):
    _name = 'dcasa.impulso'
    _description = 'Tienda de impulso (ajustes del sitio)'
    _inherit = ['mail.thread']
    _rec_name = 'website_id'

    def _compute_display_name(self):
        # Lo que sale en la pestaña del navegador y en la ruta de pantallas: el nombre de la pantalla, no el del sitio.
        for registro in self:
            registro.display_name = self.env._('Tienda de impulso')

    website_id = fields.Many2one('website', 'Sitio', required=True, ondelete='cascade', index=True,
                                 default=lambda self: self.env['website'].get_current_website())
    activo = fields.Boolean(
        'Tienda de impulso encendida', default=False, tracking=True,
        help='Interruptor general. Apagado, el sitio se ve como siempre, aunque los componentes de abajo estén '
            'marcados.')

    # --- Anuncios ----------------------------------------------------------------------------------------------
    usar_anuncios = fields.Boolean('Barra de anuncios', tracking=True)
    anuncio_ids = fields.One2many('dcasa.impulso.anuncio', 'impulso_id', 'Anuncios')

    # --- Portada -----------------------------------------------------------------------------------------------
    usar_portada = fields.Boolean('Portada de impulso', tracking=True,
                                  help='Agrega arriba de la portada las secciones de abajo que estén marcadas.')
    usar_banners = fields.Boolean('Banners promocionales', tracking=True)
    banner_ids = fields.One2many('dcasa.impulso.banner', 'impulso_id', 'Banners')
    usar_chips = fields.Boolean('Categorías con íconos', tracking=True)
    usar_relampago = fields.Boolean('Ofertas relámpago (con cuenta regresiva)', tracking=True,
                                    help='Solo con una campaña activa que tenga fecha de fin y productos con precio de '
                                        'oferta.')
    mostrar_progreso = fields.Boolean(
        'Barra «% vendido» en las ofertas relámpago', tracking=True,
        help='Sale solo en productos con inventario controlado y ventas confirmadas desde que empezó la campaña. '
             'Nunca muestra cuántas unidades quedan. Si el inventario no es confiable, déjala apagada.')
    usar_mas_vendidos = fields.Boolean('Lo más vendido', tracking=True)
    dias_mas_vendidos = fields.Integer('Días que mira «Lo más vendido»', default=90)
    usar_nuevos = fields.Boolean('Nuevos', tracking=True)
    dias_nuevos = fields.Integer('Días que un producto cuenta como nuevo', default=30)
    usar_combos = fields.Boolean('Combos', tracking=True,
                                 help='Productos de tipo Combo de Odoo, con el ahorro frente a comprar las piezas '
                                     'sueltas.')
    max_por_seccion = fields.Integer('Tarjetas por sección', default=8)

    # --- Tarjetas de producto -----------------------------------------------------------------------------------
    usar_tarjetas = fields.Boolean('Tarjetas con ahorro y estrellas', default=True, tracking=True,
                                   help='Precio tachado y «-%» solo si el precio de lista es mayor que el que cobra la '
                                        'tarifa; estrellas solo con opiniones publicadas.')
    sello_texto = fields.Char(
        'Sello de envío en las tarjetas', tracking=True, translate=True,
        help='Un texto corto que escribes tú y que sea cierto (por ejemplo «Entrega a domicilio»). Vacío = sin sello. '
             'Si defines un monto para envío gratis, ese sello sale solo.')

    # --- Ficha -------------------------------------------------------------------------------------------------
    usar_ficha = fields.Boolean('Ficha: «Te ahorras»', default=True, tracking=True)
    usar_volumen = fields.Boolean('Ficha: precios por cantidad', default=True, tracking=True,
                                  help='«Lleva 2 y ahorra…» solo si el producto tiene el precio por par o una regla '
                                       'de tarifa por cantidad.')
    usar_compra_rapida = fields.Boolean('Ficha: botón «Compra rápida»', tracking=True)
    usar_upsell_ficha = fields.Boolean('Ficha: «Completa tu pedido»', tracking=True)
    minimo_tambien = fields.Integer(
        'Pedidos mínimos para «También compraron»', default=5,
        help='«Los que compraron esto también compraron» sale solo si al menos esta cantidad de pedidos pagados lo '
             'respaldan. Con 0 no sale nunca.')
    usar_stock_bajo = fields.Boolean(
        'Ficha y tarjetas: «Quedan pocas»', tracking=True,
        help='Solo cuando el inventario real dice «pocas» (dcasa_base/disponibilidad.py). Nunca muestra la cifra. '
             'Déjalo apagado si el inventario no se mantiene al día.')
    usar_barra_movil = fields.Boolean('Barra inferior fija en el celular', tracking=True)

    # --- Carrito -----------------------------------------------------------------------------------------------
    usar_upsell_carrito = fields.Boolean('Carrito: «Completa tu pedido»', tracking=True)
    usar_resumen_carrito = fields.Boolean('Carrito: ahorro total y resumen', tracking=True)
    usar_envio_gratis = fields.Boolean('Barra de progreso hacia el envío gratis', tracking=True)
    envio_gratis_desde = fields.Float(
        'Envío gratis desde ($)', digits=(10, 2), tracking=True,
        help='La compra (sin ITBMS y sin el envío) tiene que pasar de este monto. 0 = no hay umbral y la barra no '
            'sale.')

    # --- Urgencia y compra por impulso (todo apagado de fábrica) ----------------------------------------------------
    usar_oferta_diaria = fields.Boolean(
        'Oferta del día', tracking=True,
        help='Cada día un producto (o varios) de tu lista baja de precio DE VERDAD hasta las 11:59 p. m. de Panamá y '
             'el reloj cuenta hasta ese momento. Al día siguiente vuelve su precio y entra el siguiente. Apagada de '
             'fábrica: la enciendes tú.')
    oferta_diaria_pct = fields.Float('Descuento de la oferta del día (%)', digits=(5, 1), default=10.0, tracking=True)
    oferta_diaria_cuantas = fields.Integer('Productos en oferta cada día', default=1)
    oferta_diaria_producto_ids = fields.Many2many(
        'product.template', 'dcasa_impulso_oferta_diaria_rel', 'impulso_id', 'producto_id',
        string='Productos que rotan', help='Entran uno a uno, día por día, en este orden de rotación. Solo los '
                                           'publicados; el que ya esté en otra rebaja vigente se salta.')
    usar_insignias = fields.Boolean(
        'Insignias: Oferta, Nuevo, Más vendido, Últimas unidades', tracking=True,
        help='Cada una sale solo con su dato real: Oferta (precio de lista mayor que el cobrado), Nuevo (creado en los '
             'últimos días configurados), Más vendido (ventas reales) y Últimas unidades (inventario confiable).')
    minimo_mas_vendido = fields.Integer(
        'Unidades vendidas para «Más vendido»', default=5,
        help='Un producto lleva «Más vendido» si está entre los más vendidos y suma al menos estas unidades en los '
            'días '
             'de «Lo más vendido». Con 0 nunca sale.')
    inventario_confiable = fields.Boolean(
        'Mi inventario está al día', tracking=True,
        help='Marca esta casilla solo si las existencias del sistema son de fiar. Sin ella, «Últimas unidades» no sale '
             'nunca, aunque esté encendida.')
    usar_vende_rapido = fields.Boolean(
        '«Se vende rápido» (con ventas reales)', tracking=True,
        help='Sale en un producto solo si se vendieron al menos las unidades de abajo en los días de abajo (pedidos '
             'confirmados de la tienda).')
    vende_rapido_unidades = fields.Integer('Unidades vendidas para «Se vende rápido»', default=5)
    vende_rapido_dias = fields.Integer('En cuántos días', default=7)
    usar_promos = fields.Boolean(
        'Promos «Lleva 3, paga 2» (y 2x1)', tracking=True,
        help='Reglas que tú defines abajo. El descuento lo calcula el sistema, se ve en el carrito y queda en el '
            'pedido '
             'y la factura como una línea.')
    promo_ids = fields.One2many('dcasa.impulso.promo', 'impulso_id', 'Promos')
    usar_popup_salida = fields.Boolean(
        'Aviso al salir (computadora)', tracking=True,
        help='Cuando alguien en computadora va a cerrar la pestaña, una vez por visita, le recuerda su carrito o una '
             'oferta que sigue vigente. Sin carrito ni oferta real, no sale.')
    usar_recordatorio = fields.Boolean(
        'Recordatorio de carrito en la página', tracking=True,
        help='A quien dejó productos en su carrito y sigue navegando, una barra le dice qué le espera. Solo datos '
            'de su '
             'carrito real.')
    recordatorio_minutos = fields.Integer('Minutos sin tocar el carrito antes de recordar', default=5)
    usar_postcompra = fields.Boolean(
        'Oferta de un clic tras la compra', tracking=True,
        help='En la pantalla de «Gracias por tu compra», complementos de lo que compró, para sumarlos con un clic '
            'en un '
             'pedido nuevo que ya trae su dirección.')
    usar_mi_cuenta = fields.Boolean(
        'Mi cuenta: ofertas y puntos', tracking=True,
        help='En el inicio de Mi cuenta, las ofertas que están vigentes y los puntos del socio (solo si el programa '
             'de puntos ya tiene sus cifras).')

    _sitio_unico = models.Constraint('unique(website_id)', 'Cada sitio tiene una sola tienda de impulso.')

    @api.constrains('oferta_diaria_pct', 'oferta_diaria_cuantas', 'minimo_mas_vendido', 'vende_rapido_unidades',
                    'vende_rapido_dias', 'recordatorio_minutos')
    def _check_urgencia(self):
        for registro in self:
            if not 0 < registro.oferta_diaria_pct < 90:
                raise ValidationError(self.env._('El descuento de la oferta del día va de más de 0 a menos de 90 %.'))
            if not 1 <= registro.oferta_diaria_cuantas <= 6:
                raise ValidationError(self.env._('Los productos en oferta cada día van de 1 a 6.'))
            if (registro.minimo_mas_vendido < 0 or registro.vende_rapido_unidades < 1
                    or not 1 <= registro.vende_rapido_dias <= 90):
                raise ValidationError(self.env._(
                    'Revisa los números de «Más vendido» y «Se vende rápido» (días de 1 a 90, al menos 1 unidad).'))
            if not 1 <= registro.recordatorio_minutos <= 1440:
                raise ValidationError(self.env._('Los minutos del recordatorio van de 1 a 1440.'))

    @api.constrains('envio_gratis_desde', 'dias_mas_vendidos', 'dias_nuevos', 'max_por_seccion', 'minimo_tambien')
    def _check_numeros(self):
        for registro in self:
            if registro.envio_gratis_desde < 0 or registro.minimo_tambien < 0:
                raise ValidationError(self.env._('El monto y el mínimo de pedidos no pueden ser negativos.'))
            if not (1 <= registro.dias_mas_vendidos <= 730 and 1 <= registro.dias_nuevos <= 365):
                raise ValidationError(self.env._('Los días de «Lo más vendido» van de 1 a 730 y los de «Nuevos» de 1 '
                    'a 365.'))
            if not 2 <= registro.max_por_seccion <= 24:
                raise ValidationError(self.env._('Las tarjetas por sección van de 2 a 24.'))

    # --- Aviso al borde (si dcasa_tienda_borde está instalado: la página guardada se vuelve a armar) ---------------
    def _avisar_borde(self):
        if 'dcasa.tienda.pendiente' in self.env:
            self.env['dcasa.tienda.pendiente']._dcasa_marcar([0], 'tienda de impulso')

    @api.model_create_multi
    def create(self, vals_list):
        registros = super().create(vals_list)
        registros._avisar_borde()
        return registros

    def write(self, vals):
        resultado = super().write(vals)
        self._avisar_borde()
        if {'activo', 'usar_oferta_diaria', 'oferta_diaria_pct', 'oferta_diaria_cuantas',
                'oferta_diaria_producto_ids'} & set(vals):
            self._oferta_diaria_sincronizar()
        return resultado

    def unlink(self):
        self._avisar_borde()
        self._oferta_diaria_apagar()
        return super().unlink()

    @api.model
    def action_abrir(self):
        """El menú: abre el ajuste del sitio actual (lo crea apagado si no existe)."""
        sitio = self.env['website'].get_current_website()
        registro = self.search([('website_id', '=', sitio.id)], limit=1) or self.create({'website_id': sitio.id})
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Tienda de impulso'), 'res_model': self._name,
            'res_id': registro.id, 'view_mode': 'form', 'target': 'current',
        }


class DcasaImpulsoAnuncio(models.Model):
    _name = 'dcasa.impulso.anuncio'
    _description = 'Anuncio de la barra superior'
    _order = 'sequence, id'

    impulso_id = fields.Many2one('dcasa.impulso', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    activo = fields.Boolean('Activo', default=True)
    tipo = fields.Selection([
        ('texto', 'Un texto mío'),
        ('campana', 'La campaña vigente (nombre y su fecha de fin real)'),
        ('envio', 'Envío gratis desde el monto configurado'),
    ], 'De dónde sale', required=True, default='texto')
    texto = fields.Char('Texto', translate=True, help='Solo para «Un texto mío». Escribe solo lo que sea cierto.')
    enlace = fields.Char('Enlace', help='Opcional. Una dirección del sitio, como /shop o /promociones.')
    fin = fields.Datetime(
        'Termina el (hora de Panamá)', help='Solo para «Un texto mío»: pasada esta fecha el anuncio desaparece solo y, '
                                            'mientras tanto, muestra la cuenta regresiva hasta ella. Vacío = sin '
                                                'reloj.')
    con_reloj = fields.Boolean('Mostrar cuenta regresiva', default=True,
                               help='En la campaña, hasta su fecha de fin real. Sin fecha de fin no hay reloj.')

    @api.constrains('enlace')
    def _check_enlace(self):
        for anuncio in self:
            if anuncio.enlace and (not anuncio.enlace.startswith('/') or anuncio.enlace.startswith(('//', '/\\'))):
                raise ValidationError(self.env._('El enlace debe ser una dirección del sitio, como /shop.'))

    def _avisar(self):
        self.impulso_id._avisar_borde()

    @api.model_create_multi
    def create(self, vals_list):
        registros = super().create(vals_list)
        registros._avisar()
        return registros

    def write(self, vals):
        resultado = super().write(vals)
        self._avisar()
        return resultado


class DcasaImpulsoBanner(models.Model):
    _name = 'dcasa.impulso.banner'
    _description = 'Banner promocional de la portada'
    _order = 'sequence, id'

    impulso_id = fields.Many2one('dcasa.impulso', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    activo = fields.Boolean('Activo', default=True)
    titulo = fields.Char('Título', required=True, translate=True)
    subtitulo = fields.Char('Subtítulo', translate=True)
    boton = fields.Char('Texto del botón', translate=True, default='Ver más')
    enlace = fields.Char('Enlace', required=True, default='/shop')
    estilo = fields.Selection([('marino', 'Azul marino'), ('dorado', 'Dorado'), ('claro', 'Dorado claro')],
                              'Estilo', required=True, default='marino')
    imagen = fields.Image('Imagen (opcional)', max_width=1600, max_height=900)
    desde = fields.Date('Desde')
    hasta = fields.Date('Hasta (último día)', help='Pasado este día el banner desaparece solo. Vacío = sin fin.')

    @api.constrains('enlace')
    def _check_enlace(self):
        for banner in self:
            if not banner.enlace.startswith('/') or banner.enlace.startswith(('//', '/\\')):
                raise ValidationError(self.env._('El enlace debe ser una dirección del sitio, como /shop.'))

    @api.model_create_multi
    def create(self, vals_list):
        registros = super().create(vals_list)
        registros.impulso_id._avisar_borde()
        return registros

    def write(self, vals):
        resultado = super().write(vals)
        self.impulso_id._avisar_borde()
        return resultado
