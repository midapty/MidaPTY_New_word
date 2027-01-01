"""El precio del envío por provincia en el paso de entrega de la tienda web (docs/ENVIO_POR_PROVINCIA.md).

* **Reparto propio**: la «Entrega a domicilio» de siempre (``dcasa_por_cotizar``). Con tarifa para la provincia del
  cliente da precio; sin ella sigue «Por cotizar».
* **Mensajería**: dos métodos aparte (``dcasa_zona_mensajeria``), a domicilio y con retiro en agencia
  (``dcasa_zona_agencia``). Cada uno solo sale si hay tarifa para el lugar; el retiro, además, si hay una
  agencia que se muestre (``dcasa.envio.agencia``). Se pagan antes, salvo a domicilio con el recaudo encendido
  (apagado de fábrica).

Lo que paga el cliente = la tarifa (más el cargo por gestión, en la mensajería) menos lo que ya trae
el precio de sus productos (nunca menos de cero).
"""
from odoo import api, fields, models
from odoo.addons.dcasa_envios.motor.texto import dinero

from .tarifa import normal


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    dcasa_zona_mensajeria = fields.Boolean(
        'Mensajería por provincia', readonly=True, copy=False,
        help='El método de la empresa de mensajería del «Envío por provincia» (Ajustes › Tienda en línea).')
    dcasa_zona_agencia = fields.Boolean('Retiro en la agencia de la mensajería', readonly=True, copy=False)

    @api.model
    def _dcasa_zonas_crear_mensajeria(self):
        """Los métodos de la mensajería, creados una sola vez (si ya existen, aunque estén archivados, no se tocan)."""
        Carrier = self.sudo().with_context(active_test=False)
        metodos = Carrier.search([('dcasa_zona_mensajeria', '=', True)])
        faltan = [agencia for agencia in (False, True) if agencia not in metodos.mapped('dcasa_zona_agencia')]
        if not faltan:
            return metodos
        domicilio = Carrier.search([('dcasa_por_cotizar', '=', True), ('product_id', '!=', False)],
                                   order='sequence, id', limit=1)
        if not domicilio:
            return metodos      # lo crea la configuración de la tienda; sin ella no hay a qué sumarle la mensajería
        valores = {'delivery_type': 'fixed', 'fixed_price': 0,
                   'product_id': domicilio.product_id.id, 'dcasa_zona_mensajeria': True, 'is_published': True,
                   'allow_cash_on_delivery': False, 'sequence': domicilio.sequence + 1}
        if 'dcasa_es_retiro' in Carrier._fields:
            valores['dcasa_es_retiro'] = False
        return metodos | Carrier.create([dict(
            valores, dcasa_zona_agencia=agencia, sequence=valores['sequence'] + agencia,
            name='Empresa de mensajería: retiro en agencia' if agencia else 'Empresa de mensajería')
            for agencia in faltan])

    def _dcasa_zona_servicio(self):
        if self.dcasa_zona_mensajeria:
            return 'agencia' if self.dcasa_zona_agencia else 'mensajeria'
        return 'propio' if self.dcasa_por_cotizar else ''

    def _is_available_for_order(self, order):
        disponible = super()._is_available_for_order(order)
        if disponible and self.dcasa_zona_mensajeria:
            return bool(order._dcasa_zona_precio(self))
        if disponible and self.dcasa_por_cotizar and order.sudo()._dcasa_zona_sitio()._dcasa_zonas_rige():
            # Sin tarifa para su lugar no se ofrece: quedaría «Por cotizar» en $0. Antes de saber su provincia, sí se
            # ve; y no se le quita a quien ya tiene un envío puesto por una persona o por el chat.
            return bool(not order._dcasa_zona_destino()[0] or order._dcasa_zona_tarifa(self)
                        or order._dcasa_envio_ya_resuelto())
        return disponible

    def fixed_rate_shipment(self, order):
        resultado = super().fixed_rate_shipment(order)
        zona = order._dcasa_zona_precio(self) if resultado.get('success') else None
        return dict(resultado, price=zona['paga']) if zona else resultado

    def _dcasa_sale_por_cotizar(self, orden):
        return super()._dcasa_sale_por_cotizar(orden) and not (orden and orden._dcasa_zona_precio(self))

    def _dcasa_nombre_en_la_tienda(self, orden):
        if orden and self.dcasa_zona_mensajeria:
            return orden._dcasa_zona_nombre(self)
        if orden and orden._dcasa_zona_precio(self):
            return self.env._('Entrega a domicilio con nuestros motorizados y choferes')
        return super()._dcasa_nombre_en_la_tienda(orden)


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _dcasa_es_retiro(self):
        # La mensajería en $0 (el envío ya venía en el precio) no es un «Retiro en tienda».
        return super()._dcasa_es_retiro() and not self.order_id.carrier_id.dcasa_zona_mensajeria


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    dcasa_zona_agencia_id = fields.Many2one(
        'dcasa.envio.agencia', 'Agencia donde retira', readonly=True, copy=False, ondelete='set null',
        help='La que escogió el cliente en la tienda web, si en su lugar hay varias.')

    def _dcasa_zona_sitio(self):
        """El sitio cuyas tarifas valen para esta venta: el de la compra web (los pedidos hechos a mano no llevan; los
        del chat de Juan, sí: ``chat.py``)."""
        return self.website_id

    def _dcasa_zona_destino(self):
        """``(provincia, lugares)`` de la dirección de entrega: la provincia que escogió el cliente o, si no escogió, la
        del punto que marcó en el mapa; y los nombres del lugar, del más preciso al más amplio."""
        self.ensure_one()
        destino = (self.partner_shipping_id or self.partner_id).sudo()
        provincia = destino.state_id.filtered(lambda e: e.country_id.code == 'PA')
        if not provincia and destino.dcasa_provincia:
            provincia = self.env.ref('base.pa').sudo().state_ids.filtered(
                lambda e: normal(e.name) == normal(destino.dcasa_provincia))[:1]
        # Un punto marcado en otra provincia no dice nada de esta dirección.
        en_el_mapa = not destino.dcasa_provincia or normal(destino.dcasa_provincia) == normal(provincia.name)
        lugares = (en_el_mapa and destino.dcasa_corregimiento, destino.city, en_el_mapa and destino.dcasa_distrito)
        return provincia, [lugar for lugar in lugares if lugar]

    def _dcasa_zona_nombre(self, carrier):
        empresa = self.sudo()._dcasa_zona_sitio()._dcasa_zonas_empresa()
        return self.env._('%s: retiro en agencia', empresa) if carrier.dcasa_zona_agencia else empresa

    def _dcasa_zona_incluido(self):
        """El envío que ya va dentro del precio de lo que lleva el carrito: por cada unidad que se entrega y se paga. Un
        combo cuenta una sola vez, y ninguna línea descuenta más de lo que el cliente paga por ella."""
        self.ensure_one()
        orden = self.sudo()
        lineas = orden.order_line.filtered(
            lambda ln: not ln.display_type and not ln.is_delivery and ln.product_id.type != 'service'
            and not ln.combo_item_id and ln.product_uom_qty > 0)
        return sum(min(ln.dcasa_envio_parte * ln.product_uom_qty,
                       max(sum((ln | ln.linked_line_ids).mapped('price_subtotal')), 0))
                   for ln in lineas)

    def _dcasa_zona_la_pone_la_tienda(self, diferencia, envio, tope):
        """¿La tienda pone esta ``diferencia``? Si es pequeña y a la compra le queda el margen mínimo después de pagar
        los productos y el ``envio`` completo. El tope y el margen son ajustes del sitio. Sin el costo
        de un producto no se sabe: la paga el cliente. No cuenta publicidad, empaque ni devoluciones."""
        self.ensure_one()
        orden = self.sudo().with_company(self.company_id)
        sitio = orden._dcasa_zona_sitio()
        if orden.currency_id.compare_amounts(diferencia, tope) > 0:
            return False
        lineas = orden.order_line.filtered(lambda ln: not ln.display_type and not ln.is_delivery)
        fisicas = lineas.filtered(lambda ln: ln.product_id.type == 'consu' and ln.product_uom_qty > 0)
        if not fisicas or any(ln.product_id.standard_price <= 0 for ln in fisicas):
            return False
        ventas = sum(lineas.mapped('price_subtotal'))
        costo = sum(ln.product_id.standard_price * ln.product_uom_id._compute_quantity(
            ln.product_uom_qty, ln.product_id.uom_id) for ln in fisicas)
        return ventas > 0 and orden.currency_id.compare_amounts(
            ventas - costo - envio, ventas * sitio.dcasa_zonas_margen / 100) >= 0

    def _dcasa_zona_agencias(self):
        """Las agencias que se muestran en el lugar de este cliente."""
        self.ensure_one()
        provincia, lugares = self._dcasa_zona_destino()
        return self.env['dcasa.envio.agencia']._del_lugar(provincia, lugares)

    def _dcasa_zona_agencia(self):
        """La agencia donde retira: la que escogió o, si en su lugar hay una sola, esa. Vacía si falta escoger."""
        self.ensure_one()
        escogida = self.sudo().dcasa_zona_agencia_id
        if escogida and self.state not in ('draft', 'sent'):
            return escogida         # ya comprado: aunque esa agencia deje de mostrarse
        agencias = self._dcasa_zona_agencias()
        return (agencias & escogida) or (agencias if len(agencias) == 1 else agencias.browse())

    def _dcasa_zona_tarifa(self, carrier, todas=False):
        """La tarifa que le toca a esta entrega (o vacía), rija o no el envío por provincia."""
        self.ensure_one()
        provincia, lugares = self._dcasa_zona_destino()
        if carrier.dcasa_zona_agencia:
            # Todas las de un lugar llevan la misma tarifa: el precio sale antes de escoger una.
            agencia = self._dcasa_zona_agencia() or self._dcasa_zona_agencias()[:1]
            lugares = [agencia.lugar] if agencia else []
            provincia = agencia.state_id        # sin agencia no hay retiro, aunque la provincia tenga tarifa
        return self.env['dcasa.envio.zona.tarifa']._buscar(
            carrier._dcasa_zona_servicio(), self.sudo()._dcasa_zona_sitio().dcasa_zonas_origen, provincia, *lugares,
            todas=todas)

    def _dcasa_zona_precio(self, carrier):
        """``{'tarifa', 'incluido', 'paga', 'lugar'}`` de ``carrier`` para esta compra web, o ``None`` si no rige o no
        hay tarifa para su provincia."""
        self.ensure_one()
        orden = self.sudo()
        servicio = carrier._dcasa_zona_servicio()
        if not servicio or not orden._dcasa_zona_sitio()._dcasa_zonas_rige():
            return None
        tarifa = orden._dcasa_zona_tarifa(carrier)
        if not tarifa:
            return None
        if servicio == 'propio' and orden._dcasa_envio_gratis_activo():
            # El pedido se ganó el envío gratis: lo cumple el reparto de la tienda; la mensajería sigue con su precio.
            return {'tarifa': tarifa.precio, 'incluido': 0.0, 'lugar': tarifa.state_id.name, 'paga': 0.0,
                    'gratis': True, 'dias': tarifa.dias}
        total = tarifa.precio + (orden._dcasa_zona_sitio().dcasa_zonas_cargo if carrier.dcasa_zona_mensajeria else 0.0)
        incluido = min(max(orden._dcasa_zona_incluido(), 0.0), total)
        paga = orden.currency_id.round(total - incluido)
        sitio = orden._dcasa_zona_sitio()
        if incluido and sitio.dcasa_zonas_modo == 'incluido' and sitio.dcasa_zonas_sin_diferencia:
            paga = 0.0
        tope = orden._dcasa_zona_sitio().dcasa_zonas_absorbe if carrier.dcasa_zona_mensajeria \
            else orden._dcasa_zona_sitio().dcasa_zonas_absorbe_propio
        if paga and incluido and orden._dcasa_zona_la_pone_la_tienda(paga, total, tope):
            paga = 0.0
        return {'tarifa': total, 'incluido': incluido, 'lugar': tarifa.state_id.name, 'paga': paga, 'gratis': False,
                'dias': tarifa.dias}

    def _dcasa_zona_textos(self, carrier, metodos):
        """Lo que lee el cliente bajo cada opción: la cuenta, si es la más económica y si se paga antes."""
        self.ensure_one()
        propio = self._dcasa_zona_precio(carrier)
        if not propio:
            return {}
        otros = [z['paga'] for z in (self._dcasa_zona_precio(m) for m in metodos - carrier) if z]
        if propio['gratis']:
            cuenta = self.env._('Tu pedido tiene envío gratis a %s.', propio['lugar'])
        elif not propio['paga']:
            cuenta = self.env._('El envío a %s ya va en el precio de tus productos.', propio['lugar'])
        elif propio['incluido']:
            cuenta = self.env._('Envío a %(lugar)s: %(tarifa)s. Tus productos ya traen %(incluido)s para el envío.',
                                lugar=propio['lugar'], tarifa=dinero(propio['tarifa']),
                                incluido=dinero(propio['incluido']))
        else:
            cuenta = self.env._('Envío a %s.', propio['lugar'])
        dias = propio['dias']
        # Al mismo precio, el marcado es el de la tienda: donde llegan los dos, los motorizados van primero.
        preferido = bool(otros) and carrier.dcasa_por_cotizar and propio['paga'] == min(otros)
        return {'cuenta': cuenta, 'preferido': preferido, 'viaje': self._dcasa_zona_viaje_texto(carrier),
                'corte': self._dcasa_zona_corte_texto(carrier),
                'dias': dias and (self.env._('Entrega: 1 día, aproximado.') if dias == 1
                                  else self.env._('Entrega: %s días, aproximado.', dias)),
                'recomendado': bool(otros) and propio['paga'] < min(otros),
                'pago_antes': carrier.dcasa_zona_mensajeria and (
                    carrier.dcasa_zona_agencia or not self.sudo()._dcasa_zona_sitio().dcasa_zonas_recaudo),
                'agencia': carrier.dcasa_zona_agencia and self._dcasa_zona_agencia_textos()}

    def _dcasa_zona_agencia_textos(self):
        """El retiro en agencia: dónde (o entre cuáles escoger) y la casilla obligatoria."""
        self.ensure_one()
        agencia, agencias = self._dcasa_zona_agencia(), self._dcasa_zona_agencias()
        return {'donde': agencia._como_llegar() if len(agencias) == 1 else '',
                'opciones': [{'id': a.id, 'texto': a._como_llegar(), 'elegida': a == agencia}
                             for a in agencias] if len(agencias) > 1 else [],
                'aceptada': bool(self.sudo().dcasa_flete_aceptado), 'casilla': self._dcasa_zona_casilla()}

    def _dcasa_zona_casilla(self):
        return self.env._('Entiendo que %s NO lo lleva a mi casa: lo retiro yo en su agencia.',
                          self.sudo()._dcasa_zona_sitio()._dcasa_zonas_empresa())

    def _dcasa_zona_escoger_agencia(self, agencia_id):
        """El cliente escoge la agencia en el paso de entrega. ``False`` si no es una de su lugar. El total no cambia:
        las de un mismo lugar cuestan igual."""
        self.ensure_one()
        orden = self.sudo()
        agencia = orden._dcasa_zona_agencias().filtered(lambda a: a.id == agencia_id)
        if not agencia or orden.state != 'draft':
            return False
        orden.dcasa_zona_agencia_id = agencia
        if orden.carrier_id.dcasa_zona_agencia:
            nombre = orden._dcasa_zona_nombre(orden.carrier_id)
            orden._dcasa_envio_lineas()[-1:].name = f'{nombre} ({agencia.name})'
        return True

    def _dcasa_zona_corte_texto(self, carrier):
        """Hasta qué hora se paga para que pueda llegar el mismo día. Dice las dos cosas, sin mirar el reloj ni el
        calendario: la página puede quedarse abierta y los feriados no están anotados."""
        hora = self.sudo()._dcasa_zona_sitio().dcasa_zonas_corte
        if not hora or not carrier.dcasa_por_cotizar or self._dcasa_zona_tarifa(carrier).viaje:
            return ''
        return self.env._('Si pagas antes de las %s, puede llegarte el mismo día. Después, al día siguiente. Los '
                          'feriados pueden atrasar la entrega.',
                          f'{(hora - 1) % 12 + 1}:00 {"p. m." if hora >= 12 else "a. m."}')

    def _dcasa_zona_viaje_texto(self, carrier):
        """Lo que se le dice al cliente de un lugar donde el reparto propio sale por viaje."""
        self.ensure_one()
        sitio = self.sudo()._dcasa_zona_sitio()
        if not carrier.dcasa_por_cotizar or not self._dcasa_zona_tarifa(carrier).viaje:
            return ''
        texto = self.env._('Sale cuando se juntan los pedidos de tu zona.')
        mensajeria = self.env['delivery.carrier'].sudo().search(
            [('dcasa_zona_mensajeria', '=', True), ('dcasa_zona_agencia', '=', False)], limit=1)
        horas = sitio.dcasa_zonas_viaje_horas
        if horas and mensajeria and self._dcasa_zona_precio(mensajeria):
            plazo = self.env._('1 día') if horas == 24 else self.env._('%s horas', horas)
            texto += ' ' + self.env._('Si en %(plazo)s no se juntan, puede ir por %(empresa)s, sin costo extra para '
                                      'ti. Si reservaste con abono, antes pagas lo que falta.', plazo=plazo,
                                      empresa=sitio._dcasa_zonas_empresa())
        return texto

    def _dcasa_zona_nadie_llega(self, metodos):
        """¿El cliente ya dijo dónde vive y ni el reparto propio ni la mensajería llegan? Se resuelve a mano."""
        self.ensure_one()
        return bool(self.sudo()._dcasa_zona_sitio()._dcasa_zonas_rige() and self._dcasa_zona_destino()[0]
                    and not (metodos or self.env['delivery.carrier']).filtered(lambda m: m._dcasa_zona_servicio()))

    def _dcasa_zona_sin_entrega(self):
        """¿A este carrito no se lo podemos llevar? Entonces no se le ofrece nada que suponga una entrega."""
        self.ensure_one()
        return self.state in ('draft', 'sent') and self._has_deliverable_products() \
            and self._dcasa_zona_nadie_llega(self._get_delivery_methods())

    def _cierre_sin_entrega(self):
        return super()._cierre_sin_entrega() or self._dcasa_zona_sin_entrega()

    def _dcasa_abono_estado(self):
        estado = super()._dcasa_abono_estado()
        if estado['ofrece'] and not estado['elegido'] and self._dcasa_zona_sin_entrega():
            estado = dict(estado, ofrece=False)     # no se reserva lo que no se puede entregar
        return estado

    def _cierre_entrega_linea(self):
        linea = super()._cierre_entrega_linea()
        if linea and not self.sudo().carrier_id and self._dcasa_zona_sin_entrega():
            linea = dict(linea, texto=self.env._('No llegamos a tu lugar'))
        return linea

    def _cierre_envio_espera_direccion(self):
        """Con el envío por provincia, el precio sale al saber el lugar (dcasa_cierre_venta lo pregunta)."""
        return super()._cierre_envio_espera_direccion() or bool(
            self.sudo()._dcasa_zona_sitio()._dcasa_zonas_rige() and not self._dcasa_zona_destino()[0])

    def _get_preferred_delivery_method(self, available_delivery_methods):
        """Sin una elección del cliente, queda marcado el reparto propio; donde no llega, la mensajería a su casa
        (nunca «Retiro en la tienda» a quien vive lejos)."""
        if self.carrier_id not in available_delivery_methods:
            con_tarifa = available_delivery_methods.filtered(self._dcasa_zona_precio)
            metodo = con_tarifa.filtered('dcasa_por_cotizar') or con_tarifa.filtered(
                lambda m: not m.dcasa_zona_agencia)
            if metodo:
                return metodo[:1]
        return super()._get_preferred_delivery_method(available_delivery_methods)

    def _dcasa_entrega_opcion(self):
        # La empresa de mensajería (a la casa o a su agencia): ni nuestro domicilio ni retiro en la tienda.
        if self.sudo().carrier_id.dcasa_zona_mensajeria:
            return 'mensajeria'
        return super()._dcasa_entrega_opcion()

    def _dcasa_abono_saldo_antes(self):
        """Lo que va por la mensajería se paga completo antes de que salga (con el recaudo apagado, o si el abono entró
        cuando estaba apagado: nadie quedó encargado de cobrarlo en la puerta)."""
        orden = self.sudo()
        return super()._dcasa_abono_saldo_antes() or (orden.carrier_id.dcasa_zona_mensajeria and (
            not self._dcasa_carrier_cobra_al_entregar()
            or bool(orden.dcasa_abono_recibido_el and not orden.dcasa_contra_entrega)))

    def _dcasa_envio_por_ubicacion(self):
        # Con tarifa por provincia para el reparto propio, la tabla de lugares no se usa: un solo precio.
        domicilio = self.carrier_id.filtered('dcasa_por_cotizar') or self.env['delivery.carrier'].sudo().search(
            [('dcasa_por_cotizar', '=', True)], order='sequence, id', limit=1)
        if domicilio and self._dcasa_zona_precio(domicilio):
            return None
        return super()._dcasa_envio_por_ubicacion()

    def _prepare_delivery_line_vals(self, carrier, price_unit):
        valores = super()._prepare_delivery_line_vals(carrier, price_unit)
        zona = self._dcasa_zona_precio(carrier)
        if zona and not zona['gratis'] and not self.currency_id.compare_amounts(price_unit, zona['paga']):
            nombre = self._dcasa_zona_nombre(carrier) if carrier.dcasa_zona_mensajeria \
                else self.env._('Entrega a domicilio')
            valores['name'] = f"{nombre}: {zona['lugar']}"
            if carrier.dcasa_zona_agencia:
                agencia = self._dcasa_zona_agencia()
                valores['name'] = f'{nombre} ({agencia.name})' if agencia else nombre
            if self.currency_id.is_zero(price_unit):
                valores['dcasa_envio_gratis'] = True        # Mi cuenta dice «Gratis», no «Por cotizar»
        return valores

    def _dcasa_carrier_cobra_al_entregar(self):
        carrier = self.sudo().carrier_id
        if carrier.dcasa_zona_mensajeria:
            return not carrier.dcasa_zona_agencia and self.sudo()._dcasa_zona_sitio().dcasa_zonas_recaudo
        return super()._dcasa_carrier_cobra_al_entregar()

    def _dcasa_contra_entrega_motivo(self, monto=None):
        if self.sudo().carrier_id.dcasa_zona_mensajeria and not self._dcasa_carrier_cobra_al_entregar():
            return self.env._('Con %s el pedido se paga antes de enviarlo.',
                              self.sudo()._dcasa_zona_sitio()._dcasa_zonas_empresa())
        return super()._dcasa_contra_entrega_motivo(monto)
