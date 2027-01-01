"""Las rutas del abono en la tienda: elegir la forma de pago y crear la transacción del abono.

NADA del monto viene del navegador:

* ``/dcasa/abono/elegir`` solo recibe «completo» o «abono» (y si aceptó la política). El monto lo calcula y congela el
  servidor (``sale.order._dcasa_abono_elegir``).
* ``/shop/payment/transaction/<id>`` se vuelve a escribir SOLO para el pedido con abono: el monto que manda la página
  tiene
  que ser EXACTAMENTE el del servidor, el proveedor tiene que ser Tilopay o Yappy, y la transacción se crea con ese
  monto.
  Para el pedido sin abono se llama tal cual al de Odoo (el pago completo no cambia en nada).
"""
import logging

from psycopg2.errors import LockNotAvailable

from odoo import _
from odoo.addons.website_sale.controllers.main import WebsiteSale
from odoo.addons.website_sale.controllers.payment import PaymentPortal
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.fields import Command
from odoo.http import request, route
from odoo.tools import SQL

from ..models.sale_order import CODIGOS_DE_PASARELA, FORMA_ABONO, FORMA_COMPLETO

_logger = logging.getLogger(__name__)

CLAVE_DE_AVISO = 'dcasa_abono_aviso'


class AbonoCheckout(WebsiteSale):

    @route('/dcasa/abono/elegir', type='http', auth='public', website=True, methods=['POST'], sitemap=False)
    def dcasa_abono_elegir(self, forma=FORMA_COMPLETO, acepta=None, **kwargs):
        """«Pagar todo hoy» o «Reservar con abono». Guarda la elección en el pedido del carrito y vuelve a la pantalla
        de
        pago, que se dibuja con las cifras del servidor. Un error se le dice al cliente en palabras sencillas."""
        orden = request.cart
        if not orden:
            return request.redirect('/shop/cart')
        try:
            orden.sudo()._dcasa_abono_elegir(forma if forma in (FORMA_ABONO, FORMA_COMPLETO) else '',
                                             acepta=bool(acepta))
        except (UserError, ValidationError) as error:
            request.session[CLAVE_DE_AVISO] = error.args[0] if error.args else ''
        return request.redirect('/shop/payment')

    def _get_shop_payment_values(self, order, **kwargs):
        """La pantalla de pago con las cifras del servidor: si hay abono vigente, la forma de pago cobra el abono
        (``amount``)
        y no el total. Si el carrito cambió, se recalcula y se le avisa al cliente."""
        aviso = request.session.pop(CLAVE_DE_AVISO, '')
        if order and order.sudo().dcasa_abono_elegido:
            aviso = order.sudo()._dcasa_abono_refrescar() or aviso
        valores = super()._get_shop_payment_values(order, **kwargs)
        estado = order.sudo()._dcasa_abono_estado() if order else {'ofrece': False, 'elegido': False}
        valores['dcasa_abono'] = estado
        valores['dcasa_abono_aviso'] = aviso
        if estado.get('elegido') and not estado.get('recibido') and 'amount' in valores:
            valores['amount'] = estado['hoy']
        return valores


class AbonoPago(PaymentPortal):

    @route()
    def shop_payment_transaction(self, order_id, access_token, **kwargs):
        """El pago del carrito. Sin abono elegido es exactamente el de Odoo; con abono, el monto y el proveedor los
        decide el servidor."""
        orden = request.env['sale.order'].sudo().browse(order_id).exists()
        if not orden or not orden.dcasa_abono_elegido:
            return super().shop_payment_transaction(order_id, access_token, **kwargs)
        try:
            orden_sudo = self._document_check_access('sale.order', order_id, access_token)
            request.env.cr.execute(
                SQL('SELECT 1 FROM sale_order WHERE id = %s FOR NO KEY UPDATE NOWAIT', order_id))
        except MissingError:
            raise
        except AccessError as error:
            raise ValidationError(_('The access token is invalid.')) from error
        except LockNotAvailable:
            raise UserError(_('Payment is already being processed.')) from None
        if orden_sudo.state == 'cancel':
            raise ValidationError(_('The order has been cancelled.'))
        orden_sudo._check_cart_is_ready_to_be_paid()
        self._validate_transaction_kwargs(kwargs)
        # Solo Tilopay y Yappy cobran un abono: ningún otro proveedor, aunque la petición lo mande a mano.
        proveedor = request.env['payment.provider'].sudo().browse(kwargs.get('provider_id')).exists()
        if not proveedor or proveedor.code not in CODIGOS_DE_PASARELA:
            raise ValidationError(_('El abono se paga solo con %s.',
                                    orden_sudo._dcasa_abono_medios(orden_sudo.company_id)))
        kwargs.update({
            'partner_id': orden_sudo.partner_invoice_id.id,
            'currency_id': orden_sudo.currency_id.id,
            'sale_order_id': order_id,
        })
        moneda = orden_sudo.currency_id
        esperado = orden_sudo._dcasa_monto_a_cobrar_ahora()
        if kwargs.get('amount') is None:             # solo si no mandó monto; un 0 o un negativo se rechaza abajo
            kwargs['amount'] = esperado
        if moneda.compare_amounts(kwargs['amount'], esperado):
            raise ValidationError(_('El monto cambió. Actualiza la página.'))
        if moneda.compare_amounts(esperado, 0) <= 0:
            raise UserError(_('Este pedido ya no tiene nada por pagar. Actualiza la página.'))
        if moneda.compare_amounts(esperado, orden_sudo.amount_total) >= 0:
            # El abono ya no vale (el carrito cambió): este camino no cobra el total. Se vuelve a elegir.
            raise ValidationError(_('Tu pedido cambió. Actualiza la página y vuelve a elegir cómo pagar.'))
        tx_sudo = self._create_transaction(
            custom_create_values={'sale_order_ids': [Command.set([order_id])]}, **kwargs)
        request.session['__website_sale_last_tx_id'] = tx_sudo.id
        self._validate_transaction_for_order(tx_sudo, orden_sudo)
        return tx_sudo._get_processing_values()
