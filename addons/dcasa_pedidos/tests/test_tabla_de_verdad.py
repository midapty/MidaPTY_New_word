"""La tabla de verdad del estado simple: la foto de un pedido (venta, dinero, entrega) → UNA palabra. Python puro: sin
base de datos. Los montos son de un pedido real de prueba: 2 × $100 + ITBMS 7 % + $5 de envío = $219.00."""
import itertools

from odoo.tests import BaseCase, tagged

from ..motor import estado as M

TOTAL = 219.0


def foto(**cambios):
    base = {'state': 'sale', 'total': TOTAL, 'cobrado': 0.0, 'reembolsado': 0.0, 'contra_entrega': False,
            'por_confirmar': False, 'salidas_pendientes': 1, 'salidas_hechas': 0, 'faltante': False,
            'devuelto_todo': False, 'chofer_en_camino': False}
    base.update(cambios)
    return base


# (nombre del caso, cambios a la foto, estado esperado, cobrado guardado, por cobrar, con abono)
TABLA = [
    # --- Antes de confirmar y cancelados
    ('cotización sin pagar', {'state': 'draft', 'salidas_pendientes': 0}, M.POR_PAGAR, 0.0, TOTAL, False),
    ('cotización enviada', {'state': 'sent', 'salidas_pendientes': 0}, M.POR_PAGAR, 0.0, TOTAL, False),
    ('cotización con pago ya entrado (la web aún no confirma)', {'state': 'draft', 'cobrado': TOTAL},
     M.POR_PAGAR, TOTAL, 0.0, False),
    ('cancelado sin pago', {'state': 'cancel'}, M.CANCELADO, 0.0, 0.0, False),
    ('cancelado con cobro: el dinero sigue en la tienda', {'state': 'cancel', 'cobrado': TOTAL},
     M.CANCELADO, TOTAL, 0.0, False),
    ('cancelado con entrega hecha', {'state': 'cancel', 'salidas_hechas': 1, 'salidas_pendientes': 0},
     M.CANCELADO, 0.0, 0.0, False),
    # --- Confirmado, sin dinero
    ('confirmado sin pago y sin contra entrega', {}, M.POR_PAGAR, 0.0, TOTAL, False),
    ('contra entrega por confirmar', {'contra_entrega': True, 'por_confirmar': True}, M.POR_PAGAR, 0.0, TOTAL, False),
    ('contra entrega confirmada por una persona', {'contra_entrega': True}, M.POR_ENVIAR, 0.0, TOTAL, False),
    ('contra entrega confirmada y sin salida', {'contra_entrega': True, 'salidas_pendientes': 0},
     M.POR_PAGAR, 0.0, TOTAL, False),
    # --- Pagado completo
    ('pagado completo con salida por preparar', {'cobrado': TOTAL}, M.POR_ENVIAR, TOTAL, 0.0, False),
    ('pagado completo sin salida (servicio)', {'cobrado': TOTAL, 'salidas_pendientes': 0}, M.PAGADO, TOTAL, 0.0, False),
    ('pagado de más (sobra un centavo)', {'cobrado': TOTAL + 0.01}, M.POR_ENVIAR, TOTAL + 0.01, 0.0, False),
    ('falta un centavo: es abono, no pagado', {'cobrado': TOTAL - 0.01}, M.ABONO, TOTAL - 0.01, 0.01, True),
    ('pedido en cero con salida', {'total': 0.0}, M.POR_ENVIAR, 0.0, 0.0, False),
    # --- Abono
    ('abono web de $20 sin confirmar', {'cobrado': 20.0, 'contra_entrega': True, 'por_confirmar': True},
     M.ABONO, 20.0, TOTAL - 20.0, True),
    ('abono web de $20 con contra entrega confirmada', {'cobrado': 20.0, 'contra_entrega': True},
     M.POR_ENVIAR, 20.0, TOTAL - 20.0, True),
    ('abono de factura sin contra entrega', {'cobrado': 110.0}, M.ABONO, 110.0, TOTAL - 110.0, True),
    ('abono sin salida', {'cobrado': 50.0, 'salidas_pendientes': 0}, M.ABONO, 50.0, TOTAL - 50.0, True),
    # --- Entrega
    ('entregado y pagado', {'cobrado': TOTAL, 'salidas_pendientes': 0, 'salidas_hechas': 1},
     M.ENTREGADO, TOTAL, 0.0, False),
    ('entregado contra entrega y todavía sin cobrar', {'contra_entrega': True, 'salidas_pendientes': 0,
                                                       'salidas_hechas': 1}, M.ENTREGADO, 0.0, TOTAL, False),
    ('entregado con abono: falta el saldo', {'cobrado': 20.0, 'contra_entrega': True, 'salidas_pendientes': 0,
                                             'salidas_hechas': 1}, M.ENTREGADO, 20.0, TOTAL - 20.0, True),
    ('dos salidas, solo una hecha', {'cobrado': TOTAL, 'salidas_pendientes': 1, 'salidas_hechas': 1},
     M.PARCIAL, TOTAL, 0.0, False),
    ('salida cerrada con menos de lo pedido (sin segunda salida)',
     {'cobrado': TOTAL, 'salidas_pendientes': 0, 'salidas_hechas': 1, 'faltante': True},
     M.PARCIAL, TOTAL, 0.0, False),
    ('en camino con el chofer', {'cobrado': TOTAL, 'chofer_en_camino': True}, M.EN_CAMINO, TOTAL, 0.0, False),
    ('en camino, salida ya hecha pero el chofer aún no marca llegada',
     {'cobrado': TOTAL, 'salidas_pendientes': 0, 'salidas_hechas': 1, 'chofer_en_camino': True},
     M.EN_CAMINO, TOTAL, 0.0, False),
    ('en camino contra entrega', {'contra_entrega': True, 'chofer_en_camino': True}, M.EN_CAMINO, 0.0, TOTAL, False),
    # --- Devoluciones y reembolsos
    ('devuelto: volvió todo y el dinero sigue', {'cobrado': TOTAL, 'salidas_pendientes': 0, 'salidas_hechas': 1,
                                                  'devuelto_todo': True}, M.DEVUELTO, TOTAL, 0.0, False),
    ('devuelto contra entrega sin cobrar', {'contra_entrega': True, 'salidas_pendientes': 0, 'salidas_hechas': 1,
                                            'devuelto_todo': True}, M.DEVUELTO, 0.0, 0.0, False),
    ('devolución parcial: sigue entregado', {'cobrado': TOTAL, 'salidas_pendientes': 0, 'salidas_hechas': 1,
                                              'devuelto_todo': False}, M.ENTREGADO, TOTAL, 0.0, False),
    ('reembolsado completo antes de enviar', {'cobrado': TOTAL, 'reembolsado': TOTAL}, M.REEMBOLSADO, 0.0, 0.0, False),
    ('reembolsado completo después de devolver', {'cobrado': TOTAL, 'reembolsado': TOTAL, 'salidas_pendientes': 0,
                                                  'salidas_hechas': 1, 'devuelto_todo': True},
     M.REEMBOLSADO, 0.0, 0.0, False),
    ('reembolso parcial de $19 antes de enviar: sigue pagado', {'cobrado': TOTAL, 'reembolsado': 19.0},
     M.POR_ENVIAR, TOTAL - 19.0, 0.0, False),
    ('reembolso parcial después de entregar', {'cobrado': TOTAL, 'reembolsado': 19.0, 'salidas_pendientes': 0,
                                               'salidas_hechas': 1}, M.ENTREGADO, TOTAL - 19.0, 0.0, False),
    ('reembolso de un abono completo', {'cobrado': 20.0, 'reembolsado': 20.0, 'contra_entrega': True},
     M.REEMBOLSADO, 0.0, 0.0, False),
    ('reembolso de más del cobrado se queda en reembolsado', {'cobrado': 20.0, 'reembolsado': 25.0},
     M.REEMBOLSADO, 0.0, 0.0, False),
    ('nota de crédito sin dinero cobrado no es reembolso', {'cobrado': 0.0, 'reembolsado': TOTAL},
     M.POR_PAGAR, 0.0, TOTAL, False),
    ('reembolso parcial de un abono no cuenta como abono', {'cobrado': 100.0, 'reembolsado': 30.0},
     M.ABONO, 70.0, TOTAL - 100.0, False),
]


