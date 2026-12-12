"""Escáner › Contar: buscar por nombre trae TODAS las coincidencias, de a páginas, con su total."""
from odoo.addons.dcasa_barras.models.barras import POR_PAGINA_NOMBRE
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .comun import BarrasCommon


@tagged('post_install', '-at_install')
class TestBusquedaNombre(BarrasCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cantidad = POR_PAGINA_NOMBRE + 5
        for n in range(cls.cantidad):
            cls.producto(f'ZZFAJA SHORT PRUEBA talla {n:02d}', f'ZZT-FAJA-{n:02d}')

    def test_el_nombre_sale_con_su_total_y_en_paginas(self):
        p1 = self.Barras.buscar_por_nombre_pagina('zzfaja short')
        self.assertEqual(p1['total'], self.cantidad)
        self.assertEqual(len(p1['productos']), POR_PAGINA_NOMBRE)
        self.assertTrue(p1['hay_mas'])
        p2 = self.Barras.buscar_por_nombre_pagina('zzfaja short', 1)
        self.assertEqual(len(p2['productos']), 5)
        self.assertFalse(p2['hay_mas'])
        ids = [p['id'] for p in p1['productos'] + p2['productos']]
        self.assertEqual(len(set(ids)), self.cantidad, 'todas las coincidencias, sin repetir ni perder')

    def test_mas_de_ocho_ya_no_se_recorta(self):
        # Antes buscar_por_nombre devolvía como mucho 8: quien buscaba «faja short» no veía las demás.
        self.assertGreater(len(self.Barras.buscar_por_nombre_pagina('zzfaja short')['productos']), 8)

    def test_sin_coincidencias_o_texto_corto(self):
        self.assertEqual(self.Barras.buscar_por_nombre_pagina('zzzzninguno')['total'], 0)
        self.assertEqual(self.Barras.buscar_por_nombre_pagina('x')['productos'], [])
        for malo in (-3, True, 'a', None):
            self.assertEqual(self.Barras.buscar_por_nombre_pagina('zzfaja short', malo)['pagina'], 0)

    def test_un_nombre_no_es_un_codigo(self):
        r = self.Barras.buscar('zzfaja short')
        self.assertEqual(r['resultado'], 'no_encontrado')
        self.assertEqual(self.Barras.buscar_por_nombre_pagina(r['codigo'])['total'], self.cantidad)

    def test_pide_ser_de_inventario(self):
        with self.assertRaises(AccessError):
            self.como(self.sin_inventario).buscar_por_nombre_pagina('zzfaja')
