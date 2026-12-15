import json
import time

from odoo import fields, http
from odoo.fields import Domain
from odoo.http import request

# Las páginas anónimas se guardan en el borde: nada que dependa de quién mira viaja en el HTML. Lo que cambia por
# visitante (su carrito, su recordatorio) lo trae JavaScript de esta ruta, que nunca se guarda.
SIN_CACHE = [('Content-Type', 'application/json'), ('Cache-Control', 'no-store, max-age=0')]
PAGINAS_DE_COMPRA = ('/shop/cart', '/shop/checkout', '/shop/address', '/shop/payment', '/shop/confirmation')


def _json(datos):
    return request.make_response(json.dumps(datos), headers=SIN_CACHE)


class Impulso(http.Controller):

    @http.route('/impulso/hora', type='http', auth='public', website=True, methods=['GET'], sitemap=False,
                readonly=True)
    def hora(self, **kwargs):
        """La hora del SERVIDOR (milisegundos desde 1970). Las cuentas regresivas se miden contra esta hora, no la del
        celular, y la respuesta nunca se guarda (ni en el navegador ni en el borde)."""
        return _json({'ahora': int(time.time() * 1000)})

    @http.route('/impulso/estado', type='http', auth='public', website=True, methods=['GET'], sitemap=False,
                readonly=True)
    def estado(self, **kwargs):
        """Lo que cambia por visitante, para el recordatorio de carrito, el aviso al salir y la barra de envío del
        mini-carrito. Solo datos reales de SU carrito y de lo vigente; sin nada que decir, vacío."""
        website = request.website
        salida = {'carrito': None, 'oferta': None, 'envio': None}
        if not website._impulso_on():
            return _json(salida)
        ajuste = website._impulso()
        orden = request.cart
        if orden and orden.state == 'draft':
            lineas = orden._impulso_lineas_carrito()
            if lineas:
                minutos = int(
                    (fields.Datetime.now() - (orden.write_date or fields.Datetime.now())).total_seconds() // 60)
                salida['carrito'] = {
                    'productos': len(lineas), 'unidades': int(sum(lineas.mapped('product_uom_qty'))),
                    'total': orden.currency_id.format(orden.amount_total), 'minutos': max(minutos, 0),
                    'url': '/shop/cart', 'minimo_recordatorio': ajuste.recordatorio_minutos}
                if website._impulso_on('envio_gratis'):
                    umbral = website._impulso_umbral_envio()
                    dato = orden._impulso_envio_gratis(umbral)
                    if dato:
                        salida['envio'] = {
                            'logrado': dato['logrado'], 'pct': dato['pct'],
                            'falta': orden.currency_id.format(dato['falta']),
                            'monto': orden.currency_id.format(dato['monto'])}
        salida['oferta'] = self._oferta_vigente(website)
        return _json(salida)

    def _oferta_vigente(self, website):
        """La oferta real más cercana a terminar: campaña, oferta del día o una promo con fecha de fin."""
        campana = website._impulso_campana()
        if campana:
            return {'texto': campana['nombre'], 'url': '/promociones', 'fin_iso': campana['fin_iso'],
                    'fin_texto': campana['fin_texto']}
        items, reloj = website._impulso_oferta_diaria()
        if items and reloj:
            return {'texto': request.env._('Oferta del día'), 'url': '/shop', 'fin_iso': reloj['fin_iso'],
                    'fin_texto': reloj['fin_texto']}
        for promo in request.env['dcasa.impulso.promo']._vigentes_del_sitio(website):
            fin = promo._fin_utc()
            if fin and fin > fields.Datetime.now():
                reloj = website._impulso_reloj(fin)
                return {'texto': promo.nombre, 'url': '/shop', 'fin_iso': reloj['fin_iso'],
                        'fin_texto': reloj['fin_texto']}
        return None

    @http.route('/impulso/postcompra/agregar', type='http', auth='public', website=True, methods=['POST'],
                sitemap=False)
    def postcompra(self, product_template_id=None, **kwargs):
        """Oferta de un clic tras la compra: un pedido NUEVO con ese producto y los datos de entrega del pedido que se
        acaba de hacer en esta misma sesión (nunca los de otra persona). El pedido anterior no se toca."""
        website = request.website
        if not website._impulso_on('postcompra'):
            return request.redirect('/shop')
        anterior = request.env['sale.order'].sudo().browse(request.session.get('sale_last_order_id') or 0).exists()
        try:
            producto_id = int(product_template_id or 0)
        except ValueError:
            return request.redirect('/shop')
        if not anterior or anterior.website_id != website or not 0 < producto_id < 2**31:
            return request.redirect('/shop')
        producto = request.env['product.template'].search(Domain.AND([
            website._dcasa_dominio_publicado(), [('id', '=', producto_id)]]), limit=1)
        variante = producto.product_variant_id
        if not (producto and variante and variante._is_add_to_cart_allowed()
                and website._dcasa_compra_directa(producto)):
            return request.redirect(producto.website_url if producto else '/shop')
        carrito = request.cart or website._create_cart()
        carrito._cart_add(product_id=variante.id, quantity=1)
        datos = {campo: anterior[campo].id for campo in ('partner_id', 'partner_invoice_id', 'partner_shipping_id')}
        if 'carrier_id' in anterior._fields and anterior.carrier_id:
            datos['carrier_id'] = anterior.carrier_id.id
        carrito.sudo().write(datos)
        return request.redirect('/shop/checkout?try_skip_step=true')
