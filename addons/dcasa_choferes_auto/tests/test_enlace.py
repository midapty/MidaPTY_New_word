"""El enlace del chofer (/repartidor/<secreto>): su lista y los botones «Ya entregué» y «Anoté el efectivo»."""

import json

from odoo.tests import HttpCase, tagged

from .common import AutoComun


@tagged('post_install', '-at_install')
class TestEnlaceDelChofer(AutoComun, HttpCase):
    def setUp(self):
        super().setUp()
        from odoo.addons.dcasa_envios.controllers import choferes

        choferes._ventanas.clear()
        self.addCleanup(choferes._ventanas.clear)
        self.pedido, self.salida = self.contra_entrega(self.luis)
        self.entrega = self.entrega_del(self.salida)

    def enlace(self, chofer=None):
        return f'/repartidor/{(chofer or self.luis).sudo().transportista_id.token}'

    def post(self, ruta, cuerpo=None, cabeceras=None, crudo=None):
        headers = {'Content-Type': 'application/json', 'Sec-Fetch-Site': 'same-origin'}
        headers.update(cabeceras or {})
        headers = {k: v for k, v in headers.items() if v is not None}
        return self.url_open(ruta, data=crudo if crudo is not None else json.dumps(cuerpo or {}), headers=headers)

    def test_la_lista_trae_el_pedido_con_sus_botones(self):
        pagina = self.url_open(self.enlace()).text
        self.assertIn(self.pedido.name, pagina)
        self.assertIn('data-accion="efectivo"', pagina)
        self.assertIn('data-accion="entregada"', pagina)
        self.assertIn(self.entrega.codigo, pagina)
        self.assertIn('Falta cobrar', pagina)
        self.assertNotIn('Tommalo', pagina)

    def test_la_pagina_no_muestra_lo_que_se_le_debe(self):
        pagina = self.url_open(self.enlace()).text
        self.assertNotIn('Se le debe', pagina)
        self.assertNotIn('por pagar', pagina.lower())

    def test_anotar_el_efectivo_lo_calcula_el_servidor(self):
        debia = self.total_a_cobrar(self.pedido)
        respuesta = self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo, 'monto': 0.01})
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        datos = respuesta.json()
        self.assertTrue(datos['ok'])
        self.assertEqual(datos['monto'], debia, 'el monto que mande el navegador no vale')
        self.env.invalidate_all()
        movimientos = self.Movimiento.sudo().search([('picking_id', '=', self.salida.id)])
        self.assertEqual(
            [(m.tipo, m.monto, m.transportista_id) for m in movimientos],
            [('cobrado', debia, self.luis.transportista_id)],
        )
        self.assertIn('desde su enlace', movimientos.motivo)

    def test_dos_toques_seguidos_anotan_una_sola_vez(self):
        primero = self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        segundo = self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        self.assertTrue(primero.json()['ok'] and not primero.json().get('ya'))
        self.assertTrue(segundo.json()['ok'] and segundo.json()['ya'])
        self.assertEqual(self.Movimiento.sudo().search_count([('picking_id', '=', self.salida.id)]), 1)

    def test_ya_entregue_marca_la_entrega_y_deja_su_libro(self):
        sin_cobrar = self.post(f'{self.enlace()}/entregada', {'codigo': self.entrega.codigo})
        self.assertEqual(sin_cobrar.status_code, 409)
        self.assertIn('Falta cobrar', sin_cobrar.json()['error'])
        self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        respuesta = self.post(f'{self.enlace()}/entregada', {'codigo': self.entrega.codigo})
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        self.env.invalidate_all()
        self.assertEqual(self.entrega.estado, 'entregada')
        self.assertEqual(self.libro(self.entrega)[-1], ('entrega', 'tomada', 'entregada', 'chofer'))
        lineas = len(self.libro(self.entrega))
        repetido = self.post(f'{self.enlace()}/entregada', {'codigo': self.entrega.codigo})
        self.assertTrue(repetido.json()['ya'])
        self.env.invalidate_all()
        self.assertEqual(len(self.libro(self.entrega)), lineas, 'repetir no agrega nada al libro')

    def test_entregado_pero_sin_cobrar_sigue_en_la_lista(self):
        self.entregado_sin_cobrar(self.salida, self.luis)
        self.despachar(self.salida)
        pagina = self.url_open(self.enlace()).text
        self.assertIn(self.pedido.name, pagina, 'ya despachado y entregado, pero falta cobrar')
        self.assertIn('Entregado', pagina)
        self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        self.env.invalidate_all()
        self.assertNotIn(self.pedido.name, self.url_open(self.enlace()).text, 'entregado y cobrado: sale de la lista')

    def test_despachado_en_camino_se_queda_en_la_lista(self):
        self.despachar(self.salida)
        self.assertIn(self.pedido.name, self.url_open(self.enlace()).text)

    def test_arriba_dice_cuanto_efectivo_tiene_por_entregar(self):
        self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        self.env.invalidate_all()
        pagina = self.url_open(self.enlace()).text
        self.assertIn('Efectivo que tienes por entregar', pagina)
        self.assertIn(f'{self.total_a_cobrar(self.pedido):,.2f}', pagina)

    # -- seguridad ----------------------------------------------------------------------------------------------

    def test_el_enlace_de_otro_chofer_no_toca_mi_entrega(self):
        for ruta in ('efectivo', 'entregada'):
            respuesta = self.post(f'{self.enlace(self.mario)}/{ruta}', {'codigo': self.entrega.codigo})
            self.assertEqual(respuesta.status_code, 404, ruta)
        self.assertEqual(self.entrega.estado, 'tomada')
        self.assertFalse(self.Movimiento.sudo().search_count([('picking_id', '=', self.salida.id)]))

    def test_un_secreto_malo_o_un_codigo_inventado_dan_el_mismo_404(self):
        malo = self.post('/repartidor/' + 'x' * 32 + '/efectivo', {'codigo': self.entrega.codigo})
        inventado = self.post(f'{self.enlace()}/efectivo', {'codigo': 'no-existe-este-codigo'})
        corto = self.post(f'{self.enlace()}/efectivo', {'codigo': 'a'})
        sin_codigo = self.post(f'{self.enlace()}/efectivo', {})
        respuestas = (malo, inventado, corto, sin_codigo)
        self.assertEqual({r.status_code for r in respuestas}, {404})
        self.assertEqual(len({r.text for r in respuestas}), 1, 'el mismo cuerpo para todo lo que falle')

    def test_solo_post_json_del_mismo_sitio(self):
        ruta = f'{self.enlace()}/entregada'
        cuerpo = {'codigo': self.entrega.codigo}
        self.assertEqual(self.post(ruta, cuerpo, cabeceras={'Content-Type': 'text/plain'}).status_code, 403)
        self.assertEqual(self.post(ruta, cuerpo, cabeceras={'Sec-Fetch-Site': 'cross-site'}).status_code, 403)
        self.assertEqual(
            self.post(ruta, cuerpo, cabeceras={'Sec-Fetch-Site': None}).status_code, 403, 'sin origen no pasa'
        )
        self.assertEqual(self.post(ruta, crudo='no es json').status_code, 400)
        self.assertIn(self.post(ruta, crudo=json.dumps({'codigo': 'x' * 3000})).status_code, (400, 413))
        self.assertEqual(self.entrega.estado, 'tomada')

    def test_un_chofer_suspendido_no_hace_nada(self):
        self.luis.with_user(self.ger).action_suspender()
        respuesta = self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        self.assertEqual(respuesta.status_code, 404)

    def test_con_un_cobro_de_yappy_o_tarjeta_abierto_no_se_anota_efectivo(self):
        from odoo.addons.dcasa_cobro_entrega.models.sale_order import SaleOrder

        with self.patch_cobro_en_curso(SaleOrder):
            respuesta = self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        self.assertEqual(respuesta.status_code, 409)
        self.assertFalse(respuesta.json()['ok'])
        self.assertIn('Yappy', respuesta.json()['error'])
        self.assertFalse(self.Movimiento.sudo().search_count([('picking_id', '=', self.salida.id)]))

    def patch_cobro_en_curso(self, _clase):
        from unittest.mock import patch

        return patch.object(type(self.env['sale.order']), '_dcasa_cobro_en_curso', lambda orden: True)

    def test_el_efectivo_no_se_anota_en_un_pedido_pagado_por_otro_medio(self):
        pagos = (
            self.env['account.payment.register']
            .with_context(active_model='account.move', active_ids=self.pedido.invoice_ids.ids)
            .create({})
        )
        pagos._create_payments()
        self.env.invalidate_all()
        respuesta = self.post(f'{self.enlace()}/efectivo', {'codigo': self.entrega.codigo})
        self.assertEqual(respuesta.json().get('ya'), True, 'ya no hay nada por cobrar')
        self.assertFalse(self.Movimiento.sudo().search_count([('picking_id', '=', self.salida.id)]))
