"""Duplicar, Crear factura, permisos por rol en todos los caminos, el cuadre completo y las vistas de los botones."""
from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.service.model import get_public_method
from odoo.tests import TransactionCase, tagged

from .comun_acciones import TOTAL, AccionesComun


@tagged('post_install', '-at_install')
class TestDuplicarYFacturar(AccionesComun, TransactionCase):

    def test_duplicar_no_copia_pagos_facturas_entregas_ni_marcas(self):
        orden = self.pagado_por_la_web()
        factura = self.facturar(orden)
        self.entregada(orden)
        orden.dcasa_contra_entrega_por_confirmar  # noqa: B018 - la marca existe
        accion = orden.with_user(self.vendedora).action_dcasa_duplicar()
        nueva = self.env['sale.order'].browse(accion['res_id'])
        self.assertNotEqual(nueva, orden)
        self.assertEqual((nueva.state, nueva.partner_id, nueva.amount_total), ('draft', orden.partner_id, TOTAL))
        self.assertFalse(nueva.invoice_ids)
        self.assertFalse(nueva.transaction_ids)
        self.assertFalse(nueva.picking_ids)
        self.assertFalse(nueva.dcasa_contra_entrega or nueva.dcasa_contra_entrega_por_confirmar)
        self.assertEqual(nueva.dcasa_estado_simple, 'por_pagar')
        self.assertEqual((nueva.dcasa_cobrado, nueva.dcasa_reembolso_por_hacer), (0.0, 0.0))
        self.assertFalse(nueva.dcasa_reembolso_ids)
        # Lo de la original no se movió.
        self.assertEqual((orden.state, factura.state, len(orden.transaction_ids) > 0), ('sale', 'posted', True))
        self.assertIn(nueva.name, self.mensajes(orden))
        self.assertIn(orden.name, self.mensajes(nueva))

    def test_duplicar_avisa_si_un_precio_cambio(self):
        orden = self.mostrador()
        orden.order_line.filtered(lambda ln: ln.product_id == self.producto).price_unit = 120.0
        nueva = self.env['sale.order'].browse(orden.with_user(self.vendedora).action_dcasa_duplicar()['res_id'])
        self.assertIn('Precios que cambiaron', self.mensajes(nueva))
        self.assertIn('la lista de precios de hoy dice', self.mensajes(nueva))

    def test_crear_factura_deja_un_borrador_y_no_la_publica(self):
        orden = self.mostrador()
        accion = orden.with_user(self.vendedora).action_dcasa_crear_factura()
        factura = self.env['account.move'].browse(accion['res_id'])
        self.assertEqual((factura.state, factura.move_type, factura.amount_total), ('draft', 'out_invoice', TOTAL))
        self.assertIn('Falta publicarla', self.mensajes(orden))
        with self.assertRaisesRegex(UserError, 'en borrador'):
            orden.with_user(self.vendedora).action_dcasa_crear_factura()
        self.assertEqual(len(orden.invoice_ids), 1, 'dos pulsaciones, una sola factura')

    def test_crear_factura_con_todo_facturado_o_sin_confirmar_se_niega(self):
        orden, factura = self.facturada()
        with self.assertRaisesRegex(UserError, 'facturado del todo'):
            orden.with_user(self.vendedora).action_dcasa_crear_factura()
        cotizacion = self.pedido()
        with self.assertRaisesRegex(UserError, 'no está confirmado'):
            cotizacion.with_user(self.vendedora).action_dcasa_crear_factura()


