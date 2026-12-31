"""Con el abono pagado en línea (Yappy) y la «Factura automática» encendida, los correos dicen la verdad: el pedido
recibido lleva lo pagado y lo que falta, y ninguno dice que la compra está pagada."""
import os
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from .test_pasarelas import PasarelasComun


@tagged('post_install', '-at_install')
class TestCorreoDelPedidoConAbono(PasarelasComun, TransactionCase):

    def test_el_correo_dice_lo_pagado_y_lo_que_se_paga_al_recibir(self):
        if 'dcasa.correo.envio' not in self.env:
            self.skipTest('sin el módulo de correo (dcasa_correo)')
        ICP = self.env['ir.config_parameter'].sudo()
        for clave in ('sale.automatic_invoice', 'dcasa_correo.enviar_a_clientes', 'dcasa_correo.al_pagar',
                      'dcasa_correo.pedido_recibido'):
            ICP.set_param(clave, 'True')
        Envio = self.env['dcasa.correo.envio'].sudo()
        with patch.dict(os.environ, {'RESEND_API_KEY': 're_prueba_123', 'DCASA_ENTORNO': 'produccion'}):
            orden = self.abono_elegido()
            self.pagar_con_yappy(orden, 20.0)
            aviso = Envio.search([('tipo', '=', 'pedido'), ('order_id', '=', orden.id)])
            self.assertEqual(len(aviso), 1)
            with patch('odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf',
                       return_value=(b'%PDF-1.4', 'pdf')):
                Envio._procesar()
        self.assertEqual(aviso.estado, 'enviado')
        valores = orden._dcasa_correo_pedido_valores()
        self.assertEqual((valores['pagado'], valores['falta'], valores['como']),
                         ('$20.00', f'${orden.amount_total - 20:,.2f}', 'recibir'))
        # La factura del anticipo está pagada, pero la compra no: su correo es el del abono, con las cifras del pedido.
        anticipo = orden.invoice_ids
        self.assertEqual((anticipo.amount_total, anticipo.amount_residual), (20.0, 0.0))
        valores = anticipo._dcasa_correo_valores()
        self.assertEqual((valores['titular'], valores['pagada'], valores['total'], valores['pagado'], valores['saldo']),
                         ('Recibimos tu abono', False, f'${orden.amount_total:,.2f}', '$20.00',
                          f'${orden.amount_total - 20:,.2f}'))
        correo = Envio.search([('move_id', '=', anticipo.id)])
        self.assertEqual(correo.estado, 'enviado')
        self.assertNotIn('pagada por completo', str(correo.message_id.body))
