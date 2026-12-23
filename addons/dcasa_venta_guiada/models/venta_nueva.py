# ruff: noqa: E501
"""«Nueva venta»: una pantalla guiada para armar una venta de principio a fin (cliente, productos con su variante, entrega y
cobro) con la vista previa del total: productos, envío e ITBMS por separado.

No duplica nada: al terminar crea el pedido de siempre (``sale.order``) con las mismas líneas, el mismo envío
(``set_delivery_line`` y la calculadora de ``dcasa_envios``) y, si se pide, lo confirma, lo factura y lo cobra con los
mismos botones de ``dcasa_pedidos`` y el asistente «Cobrar» (``cobro_rapido.py``). Todo corre como la persona que
pulsa (sin ``sudo``): los permisos de Vendedora y de Caja siguen mandando. Si un paso falla, no queda nada a medias.

La vista previa y el pedido salen de las mismas cifras: precio de la lista de precios del cliente, impuestos del
producto y posición fiscal del cliente. Una prueba compara el total de la vista previa con el del pedido creado.
"""
from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.addons.dcasa_abono_precio.models import calculo
from odoo.addons.dcasa_base.models.cobros import cantidad_tienda, monto_tienda
from odoo.addons.dcasa_socios.models import reglas as reglas_socios
from odoo.exceptions import UserError

ENTREGAS = [('retiro', 'Retira en la tienda'), ('domicilio', 'Entrega a domicilio')]
COBROS = [('despues', 'Todavía no cobrar'), ('ahora', 'Cobrar ahora')]


def limpiar_direccion(texto):
    """«Calle 50, Edificio Ejemplo, , Panamá  , » → «Calle 50, Edificio Ejemplo, Panamá»: sin comas sobrantes, sin
    espacios dobles y sin partes repetidas seguidas."""
    partes = []
    for trozo_crudo in (texto or '').replace('\n', ',').split(','):
        trozo = ' '.join(trozo_crudo.split())
        if trozo and (not partes or partes[-1].lower() != trozo.lower()):
            partes.append(trozo)
    return ', '.join(partes)


