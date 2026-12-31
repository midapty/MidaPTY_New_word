"""La línea de tiempo, el resumen (pago, factura, entrega) y la columna «Variante», con pedidos REALES de prueba
(contabilidad, pagos, pasarela y entregas de verdad)."""
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from lxml import etree

from odoo import Command, fields
from odoo.addons.dcasa_pedidos.motor import linea_tiempo as motor
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import file_path
from odoo.tools.safe_eval import safe_eval

from .test_estado_pedidos import Comun

CLAVES = {'cuando', 'dia', 'hora', 'doc', 'doc_nombre', 'tono', 'icono', 'titulo', 'detalle', 'quien', 'monto', 'ref',
          'abrir'}


class Ayudas(Comun):
    """Lo de siempre: poner cada documento en su día (las pruebas corren en el mismo segundo) y leer la línea."""

    def en_el_dia(self, tabla, ids, dia, hora='15:00:00', columna='create_date'):
        self.env.flush_all()
        momento = datetime.combine(
            fields.Date.today() - timedelta(days=dia), datetime.strptime(hora, '%H:%M:%S').time())
        self.env.cr.execute(f'UPDATE {tabla} SET {columna} = %s WHERE id = ANY(%s)', [momento, list(ids)])
        self.env.invalidate_all()

    def titulos(self, eventos):
        return [e['titulo'] for e in eventos]

    def los_cuatro_documentos(self):
        """Un pedido de mostrador con factura, cobro de caja y entrega; cada documento en su día."""
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        factura = self.facturar(orden)
        self.pagar(factura)
        self.despachar(self.salida(orden))
        pago = factura._get_reconciled_payments()
        self.en_el_dia('sale_order', orden.ids, 5, '09:00:00')
        self.en_el_dia('sale_order', orden.ids, 5, '09:00:00', 'date_order')
        self.en_el_dia('stock_picking', orden.picking_ids.ids, 5, '09:05:00')
        self.en_el_dia('account_move', factura.ids, 4, '10:00:00')
        self.en_el_dia('account_payment', pago.ids, 3, '11:00:00')
        self.en_el_dia('stock_picking', orden.picking_ids.ids, 2, '16:30:00', 'date_done')
        # Los avisos que Odoo escribe solos (factura pagada…) también ocurrieron en esos días, no hoy.
        mensajes = self.env['mail.message'].sudo().search([
            '|', '&', ('model', '=', 'sale.order'), ('res_id', '=', orden.id),
            '&', ('model', '=', 'account.move'), ('res_id', '=', factura.id)])
        self.en_el_dia('mail_message', mensajes.ids, 4, '10:30:00', 'date')
        return orden, factura, pago


@tagged('post_install', '-at_install')
class TestMotorLineaTiempo(TransactionCase):
    """Los textos y el orden, sin base de datos."""

    def test_dia_y_hora_en_la_zona_de_la_tienda(self):
        hoy = datetime(2026, 12, 12).date()
        self.assertEqual(motor.dia_texto(datetime(2026, 12, 12, 8, 0), hoy), 'Hoy')
        self.assertEqual(motor.dia_texto(datetime(2026, 12, 11, 23, 59), hoy), 'Ayer')
        self.assertEqual(motor.dia_texto(datetime(2026, 12, 5, 8, 0), hoy), 'sáb 5 dic 2026')
        self.assertEqual(motor.hora_texto(datetime(2026, 12, 12, 0, 5)), '12:05 a. m.')
        self.assertEqual(motor.hora_texto(datetime(2026, 12, 12, 12, 0)), '12:00 p. m.')
        self.assertEqual(motor.hora_texto(datetime(2026, 12, 12, 15, 45)), '3:45 p. m.')

    def test_orden_lo_mas_nuevo_primero_y_desempate_por_el_ciclo_del_pedido(self):
        a = motor.evento('2026-12-10 10:00:00', 'pedido', 'Pedido confirmado', orden=1)
        b = motor.evento('2026-12-10 10:00:00', 'factura', 'Factura creada', orden=3)
        c = motor.evento('2026-12-11 08:00:00', 'cobro', 'Cobro registrado', orden=5)
        d = motor.evento('2026-12-09 08:00:00', 'pedido', 'Pedido creado', orden=0)
        salida = motor.ordenar([a, b, c, d])
        self.assertEqual([e['titulo'] for e in salida],
                         ['Cobro registrado', 'Factura creada', 'Pedido confirmado', 'Pedido creado'])
        self.assertTrue(all('_orden' not in e for e in salida))
        self.assertEqual(len(motor.ordenar([a, b, c, d], limite=2)), 2)

    def test_texto_largo_se_recorta_y_un_tono_raro_se_vuelve_info(self):
        e = motor.evento('2026-12-10 10:00:00', 'pedido', 'x' * 500, detalle='y ' * 500, tono='inventado')
        self.assertLessEqual(len(e['titulo']), 160)
        self.assertLessEqual(len(e['detalle']), motor.MAX_TEXTO)
        self.assertTrue(e['detalle'].endswith('…'))
        self.assertEqual(e['tono'], 'info')

    def test_todos_los_estados_simples_tienen_tono(self):
        from odoo.addons.dcasa_pedidos.motor import estado
        self.assertEqual(set(motor.TONO_ESTADO), {clave for clave, _n in estado.ESTADOS})


