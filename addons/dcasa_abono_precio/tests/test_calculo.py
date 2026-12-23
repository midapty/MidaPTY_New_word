"""Las cifras del abono sin base de datos (models/calculo.py).

TODAS las cifras de este archivo son DATOS DE PRUEBA: la tabla real nace vacía y la fija la dueña. Los rangos de abajo
no
son una recomendación de nadie.
"""
from odoo.addons.dcasa_abono_precio.models import calculo
from odoo.tests import BaseCase, tagged

# DATOS DE PRUEBA (no son cifras del negocio).
TABLA = [(25.0, 50.0, 10.0), (50.0, 150.0, 20.0), (150.0, 300.0, 45.0)]


def linea(cantidad, subtotal, id_=1):
    return {'id': id_, 'nombre': 'x', 'cantidad': cantidad, 'subtotal': subtotal}


@tagged('post_install', '-at_install')
class TestValidarRangos(BaseCase):

    def test_tabla_vacia_sirve(self):
        self.assertEqual(calculo.validar_rangos([]), [])

    def test_tabla_de_prueba_sirve(self):
        self.assertEqual(calculo.validar_rangos(TABLA), [])

    def test_los_dos_ejemplos_del_dueno_se_cruzan(self):
        # «$25-$50 -> $10» y «$25-$70 -> $15» (ejemplos de la conversación, SOLO para probar que se rechazan).
        problemas = calculo.validar_rangos([(25, 50, 10), (25, 70, 15)])
        self.assertEqual(len(problemas), 1)
        self.assertIn('se cruzan', problemas[0])

    def test_un_borde_compartido_no_es_cruce(self):
        self.assertEqual(calculo.validar_rangos([(25, 50, 10), (50, 70, 15)]), [])

    def test_un_dolar_de_traslape_es_cruce(self):
        self.assertTrue(calculo.validar_rangos([(25, 51, 10), (50, 70, 15)]))

    def test_abono_igual_o_mayor_que_el_precio_inicial_se_rechaza(self):
        self.assertTrue(calculo.validar_rangos([(25, 50, 25)]))
        self.assertTrue(calculo.validar_rangos([(25, 50, 26)]))
        self.assertEqual(calculo.validar_rangos([(25, 50, 24.99)]), [])

    def test_cero_negativos_y_hasta_menor_se_rechazan(self):
        for fila in [(0, 50, 10), (-5, 50, 10), (25, 25, 10), (25, 20, 10), (25, 50, 0), (25, 50, -1)]:
            with self.subTest(fila=fila):
                self.assertTrue(calculo.validar_rangos([fila]))

    def test_tres_decimales_se_rechazan_no_se_redondean(self):
        self.assertTrue(calculo.validar_rangos([(25.001, 50, 10)]))
        self.assertTrue(calculo.validar_rangos([(25, 50, 10.005)]))
        self.assertEqual(calculo.validar_rangos([(25.10, 50.99, 10.50)]), [])

    def test_basura_y_cifras_absurdas(self):
        for fila in [('abc', 50, 10), (None, 50, 10), (25, float('nan'), 10), (25, float('inf'), 10),
                     (25, 999999999, 10), ('1e400', 5, 1)]:
            with self.subTest(fila=fila):
                self.assertTrue(calculo.validar_rangos([fila]))
        self.assertTrue(calculo.validar_rangos([(1, 2)]))

    def test_demasiados_rangos(self):
        filas = [(i * 2 + 1, i * 2 + 2, 0.5) for i in range(calculo.MAX_RANGOS + 1)]
        self.assertTrue(calculo.validar_rangos(filas))


