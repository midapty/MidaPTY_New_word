"""Cada cambio de estado de una transacción que tiene un cobro del chofer lo sincroniza con su cobro.

No se cambia nada de Yappy ni de Tilopay: sus ``_set_done``, ``_set_canceled``, ``_set_error`` y ``_set_pending`` ya
corren bajo el candado de la fila de la transacción (el aviso de Yappy, la consulta a Tilopay y el botón de Caja); aquí
solo se llama a ``dcasa.cobro.entrega._sincronizar`` DESPUÉS de que ellos hicieron su comprobación. El pago lo confirma
siempre la pasarela: este módulo nunca llama a ``_set_done``.
"""
from odoo import models


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _dcasa_cobro_sincronizar(self):
        """Pone al día el cobro del chofer de estas transacciones (si lo tienen)."""
        ids = [tx_id for tx_id in self.ids if tx_id]
        if not ids:
            return
        for cobro in self.env['dcasa.cobro.entrega'].sudo().search([('transaction_id', 'in', ids)]):
            cobro._sincronizar()

    def _set_pending(self, *args, **kwargs):
        resultado = super()._set_pending(*args, **kwargs)
        self._dcasa_cobro_sincronizar()
        return resultado

    def _set_authorized(self, *args, **kwargs):
        resultado = super()._set_authorized(*args, **kwargs)
        self._dcasa_cobro_sincronizar()
        return resultado

    def _set_done(self, *args, **kwargs):
        resultado = super()._set_done(*args, **kwargs)
        self._dcasa_cobro_sincronizar()
        return resultado

    def _set_canceled(self, *args, **kwargs):
        resultado = super()._set_canceled(*args, **kwargs)
        self._dcasa_cobro_sincronizar()
        return resultado

    def _set_error(self, *args, **kwargs):
        resultado = super()._set_error(*args, **kwargs)
        self._dcasa_cobro_sincronizar()
        return resultado

    def _dcasa_tilopay_aplicar_total_distinto(self, anterior, detalle):
        """Tilopay cobró y el pedido ya no valía eso: la transacción pasa a error y SOLO DESPUÉS se marca para revisión.
        Por eso el cobro del chofer se vuelve a mirar al final (en el ``_set_error`` todavía no estaba la marca)."""
        resultado = super()._dcasa_tilopay_aplicar_total_distinto(anterior, detalle)
        self._dcasa_cobro_sincronizar()
        return resultado