@tagged('post_install', '-at_install')
class TestLineaTiempo(Ayudas, TransactionCase):

    def test_los_cuatro_documentos_en_orden_de_lo_mas_nuevo_a_lo_mas_viejo(self):
        orden, factura, pago = self.los_cuatro_documentos()
        eventos = orden._dcasa_linea_tiempo()
        # Es TEXTO y diccionarios: se puede mandar tal cual por JSON, y no hay ni un registro adentro.
        json.dumps(eventos)
        self.assertTrue(all(set(e) == CLAVES for e in eventos), 'las claves de cada evento')
        self.assertEqual({e['doc'] for e in eventos}, {'pedido', 'factura', 'cobro', 'entrega'})
        cuando = [e['cuando'] for e in eventos]
        self.assertEqual(cuando, sorted(cuando, reverse=True), 'de lo más nuevo a lo más viejo')
        titulos = self.titulos(eventos)
        self.assertEqual(titulos[0], 'Salió de bodega', 'lo último que pasó')
        self.assertEqual(titulos[-1], 'Pedido creado', 'lo primero que pasó')
        # El camino del pedido, de abajo hacia arriba: creado, confirmado, entrega preparada, factura, cobro, salió.
        camino = ['Pedido creado', 'Pedido confirmado', 'Entrega preparada', 'Factura creada', 'Cobro registrado',
                  'Salió de bodega']
        propios = [t for t in reversed(titulos) if t in camino]
        self.assertEqual(propios, camino)
        por_doc = {e['doc']: e for e in eventos if e['titulo'] in ('Factura creada', 'Cobro registrado')}
        self.assertEqual(por_doc['factura']['ref'], factura.name)
        self.assertEqual(por_doc['factura']['monto'], '$ 219.00'.replace('$ ', '$\xa0'))
        self.assertEqual(por_doc['cobro']['monto'], '$ 219.00'.replace('$ ', '$\xa0'))
        self.assertEqual(por_doc['factura']['abrir'], {'modelo': 'account.move', 'id': factura.id})
        self.assertEqual(por_doc['cobro']['abrir'], {'modelo': 'account.payment', 'id': pago.id})

    def test_los_cuatro_documentos_tambien_en_un_pedido_de_la_web_con_pasarela(self):
        orden = self.pagado_por_la_web()
        factura = self.facturar(orden)
        self.despachar(self.salida(orden))
        eventos = orden._dcasa_linea_tiempo()
        documentos = {e['doc'] for e in eventos}
        self.assertTrue({'pedido', 'factura', 'pasarela', 'entrega'} <= documentos, documentos)
        pasarela = [e for e in eventos if e['doc'] == 'pasarela']
        self.assertTrue(any(e['titulo'].startswith('Pago en línea confirmado') for e in pasarela), pasarela)
        self.assertEqual([e['monto'] for e in pasarela if e['titulo'].startswith('Pago en línea confirmado')],
                         ['$\xa0219.00'])
        self.assertEqual(eventos[0]['doc'], 'entrega')
        self.assertIn(factura.name, [e['ref'] for e in eventos])

    def test_las_notas_del_pedido_salen_y_los_avisos_automaticos_de_odoo_no_se_repiten(self):
        orden = self.pedido()
        orden.message_post(body='La cliente pidió envolver para regalo.', subtype_xmlid='mail.mt_note')
        orden.action_confirm()
        eventos = orden._dcasa_linea_tiempo()
        # (el aviso «Web: pago pendiente» es propio de la tienda, no una nota del equipo)
        notas = [e for e in eventos if e['titulo'] == 'Nota'
                 and not e['detalle'].startswith('Web: pago pendiente')]
        self.assertEqual([e['detalle'] for e in notas], ['La cliente pidió envolver para regalo.'])
        self.assertFalse([e for e in eventos if 'creado' in e['detalle'].lower() and e['titulo'] == 'Nota'])
        self.assertEqual(len([e for e in eventos if e['titulo'].startswith('Pedido ')
                              and e['titulo'] != 'Pedido confirmado']), 1, 'el pedido nace una sola vez')

    def test_un_cambio_de_vacio_a_vacio_no_sale_y_los_demas_se_leen_bien(self):
        """Nunca «Cambió: … — → —»: de vacío a vacío no hay nada que contar; de vacío a algo dice «ahora»."""
        orden = self.pedido()
        orden.action_confirm()
        campo = self.env['ir.model.fields']._get('sale.order', 'client_order_ref')

        def seguimiento(antes, ahora):
            mensaje = self.env['mail.message'].sudo().create({
                'model': 'sale.order', 'res_id': orden.id, 'body': '', 'message_type': 'notification',
                'subtype_id': self.env.ref('mail.mt_note').id})
            return self.env['mail.tracking.value'].sudo().create({
                'mail_message_id': mensaje.id, 'field_id': campo.id, 'old_value_char': antes, 'new_value_char': ahora})

        vacio = seguimiento('', '')
        self.assertEqual(orden._dcasa_frase_de_cambio(vacio), '')
        self.assertTrue(orden._dcasa_frase_de_cambio(seguimiento('', 'OC-7')).endswith(': ahora OC-7'))
        self.assertTrue(orden._dcasa_frase_de_cambio(seguimiento('OC-7', '')).endswith(': se quitó OC-7'))
        self.assertTrue(orden._dcasa_frase_de_cambio(seguimiento('A', 'B')).endswith(': A → B'))
        textos = ' '.join(e['detalle'] for e in orden._dcasa_linea_tiempo())
        self.assertNotIn('— → —', textos)

    def test_una_devolucion_de_dinero_y_de_mercancia_tambien_salen(self):
        orden, factura, pago = self.los_cuatro_documentos()
        entrega = orden.picking_ids.filtered(lambda p: p.picking_type_id.code == 'outgoing')
        self.devolver(entrega, cantidad=1)
        self.nota_de_credito(factura)
        titulos = self.titulos(orden._dcasa_linea_tiempo())
        self.assertIn('Devolución a bodega preparada', titulos)
        self.assertIn('Volvió a bodega', titulos)
        self.assertIn('Nota de crédito creada', titulos)

    def test_el_libro_del_chofer_sale_en_la_linea(self):
        orden = self.pedido_confirmado()
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        entrega = self.env['dcasa.chofer.entrega'].sudo().search([('order_id', '=', orden.id)])
        if not entrega:
            entrega = self.env['dcasa.chofer.entrega'].sudo()._crear_de(self.salida(orden))
        self.env['dcasa.chofer.evento']._asentar(
            entrega, 'toma', de='disponible', a='tomada', origen='chofer', nota='Voy en camino')
        eventos = orden._dcasa_linea_tiempo()
        chofer = [e for e in eventos if e['doc'] == 'chofer']
        self.assertTrue(chofer, 'el libro de la entrega con chofer')
        self.assertIn('La tomó un chofer', self.titulos(chofer))
        self.assertIn('Voy en camino', ' '.join(e['detalle'] for e in chofer))

    def test_un_pedido_nuevo_sin_guardar_no_calcula_nada_y_el_resumen_viene_listo(self):
        nuevo = self.env['sale.order'].new({'partner_id': self.cliente.id})
        self.assertFalse(nuevo.dcasa_linea_tiempo)
        self.assertFalse(nuevo.dcasa_resumen)
        orden = self.pedido()
        self.env.invalidate_all()
        json.dumps(orden.dcasa_resumen)
        self.assertEqual(set(orden.dcasa_resumen), {'estado', 'pago', 'factura', 'entrega'})
        self.assertEqual(orden.dcasa_resumen['estado']['clave'], 'por_pagar')
        self.assertEqual(orden.dcasa_resumen['factura']['insignia'], 'Sin factura')


