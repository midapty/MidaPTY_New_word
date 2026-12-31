"""El pulido visual del panel (2026-12-12): un solo dorado, sin restos de azul ni de Oswald, íconos de módulos, estados
vacíos y contraste AA. Lee los archivos de los módulos: no necesita el navegador."""
import re
from pathlib import Path

from odoo.tests import TransactionCase, tagged

from ..marca import colores as C

ADDONS = Path(__file__).resolve().parents[2]
NAVY = '#0F1E3D'
DORADO = '#C9A227'
DORADO_TEXTO = '#8A6D12'
# Los azules y la letra de otra marca que no pueden volver a las hojas del panel y de las pantallas de trabajo.
AZULES_PROHIBIDOS = ('#1340B1', '#0B2A6F', '#0E2A6B', '#0B1F52', '#0F3591')


@tagged('post_install', '-at_install')
class TestPanelModerno(TransactionCase):

    def test_cada_modulo_trae_su_icono_png(self):
        """La página de Ajustes pide /<modulo>/static/description/icon.png de cada módulo: sin el archivo daba 404."""
        sin_icono = [m.name for m in ADDONS.iterdir()
                     if (m / '__manifest__.py').exists() and not (m / 'static/description/icon.png').exists()]
        self.assertEqual(sin_icono, [], 'módulos sin icon.png (404 en Ajustes)')

    def test_un_solo_dorado_de_relleno(self):
        """El acento de fábrica es el dorado de la marca y el botón principal lleva letra azul marino AA."""
        self.assertEqual(C.FABRICA_ACENTO, DORADO)
        self.assertGreaterEqual(C.contraste(DORADO, NAVY), C.MINIMO_TEXTO)
        for tono in ('#D1B047', '#B18F22'):    # al pasar el puntero y apretado
            self.assertGreaterEqual(C.contraste(tono, NAVY), C.MINIMO_TEXTO, tono)
        tokens = (Path(__file__).resolve().parents[1] / 'static/src/scss/tokens.scss').read_text(encoding='utf-8')
        # De día (diseño aprobado el 2026-12-31) el relleno de acción es el azul marino con letra blanca y el dorado
        # queda como detalle (--dc-oro, con letra marino); de noche el relleno sigue siendo el dorado.
        self.assertIn(f'--dc-naranja: {NAVY};', tokens)
        self.assertIn('--dc-en-naranja: #FFFFFF;', tokens)
        self.assertGreaterEqual(C.contraste(NAVY, '#FFFFFF'), C.MINIMO_TEXTO)
        for tono in ('#1D2F57', '#0A152B'):    # al pasar el puntero y apretado
            self.assertIn(tono, tokens)
            self.assertGreaterEqual(C.contraste(tono, '#FFFFFF'), C.MINIMO_TEXTO, tono)
        self.assertIn(f'--dc-oro: {DORADO};', tokens)
        self.assertIn(f'--dc-en-oro: {NAVY};', tokens)
        self.assertIn(f'--dc-amarillo: {DORADO};', tokens)
        oscuro = (Path(__file__).resolve().parents[1] / 'static/src/oscuro/tokens.dark.scss').read_text(
            encoding='utf-8')
        self.assertIn(f'--dc-naranja: {DORADO};', oscuro)
        base = (ADDONS / 'dcasa_base/static/src/scss/primary_variables.scss').read_text(encoding='utf-8')
        self.assertIn(f'$dc-bc-naranja: {DORADO};', base)

    def test_la_letra_dorada_chica_llega_a_aa(self):
        self.assertGreaterEqual(C.contraste(DORADO_TEXTO, '#FFFFFF'), C.MINIMO_TEXTO)
        self.assertGreaterEqual(C.contraste(DORADO_TEXTO, '#FCF8E9'), C.MINIMO_TEXTO)

    def test_las_hojas_no_traen_azules_de_otra_marca_ni_oswald(self):
        """Catálogo, premios, Seguimiento de ventas y demás: marino de la marca y Poppins, no el azul #1340B1 ni
        Oswald."""
        sucias = []
        for hoja in ADDONS.rglob('*.scss'):
            if 'tests' in hoja.parts:
                continue
            # Sin los comentarios: ahí se cuenta la historia, no se pinta nada.
            texto = '\n'.join(linea for linea in hoja.read_text(encoding='utf-8').split('\n')
                              if not linea.lstrip().startswith('//'))
            for azul in AZULES_PROHIBIDOS:
                if azul.lower() in texto.lower():
                    sucias.append(f'{hoja.relative_to(ADDONS)}: {azul}')
            for letra in ('Oswald', 'Anton', 'Inter'):
                if re.search(rf'["\']{letra}["\']', texto):
                    sucias.append(f'{hoja.relative_to(ADDONS)}: {letra}')
        self.assertEqual(sucias, [])

    def test_el_inicio_no_repite_los_avisos_de_por_hacer(self):
        """«711 productos sin costo» salía dos veces (en «Por hacer» y en una tira de avisos más abajo)."""
        xml = (Path(__file__).resolve().parents[1] / 'static/src/xml/inicio.xml').read_text(encoding='utf-8')
        # Desde el día 1 la tira de abajo solo muestra los avisos que NO están ya en «Por hacer» (``avisosAparte``).
        self.assertIn('t-if="avisosAparte.length" class="o_dcasa_atencion"', xml)
        self.assertIn('t-foreach="avisosAparte"', xml)
        self.assertNotIn('t-foreach="d.atencion"', xml)
        js = (Path(__file__).resolve().parents[1] / 'static/src/js/inicio.js').read_text(encoding='utf-8')
        self.assertIn('this.state.datos?.atencion', js, 'los avisos siguen saliendo, una sola vez, en «Por hacer»')
        self.assertIn('!yaEnPorHacer.has(a.clave)', js, 'la tira de abajo no repite lo que ya está en «Por hacer»')

    def test_los_botones_inteligentes_no_se_montan_sobre_el_paginador(self):
        """Los botones de la ficha (Entrega 1, Facturas 1…) van en su propia fila, de una línea cada uno."""
        scss = (Path(__file__).resolve().parents[1] / 'static/src/scss/zz_pulido.scss').read_text(encoding='utf-8')
        self.assertIn('.o_control_panel_main:has(.o-form-buttonbox)', scss)
        self.assertIn('grid-template-areas: "titulo pagina" "botones botones"', scss)
        self.assertIn('flex-direction: row', scss, 'nombre y cifra juntos: «Entrega 1», no partido')

    def test_cada_entrada_del_panel_lleva_a_una_pantalla(self):
        """«Productos» (barra de abajo y «Más») volvía a Inicio: era un menú padre sin acción. Ahora o tiene acción o
        baja a un hijo que la tiene (y el JS baja solo, ``primeroConAccion``)."""
        import json
        mapa = json.loads((Path(__file__).resolve().parents[1] / 'data/mapa_panel.json').read_text(encoding='utf-8'))
        sin_pantalla = []
        for grupo in mapa['grupos']:
            for entrada in grupo['apps']:
                menu = self.env.ref(entrada['xmlid'], raise_if_not_found=False)
                if not menu or entrada['xmlid'] == 'base.menu_tests':
                    continue    # módulo sin instalar, o el menú de pruebas (solo modo desarrollador)
                if not menu.action and not menu.child_id.filtered('action') and not any(
                        h.child_id.filtered('action') for h in menu.child_id):
                    sin_pantalla.append(entrada['xmlid'])
        self.assertEqual(sin_pantalla, [], 'entradas del panel que no abren ninguna pantalla')
        js = (Path(__file__).resolve().parents[1] / 'static/src/js/barra_lateral.js').read_text(encoding='utf-8')
        self.assertIn('item = primeroConAccion(item);', js)

    def test_la_tableta_apila_las_tarjetas_y_el_dedo_alcanza_los_botones(self):
        scss = (Path(__file__).resolve().parents[1] / 'static/src/scss/zz_pulido.scss').read_text(encoding='utf-8')
        self.assertRegex(
            scss, r"@media \(max-width: 1199\.98px\)\s*\{\s*\.dcasa_ped_resumen \{ grid-template-columns: minmax"
        )
        self.assertIn('.o_form_button_save', scss)
        self.assertIn('min-width: 44px;', scss)

    def test_la_franja_del_bot_solo_para_gerencia(self):
        js = (ADDONS / 'dcasa_conversaciones/static/src/js/conversaciones.js').read_text(encoding='utf-8')
        self.assertIn('if (!this.almacen.usuario.es_gerencia) {\n            return null;', js)