@tagged('post_install', '-at_install')
class TestCalcular(BaseCase):

    def abono(self, lineas, total, tabla=TABLA):
        resultado = calculo.calcular(tabla, lineas, total)
        return resultado and resultado['abono']

    def test_bordes_del_rango(self):
        # El rango es [desde, hasta): $25.00 entra, $49.99 entra al primero, $50.00 ya es del segundo.
        self.assertEqual(self.abono([linea(1, 24.99)], 100), None, 'bajo $25.00 no hay rango: va completo')
        self.assertEqual(self.abono([linea(1, 25.00)], 100), 1000)
        self.assertEqual(self.abono([linea(1, 49.99)], 100), 1000)
        self.assertEqual(self.abono([linea(1, 50.00)], 100), 2000)
        self.assertEqual(self.abono([linea(1, 149.99)], 300), 2000)
        self.assertEqual(self.abono([linea(1, 150.00)], 300), 4500)
        self.assertEqual(self.abono([linea(1, 300.00)], 400), 4500, 'el «hasta» del ÚLTIMO rango sí entra')
        self.assertEqual(self.abono([linea(1, 300.01)], 400), None, 'más arriba del último rango: completo')

    def test_precio_en_el_hueco_o_sin_rangos_paga_completo(self):
        tabla = [(25, 50, 10), (70, 100, 20)]
        self.assertEqual(self.abono([linea(1, 60.00)], 100, tabla), None)
        self.assertEqual(calculo.calcular([], [linea(1, 60)], 100), None)

    def test_cantidad_multiplica_el_abono_de_la_unidad(self):
        # 3 unidades de $60 cada una (subtotal $180): rango 2, abono $20 x 3 = $60.
        resultado = calculo.calcular(TABLA, [linea(3, 180.00)], 192.60)
        self.assertEqual(resultado['abono'], 6000)
        self.assertEqual(resultado['saldo'], 19260 - 6000)

    def test_linea_sin_rango_va_completa_y_mixta_suma(self):
        # Una línea de $10 (sin rango, completa) + otra de $100 (rango 2, abono $20): abono $30.00.
        resultado = calculo.calcular(TABLA, [linea(1, 10.00, 1), linea(1, 100.00, 2)], 117.70)
        self.assertEqual(resultado['abono'], 1000 + 2000)
        self.assertEqual([d['completo'] for d in resultado['desglose']], [True, False])
        self.assertEqual(resultado['saldo'], 11770 - 3000)

    def test_si_ninguna_linea_entra_no_hay_abono(self):
        self.assertIsNone(calculo.calcular(TABLA, [linea(1, 10.00), linea(2, 8.00)], 20))

    def test_el_abono_nunca_alcanza_el_total(self):
        # Una línea de $25 (abono $10) con total $10.00 (p. ej. un cupón enorme): abono >= total, sin abono.
        self.assertIsNone(calculo.calcular(TABLA, [linea(1, 25.00)], 10.00))
        self.assertIsNone(calculo.calcular(TABLA, [linea(1, 25.00)], 10.01 - 0.01))
        self.assertEqual(calculo.calcular(TABLA, [linea(1, 25.00)], 10.01)['saldo'], 1)

    def test_precio_con_oferta_se_compara_ya_con_el_descuento(self):
        # Lista $60, oferta 20% = $48.00 cobrado: cae en el rango 1 (abono $10), no en el 2.
        self.assertEqual(self.abono([linea(1, 48.00)], 60), 1000)

    def test_redondeo_de_centavos(self):
        # 3 unidades que suman $100.00: unitario $33.33 (rango 1, abono $10 x 3 = $30.00).
        resultado = calculo.calcular(TABLA, [linea(3, 100.00)], 107.00)
        self.assertEqual(resultado['desglose'][0]['unitario'], 3333)
        self.assertEqual(resultado['abono'], 3000)
        # 3 unidades que suman $149.99: unitario 4999.67 -> 5000 (medio centavo hacia arriba) = rango 2.
        self.assertEqual(calculo.calcular(TABLA, [linea(3, 149.99)], 160)['desglose'][0]['unitario'], 5000)

    def test_el_abono_de_una_linea_no_pasa_de_su_subtotal(self):
        tabla = [(1.00, 2.00, 0.99)]
        resultado = calculo.calcular(tabla, [linea(1, 1.00), linea(1, 1.00, 2)], 5.00)
        self.assertEqual(resultado['abono'], 198)

    def test_regalos_y_lineas_vacias_no_suman(self):
        resultado = calculo.calcular(TABLA, [linea(1, 0.0, 1), linea(1, 100.0, 2), linea(0, 50, 3)], 107)
        self.assertEqual(resultado['abono'], 2000)

    def test_a_centavos(self):
        self.assertEqual(calculo.a_centavos(0.1 + 0.2), 30)
        self.assertEqual(calculo.a_centavos('10,50'), 1050)
        self.assertEqual(calculo.a_centavos(1.005), 101)       # 1.005 como texto: medio centavo hacia arriba
        for malo in (None, True, 'x', float('nan')):
            with self.assertRaises(ValueError):
                calculo.a_centavos(malo)


@tagged('post_install', '-at_install')
class TestAbonoPorTotal(BaseCase):
    """Un porcentaje según el total de la compra: los tramos que aprobó el dueño (data/abono.json)."""

    TRAMOS = [(40, 45), (80, 40), (0, 35)]

    def abono(self, total, tramos=None, piso=34):
        resultado = calculo.calcular_por_total(tramos or self.TRAMOS, piso, total)
        return resultado and resultado['abono'] / 100

    def test_los_ejemplos_aprobados(self):
        for total, abono in ((23, 11), (32, 15), (41, 17), (44, 18), (47, 19), (58, 24), (74, 30), (89, 32), (95, 34),
                             (125, 44), (40, 18), (40.01, 17), (80, 32), (80.01, 29)):
            with self.subTest(total=total):
                self.assertEqual(self.abono(total), abono)

    def test_siempre_pasa_del_piso_nunca_llega_al_total_y_cuadra(self):
        for centavos in range(150, 30000, 7):
            resultado = calculo.calcular_por_total(self.TRAMOS, 34, centavos / 100)
            if resultado is None:
                self.assertLess(centavos, 300)
                continue
            self.assertGreater(resultado['abono'] * 100, centavos * 34)
            self.assertLess(resultado['abono'], centavos)
            self.assertEqual(resultado['abono'] + resultado['saldo'], centavos)
            self.assertFalse(resultado['abono'] % 100, 'dólares enteros')
        self.assertEqual(self.abono(100, [(0, 34)]), 35, 'justo el 34 % no pasa del 34 %')

    def test_mas_grande_que_el_ultimo_tramo_paga_completo(self):
        self.assertIsNone(self.abono(80.01, [(40, 45), (80, 40)]))
        self.assertIsNone(self.abono(1))
        self.assertIsNone(self.abono(0))

    def test_tramos_malos(self):
        self.assertEqual(calculo.validar_tramos(self.TRAMOS, 34), [])
        for tramos, piso in (([(40, 45), (40, 40)], 34), ([(40, 30)], 34), ([(40, 100)], 34), ([(40, 0)], 0),
                             ([(-1, 45)], 34), ([(40, 45.123)], 34), (self.TRAMOS, 100), (self.TRAMOS, -1)):
            with self.subTest(tramos=tramos, piso=piso):
                self.assertTrue(calculo.validar_tramos(tramos, piso))