class VentaNueva(models.TransientModel):
    _name = 'dcasa.venta.nueva'
    _description = 'Nueva venta guiada'

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')

    # 1. Cliente
    partner_id = fields.Many2one('res.partner', 'Cliente', domain="[('type', '!=', 'private')]")
    cliente_nuevo = fields.Boolean('Es un cliente nuevo')
    cliente_nombre = fields.Char('Nombre del cliente')
    cliente_celular = fields.Char('Celular', help='8 números, como 6123-4567.')

    # 2. Productos
    linea_ids = fields.One2many('dcasa.venta.nueva.linea', 'venta_id', 'Productos')

    # 3. Entrega
    entrega = fields.Selection(ENTREGAS, string='¿Cómo se entrega?')
    lugar_id = fields.Many2one('dcasa.envio.lugar', 'Lugar de entrega',
                               help='Si lo eliges, el envío sale con el precio de la calculadora.')
    costo_envio = fields.Monetary('Costo del envío (si ya lo sabes)', currency_field='currency_id')
    direccion = fields.Char('Dirección de entrega')

    # 4. Cobro
    puede_cobrar = fields.Boolean(compute='_compute_puede_cobrar')
    cobro = fields.Selection(COBROS, string='¿Cobrar ahora?', default='despues', required=True)
    tipo_cobro = fields.Selection([('todo', 'Todo'), ('parcial', 'Solo un abono')], string='¿Cuánto paga?',
                                  default='todo')
    monto_cobro = fields.Monetary('Monto del abono', currency_field='currency_id')
    diario_id = fields.Many2one('account.journal', '¿Cómo paga el cliente?', domain="[('id', 'in', diarios_ids)]")
    diarios_ids = fields.Many2many('account.journal', compute='_compute_diarios')
    referencia = fields.Char('Referencia')

    # Más datos
    nota = fields.Text('Nota para el pedido')
    validez = fields.Date('La cotización vale hasta')

    # Lo que se calcula
    subtotal = fields.Monetary('Subtotal de productos', compute='_compute_vista', currency_field='currency_id')
    envio = fields.Monetary('Envío', compute='_compute_vista', currency_field='currency_id')
    impuestos = fields.Monetary('ITBMS', compute='_compute_vista', currency_field='currency_id')
    total = fields.Monetary('Total', compute='_compute_vista', currency_field='currency_id')
    abono_minimo = fields.Monetary('Abono mínimo de la tabla', compute='_compute_vista', currency_field='currency_id')
    vista_previa = fields.Html('Cómo queda', compute='_compute_vista', sanitize=False)
    faltan = fields.Html('Qué falta', compute='_compute_faltan', sanitize=False)
    hay_faltantes = fields.Boolean(compute='_compute_faltan')
    avisos_lineas = fields.Html('Existencias', compute='_compute_avisos_lineas', sanitize=False)
    hay_avisos_lineas = fields.Boolean(compute='_compute_avisos_lineas')

    # ------------------------------------------------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------------------------------------------------

    @api.depends_context('uid')
    def _compute_puede_cobrar(self):
        puede = self.env.user._dcasa_puede_cobrar()
        for venta in self:
            venta.puede_cobrar = puede

    @api.depends('company_id')
    def _compute_diarios(self):
        pasarela = self.env['payment.provider'].sudo().search([('code', '=', 'tilopay')]).journal_id
        for venta in self:
            venta.diarios_ids = self.env['account.journal'].search([
                ('type', 'in', ('cash', 'bank')), ('company_id', '=', venta.company_id.id),
                ('id', 'not in', pasarela.ids)])

    @api.onchange('partner_id')
    def _onchange_partner(self):
        if self.partner_id and not self.direccion:
            self.direccion = limpiar_direccion(self.partner_id._display_address(without_company=True)) or False

    def _precio_y_impuestos(self, producto, cantidad):
        """``(base sin ITBMS, ITBMS)`` de ``cantidad`` unidades: el precio de la lista del cliente y los impuestos del
        producto con la posición fiscal del cliente (lo mismo que calcula el pedido)."""
        self.ensure_one()
        lista = self.partner_id.property_product_pricelist or self.env['product.pricelist']
        if lista:
            precio = lista._get_product_price(producto, cantidad, currency=self.currency_id)
        else:
            precio = producto.lst_price
        impuestos = producto.taxes_id.filtered(lambda t: t.company_id == self.company_id)
        posicion = self.partner_id.property_account_position_id
        if posicion:
            impuestos = posicion.map_tax(impuestos)
        datos = impuestos.compute_all(precio, self.currency_id, cantidad, product=producto, partner=self.partner_id)
        return datos['total_excluded'], datos['total_included'] - datos['total_excluded']

    def _envio_y_su_impuesto(self):
        """``(envío sin ITBMS, ITBMS del envío)`` y si el costo queda por confirmar."""
        self.ensure_one()
        if self.entrega != 'domicilio':
            return 0.0, 0.0, False
        precio = self.lugar_id.precio_envio if self.lugar_id and not self.lugar_id.cotizar_aparte else self.costo_envio
        transportista = self._transportista('domicilio')
        impuestos = transportista.product_id.taxes_id.filtered(lambda t: t.company_id == self.company_id)
        if self.partner_id.property_account_position_id:
            impuestos = self.partner_id.property_account_position_id.map_tax(impuestos)
        datos = impuestos.compute_all(precio or 0.0, self.currency_id, 1.0)
        return datos['total_excluded'], datos['total_included'] - datos['total_excluded'], not precio

    def _transportista(self, tipo):
        self.ensure_one()
        Carrier = self.env['delivery.carrier']
        todos = Carrier.search([('company_id', 'in', (False, self.company_id.id))])
        if tipo == 'domicilio':
            return todos.filtered('dcasa_por_cotizar')[:1] or todos.filtered(
                lambda c: not c.dcasa_por_cotizar and c.fixed_price)[:1]
        # Un método que lleva el pedido a la casa (la mensajería por provincia) no es un retiro.
        return todos.filtered(lambda c: not c._dcasa_es_domicilio())[:1]

    @api.depends('linea_ids.product_id', 'linea_ids.cantidad', 'partner_id', 'entrega', 'lugar_id', 'costo_envio')
    def _compute_vista(self):
        for venta in self:
            sub = imp = 0.0
            for linea in venta.linea_ids.filtered(lambda ln: ln.product_id and ln.cantidad > 0):
                base, itbms = venta._precio_y_impuestos(linea.product_id, linea.cantidad)
                sub += base
                imp += itbms
            envio, itbms_envio, por_confirmar = venta._envio_y_su_impuesto()
            venta.subtotal, venta.envio, venta.impuestos = sub, envio, imp + itbms_envio
            venta.total = sub + envio + imp + itbms_envio
            venta.abono_minimo = venta._abono_de_la_tabla(sub, envio, venta.total)
            venta.vista_previa = venta._html_vista(por_confirmar)

    def _abono_de_la_tabla(self, sub, envio, total):
        """El abono mínimo que da la tabla de abonos para este carrito (solo se muestra). ``0`` si no hay."""
        self.ensure_one()
        tabla = self.env['dcasa.abono.reglas']._vigentes()
        if not tabla['activo'] or not total:
            return 0.0
        lineas = []
        for linea in self.linea_ids.filtered(lambda ln: ln.product_id and ln.cantidad > 0):
            base, _itbms = self._precio_y_impuestos(linea.product_id, linea.cantidad)
            lineas.append({'id': linea.id, 'nombre': linea.product_id.display_name, 'cantidad': linea.cantidad,
                           'subtotal': base})
        resultado = calculo.calcular(tabla['rangos'], lineas, total)
        return resultado['abono'] / 100.0 if resultado else 0.0

    def _html_vista(self, por_confirmar):
        self.ensure_one()
        _ = self.env._
        filas = [
            (_('Productos'), monto_tienda(self.env, self.subtotal), ''),
            (_('Envío'), (_('Por confirmar') if por_confirmar else monto_tienda(self.env, self.envio))
             if self.entrega == 'domicilio' else (_('Sin envío') if self.entrega else _('Falta elegir')), ''),
            (_('ITBMS'), monto_tienda(self.env, self.impuestos), ''),
        ]
        partes = Markup('').join(Markup('<div class="o_dcasa_vg_fila"><span>%s</span><b>%s</b></div>') % (f[0], f[1])
                                 for f in filas)
        partes += Markup('<div class="o_dcasa_vg_fila o_dcasa_vg_total"><span>%s</span><b>%s</b></div>') % (
            _('Total'), monto_tienda(self.env, self.total))
        partes += Markup('<p class="o_dcasa_vg_nota">%s</p>') % _(
            'La venta que cuenta para las cifras es la de productos (%s): el envío y el ITBMS van aparte.',
            monto_tienda(self.env, self.subtotal))
        if self.abono_minimo:
            partes += Markup('<p class="o_dcasa_vg_nota">%s</p>') % _(
                'Si el cliente reserva con abono, el mínimo de la tabla de abonos es %s.', monto_tienda(self.env, self.abono_minimo))
        return Markup('<div class="o_dcasa_vg_vista">%s</div>') % partes

    # ------------------------------------------------------------------------------------------------------------
    # Qué falta
    # ------------------------------------------------------------------------------------------------------------

    def _faltantes(self):
        """``(para guardar la cotización, para confirmar y seguir)``: listas de frases sencillas."""
        self.ensure_one()
        _ = self.env._
        cotizar = []
        if self.cliente_nuevo:
            if not (self.cliente_nombre or '').strip():
                cotizar.append(_('Escribe el nombre del cliente nuevo.'))
        elif not self.partner_id:
            cotizar.append(_('Elige el cliente (o marca «Es un cliente nuevo»).'))
        lineas = self.linea_ids.filtered('product_id')
        if not lineas:
            cotizar.append(_('Agrega al menos un producto.'))
        if self.linea_ids.filtered(lambda ln: ln.product_id and ln.cantidad <= 0):
            cotizar.append(_('Cada producto tiene que llevar una cantidad mayor que cero.'))
        confirmar = list(cotizar)
        if not self.entrega:
            confirmar.append(_('Elige cómo se entrega: retira en la tienda o entrega a domicilio.'))
        if self.entrega == 'domicilio' and not (self.direccion or '').strip():
            confirmar.append(_('Escribe la dirección de entrega.'))
        if self.cobro == 'ahora':
            if not self.diario_id:
                confirmar.append(_('Elige cómo paga el cliente (efectivo, Yappy, tarjeta o transferencia).'))
            if self.tipo_cobro == 'parcial' and self.monto_cobro <= 0:
                confirmar.append(_('Escribe cuánto deja de abono.'))
            if self.tipo_cobro == 'parcial' and self.total and self.currency_id.compare_amounts(
                    self.monto_cobro, self.total) >= 0:
                confirmar.append(_('El abono tiene que ser menor que el total (%s). Si paga todo, elige «Todo».',
                                   monto_tienda(self.env, self.total)))
        return cotizar, confirmar

    @api.depends('partner_id', 'cliente_nuevo', 'cliente_nombre', 'linea_ids.product_id', 'linea_ids.cantidad',
                 'entrega', 'direccion', 'cobro', 'diario_id', 'tipo_cobro', 'monto_cobro', 'total')
    def _compute_faltan(self):
        for venta in self:
            cotizar, confirmar = venta._faltantes()
            extra = [f for f in confirmar if f not in cotizar]
            venta.hay_faltantes = bool(confirmar)
            if not confirmar:
                venta.faltan = Markup('')
                continue
            _ = venta.env._
            html = Markup('')
            if cotizar:
                html += Markup('<p class="mb-1"><b>%s</b></p><ul>%s</ul>') % (
                    _('Para guardar la cotización falta:'), Markup('').join(Markup('<li>%s</li>') % f for f in cotizar))
            if extra:
                html += Markup('<p class="mb-1"><b>%s</b></p><ul>%s</ul>') % (
                    _('Para confirmar la venta falta:'), Markup('').join(Markup('<li>%s</li>') % f for f in extra))
            venta.faltan = html

    @api.depends('linea_ids.product_id', 'linea_ids.cantidad')
    def _compute_avisos_lineas(self):
        """Un aviso entero y legible debajo de los productos (la columna «Aviso» de la lista se corta en el celular)."""
        for venta in self:
            avisos = [(ln.product_id.with_context(display_default_code=False).display_name, ln.aviso) for ln in venta.linea_ids if ln.aviso]
            venta.hay_avisos_lineas = bool(avisos)
            venta.avisos_lineas = Markup('<ul class="mb-0 ps-3">%s</ul>') % Markup('').join(
                Markup('<li><b>%s</b>: %s</li>') % (nombre, aviso) for nombre, aviso in avisos) if avisos else Markup('')

    # ------------------------------------------------------------------------------------------------------------
    # Crear
    # ------------------------------------------------------------------------------------------------------------

    def _cliente(self):
        """El cliente de la venta; si es nuevo, se crea (o se reutiliza el que ya tiene ese celular)."""
        self.ensure_one()
        if not self.cliente_nuevo:
            return self.partner_id
        celular = (self.cliente_celular or '').strip()
        if celular:
            digitos = reglas_socios.celular_normal(celular)
            existente = self.env['res.partner'].search([('dcasa_telefono_digitos', '=', digitos)], limit=1) \
                if digitos else None
            if existente:
                return existente
        valores = {'name': self.cliente_nombre.strip(), 'customer_rank': 1}
        if celular:
            valores['phone'] = celular
        return self.env['res.partner'].create(valores)

    def _crear_pedido(self):
        """El pedido en borrador con sus líneas y su envío. Devuelve el pedido."""
        self.ensure_one()
        cotizar, _confirmar = self._faltantes()
        if cotizar:
            raise UserError(self.env._('Todavía no se puede crear: %s', ' '.join(cotizar)))
        cliente = self._cliente()
        if self.entrega == 'domicilio' and (self.direccion or '').strip() and not cliente.street:
            cliente.street = self.direccion.strip()
        valores = {
            'partner_id': cliente.id,
            'order_line': [Command.create({'product_id': ln.product_id.id, 'product_uom_qty': ln.cantidad})
                           for ln in self.linea_ids.filtered('product_id')],
        }
        if self.validez:
            valores['validity_date'] = self.validez
        if self.nota:
            valores['note'] = self.nota
        orden = self.env['sale.order'].create(valores)
        self._poner_entrega(orden)
        return orden

    def _poner_entrega(self, orden):
        self.ensure_one()
        if self.entrega == 'retiro':
            transportista = self._transportista('retiro')
            if transportista:
                orden.set_delivery_line(transportista, 0.0)
        elif self.entrega == 'domicilio':
            if self.lugar_id and not self.lugar_id.cotizar_aparte and self.lugar_id.precio_envio:
                resultado = orden._dcasa_envio_poner(self.lugar_id, self.lugar_id.precio_envio)
                if resultado.get('puesto'):
                    return
            transportista = self._transportista('domicilio')
            if transportista:
                orden.set_delivery_line(transportista, self.costo_envio or 0.0)
            if self.direccion and not (self.partner_id or orden.partner_id).street:
                orden.partner_id.street = self.direccion.strip()
            if self.direccion:
                orden.message_post(body=Markup('<p>%s %s</p>') % (self.env._('Dirección de entrega:'),
                                                                  escape(self.direccion)),
                                   subtype_xmlid='mail.mt_note')

    def _abrir(self, documento):
        return {'type': 'ir.actions.act_window', 'res_model': documento._name, 'res_id': documento.id,
                'view_mode': 'form', 'target': 'current'}

    def action_crear_cotizacion(self):
        """«Crear cotización»: guarda el pedido como cotización y lo abre."""
        self.ensure_one()
        return self._abrir(self._crear_pedido())

    def action_enviar_whatsapp(self):
        """«Enviar por WhatsApp»: guarda la cotización y abre WhatsApp con el mensaje listo (el mismo del botón de la
        cotización)."""
        self.ensure_one()
        orden = self._crear_pedido()
        return orden.action_dcasa_whatsapp()

    def _exigir_para_confirmar(self):
        self.ensure_one()
        _cotizar, confirmar = self._faltantes()
        if confirmar:
            raise UserError(self.env._('Todavía no se puede confirmar la venta:\n- %s', '\n- '.join(confirmar)))

    def _confirmar_y_facturar(self):
        """Pedido creado, confirmado y con la factura publicada. Devuelve ``(pedido, factura)``."""
        self._exigir_para_confirmar()
        orden = self._crear_pedido()
        orden.action_confirm()
        accion = orden.action_dcasa_crear_factura()
        factura = self.env['account.move'].browse(accion['res_id'])
        factura.action_post()
        return orden, factura

    def action_facturar(self):
        """«Confirmar y crear factura»: confirma el pedido y deja la factura publicada, lista para cobrar."""
        self.ensure_one()
        _orden, factura = self._confirmar_y_facturar()
        return self._abrir(factura)

    def action_cobrar(self):
        """«Cobrar»: confirma, factura y registra el pago, todo en un paso (solo Caja y Gerencia)."""
        self.ensure_one()
        if not self.env.user._dcasa_puede_cobrar():
            raise UserError(self.env._('Los cobros los registra Caja. Usa «Confirmar y crear factura» y pásale la '
                                       'factura a Caja.'))
        orden, factura = self._confirmar_y_facturar()
        cobro = self.env['dcasa.cobro.rapido'].with_context(default_move_id=factura.id, default_order_id=orden.id).create({
            'move_id': factura.id, 'order_id': orden.id, 'tipo': self.tipo_cobro or 'todo',
            'monto': self.monto_cobro if self.tipo_cobro == 'parcial' else factura.amount_residual,
            'diario_id': self.diario_id.id, 'referencia': self.referencia})
        cobro.action_cobrar()
        return self._abrir(orden)

    def _compute_display_name(self):
        # Sin campo «name», Odoo pintaba «modelo,id» en el título del formulario.
        for registro in self:
            registro.display_name = registro._description