@tagged('post_install', '-at_install')
class TestResumen(Ayudas, TransactionCase):

    def bloque(self, orden, clave):
        self.env.invalidate_all()
        return orden._dcasa_resumen()[clave]

    def test_pago_factura_y_entrega_con_los_cuatro_estados_del_camino(self):
        orden = self.pedido()
        orden.website_id = False
        orden.action_confirm()
        self.assertEqual(self.bloque(orden, 'pago')['insignia'], 'Sin pagar')
        self.assertEqual(self.bloque(orden, 'factura')['insignia'], 'Falta facturar')
        self.assertEqual(self.bloque(orden, 'entrega')['insignia'], 'Por preparar')
        factura = self.facturar(orden)
        self.assertEqual(self.bloque(orden, 'factura')['insignia'], 'Publicada')
        self.pagar(factura, 100.0)
        self.assertEqual(self.bloque(orden, 'pago')['insignia'], 'Abono recibido')
        self.assertEqual(self.bloque(orden, 'factura')['insignia'], 'Con abono')
        self.pagar(factura)
        pago = self.bloque(orden, 'pago')
        self.assertEqual(pago['insignia'], 'Pagado')
        self.assertEqual({ln['etiqueta']: ln['valor'] for ln in pago['lineas']}['Por cobrar'], '$\xa00.00')
        self.assertEqual(self.bloque(orden, 'factura')['insignia'], 'Pagada')
        self.assertEqual(self.bloque(orden, 'entrega')['insignia'], 'Por enviar')
        self.despachar(self.salida(orden))
        self.assertEqual(self.bloque(orden, 'entrega')['insignia'], 'Entregada')

    def test_cancelado_y_reembolsado(self):
        orden = self.pedido()
        orden._action_cancel()
        self.assertEqual(self.bloque(orden, 'pago')['insignia'], 'Cancelado')
        self.assertEqual(self.bloque(orden, 'entrega')['insignia'], 'Cancelada')
        otra = self.pedido()
        otra.website_id = False
        otra.action_confirm()
        factura = self.facturar(otra)
        self.pagar(factura)
        self.nota_de_credito(factura)
        # La nota de crédito está publicada pero el dinero todavía no salió de la caja: falta ejecutar el reembolso.
        self.assertEqual(otra.dcasa_estado_simple, 'reembolsado')
        self.assertEqual(self.bloque(otra, 'pago')['insignia'], 'Reembolso por ejecutar')

    def test_en_la_web_el_pago_dice_por_donde_entro(self):
        orden = self.pagado_por_la_web()
        pago = self.bloque(orden, 'pago')
        self.assertEqual(pago['insignia'], 'Pagado')
        self.assertIn(('Pagó por', self.yappy.name), [(ln['etiqueta'], ln['valor']) for ln in pago['lineas']])


