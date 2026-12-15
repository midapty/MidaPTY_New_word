"""Textos del proveedor fuera de lo visible: DROPI, «al mayor», correos, políticas e imágenes rotas."""
import os
import tempfile

from odoo.addons.dcasa_catalogo.depuracion import depurar_html, srcs_relativos
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

PRODUCTO = '<p>Faja moldeadora de alta compresión.</p><ul><li>Material suave</li><li>Broche inferior</li></ul>'
DROPI = ('<p>SOMOS MAYORISTAS FABRICANTES la cantidad pautada en DROPI corresponde a lo que reservamos.</p>'
         '<p>Vendemos al mayor, escribe al 6797-8894.</p>')
CORREO = '<p>Contáctanos en <a href="mailto:ajeno@example.com">ajeno@</a><a href="gmail.com">gmail.com</a></p>'
POLITICA = ('<p><strong>POLITICAS DE GARANTIA DE CAMBIOS O REEMBOLSOS</strong></p>'
            '<p>Tenemos una política de devolución de 7 días.</p><ul><li>Duración: 10 días</li></ul>')
IMG = '<p><img src="IMAGENES_CATALOGO_DROPI_PANAMA/ID-1/descripcion-01.png"/> Hidrata todo el día.</p>'


@tagged('post_install', '-at_install')
class TestDepurarHtml(TransactionCase):

    def test_lo_del_producto_se_conserva_tal_cual(self):
        nuevo, quitado, resueltas = depurar_html(PRODUCTO)
        self.assertEqual(nuevo, PRODUCTO)
        self.assertEqual((quitado, resueltas), ([], []))

    def test_quita_dropi_mayoristas_correos_y_telefonos(self):
        nuevo, quitado, _ = depurar_html(PRODUCTO + DROPI + CORREO)
        self.assertIn('Faja moldeadora', nuevo)
        for prohibido in ('DROPI', 'MAYORISTAS', 'al mayor', 'ajeno', 'gmail', '6797', 'mailto'):
            self.assertNotIn(prohibido, nuevo)
        self.assertEqual(len(quitado), 3)

    def test_quita_la_politica_y_todo_lo_que_sigue_al_titulo(self):
        nuevo, quitado, _ = depurar_html(PRODUCTO + POLITICA + '<p>Texto suelto de la sección.</p>')
        self.assertNotIn('GARANTIA', nuevo)
        self.assertNotIn('devolución', nuevo)
        self.assertNotIn('Texto suelto', nuevo)
        self.assertIn('Faja moldeadora', nuevo)

    def test_no_confunde_palabras_del_producto(self):
        texto = ('<p>Controla los cambios hormonales de la piel.</p><p>Permite mayor elasticidad.</p>'
                 '<p>Garantizamos su frescura.</p>')
        nuevo, quitado, _ = depurar_html(texto)
        self.assertEqual(nuevo, texto)
        self.assertEqual(quitado, [])

    def test_renglon_de_lista_y_lista_vacia(self):
        nuevo, quitado, _ = depurar_html('<p>Útil.</p><ul><li>Garantía de 10 días</li></ul>')
        self.assertEqual(nuevo.strip(), '<p>Útil.</p>')
        self.assertEqual(len(quitado), 1)

    def test_imagen_relativa_sin_archivo_se_quita_y_con_archivo_se_resuelve(self):
        self.assertEqual(srcs_relativos(IMG), ['IMAGENES_CATALOGO_DROPI_PANAMA/ID-1/descripcion-01.png'])
        self.assertEqual(srcs_relativos('<img src="https://x.test/a.png"/><img src="/web/image/3"/>'), [])
        nuevo, quitado, resueltas = depurar_html(IMG)
        self.assertNotIn('<img', nuevo)
        self.assertIn('Hidrata', nuevo)
        self.assertEqual(quitado, ['imagen rota: IMAGENES_CATALOGO_DROPI_PANAMA/ID-1/descripcion-01.png'])
        nuevo, quitado, resueltas = depurar_html(IMG, lambda ruta: '/web/image/77')
        self.assertIn('src="/web/image/77"', nuevo)
        self.assertEqual((quitado, len(resueltas)), ([], 1))

    def test_si_todo_era_del_proveedor_queda_vacia(self):
        nuevo, quitado, _ = depurar_html(DROPI + CORREO + POLITICA)
        self.assertFalse(nuevo)
        self.assertTrue(quitado)