@tagged('post_install', '-at_install')
class TestPermisosPorRol(AccionesComun, TransactionCase):
    """La Vendedora no cobra ni reembolsa por ningún camino; Caja cobra; Gerencia y el administrador, todo."""

    METODOS_DE_BOTON = ('action_dcasa_cancelar_pedido', 'action_dcasa_devolver_stock', 'action_dcasa_reembolsar',
                        'action_dcasa_marcar_pagado', 'action_dcasa_registrar_devuelto', 'action_dcasa_duplicar',
                        'action_dcasa_crear_factura')

    def test_matriz_de_botones_por_rol(self):
        orden, factura = self.facturada()
        esperado = {
            self.vendedora: {'cancelar': True, 'devolver': True, 'reembolsar': False, 'pagar': False,
                             'devuelto': False, 'duplicar': True},
            self.caja: {'cancelar': True, 'devolver': True, 'reembolsar': False, 'pagar': True,
                        'devuelto': False, 'duplicar': True},
            self.gerencia: {'cancelar': True, 'devolver': True, 'reembolsar': True, 'pagar': True,
                            'devuelto': True, 'duplicar': True},
            self.admin: {'cancelar': True, 'devolver': True, 'reembolsar': True, 'pagar': True,
                         'devuelto': True, 'duplicar': True},
        }
        metodos = {'cancelar': 'action_dcasa_cancelar_pedido', 'devolver': 'action_dcasa_devolver_stock',
                   'reembolsar': 'action_dcasa_reembolsar', 'pagar': 'action_dcasa_marcar_pagado',
                   'devuelto': 'action_dcasa_registrar_devuelto'}
        for usuario, permitidos in esperado.items():
            for clave, nombre in metodos.items():
                with self.subTest(usuario=usuario.login, boton=clave):
                    llamada = getattr(orden.with_user(usuario), nombre)
                    if permitidos[clave]:
                        self.assertTrue(llamada())
                    else:
                        with self.assertRaises(AccessError):
                            llamada()

    def test_vendedora_no_reembolsa_ni_cobra_ni_paga_por_el_servidor(self):
        orden, factura = self.facturada(pagada=True)
        v = self.vendedora
        with self.assertRaises(AccessError):
            orden.with_user(v)._dcasa_emitir_nota(factura, {}, 'x')
        with self.assertRaises(AccessError):
            self.env['dcasa.reembolso'].with_user(v).create({'order_id': orden.id, 'monto': 1, 'monto_dinero': 1,
                                                           'motivo': 'x'})
        for modelo in ('dcasa.pedido.reembolsar', 'dcasa.pedido.pagar', 'dcasa.pedido.devuelto'):
            with self.subTest(modelo), self.assertRaises(AccessError):
                self.env[modelo].with_user(v).create({'order_id': orden.id, 'motivo': 'x'})
        with self.assertRaises(AccessError):
            self.env['account.move.reversal'].with_user(v).with_context(
                active_model='account.move', active_ids=factura.ids).create(
                    {'journal_id': factura.journal_id.id}).refund_moves()
        with self.assertRaises(AccessError):
            factura.with_user(v).button_draft()
        self.assertEqual((len(self.notas(orden)), factura.state), (0, 'posted'))

    def test_caja_no_reembolsa_ni_cancela_con_dinero_aunque_llame_el_metodo(self):
        orden, factura = self.facturada(pagada=True)
        with self.assertRaises(AccessError):
            self.reembolsar(orden, self.caja)
        asistente = self.cancelar(self.caja, orden)
        self.assertIn('Gerencia', asistente.bloqueo)
        with self.assertRaises(UserError):
            asistente.action_confirmar()
        with self.assertRaises(AccessError):
            orden.with_user(self.caja)._dcasa_emitir_nota(factura, {}, 'x')
        self.assertEqual((orden.state, len(self.notas(orden))), ('sale', 0))

    def test_el_dinero_por_devolver_solo_lo_cierra_gerencia(self):
        orden, factura = self.facturada(pagada=True)
        self.cancelar(self.gerencia, orden).action_confirmar()
        for usuario in (self.vendedora, self.caja):
            with self.assertRaises(AccessError):
                self.asistente('dcasa.pedido.devuelto', usuario, orden, diario_id=self.efectivo.id, referencia='x')
            fila = orden.dcasa_reembolso_ids
            with self.assertRaises(AccessError):
                orden.with_user(usuario)._dcasa_devolver_dinero(fila, self.efectivo, 'x')
        self.assertEqual(orden.dcasa_reembolso_ids.estado, 'por_devolver')

    def test_los_metodos_de_boton_son_publicos_solo_los_que_se_anotaron(self):
        """Lo que llega por RPC: cada método público tiene dueño. Si aparece uno nuevo, test_superficie_rpc lo exige."""
        orden = self.mostrador()
        for nombre in self.METODOS_DE_BOTON:
            self.assertTrue(get_public_method(orden, nombre))
        for nombre in ('_dcasa_emitir_nota', '_dcasa_devolver_dinero', '_dcasa_devolver_mercancia', '_dcasa_tomar',
                       '_dcasa_anotar_reembolso'):
            with self.assertRaises(AccessError):
                get_public_method(orden, nombre)