@tagged('post_install', '-at_install')
class TestTablaDeVerdad(BaseCase):

    def test_cada_caso_de_la_tabla(self):
        self.assertGreaterEqual(len(TABLA), 30)
        for nombre, cambios, esperado, cobrado, por_cobrar, con_abono in TABLA:
            with self.subTest(nombre):
                r = M.calcular(foto(**cambios))
                self.assertEqual(r['estado'], esperado)
                self.assertAlmostEqual(r['cobrado'], cobrado, places=2)
                self.assertAlmostEqual(r['por_cobrar'], por_cobrar, places=2)
                self.assertEqual(r['tiene_abono'], con_abono)

    def test_los_diez_estados_aparecen_en_la_tabla(self):
        vistos = {M.calcular(foto(**cambios))['estado'] for _n, cambios, *_ in TABLA}
        self.assertEqual(vistos, set(M.NOMBRES))

    def test_los_nombres_son_los_de_la_pantalla(self):
        self.assertEqual(
            [nombre for _c, nombre in M.ESTADOS],
            ['Por pagar', 'Abono recibido', 'Pagado', 'Por enviar', 'En camino', 'Entrega parcial', 'Entregado',
             'Devuelto', 'Reembolsado', 'Cancelado'])

    def test_todas_las_combinaciones_cumplen_las_reglas_de_seguridad(self):
        """Más de 6 mil combinaciones: ningún estado dice algo que el dinero o la entrega no respaldan."""
        combinaciones = itertools.product(
            ('draft', 'sent', 'sale', 'cancel'), (0.0, 20.0, TOTAL), (0.0, 19.0, 20.0, TOTAL), (False, True),
            (False, True), (0, 1), (0, 1), (False, True), (False, True), (False, True))
        cuantas = 0
        for (state, cobrado, reembolsado, ce, por_confirmar, pend, hechas, faltante, devuelto, camino) in combinaciones:
            f = foto(state=state, cobrado=cobrado, reembolsado=reembolsado, contra_entrega=ce,
                     por_confirmar=por_confirmar, salidas_pendientes=pend, salidas_hechas=hechas,
                     faltante=faltante, devuelto_todo=devuelto, chofer_en_camino=camino)
            r = M.calcular(f)
            cuantas += 1
            e = r['estado']
            self.assertIn(e, M.NOMBRES, f)
            self.assertEqual(e == M.CANCELADO, state == 'cancel', f)
            if state in ('draft', 'sent'):
                self.assertEqual(e, M.POR_PAGAR, f)
            if e in (M.PAGADO, M.POR_ENVIAR):
                # Nunca «listo para salir» sin el dinero completo o una contra entrega que una persona confirmó.
                self.assertTrue(cobrado >= TOTAL or (ce and not por_confirmar), f)
            if e == M.PAGADO:
                self.assertEqual((pend, hechas), (0, 0), f)
            if e == M.ENTREGADO:
                self.assertTrue(hechas and not pend and not faltante and not camino, f)
            if e == M.PARCIAL:
                self.assertTrue(hechas and (pend or faltante), f)
            if e == M.REEMBOLSADO:
                self.assertTrue(cobrado > 0 and reembolsado >= cobrado, f)
            if e == M.DEVUELTO:
                self.assertTrue(devuelto and hechas and not pend, f)
            if e == M.ABONO:
                self.assertTrue(0 < cobrado, f)
            if e == M.EN_CAMINO:
                self.assertTrue(camino and state == 'sale', f)
            # Los montos nunca son negativos, y el cobrado guardado nunca pasa de lo que de verdad entró.
            self.assertGreaterEqual(r['cobrado'], 0.0, f)
            self.assertGreaterEqual(r['por_cobrar'], 0.0, f)
            self.assertLessEqual(r['cobrado'], cobrado + 1e-9, f)
            if e in (M.CANCELADO, M.REEMBOLSADO, M.DEVUELTO):
                self.assertEqual(r['por_cobrar'], 0.0, f)
            if r['tiene_abono']:
                self.assertTrue(0 < cobrado < TOTAL and reembolsado == 0 and e != M.CANCELADO, f)
        self.assertEqual(cuantas, 6144)
