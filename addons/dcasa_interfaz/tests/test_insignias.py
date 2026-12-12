"""Insignias de estado: cada estado tiene UN solo tono y los colores se leen bien (contraste AA, 4.5:1)."""
import re
from pathlib import Path

from lxml import etree

from odoo.tests import TransactionCase, tagged

FUENTES = Path(__file__).resolve().parents[1] / 'static' / 'src'
TONOS = ('success', 'warning', 'danger', 'info', 'primary', 'muted')


def _luminancia(hexa):
    canales = [int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contraste(a, b):
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@tagged('post_install', '-at_install')
class TestInsignias(TransactionCase):

    def _tonos_del_campo(self, modelo, tipo_vista, campo):
        arch = self.env[modelo].get_view(view_type=tipo_vista)['arch']
        nodos = etree.fromstring(arch).xpath(f"//field[@name='{campo}'][@widget='badge']")
        self.assertTrue(nodos, f'{modelo}.{campo} no tiene insignia en la vista {tipo_vista}')
        return nodos[0]

    def _tono_de(self, nodo, valor, campo):
        """Tonos que se activan para un valor; se espera exactamente uno."""
        activos = []
        for tono in TONOS:
            expr = nodo.get(f'decoration-{tono}')
            if expr and eval(expr, {}, {campo: valor}):  # noqa: S307 (expresiones de nuestra propia vista)
                activos.append(tono)
        return activos

    def test_estado_del_pedido_un_solo_tono(self):
        nodo = self._tonos_del_campo('sale.order', 'list', 'state')
        for valor in ('draft', 'sent', 'sale', 'cancel'):
            self.assertEqual(len(self._tono_de(nodo, valor, 'state')), 1, f'estado {valor}')
        self.assertEqual(self._tono_de(nodo, 'cancel', 'state'), ['danger'])
        self.assertEqual(self._tono_de(nodo, 'sent', 'state'), ['warning'])

    def test_entrega_del_pedido_un_solo_tono(self):
        nodo = self._tonos_del_campo('sale.order', 'list', 'delivery_status')
        for valor in ('pending', 'started', 'partial', 'full'):
            self.assertEqual(len(self._tono_de(nodo, valor, 'delivery_status')), 1, f'entrega {valor}')
        self.assertEqual(self._tono_de(nodo, 'full', 'delivery_status'), ['success'])

    def test_facturacion_del_pedido_un_solo_tono(self):
        nodo = self._tonos_del_campo('sale.order', 'list', 'invoice_status')
        for valor in ('upselling', 'invoiced', 'to invoice', 'no'):
            tonos = self._tono_de(nodo, valor, 'invoice_status')
            self.assertLessEqual(len(tonos), 1, f'facturación {valor}')
        self.assertEqual(self._tono_de(nodo, 'invoiced', 'invoice_status'), ['success'])

    def test_estado_de_la_factura_un_solo_tono(self):
        nodo = self._tonos_del_campo('account.move', 'list', 'status_in_payment')
        for valor in ('draft', 'posted', 'sent', 'partial', 'in_payment', 'paid', 'cancel', 'blocked', 'reversed'):
            self.assertEqual(len(self._tono_de(nodo, valor, 'status_in_payment')), 1, f'factura {valor}')
        self.assertEqual(self._tono_de(nodo, 'paid', 'status_in_payment'), ['success'])
        self.assertEqual(self._tono_de(nodo, 'cancel', 'status_in_payment'), ['danger'])

    def _pares(self, archivo):
        texto = (FUENTES / archivo).read_text()
        pares = []
        for tono in ('exito', 'aviso', 'critico', 'info', 'neutro', 'dorado'):
            fondo = re.search(rf'--dc-tono-{tono}-fondo:\s*(#[0-9A-Fa-f]{{6}})', texto)
            color = re.search(rf'--dc-tono-{tono}-texto:\s*(#[0-9A-Fa-f]{{6}})', texto)
            self.assertTrue(fondo and color, f'{archivo}: falta el tono {tono}')
            pares.append((tono, fondo.group(1), color.group(1)))
        return pares

    def test_contraste_aa_claro_y_oscuro(self):
        for archivo in ('scss/insignias.scss', 'oscuro/insignias.dark.scss'):
            for tono, fondo, texto in self._pares(archivo):
                self.assertGreaterEqual(_contraste(fondo, texto), 4.5, f'{archivo}: {tono}')