class VentaNuevaLinea(models.TransientModel):
    _name = 'dcasa.venta.nueva.linea'
    _description = 'Producto de la nueva venta'

    venta_id = fields.Many2one('dcasa.venta.nueva', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='venta_id.currency_id')
    product_id = fields.Many2one('product.product', 'Producto', domain="[('sale_ok', '=', True)]")
    variante = fields.Char('Variante', compute='_compute_info')
    cantidad = fields.Float('Cantidad', default=1.0)
    disponible = fields.Float('En existencia', compute='_compute_info')
    precio = fields.Monetary('Precio unitario', compute='_compute_info', currency_field='currency_id')
    importe = fields.Monetary('Importe', compute='_compute_info', currency_field='currency_id')
    aviso = fields.Char('Aviso', compute='_compute_info')

    @api.depends('product_id', 'cantidad', 'venta_id.partner_id')
    def _compute_info(self):
        for linea in self:
            producto = linea.product_id
            linea.variante = producto.product_template_variant_value_ids._get_combination_name() if producto else ''
            linea.disponible = producto.qty_available if producto and producto.is_storable else 0.0
            if producto:
                base, _itbms = linea.venta_id._precio_y_impuestos(producto, linea.cantidad or 1.0)
                linea.importe = base
                linea.precio = base / (linea.cantidad or 1.0)
            else:
                linea.importe = linea.precio = 0.0
            linea.aviso = (
                self.env._('Solo hay %s en existencia.', cantidad_tienda(self.env, linea.disponible))
                if producto and producto.is_storable and linea.cantidad > linea.disponible else False)