@tagged('post_install', '-at_install')
class TestPermisosLineaTiempo(Ayudas, TransactionCase):
    """Quien no ve facturas ni cobros no ve montos: el pedido sí, los documentos de dinero no."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sin_facturas = new_test_user(
            cls.env, login='ped_b_sin_facturas', name='Ventas sin facturas',
            groups='base.group_user,sales_team.group_sale_salesman')
        cls.vendedora = new_test_user(cls.env, login='ped_b_vendedora', name='Vendedora B',
                                      groups='base.group_user,dcasa_base.group_vendedora')
        cls.caja = new_test_user(cls.env, login='ped_b_caja', name='Caja B',
                                 groups='base.group_user,dcasa_base.group_caja')
        cls.gerencia = new_test_user(cls.env, login='ped_b_gerencia', name='Gerencia B',
                                     groups='base.group_user,dcasa_base.group_gerencia')

    def montos(self, eventos):
        return [e['monto'] for e in eventos if e['monto']]

    def test_quien_no_ve_facturas_ve_que_pasaron_pero_sin_numero_ni_monto(self):
        orden, factura, pago = self.los_cuatro_documentos()
        orden.user_id = self.sin_facturas       # es su pedido: lo ve...
        factura.invoice_user_id = self.gerencia  # ...pero la factura es de otra persona: «solo lo suyo» la esconde
        self.assertFalse(factura.with_user(self.sin_facturas).has_access('read'),
                         'la persona de prueba de verdad no lee la factura')
        self.assertFalse(pago.with_user(self.sin_facturas).has_access('read'), 'ni el cobro')
        orden = orden.with_user(self.sin_facturas)
        # Como hace el formulario: el botón «Facturas» lee primero invoice_ids con los permisos de la persona (y le
        # sale vacío); la línea de tiempo no debe heredar esa lista vacía.
        self.env.invalidate_all()
        self.assertFalse(orden.invoice_ids)
        self.assertEqual(orden.invoice_count, 0)
        eventos = orden._dcasa_linea_tiempo()
        documentos = {e['doc'] for e in eventos}
        self.assertTrue({'pedido', 'factura', 'cobro', 'entrega'} <= documentos, 'sí ve que pasaron')
        for e in eventos:
            if e['doc'] in ('factura', 'cobro'):
                self.assertEqual((e['monto'], e['ref'], e['abrir']), ('', '', False), e)
                self.assertNotIn(factura.name, e['detalle'] + e['titulo'])
        texto = json.dumps(eventos, ensure_ascii=False)
        self.assertNotIn(factura.name, texto)
        # El total del PEDIDO sí (es del pedido que ve); el de la factura y el del cobro, ni escondido en un texto.
        self.assertNotIn('219.00', json.dumps([e for e in eventos if e['doc'] != 'pedido'], ensure_ascii=False))
        resumen = orden._dcasa_resumen()
        etiquetas = [ln['etiqueta'] for ln in resumen['pago']['lineas']]
        self.assertNotIn('Cobrado', etiquetas)
        self.assertNotIn('Por cobrar', etiquetas)
        self.assertFalse(resumen['factura']['abrir'], 'tampoco puede abrir la factura')
        self.assertNotEqual(resumen['factura']['insignia'], 'Sin factura', 'la factura existe: solo no la puede ver')
        self.assertEqual(resumen['entrega']['insignia'], 'Entregada')
        self.assertNotIn(factura.name, json.dumps(resumen, ensure_ascii=False))

    def test_caja_y_gerencia_ven_los_montos_y_pueden_abrir(self):
        orden, factura, pago = self.los_cuatro_documentos()
        for usuario in (self.caja, self.gerencia):
            with self.subTest(usuario.name):
                eventos = orden.with_user(usuario)._dcasa_linea_tiempo()
                self.assertEqual(len(self.montos([e for e in eventos if e['doc'] in ('factura', 'cobro')])), 2)
                self.assertTrue(all(e['abrir'] for e in eventos if e['doc'] in ('factura', 'cobro')))
                etiquetas = [ln['etiqueta'] for ln in orden.with_user(usuario)._dcasa_resumen()['pago']['lineas']]
                self.assertIn('Cobrado', etiquetas)

    def test_el_vendedor_con_ver_solo_lo_suyo_no_lee_la_linea_de_un_pedido_ajeno(self):
        orden, _f, _p = self.los_cuatro_documentos()
        orden.user_id = self.gerencia
        for ajena in (self.sin_facturas, self.vendedora):
            with self.subTest(ajena.name), self.assertRaises(AccessError):
                orden.with_user(ajena)._dcasa_linea_tiempo()
        propio = orden.copy()
        propio.user_id = self.vendedora
        self.assertTrue(propio.with_user(self.vendedora)._dcasa_linea_tiempo())

    def test_el_nombre_del_chofer_solo_a_quien_puede_leerlo(self):
        orden = self.pedido_confirmado()
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        entrega = self.env['dcasa.chofer.entrega'].sudo().search([('order_id', '=', orden.id)])
        if not entrega:
            entrega = self.env['dcasa.chofer.entrega'].sudo()._crear_de(self.salida(orden))
        chofer = self.env['dcasa.chofer'].sudo().create({'name': 'Chofer Secreto', 'celular': '6000-1111'})
        self.env['dcasa.chofer.evento']._asentar(entrega, 'toma', de='disponible', a='tomada', origen='chofer',
                                                 chofer=chofer, nota='Salí de la tienda')
        orden.user_id = self.gerencia
        con = json.dumps(orden.with_user(self.gerencia)._dcasa_linea_tiempo(), ensure_ascii=False)
        self.assertIn('Chofer Secreto', con, 'Gerencia sí lee a los choferes')
        # Una persona de Inventario lee el libro de la entrega pero no la ficha del chofer.
        inventario = new_test_user(self.env, login='ped_b_inventario', name='Inventario B',
                                   groups='base.group_user,stock.group_stock_user,sales_team.group_sale_salesman_all_leads')
        sin = json.dumps(orden.with_user(inventario)._dcasa_linea_tiempo(), ensure_ascii=False)
        self.assertNotIn('Chofer Secreto', sin)
        self.assertIn('Salí de la tienda', sin)
        # Y quien no lee ni el libro, no ve esos eventos.
        orden.user_id = self.sin_facturas
        sin_libro = [e for e in orden.with_user(self.sin_facturas)._dcasa_linea_tiempo() if e['doc'] == 'chofer']
        self.assertFalse(sin_libro)


@tagged('post_install', '-at_install')
class TestVariante(Comun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        color = cls.env['product.attribute'].create({
            'name': 'Color', 'value_ids': [Command.create({'name': 'Rojo'}), Command.create({'name': 'Azul'})]})
        talla = cls.env['product.attribute'].create({
            'name': 'Talla', 'value_ids': [Command.create({'name': 'M'}), Command.create({'name': 'L'})]})
        plantilla = cls.env['product.template'].create({
            'name': 'Blusa de prueba', 'type': 'consu', 'is_storable': True, 'list_price': 10.0,
            'attribute_line_ids': [
                Command.create({'attribute_id': color.id, 'value_ids': [Command.set(color.value_ids.ids)]}),
                Command.create({'attribute_id': talla.id, 'value_ids': [Command.set(talla.value_ids.ids)]})]})
        cls.rojo_m = plantilla.product_variant_ids.filtered(
            lambda p: set(p.product_template_attribute_value_ids.mapped('name')) == {'Rojo', 'M'})
        cls.sin_variantes = cls.env['product.product'].create({'name': 'Cinta sin variantes', 'type': 'consu'})

    def orden_con(self, *lineas):
        return self.env['sale.order'].create({
            'partner_id': self.cliente.id, 'website_id': False,
            'order_line': [Command.create({'product_id': p.id, 'product_uom_qty': q}) for p, q in lineas]})

    def test_la_variante_en_la_linea_del_pedido_y_de_la_factura(self):
        orden = self.orden_con((self.rojo_m, 2), (self.sin_variantes, 1))
        con, sin = orden.order_line
        self.assertEqual(con.dcasa_variante, 'Color: Rojo · Talla: M')
        self.assertFalse(sin.dcasa_variante, 'un producto sin variantes no inventa nada')
        orden.action_confirm()
        factura = self.facturar(orden)
        lineas = factura.invoice_line_ids.filtered(lambda ln: ln.display_type == 'product')
        self.assertEqual([v for v in lineas.mapped('dcasa_variante') if v], ['Color: Rojo · Talla: M'])
        self.assertEqual(len(lineas), 2)
        secciones = factura.line_ids.filtered(lambda ln: ln.display_type != 'product')
        self.assertFalse(any(secciones.mapped('dcasa_variante')), 'impuestos y cuentas por cobrar no llevan variante')

    def test_el_resumen_de_la_lista_dice_cuanto_y_de_cual(self):
        orden = self.orden_con((self.rojo_m, 2), (self.sin_variantes, 1))
        self.assertEqual(orden.dcasa_variantes_txt, f'2 × {self.rojo_m.product_tmpl_id.name} (Rojo · M), 1 × '
                                                    f'{self.sin_variantes.product_tmpl_id.name}')
        grande = self.orden_con(*[(self.rojo_m, 1)] * 5)
        self.assertTrue(grande.dcasa_variantes_txt.endswith('y 2 más'))

    def test_los_papeles_impresos_no_cambian(self):
        # Ningún papel (vista qweb) lee el campo nuevo: solo las pantallas.
        usan = self.env['ir.ui.view'].sudo().search([('type', '=', 'qweb'), ('arch_db', 'ilike', 'dcasa_variante')])
        self.assertFalse(usan.mapped('xml_id'))
        orden = self.orden_con((self.rojo_m, 1))
        orden.action_confirm()
        factura = self.facturar(orden)
        for reporte, documento in (('sale.report_saleorder', orden), ('account.report_invoice', factura)):
            with self.subTest(reporte):
                html = self.env['ir.actions.report']._render_qweb_html(reporte, documento.ids)[0].decode()
                self.assertIn(documento.name, html)
                self.assertNotIn('Talla: M', html, 'el papel no trae la columna nueva')
        for modelo in ('sale.order.line', 'account.move.line'):
            self.assertFalse(self.env[modelo]._fields['dcasa_variante'].store, 'no se guarda: no toca la base')


@tagged('post_install', '-at_install')
class TestPantallaYMenus(Comun, TransactionCase):

    def vista(self, xmlid, tipo):
        return self.env['sale.order'].get_view(self.env.ref(xmlid).id, tipo)['arch']

    def test_el_formulario_trae_los_botones_seguros_y_la_pantalla_nueva(self):
        arch = self.env['sale.order'].get_view(self.env.ref('sale.view_order_form').id, 'form')['arch']
        for pieza in ('widget="dcasa_pedido_resumen"', 'widget="dcasa_linea_tiempo"', 'widget="dcasa_estado_insignia"',
                      'name="dcasa_variante"'):
            self.assertIn(pieza, arch)
        # Los botones seguros (paquete C) y la pantalla nueva conviven en el mismo encabezado, directo bajo el <header>.
        self.assertRegex(arch, r'(?s)<header>.*name="action_dcasa_cancelar_pedido".*</header>')

    def test_el_formulario_no_repite_bloques(self):
        """Una sola línea de tiempo, un solo estado, y los botones de Odoo que los nuestros reemplazan, escondidos."""
        vista = self.env['sale.order'].get_view(self.env.ref('sale.view_order_form').id, 'form')
        raiz = etree.fromstring(vista['arch'])
        self.assertEqual(len(raiz.xpath('//field[@widget="dcasa_linea_tiempo"]')), 1)
        self.assertEqual(len(raiz.xpath('//field[@widget="dcasa_estado_insignia"]')), 1)
        self.assertFalse(raiz.xpath('//*[contains(@class, "o_dcasa_pedido_insignias")]'), 'las insignias de interfaz')
        for boton in raiz.xpath('//header/button[@name="action_cancel" or @id="create_invoice"]'):
            self.assertEqual(boton.get('invisible'), '1', 'lo reemplaza un botón de dcasa_pedidos')
        for nombre in ('action_dcasa_cancelar_pedido', 'action_dcasa_crear_factura'):
            self.assertEqual(len(raiz.xpath(f'//header/button[@name="{nombre}"]')), 1)
        # Lo de menos uso va al menú «Acciones».
        en_acciones = {b.get('name') for b in raiz.xpath('//header/button[contains(@class, "o_dcasa_en_acciones")]')}
        self.assertTrue({'action_dcasa_duplicar', 'action_dcasa_reembolsar', 'action_dcasa_devolver_stock',
                         'action_dcasa_cancelar_pedido'} <= en_acciones)

    def test_una_sola_lista_de_pedidos_y_un_solo_menu(self):
        """El menú «Pedidos» y el grupo «Pedidos» del panel abren la misma lista con pestañas; sin menús repetidos."""
        menu = self.env.ref('sale.menu_sale_order')
        self.assertEqual(menu.name, 'Pedidos')
        self.assertEqual(menu.parent_id, self.env.ref('sale.sale_menu_root'))
        self.assertEqual(menu.action, self.env.ref('sale.action_orders'))
        hermanos = self.env.ref('sale.sale_menu_root').child_id.filtered('action').sorted(
            lambda m: (m.sequence, m.id))
        # Lo primero con acción es el tablero de la sección (2026-12-31); la lista de pedidos va enseguida.
        self.assertEqual(hermanos[:2], self.env.ref('dcasa_interfaz.menu_ventas_tablero') | menu)
        accion = self.env.ref('sale.action_orders')
        self.assertEqual(accion.view_ids.filtered(lambda v: v.view_mode == 'list').view_id,
                         self.env.ref('dcasa_pedidos.sale_order_list_dcasa_pedidos'))
        for sobra in ('menu_dcasa_pedidos', 'menu_dcasa_pedidos_todos', 'menu_dcasa_pedidos_por_pagar'):
            self.assertFalse(self.env.ref(f'dcasa_pedidos.{sobra}', raise_if_not_found=False), sobra)
        # El mapa del panel apunta a la raíz de ventas, cuya primera entrada es esta lista.
        mapa = json.loads(Path(file_path('dcasa_interfaz/data/mapa_panel.json')).read_text(encoding='utf-8'))
        grupo = next(g for g in mapa['grupos'] if g['clave'] == 'pedidos')
        self.assertEqual([a['xmlid'] for a in grupo['apps']], ['sale.sale_menu_root'])

    def test_las_pestanas_leen_el_estado_simple(self):
        """Cada pestaña de la lista dice lo mismo que la insignia; un abono no es «Pagado»."""
        Orden = self.env['sale.order']
        abono = self.abono_elegido()
        self.pagar_con_yappy(abono, 20.0)
        pagado = self.pagado_por_la_web()
        sin_pagar = self.pedido()
        sin_pagar.action_confirm()
        arch = etree.fromstring(Orden.get_view(self.env.ref('sale.view_sales_order_filter').id, 'search')['arch'])
        doms = {f.get('name'): safe_eval(f.get('domain'))
                for f in arch.xpath("//filter[starts-with(@name,'dcasa_tab_')]")}
        self.assertIn('dcasa_tab_en_camino', doms)

        def en(nombre, orden):
            return bool(Orden.search([('id', '=', orden.id)] + doms[nombre]))
        self.assertEqual(abono.dcasa_estado_simple, 'abono')
        self.assertTrue(en('dcasa_tab_con_abono', abono))
        self.assertFalse(en('dcasa_tab_pagados', abono), 'un abono parcial NO es pagado')
        self.assertTrue(en('dcasa_tab_pagados', pagado))
        self.assertTrue(en('dcasa_tab_por_enviar', pagado))
        self.assertTrue(en('dcasa_tab_por_pagar', sin_pagar))
        self.assertFalse(en('dcasa_tab_por_pagar', abono))

    def test_estado_y_tono_una_sola_tabla(self):
        """El estado simple se pinta con los tonos del panel y la tabla de JS es la de Python."""
        from odoo.addons.dcasa_pedidos.motor import estado
        tonos_panel = {'exito', 'aviso', 'critico', 'info', 'neutro'}
        self.assertTrue(set(estado.TONO_ESTADO.values()) <= tonos_panel)
        js = Path(file_path('dcasa_pedidos/static/src/js/pedidos.js')).read_text(encoding='utf-8')
        bloque = js[js.index('export const TONO_ESTADO'):js.index('};', js.index('export const TONO_ESTADO'))]
        del_js = dict(re.findall(r'(\w+): "(\w+)"', bloque))
        self.assertEqual(del_js, estado.TONO_ESTADO)
        scss = Path(file_path('dcasa_interfaz/static/src/scss/insignias.scss')).read_text(encoding='utf-8')
        for tono in tonos_panel:
            self.assertIn(f'.o_tono_{tono}', scss)

    def test_la_lista_trae_estado_cobrado_por_cobrar_y_variantes(self):
        arch = self.env['sale.order'].get_view(self.env.ref('dcasa_pedidos.sale_order_list_dcasa_pedidos').id,
                                               'list')['arch']
        for campo in ('dcasa_estado_simple', 'dcasa_cobrado', 'dcasa_por_cobrar', 'dcasa_variantes_txt',
                      'amount_total'):
            self.assertIn(f'name="{campo}"', arch)
