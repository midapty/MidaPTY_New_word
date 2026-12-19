"""La búsqueda única y las ocho vistas guardadas, con pedidos reales de prueba."""
from odoo import Command
from odoo.addons.dcasa_pedidos.models.sale_order_buscar import PARAMETRO_STOCK_BAJO
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.safe_eval import safe_eval

from .test_estado_pedidos import Comun

FILTROS = [
    'filtro_pagados_web', 'filtro_por_despachar', 'filtro_contra_entrega_por_cobrar', 'filtro_con_abono',
    'filtro_pendientes_de_pago', 'filtro_por_facturar', 'filtro_cancelados_reembolsados',
    'filtro_variantes_poco_stock']


@tagged('post_install', '-at_install')
class TestBuscarYFiltros(Comun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Orden = cls.env['sale.order']
        # Una variante real: Color Rojo / Azul.
        atributo = cls.env['product.attribute'].create({
            'name': 'Color de prueba', 'value_ids': [Command.create({'name': 'Rojo vivo'}),
                                                      Command.create({'name': 'Azul marino'})]})
        plantilla = cls.env['product.template'].create({
            'name': 'Camiseta de prueba', 'type': 'consu', 'is_storable': True, 'list_price': 10.0,
            'attribute_line_ids': [Command.create({
                'attribute_id': atributo.id, 'value_ids': [Command.set(atributo.value_ids.ids)]})]})
        cls.rojo, cls.azul = plantilla.product_variant_ids.sorted('id')
        cls.rojo.default_code = 'CAM-ROJ'
        cls.azul.default_code = 'CAM-AZU'

    def ids_de(self, texto, base=None):
        return set((self.Orden if base is None else base).search([('dcasa_buscar', 'ilike', texto)]).ids)

    def con_variante(self, variante, cliente=None):
        return self.env['sale.order'].create({
            'partner_id': (cliente or self.cliente).id, 'website_id': self.website.id,
            'order_line': [Command.create({'product_id': variante.id, 'product_uom_qty': 1})]})

    # --- Búsqueda única ---------------------------------------------------------------------------------------------

    def test_por_numero_de_pedido_y_referencia_del_cliente(self):
        orden = self.pedido()
        orden.client_order_ref = 'REF-CLIENTE-7781'
        self.assertIn(orden.id, self.ids_de(orden.name))
        self.assertIn(orden.id, self.ids_de('ref-cliente-7781'))
        self.assertNotIn(orden.id, self.ids_de('NO-EXISTE-9999'))

    def test_por_numero_de_factura(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        otra = self.pedido()
        self.assertIn(orden.id, self.ids_de(factura.name))
        self.assertNotIn(otra.id, self.ids_de(factura.name))

    def test_por_cliente(self):
        otro = self.env['res.partner'].create({'name': 'Zuleyka Pinzón de Prueba', 'phone': '+507 6999-4321'})
        propia = self.pedido(cliente=otro)
        ajena = self.pedido()
        self.assertEqual(self.ids_de('Zuleyka Pinzón') & {propia.id, ajena.id}, {propia.id})

    def test_por_telefono_con_cualquier_formato(self):
        otro = self.env['res.partner'].create({'name': 'Cliente del teléfono', 'phone': '+507 6999-4321'})
        propia = self.pedido(cliente=otro)
        ajena = self.pedido()
        for escrito in ('6999-4321', '69994321', '+507 6999 4321', '(507) 6999-4321', '9994'):
            with self.subTest(escrito):
                self.assertEqual(self.ids_de(escrito) & {propia.id, ajena.id}, {propia.id})
        # Dos dígitos del teléfono que no estén en el número de ninguno de los dos pedidos:
        # si no, la búsqueda acierta por el número del pedido y no por el teléfono.
        numeros = (propia.name or '') + (ajena.name or '')
        dos = next(d for d in ('99', '43', '32', '21', '69') if d not in numeros)
        self.assertEqual(self.ids_de(dos) & {propia.id, ajena.id}, set(), 'dos dígitos no buscan teléfonos')

    def test_por_referencia_de_pago(self):
        orden = self.pedido()
        tx = self.tx_yappy(orden, orden.amount_total)
        tx.provider_reference = 'PROV-REF-55123'
        otra = self.pedido()
        self.assertIn(orden.id, self.ids_de('PROV-REF-55123'))
        self.assertIn(orden.id, self.ids_de(tx.reference))
        self.assertNotIn(otra.id, self.ids_de('PROV-REF-55123'))
        tx.dcasa_yappy_orden = 'ORDENYAPPY0042'
        self.assertIn(orden.id, self.ids_de('ORDENYAPPY0042'))

    def test_por_producto_y_por_variante(self):
        con_rojo = self.con_variante(self.rojo)
        con_azul = self.con_variante(self.azul)
        ambos = {con_rojo.id, con_azul.id}
        self.assertEqual(self.ids_de('Camiseta de prueba') & ambos, ambos)
        self.assertEqual(self.ids_de('Rojo vivo') & ambos, {con_rojo.id}, 'por el valor de la variante')
        self.assertEqual(self.ids_de('camiseta azul') & ambos, {con_azul.id}, 'producto y variante, en cualquier orden')
        self.assertEqual(self.ids_de('azul camiseta') & ambos, {con_azul.id})
        self.assertEqual(self.ids_de('CAM-ROJ') & ambos, {con_rojo.id}, 'por código interno')
        self.rojo.barcode = '7501234567890'
        self.assertEqual(self.ids_de('7501234567890') & ambos, {con_rojo.id}, 'por código de barras')
        self.assertEqual(self.ids_de('camiseta verde') & ambos, set())

    def test_el_vendedor_con_ver_solo_lo_suyo_no_encuentra_pedidos_ajenos(self):
        vendedora = new_test_user(self.env, login='vendedora_pedidos_a', name='Vendedora de prueba',
                                  groups='base.group_user,sales_team.group_sale_salesman')
        otra = new_test_user(self.env, login='otra_vendedora_pedidos_a', name='Otra vendedora',
                             groups='base.group_user,sales_team.group_sale_salesman')
        cliente = self.env['res.partner'].create({'name': 'Cliente compartido', 'phone': '+507 6888-1357'})
        suyo = self.pedido(cliente=cliente)
        suyo.user_id = vendedora
        ajeno = self.pedido(cliente=cliente)
        ajeno.user_id = otra
        tx = self.tx_yappy(ajeno, ajeno.amount_total)
        tx.provider_reference = 'PAGO-AJENO-8841'
        self.env.flush_all()
        Orden = self.Orden.with_user(vendedora)
        self.assertEqual(self.ids_de('6888-1357', Orden) & {suyo.id, ajeno.id}, {suyo.id}, 'teléfono')
        self.assertEqual(self.ids_de('PAGO-AJENO-8841', Orden), set(), 'referencia de pago del pedido ajeno')
        self.assertEqual(self.ids_de('Cliente compartido', Orden) & {suyo.id, ajeno.id}, {suyo.id})

    def test_la_busqueda_de_odoo_sigue_igual(self):
        vista = self.Orden.get_view(self.env.ref('sale.view_sales_order_filter').id, 'search')
        arch = vista['arch']
        for campo in ('dcasa_buscar', 'name="partner_id"', 'name="user_id"', 'name="order_line"'):
            self.assertIn(campo, arch)
        for estado in ('por_pagar', 'abono', 'por_enviar', 'en_camino', 'entregado', 'cancelado', 'devuelto',
                       'reembolsado'):
            self.assertIn(f"'{estado}'", arch)
        # La caja «Todo» va primero (es la que se usa al escribir y dar Enter).
        self.assertLess(arch.index('dcasa_buscar'), arch.index('name="partner_id"'))
        # Y las vistas hijas de Odoo (cotizaciones, pedidos) siguen cargando.
        for xmlid in ('sale.sale_order_view_search_inherit_quotation', 'sale.sale_order_view_search_inherit_sale'):
            self.Orden.get_view(self.env.ref(xmlid).id, 'search')

    def test_texto_vacio_y_operador_raro(self):
        orden = self.pedido()
        self.assertIn(orden.id, self.ids_de(''))
        with self.assertRaises(UserError):
            self.Orden.search([('dcasa_buscar', '>', 'x')])

    # --- Las vistas guardadas ---------------------------------------------------------------------------------------

    def filtro(self, nombre, base=None):
        registro = self.env.ref(f'dcasa_pedidos.{nombre}')
        self.assertEqual(registro.model_id, 'sale.order')
        self.assertFalse(registro.user_ids, 'compartida con todos')
        dominio = safe_eval(registro.domain)
        return set((self.Orden if base is None else base).search(dominio).ids)

    def test_las_ocho_vistas_existen_y_corren(self):
        self.assertEqual(len(FILTROS), 8)
        for nombre in FILTROS:
            with self.subTest(nombre):
                self.filtro(nombre)

    def test_vistas_con_datos_de_ejemplo(self):
        # Muchos pedidos del mismo producto: con existencias de sobra, «lo apartado no se vende» no frena ninguno.
        self.env['stock.quant']._update_available_quantity(self.producto, self.ubicacion, 100.0)
        cotizacion = self.pedido()                                              # por pagar
        web = self.pagado_por_la_web()                                          # por enviar, pasarela
        ce_sin_confirmar = self.pedido_confirmado()                             # por pagar, contra entrega
        ce_lista = self.pedido_confirmado()
        ce_lista.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()  # por enviar, contra entrega
        con_abono = self.abono_elegido()
        self.pagar_con_yappy(con_abono, 20.0)
        mostrador = self.pedido()
        mostrador.website_id = False
        mostrador.action_confirm()                                              # por facturar
        cancelado = self.pedido()
        cancelado.action_confirm()
        cancelado._action_cancel()
        reembolsado = self.pagado_por_la_web()
        tx = reembolsado.transaction_ids.filtered(lambda t: t.state == 'done')
        tx._create_child_transaction(TOTAL_WEB, is_refund=True)._set_done()
        mios = {cotizacion.id, web.id, ce_sin_confirmar.id, ce_lista.id, con_abono.id, mostrador.id, cancelado.id,
                reembolsado.id}
        self.env.flush_all()
        self.assertEqual(self.filtro('filtro_pagados_web') & mios, {web.id})
        self.assertEqual(self.filtro('filtro_por_despachar') & mios, {web.id, ce_lista.id})
        self.assertEqual(self.filtro('filtro_contra_entrega_por_cobrar') & mios,
                         {ce_sin_confirmar.id, ce_lista.id, con_abono.id}, 'saldo por cobrar al entregar')
        self.assertEqual(self.filtro('filtro_con_abono') & mios, {con_abono.id})
        self.assertEqual(self.filtro('filtro_pendientes_de_pago') & mios,
                         {cotizacion.id, ce_sin_confirmar.id, mostrador.id})
        self.assertIn(mostrador.id, self.filtro('filtro_por_facturar'))
        self.assertNotIn(cotizacion.id, self.filtro('filtro_por_facturar'))
        self.assertEqual(self.filtro('filtro_cancelados_reembolsados') & mios, {cancelado.id, reembolsado.id})

    def test_vista_de_poco_stock_usa_el_umbral_de_la_duena(self):
        # El producto de la prueba tiene 10 en existencia: con el umbral por defecto (agotado) no es poco.
        orden = self.pagado_por_la_web()
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_STOCK_BAJO, '')
        self.assertNotIn(orden.id, self.filtro('filtro_variantes_poco_stock'))
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_STOCK_BAJO, '10')
        self.env.flush_all()
        self.assertIn(orden.id, self.filtro('filtro_variantes_poco_stock'))
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_STOCK_BAJO, 'no es un número')
        self.assertNotIn(orden.id, self.filtro('filtro_variantes_poco_stock'))
        # Un pedido ya entregado no cuenta: ya no necesita esas existencias.
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_STOCK_BAJO, '1000')
        self.despachar(self.salida(orden))
        self.assertNotIn(orden.id, self.filtro('filtro_variantes_poco_stock'))
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_STOCK_BAJO, '')


TOTAL_WEB = 219.0
