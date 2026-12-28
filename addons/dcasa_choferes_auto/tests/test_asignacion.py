"""La entrega del chofer y su enlace se mueven juntos; la asignación sugerida con un clic."""

from odoo.addons.dcasa_choferes.models.entrega import EntregaNoDisponible
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import AutoComun


@tagged('post_install', '-at_install')
class TestSeguirAlTransportista(AutoComun):
    def test_tomar_una_entrega_le_pone_su_enlace_a_la_salida(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.luis.transportista_id)

    def test_asignarla_desde_el_panel_tambien(self):
        entrega = self.disponible()
        entrega.with_user(self.ger)._asignar(self.mario)
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.mario.transportista_id)

    def test_soltarla_libera_la_salida(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        entrega.with_user(self.ger).action_liberar()
        self.assertFalse(entrega.picking_id.dcasa_transportista_id)
        self.assertEqual(entrega.estado, 'disponible')

    def test_al_recibirla_en_bodega_se_libera_del_chofer_que_la_regreso(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        entrega._salir(self.luis)
        entrega._dejar(self.luis, 'No cabe en el carro')
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.luis.transportista_id, 'aún la trae él')
        entrega.with_user(self.ger)._recibir_en_bodega()
        self.assertEqual(entrega.estado, 'disponible')
        self.assertFalse(entrega.picking_id.dcasa_transportista_id)
        entrega._tomar(self.mario)
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.mario.transportista_id)

    def test_pasarla_a_otro_chofer_cambia_el_enlace(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        entrega.with_user(self.ger)._asignar(self.mario)
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.mario.transportista_id)

    def test_con_efectivo_anotado_no_se_pasa_a_otro_chofer(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        entrega = self.entrega_del(salida)
        with self.assertRaises(UserError) as error:
            entrega.with_user(self.ger)._asignar(self.mario)
        self.assertIn('efectivo', str(error.exception.args[0]))
        self.assertEqual(entrega.chofer_id, self.luis)
        self.assertEqual(salida.dcasa_transportista_id, self.luis.transportista_id)

    def test_con_efectivo_anotado_soltar_deja_el_enlace_con_quien_lo_tiene(self):
        pedido, salida = self.contra_entrega(self.luis)
        self.Movimiento.sudo()._anotar_del_chofer(salida, self.luis)
        self.entrega_del(salida).with_user(self.ger).action_liberar()
        self.assertEqual(salida.dcasa_transportista_id, self.luis.transportista_id, 'ese dinero tiene dueño')

    def test_suspender_suelta_lo_que_lleva_y_libera_sus_salidas(self):
        entrega = self.disponible()
        entrega._tomar(self.luis)
        self.luis.with_user(self.ger).action_suspender()
        self.assertFalse(entrega.picking_id.dcasa_transportista_id)

    def test_un_pedido_contra_entrega_asignado_por_caja_nace_como_entrega_del_chofer(self):
        pedido, salida = self.contra_entrega()
        self.assertFalse(self.entrega_del(salida))
        salida.with_user(self.cajera).sudo().dcasa_transportista_id = self.luis.transportista_id
        entrega = self.entrega_del(salida)
        self.assertEqual((entrega.estado, entrega.chofer_id), ('tomada', self.luis))
        self.assertEqual(self.libro(entrega)[-1][0], 'asigna')

    def test_quitarle_el_transportista_lo_suelta(self):
        pedido, salida = self.contra_entrega(self.luis)
        salida.sudo().dcasa_transportista_id = False
        self.assertIn(self.entrega_del(salida).estado, ('disponible', 'pendiente'))
        self.assertFalse(self.entrega_del(salida).chofer_id)

    def test_cambiarle_el_transportista_a_otro_chofer_lo_reasigna(self):
        pedido, salida = self.contra_entrega(self.luis)
        salida.sudo().dcasa_transportista_id = self.mario.transportista_id
        entrega = self.entrega_del(salida)
        self.assertEqual((entrega.estado, entrega.chofer_id), ('tomada', self.mario))

    def test_el_transportista_de_una_empresa_no_toca_las_entregas_de_choferes(self):
        externo = self.env['dcasa.transportista'].create({'name': 'Mensajería Externa', 'tipo': 'empresa'})
        pedido, salida = self.contra_entrega()
        salida.sudo().dcasa_transportista_id = externo
        self.assertFalse(self.entrega_del(salida))

    def test_un_pedido_pagado_con_transportista_no_se_vuelve_entrega_por_si_solo(self):
        pedido, salida = self.venta(self.cliente_envio, [(self.lampara, 1)])
        salida.sudo().dcasa_transportista_id = self.luis.transportista_id
        self.assertFalse(self.entrega_del(salida), 'los pagados siguen su camino: los toma el chofer o se los asignan')

    def test_la_sincronia_encuentra_los_que_caja_asigno_antes_de_confirmar(self):
        pedido, salida = self.contra_entrega()
        pedido._dcasa_ce_escribir(dcasa_contra_entrega_por_confirmar=True)
        salida.sudo().dcasa_transportista_id = self.luis.transportista_id
        self.assertFalse(self.entrega_del(salida), 'sin confirmar no sale')
        pedido._dcasa_ce_escribir(dcasa_contra_entrega_por_confirmar=False)
        self.Entrega._sincronizar()
        self.assertEqual(self.entrega_del(salida).chofer_id, self.luis)
        self.Entrega._sincronizar()
        self.assertEqual(len(self.entrega_del(salida)), 1, 'repetir no duplica')


@tagged('post_install', '-at_install')
class TestAsignarEntregas(AutoComun):
    def setUp(self):
        super().setUp()
        self.luis.sudo().zonas = 'Barrio Inventado'
        self.mario.sudo().zonas = 'Colón'

    def armar(self, usuario=None):
        Sugerencia = self.env['dcasa.chofer.sugerencia'].with_user(usuario or self.ger)
        return Sugerencia.create(Sugerencia.default_get(['linea_ids', 'resumen', 'hay_choferes']))

    def test_asignar_todo_funciona_con_lo_que_manda_el_navegador(self):
        """El navegador no manda las columnas de solo lectura: «Asignar todo» no puede depender de ellas."""
        entrega = self.disponible()
        pedido, salida = self.contra_entrega()
        with Form(self.env['dcasa.chofer.sugerencia'].with_user(self.ger)) as pantalla:
            self.assertTrue(pantalla.linea_ids._records)
        sugerencia = pantalla.save()
        accion = sugerencia.action_asignar()
        self.assertEqual(accion['params']['type'], 'success', accion['params']['message'])
        self.assertEqual(entrega.estado, 'tomada')
        self.assertTrue(self.entrega_del(salida).chofer_id)

    def test_una_fila_sin_clave_no_rompe_con_jerga(self):
        sugerencia = self.armar()
        sugerencia.linea_ids.write({'clave': False, 'kind': False})
        accion = sugerencia.action_asignar()
        self.assertEqual(accion['params']['type'], 'warning')
        self.assertIn('Vuelve a calcular', accion['params']['message'])
        self.assertNotIn('object', accion['params']['message'])

    def test_sugiere_por_zona_y_asigna_con_un_clic(self):
        entrega = self.disponible()
        sugerencia = self.armar()
        fila = sugerencia.linea_ids.filtered(lambda ln: ln.clave == f'e{entrega.id}')
        self.assertEqual(fila.chofer_id, self.luis, 'Luis cubre Barrio Inventado')
        self.assertEqual(fila.motivo, 'Cubre esa zona')
        accion = sugerencia.action_asignar()
        self.assertEqual(accion['params']['type'], 'success')
        self.assertEqual((entrega.estado, entrega.chofer_id), ('tomada', self.luis))
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.luis.transportista_id)

    def test_reparte_tambien_los_contra_entrega_sin_transportista(self):
        pedido, salida = self.contra_entrega()
        sugerencia = self.armar()
        fila = sugerencia.linea_ids.filtered(lambda ln: ln.clave == f's{salida.id}')
        self.assertEqual(fila.kind, 'salida')
        self.assertEqual(fila.chofer_id, self.luis)
        sugerencia.action_asignar()
        self.assertEqual(self.entrega_del(salida).chofer_id, self.luis)

    def test_se_puede_cambiar_el_chofer_o_quitar_una_fila(self):
        entrega = self.disponible()
        sugerencia = self.armar()
        fila = sugerencia.linea_ids.filtered(lambda ln: ln.clave == f'e{entrega.id}')
        fila.chofer_id = self.mario
        sugerencia.action_asignar()
        self.assertEqual(entrega.chofer_id, self.mario)
        self.assertEqual(entrega.picking_id.dcasa_transportista_id, self.mario.transportista_id)

    def test_una_fila_sin_marca_no_se_asigna(self):
        entrega = self.disponible()
        sugerencia = self.armar()
        sugerencia.linea_ids.incluir = False
        with self.assertRaises(UserError):
            sugerencia.action_asignar()
        self.assertEqual(entrega.estado, 'disponible')

    def test_una_entrega_que_ya_cambio_no_frena_a_las_demas(self):
        entrega = self.disponible()
        pedido, salida = self.contra_entrega()
        sugerencia = self.armar()
        entrega._tomar(self.mario)  # mientras la persona miraba, otro chofer la tomó
        accion = sugerencia.action_asignar()
        self.assertEqual(accion['params']['type'], 'warning')
        self.assertEqual(entrega.chofer_id, self.mario)
        self.assertEqual(self.entrega_del(salida).chofer_id, self.luis, 'la otra sí se asignó')

    def test_el_tope_de_pedidos_se_respeta_en_la_sugerencia(self):
        self.env['dcasa.chofer.ajustes'].sudo().search([], limit=1).max_pedidos_a_la_vez = 1
        for _ in (self.luis, self.mario):
            self.disponible(self.venta(self.cliente_envio, [(self.lampara, 1)], metodo=self.metodo_envio)[1])
        self.sincronizar()
        sugerencia = self.armar()
        con_chofer = sugerencia.linea_ids.filtered('chofer_id')
        self.assertEqual(len(con_chofer.chofer_id), len(con_chofer), 'nadie recibe dos con tope de uno')
        sin_cupo = sugerencia.linea_ids - con_chofer
        self.assertTrue(all(not ln.incluir for ln in sin_cupo))

    def test_la_persona_de_la_zona_puede_y_la_vendedora_no(self):
        self.disponible()
        self.armar(self.zona)
        with self.assertRaises(AccessError):
            self.armar(self.vend).action_asignar()

    def test_sin_choferes_lo_dice(self):
        self.disponible()
        self.env['dcasa.chofer'].sudo().search([]).sudo().write({'estado': 'suspendido'})
        sugerencia = self.armar()
        self.assertFalse(sugerencia.hay_choferes)
        self.assertIn('No hay choferes activos', sugerencia.resumen)

    def test_una_entrega_cancelada_a_medias_se_avisa(self):
        entrega = self.disponible()
        sugerencia = self.armar()
        entrega.sudo().picking_id.action_cancel()
        accion = sugerencia.action_asignar()
        self.assertEqual(accion['params']['type'], 'warning')
        self.assertTrue(isinstance(EntregaNoDisponible('x'), UserError))
