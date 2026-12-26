"""La migración que escribe la garantía y los cambios, y la página de Términos que los enseña."""
import importlib.util

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path


@tagged('post_install', '-at_install')
class TestGarantiaYCambios(TransactionCase):

    def test_escribe_solo_lo_vacio(self):
        spec = importlib.util.spec_from_file_location(
            'mig_garantia', file_path('dcasa_invoice/migrations/19.0.2.9.0/post-migrate.py'))
        migracion = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migracion)
        empresa = self.env.company
        empresa.write({'dcasa_factura_garantia': 'La que ya escribí', 'dcasa_factura_cambios': False})
        migracion.migrate(self.env.cr, '19.0.2.8.0')
        self.assertEqual(empresa.dcasa_factura_garantia, 'La que ya escribí')
        self.assertIn('de 3 meses desde la entrega', migracion.TEXTOS['dcasa_factura_garantia'],
                      'no menos que la garantía legal de los bienes nuevos')
        self.assertIn('7 días', empresa.dcasa_factura_cambios)
        self.assertIn('ropa íntima', empresa.dcasa_factura_cambios)