@tagged('post_install', '-at_install')
class TestCuadreCompleto(AccionesComun, TransactionCase):

    def test_ciclo_completo_asientos_e_inventario_cuadran(self):
        antes = self.existencias()
        valor_antes = self.producto.total_value if 'total_value' in self.producto._fields else None
        orden, factura = self.facturada(pagada=True)
        self.entregada(orden)
        self.devolver(orden).action_confirmar()
        self.reembolsar(orden, devolver_stock=False).action_confirmar()
        self.asistente('dcasa.pedido.devuelto', self.gerencia, orden, diario_id=self.efectivo.id,
                       referencia='CIERRE-1').action_confirmar()
        # Dinero: entró TOTAL y salió TOTAL.
        self.assertEqual(self.dinero_neto(), 0.0)
        self.assertEqual(self.por_cobrar_del_cliente(orden), 0.0)
        # Ventas e impuestos: la factura y la nota se anulan entre sí (todo el dinero de ese cliente suma cero).
        lineas = self.env['account.move.line'].sudo().search([
            ('partner_id', '=', orden.partner_id.commercial_partner_id.id), ('parent_state', '=', 'posted')])
        self.assertEqual(round(sum(lineas.mapped('balance')), 2), 0.0)
        # Inventario: lo mismo que antes, en cantidad y en valor.
        self.assertEqual(self.existencias(), antes)
        if valor_antes is not None:
            self.assertEqual(round(self.producto.total_value, 2), round(valor_antes, 2))
        # Todo asiento publicado está cuadrado (debe = haber).
        movimientos = lineas.move_id
        for asiento in movimientos:
            self.assertEqual(round(sum(asiento.line_ids.mapped('balance')), 2), 0.0, asiento.name)
        self.assertEqual(orden.dcasa_estado_simple, 'reembolsado')


@tagged('post_install', '-at_install')
class TestVistaDeLosBotones(TransactionCase):

    def test_los_botones_van_directo_en_el_encabezado_para_que_el_celular_los_acomode(self):
        vista = self.env.ref('sale.view_order_form').get_view()  # noqa: F841 - se arma sin errores
        arch = self.env['sale.order'].get_view(self.env.ref('sale.view_order_form').id)['arch']
        raiz = etree.fromstring(arch)
        # Directo bajo el encabezado (no en un div): en el celular Odoo mete los botones sueltos del encabezado en
        # su menú «⋮», y un div los dejaba pegados en una sola línea.
        self.assertFalse(raiz.xpath('//header//div[@name="dcasa_acciones"]'))
        botones = [b.get('name') for b in raiz.xpath('//header/button[starts-with(@name, "action_dcasa_")]')]
        mios = {
            'action_dcasa_crear_factura', 'action_dcasa_marcar_pagado', 'action_dcasa_devolver_stock',
            'action_dcasa_reembolsar', 'action_dcasa_registrar_devuelto', 'action_dcasa_duplicar',
            'action_dcasa_cancelar_pedido'}
        self.assertEqual(mios - set(botones), set(), 'los 7 botones van directo en el encabezado')
        for nombre in mios:
            self.assertEqual(botones.count(nombre), 1, nombre)

    def test_funciona_tambien_sobre_otra_pantalla_con_su_propio_encabezado(self):
        """La pantalla «Pedido» del paquete B arma su propio formulario: los botones solo piden un ``<header>``."""
        base = self.env['ir.ui.view'].create({
            'name': 'Pedido de prueba (otra pantalla)', 'model': 'sale.order', 'mode': 'primary',
            'inherit_id': self.env.ref('sale.view_order_form').id,
            'arch': '<xpath expr="//header" position="inside"><button name="action_confirm" type="object" '
                    'string="Otro botón"/></xpath>'})
        hija = self.env['ir.ui.view'].create({
            'name': 'Botones sobre otra pantalla', 'model': 'sale.order', 'inherit_id': base.id,
            'arch': self.env.ref('dcasa_pedidos.view_order_form_dcasa_botones').arch_db})
        arch = self.env['sale.order'].get_view(base.id)['arch']
        self.assertIn('action_dcasa_cancelar_pedido', arch)
        self.assertTrue(hija.exists())


@tagged('post_install', '-at_install')
class TestPeriodoCerrado(AccionesComun, TransactionCase):

    def test_con_el_mes_cerrado_los_botones_de_dinero_se_niegan_sin_dejar_nada(self):
        orden, factura = self.facturada(pagada=True)
        otra, otra_factura = self.facturada()
        self.company.sudo().fiscalyear_lock_date = fields.Date.context_today(orden)
        for asistente in (self.reembolsar(orden), self.cancelar(self.gerencia, orden),
                          self.asistente('dcasa.pedido.devuelto', self.gerencia, orden,
                                         diario_id=self.efectivo.id, referencia='x')):
            self.assertIn('cerrado', asistente.bloqueo)
            with self.assertRaisesRegex(UserError, 'cerrado'):
                asistente.action_confirmar()
        self.assertEqual((orden.state, len(self.notas(orden)), len(orden.dcasa_reembolso_ids)), ('sale', 0, 0))
        self.assertIn('cerrado', self.pagar_asistente(otra).bloqueo)
