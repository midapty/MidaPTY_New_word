"""Guardia de textos que ve el cliente (auditoría 2026-12-12): sin tienda física, sin «usted» en la ubicación y el
carrito, sin «PENDIENTE» sembrado en los papeles. Lee el código fuente: no necesita Odoo."""
import os
import re
import unittest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ADDONS = os.path.join(RAIZ, 'addons')
EXT = ('.py', '.xml', '.js', '.json')


def archivos():
    for d, ds, fs in os.walk(ADDONS):
        ds[:] = [x for x in ds if x not in ('tests', 'node_modules', 'lib', 'migrations')]
        for f in fs:
            if f.endswith(EXT):
                yield os.path.join(d, f)


def buscar(patron, solo=None):
    rx = re.compile(patron)
    halladas = []
    for ruta in archivos():
        rel = os.path.relpath(ruta, ADDONS)
        if solo and not any(rel.startswith(s) for s in solo):
            continue
        with open(ruta, encoding='utf-8', errors='ignore') as f:
            lineas = f.read().splitlines()
        for n, linea in enumerate(lineas, 1):
            if linea.lstrip().startswith(('#', '//', '*', '<!--')):
                continue
            if rx.search(linea):
                halladas.append(f'{rel}:{n}: {linea.strip()[:120]}')
    return halladas


class TextosDelCliente(unittest.TestCase):

    def test_la_tienda_es_solo_en_linea(self):
        """MidaPTY no tiene local: nada manda al cliente a «pasar por la tienda»."""
        self.assertEqual(buscar(r'(?i)pas(a|ar|e|es)\s+por\s+la\s+tienda'), [])
        self.assertEqual(buscar(r'Cotizaciones abiertas en tienda'), [])

    def test_tuteo_en_la_ubicacion_y_el_asistente_de_la_tienda(self):
        usted = (r"Marque su|Escriba el n|espere un minuto|vuelva a intent|Cuéntenos|intente otra|usar su ubicación"
                 r"|Escríbanos|Escríbame el barrio, el PH")
        self.assertEqual(buscar(usted, solo=('dcasa_ubicacion/controllers', 'dcasa_brian_tienda/static',
                                             'dcasa_brian_tienda/controllers')), [])

    def test_los_papeles_no_siembran_pendiente(self):
        with open(os.path.join(ADDONS, 'dcasa_invoice/models/res_company.py'), encoding='utf-8') as f:
            texto = f.read()
        self.assertIn('TEXTOS_INICIALES = {}', texto)

    def test_las_paginas_legales_no_imprimen_pendiente(self):
        self.assertEqual(buscar(r'PENDIENTE', solo=('website_dcasa/views/legal_templates.xml',)), [])

    def test_nombres_de_archivo_y_menus_sin_rastros_del_molde(self):
        molde = 'dca' + 'sa'
        self.assertEqual(buscar(rf'(cotizacion|mi-cuarto|envios|brian)-{molde}'), [])
        self.assertEqual(buscar('Zona de ' + 'Ataque'), [])

    def test_titulos_tecnicos_de_pestana(self):
        """Los modelos de ajustes que se abren en pantalla tienen un nombre legible para la pestaña."""
        with open(os.path.join(ADDONS, 'website_dcasa/models/portada.py'), encoding='utf-8') as f:
            texto = f.read()
        self.assertIn('def _compute_display_name', texto)


if __name__ == '__main__':
    unittest.main()
