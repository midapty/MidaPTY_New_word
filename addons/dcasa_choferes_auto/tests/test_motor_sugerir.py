"""La regla de reparto (Python puro): zona, misma ruta, carga, tope y sin choferes."""

from odoo.addons.dcasa_choferes_auto.motor import sugerir
from odoo.tests import tagged
from odoo.tests.common import BaseCase


def entrega(n, zona, km=10.0):
    return {'id': n, 'zona': zona, 'km': km}


def chofer(n, zonas='', carga=0, tope=0):
    return {'id': n, 'zonas': zonas, 'carga': carga, 'tope': tope}


def de(asignadas):
    return {a['entrega']: a['chofer'] for a in asignadas}


@tagged('post_install', '-at_install')
class TestSugerir(BaseCase):
    def test_zona_sin_tildes_ni_mayusculas(self):
        self.assertTrue(sugerir.cubre('La Chorrera, Arraiján', 'Barrio Colón, la chorrera'))
        self.assertTrue(sugerir.cubre('arraijan', 'Arraiján Cabecera'))
        self.assertFalse(sugerir.cubre('Colón', 'La Chorrera'))
        self.assertFalse(sugerir.cubre('', 'La Chorrera'))
        self.assertFalse(sugerir.cubre('La Chorrera', ''))

    def test_quien_cubre_la_zona_se_la_lleva(self):
        asignadas, sin = sugerir.sugerir(
            [entrega(1, 'La Chorrera'), entrega(2, 'Colón')], [chofer(10, 'Colón'), chofer(11, 'La Chorrera')]
        )
        self.assertEqual(de(asignadas), {1: 11, 2: 10})
        self.assertEqual([a['motivo'] for a in asignadas], [sugerir.MOTIVO_ZONA] * 2)
        self.assertEqual(sin, [])

    def test_sin_quien_cubra_gana_el_que_menos_lleva(self):
        asignadas, _ = sugerir.sugerir(
            [entrega(1, 'Penonomé')], [chofer(10, 'Colón', carga=3), chofer(11, 'David', carga=1)]
        )
        self.assertEqual(de(asignadas), {1: 11})
        self.assertEqual(asignadas[0]['motivo'], sugerir.MOTIVO_CARGA)

    def test_la_misma_zona_va_junta_si_no_se_pasa_de_la_holgura(self):
        # Dos choferes sin zona: la segunda entrega de la misma zona va con quien ya va por ahí (lleva 1 vs 0).
        asignadas, _ = sugerir.sugerir(
            [entrega(1, 'La Chorrera', 5), entrega(2, 'La Chorrera', 6)], [chofer(10), chofer(11)]
        )
        self.assertEqual(de(asignadas), {1: 10, 2: 10})
        self.assertEqual(asignadas[1]['motivo'], sugerir.MOTIVO_RUTA)

    def test_pasada_la_holgura_se_reparte(self):
        entregas = [entrega(n, 'La Chorrera', n) for n in range(1, 5)]
        asignadas, _ = sugerir.sugerir(entregas, [chofer(10), chofer(11)])
        cuentas = {c: list(de(asignadas).values()).count(c) for c in (10, 11)}
        self.assertEqual(sorted(cuentas.values()), [2, 2], 'no se queda uno con todo')

    def test_el_tope_se_respeta(self):
        asignadas, sin = sugerir.sugerir(
            [entrega(1, 'A', 1), entrega(2, 'B', 2), entrega(3, 'C', 3)],
            [chofer(10, carga=1, tope=2), chofer(11, carga=2, tope=2)],
        )
        self.assertEqual(de(asignadas), {1: 10})
        self.assertEqual({s['entrega'] for s in sin}, {2, 3})
        self.assertTrue(all(s['razon'] == sugerir.SIN_CUPO for s in sin))

    def test_sin_choferes_nada_se_asigna(self):
        asignadas, sin = sugerir.sugerir([entrega(1, 'A')], [])
        self.assertEqual(asignadas, [])
        self.assertEqual(sin, [{'entrega': 1, 'razon': sugerir.SIN_CHOFERES}])

    def test_lo_mas_cerca_se_reparte_primero_y_no_cambia_lo_recibido(self):
        entregas = [entrega(1, 'Lejos', 50), entrega(2, 'Cerca', 5)]
        copia = [dict(e) for e in entregas]
        asignadas, _ = sugerir.sugerir(entregas, [chofer(10, tope=1), chofer(11, tope=1)])
        self.assertEqual([a['entrega'] for a in asignadas], [2, 1])
        self.assertEqual(entregas, copia)

    def test_el_orden_de_la_ficha_desempata(self):
        asignadas, _ = sugerir.sugerir([entrega(1, 'A')], [chofer(11), chofer(10)])
        self.assertEqual(de(asignadas), {1: 11})
