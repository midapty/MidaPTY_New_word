"""Nadie paga una compra de la tienda web sin un envío puesto y cobrado (docs/ENVIO_POR_PROVINCIA.md).

Se apoya en las puertas de ``dcasa_ubicacion/models/flete.py``: la página de pago (``_dcasa_flete_bloqueo``), el botón
de pagar (``_check_cart_is_ready_to_be_paid``) y cualquier pago nuevo (``payment.transaction.create``: Yappy, Tilopay,
transferencia, contra entrega, un abono, un enlace de pago o Mi cuenta).

Rige con el envío por provincia encendido y, con «No cobrar sin envío», también si después se apaga. No toca lo ya
confirmado (el saldo de un abono), el envío que puso una persona ni el que ya calculó el chat."""
from odoo import fields, models

MOTIVOS = ('sin_envio', 'sin_cobertura', 'envio_cambio', 'sin_agencia', 'agencia_sin_aceptar')


class Website(models.Model):
    _inherit = 'website'

    dcasa_envio_exigido = fields.Boolean(
        'No cobrar sin envío', default=False,
        help='La tienda no deja pagar, con ninguna forma de pago, una compra sin un envío con precio (o gratis). Se '
             'enciende solo al encender el envío por provincia y se queda encendido si se apaga.')

    def write(self, vals):
        if vals.get('dcasa_zonas_activo') and 'dcasa_envio_exigido' not in vals:
            vals = dict(vals, dcasa_envio_exigido=True)
        return super().write(vals)

    def _dcasa_textos_del_punto(self, con_lugares):
        textos = super()._dcasa_textos_del_punto(con_lugares)
        if self._dcasa_zonas_rige():
            # El precio sale de la provincia y el lugar que escribe, no del punto: no es que ahí no lleguemos.
            textos.update(sin_zona=self.env._('Ubicación marcada'),
                          sin_precio=self.env._('El costo del envío lo ves al escoger la entrega'))
        elif self.sudo().dcasa_envio_exigido:
            textos['sin_precio'] = self.env._('Todavía no tenemos el precio del envío a este punto')
        return textos


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_envio_lineas(self):
        return self.sudo().order_line.filtered(
            lambda ln: ln.is_delivery and not ln.display_type and not ln.dcasa_promocion_envio_id)

    def _dcasa_envio_ya_resuelto(self):
        """¿El envío lo puso una persona, o ya lo calculó el chat con la tabla de lugares?"""
        self.ensure_one()
        return self._dcasa_flete_atendida_por_persona() or any(
            ln.dcasa_envio_lugar_id and ln.price_unit > 0 for ln in self._dcasa_envio_lineas())

    def _dcasa_envio_que_falta(self):
        """El motivo por el que a esta compra le falta su envío, o ``''``."""
        self.ensure_one()
        orden = self.sudo()
        if orden._dcasa_envio_ya_resuelto():
            return ''
        carrier = orden.carrier_id
        if not carrier:
            return 'sin_envio'
        lineas = orden._dcasa_envio_lineas()
        cobrado = sum(lineas.mapped('price_unit'))
        zona = orden._dcasa_zona_precio(carrier)
        if zona:
            if not lineas or orden.currency_id.compare_amounts(cobrado, zona['paga']):
                return 'envio_cambio'
            if carrier.dcasa_zona_agencia:
                if not orden._dcasa_zona_agencia():
                    return 'sin_agencia'
                return '' if orden.dcasa_flete_aceptado else 'agencia_sin_aceptar'
            return ''
        if carrier.dcasa_zona_mensajeria:
            return 'sin_cobertura'
        if carrier._dcasa_sale_por_cotizar(orden) and orden.currency_id.compare_amounts(cobrado, 0) <= 0:
            return 'sin_cobertura'
        return ''

    def _dcasa_flete_bloqueo(self):
        motivo = super()._dcasa_flete_bloqueo()
        orden = self.sudo()
        sitio = orden.website_id
        rige = (sitio.dcasa_envio_exigido or sitio._dcasa_zonas_rige()) and not orden._dcasa_flete_activo()
        if motivo or not rige or orden.state not in ('draft', 'sent') or not orden._has_deliverable_products():
            return motivo
        return orden._dcasa_envio_que_falta()

    def _dcasa_flete_mensaje(self, motivo, fuera_del_checkout=False):
        if motivo not in MOTIVOS:
            return super()._dcasa_flete_mensaje(motivo, fuera_del_checkout)
        if fuera_del_checkout:
            falta = {
                'sin_envio': self.env._('falta escoger la entrega'),
                'sin_cobertura': self.env._('todavía no tenemos envío a tu lugar'),
                'envio_cambio': self.env._('el precio del envío cambió'),
                'sin_agencia': self.env._('falta escoger la agencia donde lo retiras'),
                'agencia_sin_aceptar': self.env._('falta que aceptes que lo retiras tú en la agencia'),
            }[motivo]
            return self.env._('Este pedido todavía no se puede pagar: %s. Escríbenos por WhatsApp y lo resolvemos '
                              'contigo.', falta)
        if motivo == 'sin_cobertura' or (motivo == 'sin_envio' and self._dcasa_zona_nadie_llega(
                self._get_delivery_methods())):
            return self.env._('Todavía no tenemos envío a tu lugar. Revisa que tu provincia y tu ciudad estén bien '
                              'escritas, o escríbenos por WhatsApp y te ayudamos.')
        return {
            'sin_envio': self.env._('Escoge cómo quieres recibir tu pedido para ver el costo del envío y pagar.'),
            'envio_cambio': self.env._('El precio del envío cambió. Vuelve al paso de entrega para verlo y seguir con '
                                       'tu compra.'),
            'sin_agencia': self.env._('Vuelve al paso de entrega y escoge en qué agencia lo vas a retirar.'),
            'agencia_sin_aceptar': self.env._('Vuelve al paso de entrega y marca la casilla «%s», o escoge otra '
                                              'entrega.', self._dcasa_zona_casilla()),
        }[motivo]

    def _check_cart_is_ready_to_be_paid(self):
        # Primero esto: dice qué falta en palabras del cliente; el aviso de Odoo es genérico.
        for orden in self:
            orden._dcasa_flete_exigir()
        return super()._check_cart_is_ready_to_be_paid()

    def _has_to_be_signed(self):
        # Firmar confirmaría la venta sin pasar por el pago.
        return super()._has_to_be_signed() and self._dcasa_flete_bloqueo() not in MOTIVOS

    def _dcasa_pide_casilla(self):
        return super()._dcasa_pide_casilla() or self.sudo().website_id._dcasa_zonas_rige()
