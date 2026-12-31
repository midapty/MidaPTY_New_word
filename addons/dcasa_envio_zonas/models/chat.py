"""Juan y su enlace de pago, con las tarifas por provincia (2026-12-31).

Sin esto Juan solo miraba la calculadora de lugares: si no tiene tarifa aprobada, pasaba a una persona a todo el que
preguntaba por el envío, y quien marcaba su casa en el enlace de pago se quedaba sin poder pagar («se cotiza aparte»).

* Rige solo con el envío por provincia encendido y solo en lo que cobra Juan (``dcasa_zona_del_chat``): las ventas
  hechas a mano siguen igual. Lo que paga el cliente sale de la MISMA cuenta de la tienda web (``_dcasa_zona_precio``).
* El enlace pone solo el que menos le cuesta al cliente; al mismo precio, el reparto propio. El retiro en agencia no.
* Donde no hay tarifa, todo sigue como estaba (la calculadora o una persona).
* El chat de la tienda web (sin conversación) usa lo mismo, con lo que el visitante lleva en el carrito
  (``dcasa_zona_carrito``, ``controllers/juan.py``) y también con «Usar mi ubicación»."""
import re

from odoo import Command, api, fields, models
from odoo.addons.dcasa_envios.motor.texto import dinero
from odoo.addons.dcasa_ubicacion.models.herramientas import SIN_UBICACION
from odoo.addons.dcasa_ubicacion.motor import geo

from .cobro import MOTIVOS
from .tarifa import normal

A_DOMICILIO = ('propio', 'mensajeria')
MAX_LUGAR = 80
MAX_SIN_ENVIO = 3               # más productos sin el envío en el precio, y ya no se nombran: se pregunta cuál quiere
ANTES = re.compile(r'^(?:(?:soy|vivo|estoy|es|para|hasta|hacia|a|en|de|provincia|distrito|corregimiento) )+')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_zona_del_chat = fields.Boolean(
        'Envío por provincia desde el chat', readonly=True, copy=False,
        help='La cobra Juan con su enlace: el envío sale de las tarifas por provincia, como en la tienda web.')

    def _dcasa_zona_sitio(self):
        sitio = super()._dcasa_zona_sitio()
        if not sitio and self and (self.sudo().dcasa_zona_del_chat or self.env.context.get('dcasa_zona_chat')):
            return self._dcasa_zona_sitio_que_rige()
        return sitio

    def _dcasa_zona_destino(self):
        # El lugar que el cliente escribió en el chat, antes de tener una dirección.
        return self.env.context.get('dcasa_zona_donde') or super()._dcasa_zona_destino()

    def _dcasa_zona_opciones(self):
        """Quién se lo lleva a la casa y cuánto paga el cliente, del que menos cuesta al que más."""
        self.ensure_one()
        Carrier = self.env['delivery.carrier'].sudo()
        metodos = Carrier.search([('dcasa_por_cotizar', '=', True)], order='sequence, id', limit=1) | Carrier.search(
            [('dcasa_zona_mensajeria', '=', True), ('dcasa_zona_agencia', '=', False)], limit=1)
        opciones = [dict(zona, carrier=m) for m in metodos if (zona := self._dcasa_zona_precio(m))]
        return sorted(opciones, key=lambda o: (o['paga'], not o['carrier'].dcasa_por_cotizar))


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _dcasa_envio_ajeno(self):
        """El envío por provincia que puso el enlace de Juan no es de una persona: se cambia con la dirección."""
        return super()._dcasa_envio_ajeno() and not (
            self.order_id.dcasa_zona_del_chat and self.is_delivery and not self.dcasa_envio_a_mano)


