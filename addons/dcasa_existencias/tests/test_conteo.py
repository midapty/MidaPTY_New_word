"""«Hacer inventario»: preparar la lista, contar, importar la hoja, ver diferencias y aplicar."""
import base64
import io

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .comun import BodegaComun


@tagged('post_install', '-at_install')
class TestConteo(BodegaComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cat_a = cls.env['product.category'].create({'name': 'ZZCAT A'})
        cls.cat_b = cls.env['product.category'].create({'name': 'ZZCAT B'})
        cls.pa = cls._prod('ZZ Prod A', 'ZZ-A', cls.cat_a)
        cls.pb = cls._prod('ZZ Prod B', 'ZZ-B', cls.cat_b)
        cls.pc = cls._prod('ZZ Prod C', 'ZZ-C', cls.cat_b)
        cls.env['stock.quant']._update_available_quantity(cls.pc, cls.ubicacion, 4)
        cls.Conteo = cls.env['dcasa.conteo'].with_user(cls.gerencia)

    @classmethod
    def _prod(cls, nombre, codigo, cat):
        return cls.env['product.product'].create({
            'name': nombre, 'default_code': codigo, 'is_storable': True, 'categ_id': cat.id})

    def _conteo(self, **extra):
        return self.Conteo.create({'ubicacion_id': self.ubicacion.id, **extra})

    def test_lista_completa_trae_todas_las_variantes_con_stock_cero(self):
        # El problema original: con todo en cero el «Inventario físico» de Odoo sale vacío.
        c = self._conteo()
        c.action_preparar()
        self.assertEqual(c.state, 'contando')
        productos = c.linea_ids.producto_id
        self.assertTrue({self.pa, self.pb, self.pc} <= set(productos))
        self.assertEqual(c.linea_ids.filtered(lambda ln: ln.producto_id == self.pa).en_sistema, 0)
        self.assertEqual(c.linea_ids.filtered(lambda ln: ln.producto_id == self.pc).en_sistema, 4)
        self.assertEqual(c.contadas, 0)

    def test_por_categoria_solo_esas(self):
        c = self._conteo(modo='categoria', categoria_ids=[Command.set(self.cat_b.ids)])
        c.action_preparar()
        self.assertEqual(c.linea_ids.producto_id, self.pb | self.pc)
        sin = self._conteo(modo='categoria')
        with self.assertRaises(UserError):
            sin.action_preparar()

    def test_no_entran_servicios_ni_archivados(self):
        archivado = self._prod('ZZ Archivado', 'ZZ-X', self.cat_a)
        archivado.active = False
        c = self._conteo()
        c.action_preparar()
        self.assertNotIn(archivado, c.linea_ids.producto_id)
        self.assertFalse(c.linea_ids.filtered(lambda ln: not ln.producto_id.is_storable))

    def test_contar_ver_diferencias_y_aplicar(self):
        c = self._conteo()
        c.action_preparar()
        la = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pa)
        lc = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pc)
        lb = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pb)
        la.contada = 7
        lc.no_hay = True          # el sistema dice 4, contó 0
        lb.contada = 0            # sin marcar «No hay»: no cuenta (queda sin contar)
        self.assertTrue(la.contado and lc.contado and not lb.contado)
        self.assertEqual((la.diferencia, lc.diferencia, lb.diferencia), (7, -4, 0))
        a = self.env['dcasa.conteo.aplicar'].with_user(self.gerencia).create({'conteo_id': c.id})
        self.assertEqual(set(a.linea_ids), {la, lc})
        self.assertEqual((a.suben, a.bajan), (7, 4))
        # La vista previa no cambia ninguna existencia.
        self.assertEqual(self.pa.with_user(self.gerencia).qty_available, 0)
        a.motivo = 'Primer inventario de prueba'
        a.action_aplicar()
        self.assertEqual(c.state, 'aplicado')
        self.assertEqual(self.pa.qty_available, 7)
        self.assertEqual(self.pc.qty_available, 0)
        self.assertEqual(self.pb.qty_available, 0)
        bit = self.env['dcasa.bitacora.bodega'].search([('producto_id', 'in', (self.pa | self.pc).ids)])
        self.assertEqual(len(bit), 2)
        self.assertEqual(set(bit.mapped('motivo')), {'Primer inventario de prueba'})
        self.assertEqual(set(bit.mapped('origen')), {'conteo'})
        self.assertIn('Cambiaron 2', c.resumen)
        with self.assertRaises(UserError):
            c._aplicar('otra vez')
        with self.assertRaises(UserError):
            la.write({'contada': 1})

    def test_el_motivo_es_obligatorio(self):
        c = self._conteo()
        c.action_preparar()
        c.linea_ids.filtered(lambda ln: ln.producto_id == self.pa).contada = 2
        with self.assertRaises(UserError):
            c._aplicar('   ')
        self.assertEqual(self.pa.qty_available, 0)

    def test_sin_contar_nada_no_hay_vista_previa(self):
        c = self._conteo()
        c.action_preparar()
        with self.assertRaises(UserError):
            c.action_ver_diferencias()

    def test_negativos_y_exageradas_se_rechazan(self):
        c = self._conteo()
        c.action_preparar()
        la = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pa)
        for malo in (-1, 10 ** 6):
            with self.assertRaises(Exception, msg=str(malo)):  # noqa: B017  # basta con que falle
                la.contada = malo

    def test_solo_gerencia(self):
        with self.assertRaises(AccessError):
            self.env['dcasa.conteo'].with_user(self.vendedora).create({'ubicacion_id': self.ubicacion.id})
        with self.assertRaises(AccessError):
            self.env['dcasa.conteo'].with_user(self.vendedora).action_abrir()

    def test_action_abrir_sigue_el_conteo_a_medias(self):
        a1 = self.Conteo.action_abrir()
        a2 = self.Conteo.action_abrir()
        self.assertEqual(a1['res_id'], a2['res_id'])

    def test_importar_hoja_csv(self):
        c = self._conteo()
        c.action_preparar()
        csv = ('Código,Producto,Categoría,Ubicación,En el sistema,Cantidad contada\n'
               'ZZ-A,x,,,0,5\nzz-b,x,,,0,0\nZZ-C,x,,,4,\nNO-EXISTE,x,,,0,3\nZZ-A,x,,,0,9\nZZ-X,,,,,abc\n')
        imp = self.env['dcasa.conteo.importar'].with_user(self.gerencia).create({
            'conteo_id': c.id, 'archivo': base64.b64encode(csv.encode()), 'nombre': 'hoja.csv'})
        imp.action_importar()
        la = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pa)
        lb = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pb)
        lc = c.linea_ids.filtered(lambda ln: ln.producto_id == self.pc)
        self.assertFalse(la.contado, 'repetido: no se cambia ninguna de las dos filas')
        self.assertTrue(lb.contado and lb.no_hay and lb.cuenta == 0, 'un 0 en la hoja cuenta como «no hay»')
        self.assertFalse(lc.contado, 'celda vacía: sin contar')
        self.assertIn('NO-EXISTE', imp.resultado)
        self.assertIn('repetido', imp.resultado)
        self.assertIn('abc', imp.resultado)
        self.assertIn('Importé 1', imp.resultado)

    def test_importar_xlsx_y_descargar_hoja(self):
        c = self._conteo()
        c.action_preparar()
        accion = c.action_descargar_hoja()
        self.assertIn('/web/content/', accion['url'])
        adjunto = self.env['ir.attachment'].browse(int(accion['url'].split('/')[3].split('?')[0]))
        import openpyxl
        libro = openpyxl.load_workbook(io.BytesIO(adjunto.raw))
        hoja = libro.active
        encabezado = [cel.value for cel in hoja[1]]
        self.assertEqual(encabezado[0], 'Código')
        self.assertEqual(encabezado[-1], 'Cantidad contada')
        filas = {fila[0].value: fila for fila in hoja.iter_rows(min_row=2)}
        self.assertIn('ZZ-A', filas)
        filas['ZZ-A'][5].value = 6
        salida = io.BytesIO()
        libro.save(salida)
        imp = self.env['dcasa.conteo.importar'].with_user(self.gerencia).create({
            'conteo_id': c.id, 'archivo': base64.b64encode(salida.getvalue()), 'nombre': 'hoja.xlsx'})
        imp.action_importar()
        self.assertEqual(c.linea_ids.filtered(lambda ln: ln.producto_id == self.pa).cuenta, 6)

    def test_hoja_rota_se_explica(self):
        c = self._conteo()
        c.action_preparar()
        for contenido, nombre in ((b'PK\x03\x04basura', 'x.xlsx'), (b'a,b\n1,2\n', 'x.csv')):
            imp = self.env['dcasa.conteo.importar'].with_user(self.gerencia).create({
                'conteo_id': c.id, 'archivo': base64.b64encode(contenido), 'nombre': nombre})
            with self.assertRaises(UserError):
                imp.action_importar()

    def test_primer_inventario_aparece_aunque_el_fisico_de_odoo_salga_vacio(self):
        # Regresión del hallazgo: la lista del asistente no depende de que haya quants en cero.
        self.env['stock.quant'].search([('location_id.usage', '=', 'internal')]).unlink()
        c = self._conteo()
        c.action_preparar()
        self.assertGreaterEqual(len(c.linea_ids), 3)