@tagged('post_install', '-at_install')
class TestDepurarDescripciones(TransactionCase):

    def _producto(self, nombre, html):
        return self.env['product.template'].create({
            'name': nombre, 'description_ecommerce': html, 'list_price': 10, 'is_published': True})

    def test_limpia_registra_marca_lo_vacio_y_se_puede_deshacer(self):
        from odoo.addons.dcasa_catalogo.depuracion import depurar_descripciones
        con_texto = self._producto('ZZDEP CON TEXTO', PRODUCTO + DROPI + POLITICA)
        vacio = self._producto('ZZDEP VACIO', DROPI + CORREO)
        limpio = self._producto('ZZDEP LIMPIO', PRODUCTO)
        res = depurar_descripciones(self.env, None, con_texto | vacio | limpio)
        self.assertEqual((res['revisados'], res['limpiados']), (3, 2))
        self.assertEqual(res['vacias'], [vacio.display_name])
        self.assertNotIn('DROPI', con_texto.description_ecommerce)
        self.assertIn('Faja moldeadora', con_texto.description_ecommerce)
        self.assertFalse(vacio.description_ecommerce)
        self.assertTrue(vacio.dcasa_descripcion_pendiente)
        self.assertFalse(con_texto.dcasa_descripcion_pendiente)
        self.assertEqual(limpio.description_ecommerce, PRODUCTO)
        registro = self.env['dcasa.catalogo.limpieza'].search([('plantilla_id', '=', con_texto.id)])
        self.assertEqual(len(registro), 1)
        self.assertIn('DROPI', registro.antes)
        self.assertIn('DROPI', registro.quitado)
        # Idempotente: una segunda pasada no toca nada.
        res2 = depurar_descripciones(self.env, None, con_texto | vacio | limpio)
        self.assertEqual(res2['limpiados'], 0)
        # Escribir la descripción nueva desmarca el aviso.
        vacio.description_ecommerce = '<p>Mi texto propio.</p>'
        self.assertFalse(vacio.dcasa_descripcion_pendiente)
        # Deshacer: vuelve lo de antes; si cambió después, no.
        gerente = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Gerente dep', 'login': 'gerente_dep', 'group_ids': [
                (6, 0, [self.env.ref('base.group_user').id, self.env.ref('product.group_product_manager').id])]})
        registro.with_user(gerente).action_deshacer()
        self.assertIn('DROPI', con_texto.description_ecommerce)
        self.assertTrue(registro.revertida)
        with self.assertRaises(UserError):
            registro.with_user(gerente).action_deshacer()
        reg_vacio = self.env['dcasa.catalogo.limpieza'].search([('plantilla_id', '=', vacio.id)])
        with self.assertRaises(UserError):
            reg_vacio.with_user(gerente).action_deshacer()   # ya tiene el texto de la dueña

    def test_imagen_existente_se_guarda_publica_y_la_ausente_se_quita(self):
        from odoo.addons.dcasa_catalogo.depuracion import depurar_descripciones
        png = (b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4'
               b'\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82')
        with tempfile.TemporaryDirectory() as carpeta:
            os.makedirs(os.path.join(carpeta, 'IMAGENES_CATALOGO_DROPI_PANAMA', 'ID-1'))
            with open(os.path.join(carpeta, 'IMAGENES_CATALOGO_DROPI_PANAMA', 'ID-1', 'descripcion-01.png'), 'wb') as f:
                f.write(png)
            hay = self._producto('ZZDEP IMG HAY', IMG)
            falta = self._producto('ZZDEP IMG FALTA', '<p>Texto.</p><img '
                                                      'src="IMAGENES_CATALOGO_DROPI_PANAMA/ID-9/x.png"/>')
            res = depurar_descripciones(self.env, carpeta, hay | falta)
        self.assertEqual((res['imagenes_resueltas'], res['imagenes_quitadas']), (1, 1))
        self.assertRegex(hay.description_ecommerce, r'src="/web/image/\d+"')
        adjunto = self.env['ir.attachment'].search([('res_model', '=', 'product.template'), ('res_id', '=', hay.id)])
        self.assertTrue(adjunto.public)
        self.assertNotIn('<img', falta.description_ecommerce)
        self.assertIn('Texto', falta.description_ecommerce)
        for p in (hay, falta):
            self.assertNotIn('DROPI', p.description_ecommerce)


@tagged('post_install', '-at_install')
class TestCodigoDelProveedorEnLaLinea(TransactionCase):

    def test_la_linea_de_la_cotizacion_no_lleva_el_codigo_drp(self):
        drp = self.env['product.product'].create(
            {'name': 'ZZDRP PRODUCTO', 'default_code': 'DRP-9999', 'list_price': 5})
        propio = self.env['product.product'].create({'name': 'ZZPROPIO', 'default_code': 'ZZ-001', 'list_price': 5})
        self.assertNotIn('DRP-', drp.get_product_multiline_description_sale())
        self.assertIn('ZZDRP PRODUCTO', drp.get_product_multiline_description_sale())
        self.assertIn('ZZ-001', propio.get_product_multiline_description_sale(), 'otros códigos no se tocan')
        orden = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'CLIENTE DRP'}).id,
            'order_line': [(0, 0, {'product_id': drp.id, 'product_uom_qty': 1})]})
        self.assertNotIn('DRP-', orden.order_line.name)
