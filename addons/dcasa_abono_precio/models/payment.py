"""Pagos del abono: solo Tilopay y Yappy, y al llegar el abono el pedido queda «Abono recibido».

* ``payment.provider``: con el abono elegido (y vigente) el pedido solo ofrece Tilopay y Yappy (en línea, confirmados
  por
  el servidor). Nada de contra entrega, pago en la tienda ni transferencia: esos no cobran el abono. No basta con
  ocultarlos: la ruta de pago lo vuelve a exigir (controllers/pago.py).
* ``payment.transaction``: una vez confirmada la transacción y el pedido, si fue el abono congelado, el pedido se marca
  (``_dcasa_abono_registrar_recibido``). Si llega OTRO pago en línea después del abono, queda una nota.
"""
import logging

from odoo import Command, models
from odoo.exceptions import ValidationError
from odoo.tools import float_repr

from .sale_order import CODIGOS_DE_PASARELA

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    def _get_compatible_providers(self, *args, sale_order_id=None, report=None, **kwargs):
        proveedores = super()._get_compatible_providers(*args, sale_order_id=sale_order_id, report=report, **kwargs)
        if not sale_order_id:
            return proveedores
        orden = self.env['sale.order'].sudo().browse(sale_order_id).exists()
        if (not orden or not orden.dcasa_abono_elegido or not orden._dcasa_abono_vigente()
                or orden.dcasa_abono_recibido_el):
            return proveedores
        fuera = proveedores.filtered(lambda p: p.code not in CODIGOS_DE_PASARELA)
        if fuera and report is not None:
            from odoo.addons.payment import utils as payment_utils  # noqa: PLC0415
            payment_utils.add_to_report(report, fuera, available=False, reason=self.env._(
                'El abono se paga solo con %s.', orden._dcasa_abono_medios(orden.company_id)))
        return proveedores - fuera


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    def _get_processing_values(self):
        """Todas las rutas de pago (la tienda, «Mi cuenta», el portal) pasan por aquí: un pedido con abono elegido (y
        vigente, sin pagar) NO se paga con otro proveedor que Tilopay o Yappy, aunque la petición lo mande a mano."""
        for tx in self.sudo():
            ordenes = tx.sale_order_ids
            if (len(ordenes) == 1 and tx.operation != 'validation' and tx.provider_code not in CODIGOS_DE_PASARELA
                    and ordenes.dcasa_abono_elegido and not ordenes.dcasa_abono_recibido_el
                    and ordenes._dcasa_abono_vigente()):
                raise ValidationError(self.env._('El abono se paga solo con %s.',
                                                 ordenes._dcasa_abono_medios(ordenes.company_id)))
        return super()._get_processing_values()

    def _create_payment(self, **extra_create_values):
        """El saldo de un pedido que ya tiene factura se aplica a ESA factura (Odoo solo concilia las que la transacción
        trae anotadas, y una pagada desde el pedido no trae ninguna)."""
        orden = self.sudo().sale_order_ids
        borradores = self.env['account.move']
        if not self.invoice_ids and len(orden) == 1 and orden._dcasa_es_el_saldo(self.amount, excepto=self):
            facturas = orden.invoice_ids.filtered(lambda f: f.move_type == 'out_invoice')
            borradores = facturas.filtered(lambda f: f.state == 'draft')
            if publicadas := facturas.filtered(lambda f: f.state == 'posted' and f.amount_residual > 0):
                self.sudo().invoice_ids = publicadas
        pago = super()._create_payment(**extra_create_values)
        # La que está en borrador lo toma cuando una persona la publique (antes no: Odoo la publicaría sola).
        borradores.write({'transaction_ids': [Command.link(self.id)]})
        return pago

    def _check_amount_and_confirm_order(self):
        """Después de la revisión de monto de la pasarela y de confirmar el pedido: si lo cobrado fue el abono
        congelado,
        el pedido queda «Abono recibido». Lo que no cuadró ya lo apartó la pasarela (no llega aquí como «bueno»)."""
        # ``amount_paid`` de Odoo solo depende de la lista de transacciones, no de su estado: si ya se leyó en esta
        # misma
        # operación (p. ej. al abrir el pago) queda viejo y el pedido no se confirmaría. Se vuelve a calcular.
        self.sudo().sale_order_ids.invalidate_recordset(['amount_paid'])
        confirmados = super()._check_amount_and_confirm_order()
        for tx in self.filtered(lambda t: t.state == 'done'):
            for orden in tx.sudo().sale_order_ids.filtered(lambda o: o.dcasa_abono_elegido):
                moneda = orden.currency_id
                if orden.state != 'sale':
                    continue
                if not orden.dcasa_abono_recibido_el:
                    orden._dcasa_abono_registrar_recibido(tx)
                elif moneda.compare_amounts(tx.amount, orden.dcasa_abono_monto) != 0 or tx.id not in \
                        orden.transaction_ids.filtered(lambda t: t.state == 'done').sorted('id')[:1].ids:
                    orden.message_post(
                        body=self.env._(
                            'Llegó otro pago en línea de %(monto)s (%(ref)s) después del abono. Revisa que sea el pago '
                            'del '
                            'saldo y que no haya quedado cobrado dos veces.', monto=float_repr(tx.amount, 2),
                            ref=tx.reference),
                        subtype_xmlid='mail.mt_note')
        return confirmados
