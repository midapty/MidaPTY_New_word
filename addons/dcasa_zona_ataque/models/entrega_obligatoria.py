"""Envío o retiro OBLIGATORIO antes de cobrar o confirmar (aprobado por el dueño el 2026-12-19, punto 2 del plan «del
pago al chofer»). Extiende lo de PR #169 (``cotizacion_api._za_falta_como_se_entrega``): ya no basta con «tiene envío».

«Así ningún pedido se queda sin saber a dónde va.» Cuenta como «dicho» una de estas tres:

* **Retiro en la tienda** (el método de entrega de retiro de Bodega, ``dcasa_es_retiro``, u otro que no es a
  domicilio), si el negocio tiene tienda;
* **Sucursal de una transportista** (el método de la empresa de transporte de la tienda web, ``dcasa_transporte``) o
  **Mensajería** con su precio y la dirección de quien recibe;
* **A domicilio**: con el precio del envío en la cotización (el de la tabla o, si el lugar no tiene tarifa, el que puso
  una persona) **y** a dónde va. En la Zona, la UBICACIÓN EXACTA confirmada (el punto en el mapa, ``dcasa_ubicacion``):
  la zona sola no basta para el chofer. En las ventas de las vendedoras y las de Juan vale también la dirección
  escrita, y hace falta el celular de quien recibe.

Interruptores (Ajustes de Seguimiento de ventas › «Envío o retiro obligatorio»):

* ``envio_obligatorio_zona`` (ENCENDIDO de fábrica): la Zona no manda el comprobante a Caja sin eso (Caja confirma la
  venta al validar el comprobante). El **enlace de pago** ya no depende del envío (el dueño, 2026-12-20): solo pide
  decir si es envío o retiro, con un toque (``enlace_pago.py``); la zona, el precio del envío y el punto no lo frenan.
* ``envio_obligatorio_ventas``: una vendedora no confirma una venta suya (origen «Vendedora») sin eso.
* ``envio_obligatorio_juan``: nadie confirma a mano una cotización de Juan (origen «Chatbot») sin eso.

Los dos últimos los enciende el arranque UNA vez si el negocio lo pide (``DCASA_ENVIO_OBLIGATORIO=1`` en
``docker/negocio.env``: el dueño, 2026-12-23), junto con «Envío en el chat para las vendedoras», que es donde se llena:
``_dcasa_aplicar_envio_obligatorio``. Lo que Gerencia cambie después se respeta.

Lo que nunca se frena: un pedido con un pago en marcha o hecho (la pasarela confirma después de cobrar: un pago nunca
falla por esto, igual que los apartados), el pedido de un cambio de producto y las compras de la tienda web (tienen sus
propias reglas en el paso de entrega, ``dcasa_ubicacion/models/flete.py``). Sin tienda física no hay retiro que escoger:
la regla vale igual, con las otras formas.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

# Lo que falta, en una palabra (para la pantalla y las pruebas).
FALTA_DECIR = 'sin_decir'          # ni retiro, ni sucursal, ni envío
FALTA_ENVIO = 'sin_envio'          # va a domicilio pero sin la zona ni el precio del envío
FALTA_PUNTO = 'sin_punto'          # tiene la zona y el precio, pero no la ubicación exacta confirmada
FALTA_TARIFA = 'sin_tarifa'        # va por mensajería y una persona todavía no le puso el precio
FALTA_DIRECCION = 'sin_direccion'  # se le lleva y no hay ni dirección escrita ni ubicación
FALTA_CELULAR = 'sin_celular'      # se le manda y no hay a quién llamar
CANALES = ('zona', 'ventas', 'juan')
# Ya se encendió una vez lo que pide el negocio (``docker/negocio.env``): lo que Gerencia cambie después no se pisa.
PARAMETRO_ENVIO_OBLIGATORIO = 'dcasa_zona_ataque.envio_obligatorio_puesto'


class ZaAjustesEntregaObligatoria(models.Model):
    _inherit = 'dcasa.za.ajustes'

    envio_obligatorio_zona = fields.Boolean(
        'Zona: envío o retiro obligatorio', default=True, tracking=True,
        help='La Zona no manda el comprobante a Caja de una venta que no dice cómo se entrega: «Retira en la tienda», '
             '«Sucursal de transporte» o a domicilio con su zona, el precio del envío y la ubicación exacta del '
             'cliente '
             '(la zona sola no basta). El enlace de pago solo pide decir si es envío o retiro. Encendido de fábrica.')
    envio_obligatorio_ventas = fields.Boolean(
        'Ventas: envío o retiro obligatorio', default=False, tracking=True,
        help='Las ventas de las vendedoras no se confirman sin decir cómo se entregan, con los datos de quien recibe y '
             'el precio del envío.')
    envio_obligatorio_juan = fields.Boolean(
        'Juan: envío o retiro obligatorio', default=False, tracking=True,
        help='Lo mismo para las cotizaciones que arma Juan: no se confirman a mano sin decir cómo se entregan (un pago '
             'en línea nunca se frena).')

    @api.private
    def envio_obligatorio(self, canal):
        """¿El interruptor de ``canal`` (``zona``, ``ventas`` o ``juan``) está encendido?"""
        self.ensure_one()
        return canal in CANALES and bool(self.sudo()[f'envio_obligatorio_{canal}'])

    @api.private
    @api.model
    def _dcasa_aplicar_envio_obligatorio(self):
        """Enciende UNA sola vez que las vendedoras digan cómo se entrega cada venta, y «🚚 Envío» en sus chats, que es
        donde lo llenan. De paso, «Pagos por validar» en el Inicio de Caja (el dueño lo pidió el mismo
        día). Si ya se hizo, no toca nada. Devuelve si lo encendió (para el registro del arranque)."""
        parametros = self.env['ir.config_parameter'].sudo()
        if parametros.get_param(PARAMETRO_ENVIO_OBLIGATORIO) == '1':
            return False
        parametros.set_param(PARAMETRO_ENVIO_OBLIGATORIO, '1')
        self.obtener().sudo().write({'envio_obligatorio_zona': True, 'envio_obligatorio_ventas': True,
                                     'envio_obligatorio_juan': True, 'envio_vendedoras': True,
                                     'pagos_inicio_activo': True})
        return True


class SaleOrderEntregaObligatoria(models.Model):
    _inherit = 'sale.order'

    @api.model_create_multi
    def create(self, vals_list):
        ordenes = super().create(vals_list)
        if any(self._dcasa_dice_que_es_web(vals) for vals in vals_list):
            ordenes._dcasa_exigir_origen_de_verdad()
        return ordenes

    def write(self, vals):
        dice_web = self._dcasa_dice_que_es_web(vals)
        eran_web = self.filtered(lambda o: o._dcasa_canal_de_entrega() == 'web') if dice_web else self.browse()
        resultado = super().write(vals)
        if dice_web:
            (self - eran_web)._dcasa_exigir_origen_de_verdad()
        return resultado

    @api.model
    @api.private
    def _dcasa_dice_que_es_web(self, vals):
        return bool(vals.get('website_id')) or vals.get('dcasa_origen') == 'web'

    @api.private
    def _dcasa_exigir_origen_de_verdad(self):
        """Solo la tienda en línea (que trabaja con ``sudo``) marca una venta como «de la web»: si una vendedora
        pudiera, se saltaría decir cómo se entrega. Gerencia sí puede corregirlo."""
        if self.env.su or not self.env.user._is_internal() \
                or self.env.user.has_group('sales_team.group_sale_manager') \
                or not self.env['dcasa.za.ajustes'].sudo().obtener().envio_obligatorio('ventas'):
            return
        if self.filtered(lambda o: o._dcasa_canal_de_entrega() == 'web'):
            raise UserError(self.env._('Una venta tuya no puede quedar como hecha en la tienda en línea. Pídele a '
                                       'Gerencia que lo corrija si de verdad se hizo ahí.'))

    @api.private
    def _dcasa_canal_de_entrega(self):
        """De quién es la venta para esta regla: ``zona``, ``juan`` (la armó el chatbot), ``web`` (tienda en línea:
        tiene sus propias reglas) o ``ventas`` (una vendedora)."""
        self.ensure_one()
        orden = self.sudo()
        if orden.dcasa_za_caso_id or orden.dcasa_za_armada or orden.dcasa_origen == 'zona':
            return 'zona'
        if orden.dcasa_origen == 'chatbot':
            return 'juan'
        if orden.website_id or orden.dcasa_origen == 'web':
            return 'web'
        return 'ventas'

    @api.private
    def _dcasa_destino_de_entrega(self):
        """La dirección a la que va (la de entrega de la venta, o el cliente)."""
        self.ensure_one()
        orden = self.sudo()
        return orden.partner_shipping_id or orden.partner_id

    @api.private
    def _dcasa_como_se_entrega(self, canal=None):
        """Cómo se entrega y qué le falta: ``{opcion, falta, zona, tiene_punto, punto_confirmado}``. ``canal``: con las
        reglas de quién (``ventas`` y ``juan`` aceptan la dirección escrita y piden el celular); sin él, las de la Zona.

        ``opcion``: ``retiro``, ``transporte``, ``mensajeria``, ``domicilio`` o ``''``. ``falta``: ``''`` (está dicho) o
        ``sin_decir``, ``sin_envio``, ``sin_punto``, ``sin_tarifa``, ``sin_direccion`` o ``sin_celular``. ``zona``: el
        lugar del envío sumado."""
        self.ensure_one()
        orden = self.sudo()
        # dcasa_ubicacion/models/flete.py: la misma regla del checkout; o ya dijo «A domicilio» y falta el envío.
        opcion = orden._dcasa_entrega_opcion() or ('domicilio' if orden.dcasa_za_a_domicilio else '')
        envios = orden.order_line.filtered(lambda linea: linea._dcasa_es_envio() and not linea.display_type)
        lugar = envios.dcasa_envio_lugar_id[:1]
        destino = orden._dcasa_destino_de_entrega()
        tiene_punto = bool(destino and destino._dcasa_ubic_punto())
        confiable = bool(destino and destino._dcasa_ubic_confiable())
        escrita = bool(destino and (destino.street or '').strip())
        de_vendedora = canal in ('ventas', 'juan')
        sin_celular = de_vendedora and not (destino.phone or orden.partner_id.phone)
        datos = {'opcion': opcion, 'falta': '', 'zona': lugar.display_name or orden.dcasa_envio_aparte or '',
                 'tiene_punto': tiene_punto, 'punto_confirmado': confiable,
                 'zona_del_punto': (destino.dcasa_ubic_zona or '') if destino else ''}
        if opcion == 'retiro':
            return datos
        if opcion == 'transporte':
            return {**datos, 'falta': FALTA_CELULAR if sin_celular else ''}
        if opcion == 'mensajeria':
            if orden._dcasa_mensajeria_por_confirmar():
                return {**datos, 'falta': FALTA_TARIFA}
            if not (escrita or tiene_punto):
                return {**datos, 'falta': FALTA_DIRECCION}
            return {**datos, 'falta': FALTA_CELULAR if sin_celular else ''}
        if opcion != 'domicilio':
            return {**datos, 'falta': FALTA_DECIR}
        cobrado = sum(envios.filtered(lambda linea: not linea.dcasa_promocion_envio_id).mapped('price_unit'))
        # Un lugar sin tarifa lleva el precio que le puso una persona: también está dicho.
        a_mano = any(linea._dcasa_envio_ajeno() and linea.price_unit > 0 for linea in envios)
        if not (lugar or a_mano) \
                or orden.currency_id.compare_amounts(cobrado, 0) <= 0 and not envios.dcasa_promocion_envio_id:
            return {**datos, 'falta': FALTA_ENVIO}
        if not confiable and not (de_vendedora and escrita):
            return {**datos, 'falta': FALTA_DIRECCION if de_vendedora else FALTA_PUNTO}
        return {**datos, 'falta': FALTA_CELULAR if sin_celular else ''}

    @api.private
    def _dcasa_texto_de_lo_que_falta(self, falta, zona=''):
        """La frase para la persona (sin el «antes de…», que pone cada puerta)."""
        self.ensure_one()
        if falta == FALTA_DECIR:
            return self.env._(
                'di cómo se entrega %(n)s: en «🚚 ¿Cómo se entrega?», arriba del chat del cliente, escoge %(formas)s.',
                n=self.name, formas=self._dcasa_formas_de_entrega_texto())
        if falta == FALTA_ENVIO:
            return self.env._(
                '%s va a domicilio pero no tiene la zona ni el precio del envío: en «🚚 Envío», «Calcular con su '
                'ubicación» y «Agregar a la cotización» (o cotiza el envío en «Cerrar venta»). Si su zona no tiene '
                'tarifa, ponle tú el precio en «🚚 ¿Cómo se entrega?».', self.name)
        if falta == FALTA_PUNTO:
            return self.env._(
                '%(n)s va a domicilio%(a)s, pero falta la ubicación exacta del cliente: la zona sola no basta para el '
                'chofer. En «🚚 Envío», toca «Pedir ubicación al cliente» o pega el enlace de Google Maps que te '
                'mandó.',
                n=self.name, a=self.env._(' a %s', zona) if zona else '')
        if falta == FALTA_DIRECCION:
            return self.env._(
                'falta a dónde se lleva %s: escribe la dirección en la ficha del cliente, o en «🚚 Envío» toca «Pedir '
                'ubicación al cliente».', self.name)
        if falta == FALTA_CELULAR:
            return self.env._('falta el celular de quien recibe %s: ponlo en la ficha del cliente.', self.name)
        if falta == FALTA_TARIFA:
            return self.env._('%s va por mensajería y no tiene precio: pónselo en «🚚 ¿Cómo se entrega?».', self.name)
        return ''

    @api.private
    def _dcasa_formas_de_entrega_texto(self):
        """Las formas de entrega que hay de verdad, para la frase («a domicilio, por mensajería o retiro»)."""
        self.ensure_one()
        formas = [self.env._('a domicilio')]
        if self.env['delivery.carrier']._dcasa_mensajeria_metodo():
            formas.append(self.env._('mensajería'))
        if self.sudo()._dcasa_transporte_metodo():
            formas.append(self.env._('sucursal de transporte'))
        if self.env['dcasa.za.caso']._za_metodo_retiro():
            formas.append(self.env._('retira en la tienda'))
        return self.env._(' o ').join([', '.join(formas[:-1]), formas[-1]] if len(formas) > 1 else formas)

    @api.private
    def _dcasa_falta_entrega(self, canal=None):
        """La frase de lo que falta para decir cómo se entrega, o ``''`` si está dicho o la regla no aplica a esta venta
        (su interruptor apagado o tienda web)."""
        self.ensure_one()
        canal = canal or self._dcasa_canal_de_entrega()
        if canal not in CANALES or not self.env['dcasa.za.ajustes'].obtener().envio_obligatorio(canal):
            return ''
        orden = self.sudo()
        if not orden._has_deliverable_products() and not orden.order_line.filtered(lambda ln: ln._dcasa_es_envio()):
            return ''      # solo servicios: no hay nada que entregar
        como = orden._dcasa_como_se_entrega(canal)
        return orden._dcasa_texto_de_lo_que_falta(como['falta'], como['zona']) if como['falta'] else ''

    def action_confirm(self):
        """Ventas y Juan (con su interruptor encendido): no se confirma sin decir cómo se entrega. La Zona se revisa en
        sus propias puertas (el comprobante a Caja; el enlace de pago solo pregunta si es envío o retiro); la tienda
        web, en su paso de entrega. Lo que ya trae un pago en marcha o hecho nunca se frena (un pago no falla por
        esto).

        Por Mensajería sin precio no se confirma ninguna, sin importar los interruptores: el envío quedaría sin cobrar.
        Solo pasa si ya se pagó en línea."""
        for orden in self:
            if orden._dcasa_mensajeria_por_confirmar() and not orden.sudo().transaction_ids.filtered(
                    lambda t: t.state in ('authorized', 'done')):
                raise UserError(self.env._('Antes de confirmar, %s',
                                           orden._dcasa_texto_de_lo_que_falta(FALTA_TARIFA)))
        for orden in self:
            canal = orden._dcasa_canal_de_entrega()
            if canal not in ('ventas', 'juan'):
                continue
            if 'dcasa_cambio_origen_id' in orden._fields and orden.sudo().dcasa_cambio_origen_id:
                continue       # el pedido de un cambio de producto (dcasa_sencillez): se hace en el momento
            # Solo se lee el estado del pago (la vendedora no ve las transacciones).
            if orden.sudo().transaction_ids.filtered(lambda t: t.state in ('pending', 'authorized', 'done')):
                continue
            falta = orden._dcasa_falta_entrega(canal)
            if falta:
                raise UserError(self.env._('Antes de confirmar, %s', falta))
        return super().action_confirm()