@tagged('post_install', '-at_install')
class TestPedidoArribaYFiltrosAlaVista(TransactionCase):
    """Pedido del dueño (2026-12-19): en la cotización todo arriba y los productos abajo; en Productos, «Existencias
    por variante» primero y los filtros en renglones en la computadora (hay equipos que no deslizan de lado)."""

    RAIZ = Path(__file__).resolve().parents[1] / 'static/src'

    def test_la_cotizacion_pone_los_productos_abajo_a_todo_el_ancho(self):
        scss = (self.RAIZ / 'scss/pantallas.scss').read_text(encoding='utf-8')
        self.assertIn('> .o_widget_dcasa_mas_datos { grid-column: 1 / -1; grid-row: 2;', scss)
        self.assertIn('> .o_notebook { grid-column: 1 / -1; grid-row: 5;', scss)

    def test_existencias_por_variante_va_primero_en_la_fila(self):
        xml = (self.RAIZ / 'xml/filtros_rapidos.xml').read_text(encoding='utf-8')
        fila = xml[xml.index('class="o_dcasa_filtros_rapidos'):]
        self.assertLess(fila.index('dcasa_interfaz.InterruptorVariantes'), fila.index('Filtrar:'))
        scss = (self.RAIZ / 'scss/zz_pulido.scss').read_text(encoding='utf-8')
        self.assertRegex(scss, r'@media \(min-width: 768px\) \{\s*\.o_dcasa_filtros_rapidos \{\s*flex-wrap: wrap;')
