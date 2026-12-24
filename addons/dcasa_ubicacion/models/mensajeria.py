"""«Mensajería» como forma de entrega (aprobado por la dueña el 2026-12-22).

Todavía NO tiene tarifa y aquí no se inventa ninguna. Es un método de entrega **sin publicar** en la tienda web (solo lo
escoge una persona en «🚚 ¿Cómo se entrega?») y, mientras una persona no le ponga el precio a ESA cotización:

* no lleva línea de envío: un «$0.00» se leería como envío gratis. El PDF dice «Mensajería (tarifa por confirmar, no
  va en el total)»;
* la cotización **no se puede pagar en línea ni firmar** (``_has_to_be_paid``, ``_has_to_be_signed`` y al abrir un
  pago): ni con un enlace de pago que el cliente ya tuviera de antes;
* «Agregar envío» de Odoo no le da precio (la persona lo pone en «¿Cómo se entrega?»).

El precio que pone la persona es la línea de envío de siempre, con su nota de quién lo puso."""
from odoo import api, fields, models
from odoo.exceptions import UserError

MENSAJERIA_NOMBRE = 'Mensajería'
MENSAJERIA_LINEA = 'Envío por mensajería'


class DeliveryCarrier(models.Model):
    _inherit = 'delivery.carrier'

    dcasa_mensajeria = fields.Boolean(
        'Es Mensajería', copy=False,
        help='La entrega por mensajería. No tiene tarifa: una persona le pone el precio a cada cotización y, mientras '
             'no lo haga, la cotización dice «Tarifa por confirmar» y no se puede pagar en línea.')

    @api.model
    def _dcasa_mensajeria_crear(self):
        """El método «Mensajería», creado una sola vez (al instalar o actualizar) y sin publicar en la tienda. Si ya
        existe, aunque esté archivado, no se toca: archivarlo lo quita de «¿Cómo se entrega?»."""
        Carrier = self.sudo().with_context(active_test=False)
        metodo = Carrier.search([('dcasa_mensajeria', '=', True)], limit=1)
        if metodo:
            return metodo
        # El producto de entrega de la tienda, el mismo de los otros métodos: sus impuestos y su cuenta. El método de la
        # empresa de transporte no se crea aquí: nace cuando la tienda enciende ese envío (flete.py).
        ultimo = Carrier.search([('dcasa_transporte', '=', True)], limit=1) or Carrier.search(
            [('dcasa_por_cotizar', '=', True)], order='sequence desc, id desc', limit=1)
        valores = {'name': MENSAJERIA_NOMBRE, 'delivery_type': 'fixed', 'fixed_price': 0,
                   'product_id': Carrier._dcasa_producto_entrega().id, 'dcasa_mensajeria': True, 'is_published': False,
                   'sequence': (ultimo.sequence + 1) if ultimo else 4}
        if 'dcasa_es_retiro' in Carrier._fields:
            valores['dcasa_es_retiro'] = False      # Bodega: «Para despachar»
        return Carrier.create(valores)

    @api.model
    def _dcasa_mensajeria_metodo(self):
        return self.sudo().search([('dcasa_mensajeria', '=', True)], order='sequence, id', limit=1)

    def _dcasa_es_domicilio(self):
        # Lo lleva Mensajería, no el chofer de la tienda: ni la frase del plazo a domicilio ni pedir el punto.
        return False if self.dcasa_mensajeria else super()._dcasa_es_domicilio()

    def fixed_rate_shipment(self, order):
        if self.dcasa_mensajeria:
            return {'success': False, 'price': 0.0, 'warning_message': False, 'error_message': self.env._(
                'Mensajería no tiene tarifa: ponle el precio a esta cotización en «¿Cómo se entrega?», en el chat del '
                'cliente.')}
        return super().fixed_rate_shipment(order)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_mensajeria_por_confirmar(self):
        """¿Va por mensajería y ninguna persona le ha puesto el precio todavía?"""
        self.ensure_one()
        orden = self.sudo()
        if not orden.carrier_id.dcasa_mensajeria:
            return False
        envios = orden.order_line.filtered(lambda linea: not linea.display_type and linea._dcasa_es_envio())
        return orden.currency_id.compare_amounts(sum(envios.mapped('price_unit')), 0) <= 0

    def _has_to_be_paid(self):
        return super()._has_to_be_paid() and not self._dcasa_mensajeria_por_confirmar()

    def _has_to_be_signed(self):
        # Sin esto, firmar confirmaría la venta sin pagarla (``portal_quote_accept`` mira si falta pagar).
        return super()._has_to_be_signed() and not self._dcasa_mensajeria_por_confirmar()

    def _dcasa_flete_exigir(self, fuera_del_checkout=False):
        """Al abrir un pago (la tienda, el enlace de pago, Mi cuenta): tampoco con Mensajería sin precio."""
        for orden in self:
            if orden.state in ('draft', 'sent') and orden._dcasa_mensajeria_por_confirmar():
                raise UserError(self.env._('Todavía te confirmamos el costo del envío por mensajería. Escríbenos y te '
                                           'pasamos el total para pagar.'))
        return super()._dcasa_flete_exigir(fuera_del_checkout=fuera_del_checkout)

    def _dcasa_datos(self, proforma=False):
        datos = super()._dcasa_datos(proforma)
        if self.state in ('draft', 'sent') and self._dcasa_mensajeria_por_confirmar():
            entrega = self.env._('Entrega')
            datos = [(etiqueta, valor) for etiqueta, valor in datos if etiqueta != entrega]
            datos.append((entrega, self.env._('Mensajería (tarifa por confirmar, no va en el total)')))
        return datos