class EnvioReglas(models.AbstractModel):
    _inherit = 'dcasa.envio.reglas'

    @api.private
    @api.model
    def _zona_puesta(self, orden):
        """¿Lleva su envío por provincia, al día?"""
        orden = orden.sudo()
        return bool(orden.dcasa_zona_del_chat and self._lineas_de_envio(orden) and orden.carrier_id
                    and orden._dcasa_zona_precio(orden.carrier_id) and not orden._dcasa_envio_que_falta())

    @api.private
    @api.model
    def _sumar_el_punto(self, orden, ficha):
        if not orden.dcasa_zona_del_chat:
            return super()._sumar_el_punto(orden, ficha)
        if orden.partner_shipping_id != ficha.sudo():
            orden.partner_shipping_id = ficha.sudo()
        opciones = orden._dcasa_zona_opciones()
        if not opciones:
            return super()._sumar_el_punto(orden, ficha)
        zona = opciones[0]
        self._lineas_de_envio(orden).unlink()
        orden.write({'dcasa_envio_aparte': False, 'dcasa_envio_aparte_visto': False,
                     'dcasa_za_a_domicilio': bool(zona['carrier'].dcasa_por_cotizar)})
        orden.set_delivery_line(zona['carrier'], zona['paga'])
        return {'estado': 'precio', 'agregado': True, 'frase': self.env._('Va a su casa: %s.', dinero(zona['paga']))}

    @api.private
    @api.model
    def _sin_tarifa(self, orden):
        return '' if self._zona_puesta(orden) else super()._sin_tarifa(orden)

    @api.private
    @api.model
    def _orden_como_dict(self, orden):
        datos = super()._orden_como_dict(orden)
        if self._zona_puesta(orden):
            datos['falta'] = ''
            if orden.currency_id.is_zero(sum(self._lineas_de_envio(orden).mapped('price_total'))):
                datos['precio_texto'] = self.env._('Ya va en el precio')
        return datos


class EnlaceDePago(models.AbstractModel):
    _inherit = 'dcasa.enlace.pago'

    @api.private
    @api.model
    def _faltantes(self, orden):
        # «Falta el precio de la mensajería»: el de la zona en $0 ya va en el precio de los productos.
        faltan = super()._faltantes(orden)
        if self.env['dcasa.envio.reglas']._zona_puesta(orden):
            faltan = [f for f in faltan if f[0] not in ('mensajeria', 'tarifa')]
        return faltan


class CompraEnlace(models.Model):
    _inherit = 'dcasa.compra.enlace'

    @api.private
    def _faltan(self):
        """Si cambió lo que lleva o la dirección, el envío de antes ya no vale: que marque su casa otra vez."""
        codigos, orden = super()._faltan(), self.sudo().orden_id
        if orden.dcasa_zona_del_chat and not orden.dcasa_envio_aparte \
                and not {'entrega', 'direccion', 'envio'} & set(codigos) and orden._dcasa_envio_que_falta() in MOTIVOS:
            codigos.append('envio')
        return codigos

    @api.private
    def _casa_marcada(self, casa):
        orden = self.sudo().orden_id
        if orden.dcasa_zona_del_chat and orden.carrier_id.dcasa_zona_mensajeria \
                and not orden._dcasa_envio_ya_resuelto():
            # Había salido por la mensajería: en la casa nueva se escoge otra vez.
            orden = self.env['dcasa.envio.reglas'].sudo()._tocable(orden)
            orden._dcasa_envio_lineas().unlink()
            orden.carrier_id = False
        return super()._casa_marcada(casa)


