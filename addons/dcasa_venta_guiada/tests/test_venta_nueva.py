"""«Nueva venta»: la vista previa cuadra con el pedido, avisa qué falta y arma la venta de principio a fin."""
from odoo import Command
from odoo.addons.dcasa_pedidos.tests.comun_acciones import AccionesComun
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestVentaNueva(AccionesComun, TransactionCase):

    def setUp(self):
        super().setUp()
        # El formato lo manda el idioma de la tienda (Ajustes › Idiomas), igual que en las listas del panel. Aquí se
        # fija coma decimal y miles con punto («$ 2.650,00»); en otra configuración sale con la suya.
        lang = self.env['res.lang']._activate_lang('es_419')
        lang.write({'decimal_point': ',', 'thousands_sep': '.'})
        self.vendedora.lang = 'es_419'

    def venta(self, usuario=None, cantidad=2, **valores):
        venta = self.env['dcasa.venta.nueva'].with_user(usuario or self.vendedora).with_context(
            lang='es_419').create(dict({
            'partner_id': self.cliente.id,
            'linea_ids': [Command.create({'product_id': self.producto.id, 'cantidad': cantidad})]}, **valores))
        return venta

    def test_faltantes_en_palabras_sencillas(self):
        vacia = self.env['dcasa.venta.nueva'].with_user(self.vendedora).create({})
        cotizar, confirmar = vacia._faltantes()
        self.assertEqual(len(cotizar), 2)
        self.assertIn('Elige el cliente', cotizar[0])
        self.assertIn('Agrega al menos un producto', cotizar[1])
        self.assertIn('Elige cómo se entrega', ' '.join(confirmar))
        self.assertTrue(vacia.hay_faltantes)
        self.assertIn('Para guardar la cotización falta', vacia.faltan)
        with self.assertRaisesRegex(UserError, 'Todavía no se puede crear'):
            vacia.action_crear_cotizacion()
        completa = self.venta(entrega='retiro')
        self.assertFalse(completa.hay_faltantes)
        a_domicilio = self.venta(entrega='domicilio')
        self.assertIn('dirección de entrega', ' '.join(a_domicilio._faltantes()[1]))
        with self.assertRaisesRegex(UserError, 'dirección'):
            a_domicilio.action_facturar()

    def test_la_vista_previa_cuadra_con_el_pedido(self):
        venta = self.venta(entrega='domicilio', direccion='Calle 50', costo_envio=5.0)
        self.assertEqual((venta.subtotal, venta.envio, venta.impuestos, venta.total), (200.0, 5.0, 14.0, 219.0))
        self.assertIn('$\xa0200,00', venta.vista_previa)
        self.assertIn('$\xa014,00', venta.vista_previa)
        orden = self.env['sale.order'].browse(venta.action_crear_cotizacion()['res_id'])
        self.assertEqual(orden.state, 'draft')
        self.assertEqual(round(orden.amount_total, 2), venta.total)
        self.assertEqual(round(orden.amount_untaxed, 2), venta.subtotal + venta.envio)
        self.assertEqual(round(orden.amount_tax, 2), venta.impuestos)
        self.assertEqual(orden.user_id, self.vendedora)

    def test_retiro_en_tienda_no_suma_envio(self):
        venta = self.venta(entrega='retiro')
        self.assertEqual((venta.envio, venta.total), (0.0, 214.0))
        orden = self.env['sale.order'].browse(venta.action_crear_cotizacion()['res_id'])
        self.assertEqual(round(orden.amount_total, 2), 214.0)

    def test_envio_por_confirmar_se_dice(self):
        venta = self.venta(entrega='domicilio', direccion='Calle 50')
        self.assertIn('Por confirmar', venta.vista_previa)

    def test_la_venta_que_cuenta_no_incluye_el_envio(self):
        venta = self.venta(entrega='domicilio', direccion='Calle 50', costo_envio=5.0)
        self.assertIn('es la de productos ($\xa0200,00)', venta.vista_previa)

    def test_confirmar_y_crear_factura_deja_la_factura_publicada(self):
        venta = self.venta(entrega='retiro')
        accion = venta.action_facturar()
        factura = self.env['account.move'].browse(accion['res_id'])
        self.assertEqual((factura.state, factura.move_type, factura.amount_total), ('posted', 'out_invoice', 214.0))
        orden = factura.line_ids.sale_line_ids.order_id
        self.assertEqual((orden.state, orden.invoice_status), ('sale', 'invoiced'))

    def test_la_vendedora_no_cobra_desde_nueva_venta(self):
        venta = self.venta(entrega='retiro', cobro='ahora', diario_id=self.efectivo.id)
        with self.assertRaisesRegex(UserError, 'Caja'):
            venta.action_cobrar()
        self.assertFalse(self.env['sale.order'].search([('partner_id', '=', self.cliente.id), ('state', '=', 'sale'),
                                                        ('create_uid', '=', self.vendedora.id)]))

    def test_gerencia_cobra_todo_en_un_paso(self):
        venta = self.venta(usuario=self.gerencia, entrega='retiro', cobro='ahora', diario_id=self.efectivo.id,
                           referencia='R-1')
        orden = self.env['sale.order'].browse(venta.action_cobrar()['res_id'])
        self.assertEqual((orden.state, orden.invoice_status, orden.invoice_ids.payment_state in ('paid', 'in_payment')),
                         ('sale', 'invoiced', True))
        self.assertEqual(self.dinero_neto(), 214.0)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)

    def test_cobrar_con_un_abono_deja_saldo(self):
        venta = self.venta(usuario=self.gerencia, entrega='retiro', cobro='ahora', diario_id=self.efectivo.id,
                           tipo_cobro='parcial', monto_cobro=100.0)
        orden = self.env['sale.order'].browse(venta.action_cobrar()['res_id'])
        self.assertEqual(orden.invoice_ids.amount_residual, 114.0)
        self.assertEqual(orden.dcasa_estado_simple, 'abono')

    def test_un_abono_igual_o_mayor_al_total_se_avisa(self):
        venta = self.venta(usuario=self.gerencia, entrega='retiro', cobro='ahora', diario_id=self.efectivo.id,
                           tipo_cobro='parcial', monto_cobro=500.0)
        self.assertIn('menor que el total', ' '.join(venta._faltantes()[1]))
        with self.assertRaises(UserError):
            venta.action_cobrar()

    def test_si_algo_falla_no_queda_nada_a_medias(self):
        venta = self.venta(usuario=self.gerencia, entrega='retiro', cobro='ahora', diario_id=self.efectivo.id,
                           tipo_cobro='parcial', monto_cobro=500.0)
        antes = self.env['sale.order'].search_count([])
        with self.assertRaises(UserError):
            venta.action_cobrar()
        self.assertEqual(self.env['sale.order'].search_count([]), antes)

    def test_cliente_nuevo_se_crea_y_se_reutiliza_por_celular(self):
        venta = self.env['dcasa.venta.nueva'].with_user(self.vendedora).create({
            'cliente_nuevo': True, 'cliente_nombre': 'Rosa Prueba Nueva', 'cliente_celular': '6555-0101',
            'linea_ids': [Command.create({'product_id': self.producto.id, 'cantidad': 1})], 'entrega': 'retiro'})
        orden = self.env['sale.order'].browse(venta.action_crear_cotizacion()['res_id'])
        self.assertEqual(orden.partner_id.name, 'Rosa Prueba Nueva')
        self.assertIn('6555-0101', orden.partner_id.phone)
        otra = self.env['dcasa.venta.nueva'].with_user(self.vendedora).create({
            'cliente_nuevo': True, 'cliente_nombre': 'Otro nombre', 'cliente_celular': '6555 0101'})
        self.assertEqual(otra._cliente().name, orden.partner_id.name, 'el mismo celular es el mismo cliente')

    def test_nueva_venta_se_ve_para_quien_vende_y_el_cobro_solo_para_caja(self):
        venta = self.venta()
        self.assertFalse(venta.puede_cobrar)
        self.assertTrue(venta.with_user(self.caja).puede_cobrar)

    def test_el_menu_y_la_accion_existen(self):
        accion = self.env.ref('dcasa_venta_guiada.action_venta_nueva')
        self.assertEqual((accion.res_model, accion.target), ('dcasa.venta.nueva', 'new'))
        self.assertTrue(self.env.ref('dcasa_venta_guiada.menu_venta_nueva'))

    def test_en_el_pedido_la_accion_principal_es_el_primer_boton(self):
        """En el celular solo se ve el primer botón: «Confirmar» (cotización) o «Cobrar» (Caja), no el de WhatsApp."""
        from lxml import etree
        orden = self.env['sale.order'].with_user(self.caja).create({'partner_id': self.cliente.id})
        arch = orden.get_view(view_type='form')['arch']
        botones = etree.fromstring(arch).xpath('//header/button')
        self.assertEqual([b.get('id') for b in botones[:2]], ['dcasa_confirmar_primero', 'dcasa_cobrar'])
        nativos = [b for b in botones if b.get('name') == 'action_confirm' and b.get('id') != 'dcasa_confirmar_primero']
        self.assertTrue(all(b.get('invisible') in ('1', 'True', 'true') for b in nativos), 'no se repite «Confirmar»')

    def test_formato_de_la_tienda_en_miles_y_cantidades(self):
        venta = self.venta(entrega='retiro', cantidad=13)   # 13 × $100 = $1.300 (miles con punto)
        self.assertIn('$\xa01.300,00', venta.vista_previa)
        self.assertNotIn('1,300.00', venta.vista_previa)

    def test_aviso_de_faltante_sin_punto_cero_y_entero_debajo_de_los_productos(self):
        self.assertTrue(self.producto.is_storable)
        hay = int(self.producto.qty_available)
        venta = self.venta(entrega='retiro', cantidad=hay + 30)
        aviso = venta.linea_ids.aviso
        self.assertIn(f'Solo hay {hay} en existencia', aviso)
        self.assertNotIn(f'{hay}.0', aviso)
        self.assertTrue(venta.hay_avisos_lineas)
        self.assertIn(f'Solo hay {hay} en existencia', venta.avisos_lineas)

    def test_la_direccion_del_cliente_no_trae_comas_sobrantes(self):
        from odoo.addons.dcasa_venta_guiada.models.venta_nueva import limpiar_direccion
        self.assertEqual(limpiar_direccion('Calle 50, Edificio Ejemplo, , Panamá  , '),
                         'Calle 50, Edificio Ejemplo, Panamá')
        self.assertEqual(limpiar_direccion('Calle 50\nPanamá\nPanamá'), 'Calle 50, Panamá')
        self.assertEqual(limpiar_direccion(False), '')