class BrianHerramientasZonasDeJuan(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _j_preparar_el_envio(self, conv, orden):
        """Antes de sacar el enlace: manda la tarifa por provincia; si ya marcó su casa en este chat, el envío se
        pone de una vez."""
        super()._j_preparar_el_envio(conv, orden)
        orden = orden.sudo()
        if orden.website_id or not orden._dcasa_zona_sitio_que_rige()._dcasa_zonas_rige():
            return
        if not orden.dcasa_zona_del_chat:
            orden.dcasa_zona_del_chat = True
        Reglas = self.env['dcasa.envio.reglas'].sudo()
        casa = orden._dcasa_destino_de_entrega() or orden.partner_shipping_id
        if Reglas._opcion(orden) in ('', 'domicilio', 'mensajeria') and not Reglas._zona_puesta(orden) \
                and not orden._dcasa_envio_ya_resuelto() and casa._dcasa_ubic_confiable() \
                and conv._dcasa_ubic_punto_de_este_chat(casa):
            orden._dcasa_envio_lineas().unlink()
            orden.carrier_id = False
            Reglas._decidir(orden, 'domicilio', ficha=casa, forzar=True)

    @api.model
    def _j_cotizar_envio(self, lugar=None, lugar_id=None, confirmada=False, destino=None):
        return self._j_envio_por_provincia(lugar, lugar_id, confirmada) or super()._j_cotizar_envio(
            lugar=lugar, lugar_id=lugar_id, confirmada=confirmada, destino=destino)

    @api.model
    def _j_envio_al_punto(self, zona):
        """«Usar mi ubicación» del chat de la tienda: lo mismo que por escrito, con la zona del punto (``geo``). Las
        coordenadas no llegan aquí."""
        respuesta = self._j_envio_por_provincia(None, None, False, punto=zona)
        return dict(respuesta, por_ubicacion=True) if respuesta else None

    @api.model
    def _j_envio_por_provincia(self, lugar, lugar_id, confirmada, punto=None):
        """La respuesta con las tarifas por provincia, o ``None`` si no rigen o no hay para ese lugar."""
        sitio = self.env['website'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
        if lugar_id is not None or not sitio._dcasa_zonas_rige() \
                or not self.env['dcasa.juan.ajustes'].obtener().cotizar_envios:
            return None
        conv = self._j_conversacion_opcional()
        if punto is not None:
            provincia, pregunta, nombre = self._j_provincia(punto['provincia']), None, geo.donde(punto)
            lugares = [p for p in (punto['corregimiento'], punto['distrito']) if p]
            nombre = nombre or provincia.name or ''
            no_vamos = self._j_punto_a_donde_no_vamos(provincia, lugares)
            if no_vamos:
                return no_vamos
        elif isinstance(lugar, str) and lugar.strip():
            nombre = ' '.join(lugar.split())[:MAX_LUGAR]
            provincia, lugares, pregunta = self._j_zona_de_un_texto(nombre)
        else:
            provincia, lugares, pregunta, nombre = self._j_zona_de_su_punto(conv, confirmada)
        if pregunta or not provincia:
            return pregunta
        donde = nombre if normal(provincia.name) in normal(nombre) else f'{nombre}, {provincia.name}'
        Tarifa = self.env['dcasa.envio.zona.tarifa']
        estados = [t.estado for s in A_DOMICILIO if (t := Tarifa._buscar(
            s, sitio.dcasa_zonas_origen, provincia, *lugares, todas=True))]
        if estados and set(estados) == {'no'}:
            return {'estado': 'sin_cobertura',
                    'frase_para_el_cliente': self.env._(
                        'Lo sentimos, por ahora no tenemos envío a %s. ¿Lo puedes recibir en otro lugar?', donde),
                    'instruccion': 'Dile la frase con amabilidad, sin ningún precio de envío. Si da otro lugar, '
                                   'vuelve a llamar.'}
        if 'si' not in estados:
            return None
        abiertas = self.env['sale.order'].sudo()
        if conv:
            abiertas |= self._j_cotizaciones_de_la_conversacion(conv) | self._j_abiertas_de_juan(conv)
        orden = abiertas if len(abiertas) == 1 else abiertas.browse()
        cuenta = orden or self._j_carrito_de_la_tienda(sitio)
        sin_envio = [] if cuenta else self._j_productos_sin_el_envio(sitio)
        paga, itbms = 0.0 if sin_envio is not None else None, False
        if cuenta:
            opciones = cuenta.with_context(
                dcasa_zona_chat=True, dcasa_zona_donde=(provincia, lugares))._dcasa_zona_opciones()
            if not opciones:
                return None
            paga, itbms = opciones[0]['paga'], cuenta._dcasa_envio_lleva_itbms()
        return self._j_respuesta_por_provincia(
            donde, [nombre, provincia.name, *lugares], orden, paga, itbms, sin_envio=sin_envio)

    @api.model
    def _j_punto_a_donde_no_vamos(self, provincia, lugares):
        """La disculpa si el punto cae donde la tienda no entrega («A dónde no vamos», si está instalado)."""
        if 'dcasa.envio.no.vamos' not in self.env:
            return None
        NoVamos = self.env['dcasa.envio.no.vamos'].sudo()
        donde = NoVamos._veta(provincia, *lugares)
        return {'estado': 'no_vamos', 'motivo': 'no_vamos', 'lugar': {'nombre': donde, 'zona': ''},
                'frase_para_el_cliente': NoVamos._frase(donde),
                'instruccion': 'La tienda no entrega ahí. Dile la frase con amabilidad, sin precio de envío y sin '
                               'mandarlo a una vendedora. Si da otro lugar, vuelve a llamar.'} if donde else None

    @api.model
    def _j_carrito_de_la_tienda(self, sitio):
        """Lo que el visitante de la web lleva en el carrito (o el producto que mira) como una venta en memoria, para
        sacar el envío con la misma cuenta del carrito. No se guarda nada."""
        cantidades = dict(self.env.context.get('dcasa_zona_carrito') or [])
        productos = self.env['product.product'].sudo().browse(cantidades).exists().filtered(
            lambda p: p.is_published and p.sale_ok)
        if not productos:
            return self.env['sale.order']
        return self.env['sale.order'].sudo().with_company(sitio.company_id).new({
            'website_id': sitio.id, 'company_id': sitio.company_id.id, 'partner_id': sitio.user_id.partner_id.id,
            'order_line': [Command.create({'product_id': p.id, 'product_uom_qty': cantidades[p.id]})
                           for p in productos]})

    @api.model
    def _j_zona_de_su_punto(self, conv, confirmada):
        """``(provincia, lugares, respuesta, nombre)`` de la ubicación que ya tenemos de este cliente."""
        nada = self.env['res.country.state']
        ficha = conv._dcasa_ubic_destino() if conv else None
        if not ficha:
            return nada, [], None, ''
        if not ficha._dcasa_ubic_punto():
            return nada, [], {'estado': 'sin_ubicacion', 'instruccion': SIN_UBICACION}, ''
        nombre = ficha._dcasa_ubic_donde() or ''
        if confirmada is True:
            conv._dcasa_ubic_confirmar_punto(ficha)
        elif not conv._dcasa_ubic_punto_de_este_chat(ficha):
            return nada, [], self._j_envio_confirmar_ubicacion(nombre), nombre
        lugares = [p for p in (ficha.dcasa_corregimiento, ficha.dcasa_distrito) if p]
        return self._j_provincia(ficha.dcasa_provincia), lugares, None, nombre or ficha.dcasa_provincia or ''

    @api.model
    def _j_respuesta_por_provincia(self, donde, nombres, orden, paga, itbms, sin_envio=None):
        en_la_tienda = 'dcasa_zona_carrito' in self.env.context
        if en_la_tienda:
            sigue = ' No lo mandes a una vendedora por el envío: lo ve en su carrito.'
        elif orden:
            sigue = (' Si quiere comprarlo, llama a enlace_de_pago: en esa página marca su casa y el envío queda '
                     'puesto solo. No llames a agregar_envio.')
        else:
            sigue = ' Si quiere comprar, arma la cotización con cotizar.'
        if paga is None:
            return {'estado': 'falta_producto',
                    'frase_para_el_cliente': self.env._(
                        'Sí llegamos a %s. ¿Qué producto quieres? Con eso te digo cuánto sale con tu envío.', donde),
                    'instruccion': 'No des ningún precio de envío todavía: depende del producto. Si ya sabes cuál '
                                   'quiere, ' + ('ofrécele ponerlo en el carrito: ahí sale su envío. No lo mandes a '
                                                 'una vendedora.' if en_la_tienda else
                                                 'arma la cotización con cotizar y vuelve a llamar.')}
        gratis = not paga
        frase = self.env._('Sí llegamos a %s. El envío ya va incluido en el precio: no pagas nada aparte.', donde) \
            if gratis else self.env._('El envío a %(donde)s cuesta %(paga)s%(itbms)s.', donde=donde, paga=dinero(paga),
                                      itbms=self.env._(' más ITBMS') if itbms else '')
        if sin_envio:
            frase = self.env._(
                'Sí llegamos a %(donde)s. El envío ya va incluido en el precio de nuestros productos, menos en: '
                '%(productos)s.', donde=donde, productos=', '.join(sin_envio))
        return {
            'estado': 'precio', 'lugar': {'nombre': donde, 'zona': ''}, 'frase_para_el_cliente': frase,
            'cotizacion': {'numero': orden.name} if orden else None,
            'instruccion': 'Dile la frase tal cual. No prometas el día de la entrega.' + sigue,
            'respaldo_envio': {'lugares': [{
                'nombres': list(dict.fromkeys(n for n in nombres if n)), 'normal': None if gratis else paga,
                'final': None, 'ahorro': None, 'gratis': gratis, 'condicional': False, 'minimo': None, 'compra': None,
                'cargos': [], 'lleva_itbms': bool(itbms)}], 'total': None},
        }

    @api.model
    def _j_productos_sin_el_envio(self, sitio):
        """Sin cotización ni carrito no se sabe el producto: los nombres de los que no traen el envío en el precio, para
        decir «ya va incluido, menos en…». ``None`` si son muchos o si el cliente podría pagar una diferencia."""
        if sitio.dcasa_zonas_modo != 'incluido' or not sitio.dcasa_zonas_sin_diferencia:
            return None
        Plantilla = self.env['product.template'].sudo()
        a_la_venta = [('sale_ok', '=', True), ('is_published', '=', True), ('type', '!=', 'service')]
        sin_envio = Plantilla.search(
            a_la_venta + ['|', ('dcasa_envio_parte', '<=', 0), ('dcasa_envio_quitado', '>', 0)],
            limit=MAX_SIN_ENVIO + 1)
        if len(sin_envio) > MAX_SIN_ENVIO or len(sin_envio) >= Plantilla.search_count(a_la_venta):
            return None
        return sin_envio.mapped('name')

    @api.model
    def _j_provincia(self, nombre):
        return self.env.ref('base.pa').sudo().state_ids.filtered(
            lambda e: normal(nombre) and normal(e.name) == normal(nombre))[:1]

    @api.model
    def _j_zona_de_un_texto(self, texto):
        """``(provincia, lugares, None)`` de lo que escribió el cliente («David, Chiriquí»; «Santiago de Veraguas»), o
        la pregunta que falta. Nunca adivina la provincia."""
        partes = [ANTES.sub('', normal(p)) for p in re.split(r'[,;/()\n]', texto)]
        partes = [p for p in partes if p]
        if len(partes) > 1 and partes[-1] == 'panama':
            # «David, Panamá»: puede ser el país. Solo es la provincia si el lugar no es de otra.
            provincia, lugares, _pregunta = self._j_zona_de_un_texto(', '.join(partes[:-1]))
            if provincia:
                return provincia, lugares, None
        provincia, lugares = self._j_provincia_dicha(partes)
        if not provincia and lugares:
            provincia = self.env['dcasa.envio.zona.tarifa'].sudo().search([('distrito_llave', 'in', lugares)]).state_id
            if not provincia:
                provincia, lugares = self._j_zona_de_una_barriada(texto, lugares)
        if len(provincia) == 1 or not lugares:
            return provincia, lugares, None
        return provincia.browse(), lugares, {
            'estado': 'falta_provincia',
            'frase_para_el_cliente': self.env._('¿En qué provincia queda %s?', texto),
            'instruccion': 'Pregúntale la provincia y vuelve a llamar con «lugar, provincia». No des ningún precio.'}

    @api.model
    def _j_provincia_dicha(self, partes):
        """La provincia que escribió y los lugares que quedan."""
        # La más larga primero: «Arraiján Panamá Oeste» no es Panamá.
        estados = self.env.ref('base.pa').sudo().state_ids.sorted(lambda e: -len(e.name))
        for parte in reversed(partes):
            for estado in estados:
                nombre = normal(estado.name)
                cola = re.fullmatch(rf'(?:(.+?) (?:(?:de|en) )?)?{re.escape(nombre)}', parte)
                if cola:
                    return estado, [p for p in (cola[1] if q == parte else q for q in partes) if p]
        return estados.browse(), partes

    @api.model
    def _j_zona_de_una_barriada(self, texto, lugares):
        """La tabla de lugares sabe en qué distrito y provincia queda una barriada, si todas las que se llaman así son
        de la misma provincia."""
        nada = self.env['res.country.state']
        tabla = self.env['dcasa.envio.lugar'].sudo().buscar_para_cotizar(texto, limite=200)
        filas = [t for t in tabla['resultados'] if normal(t['nombre']) in lugares] or tabla['resultados']
        if len({t['prov'] for t in filas}) != 1:
            return nada, lugares
        for campo in ('corr', 'dist'):
            valores = {t[campo] for t in filas if t[campo]}
            if len(valores) == 1:
                lugares = [*lugares, *valores]
        return self._j_provincia(filas[0]['prov']), lugares
