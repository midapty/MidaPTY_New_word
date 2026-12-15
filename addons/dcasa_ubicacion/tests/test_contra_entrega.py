"""Pago contra entrega con la ubicación de entrega (website_dcasa/models/contra_entrega.py): solo se ofrece con la
ubicación que el checkout exige, y la página del chofer y la nota con su QR dicen cuánto cobrar."""
from odoo.addons.website_dcasa.models.contra_entrega import monto_como_en_la_tienda
from odoo.addons.website_dcasa.tests import test_contra_entrega as base
from odoo.exceptions import ValidationError
from odoo.tests import HttpCase, TransactionCase, tagged

from .common import CERCA


@tagged('post_install', '-at_install')
class TestContraEntregaUbicacion(base.ContraEntregaComun, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def sin_ubicacion(self):
        return self.env['res.partner'].create({
            'name': 'Cliente Sin Ubicación', 'phone': '+507 6000-0456', 'email': 'sin.ubicacion@example.com'})

    def test_sin_ubicacion_no_se_ofrece_ni_se_acepta(self):
        orden = self.pedido(cliente=self.sin_ubicacion())
        self.assertIn('ubicación', orden._dcasa_contra_entrega_motivo())
        self.assertNotIn(self.proveedor, self.ofrecidos(orden))
        with self.assertRaises(ValidationError):
            self.transaccion(orden)

    def test_la_direccion_escrita_con_indicaciones_si_vale(self):
        cliente = self.sin_ubicacion()
        orden = self.pedido(cliente=cliente)
        cliente._dcasa_poner_escrita(referencia='')
        self.assertTrue(orden._dcasa_contra_entrega_motivo(), 'escrita, pero sin indicaciones para el chofer')
        cliente._dcasa_poner_escrita(referencia='Casa verde, portón negro')
        self.assertEqual(orden._dcasa_contra_entrega_motivo(), '')
        self.assertIn(self.proveedor, self.ofrecidos(orden))

    def test_el_punto_en_el_mapa_con_indicaciones_si_vale(self):
        cliente = self.sin_ubicacion()
        cliente._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Portón negro')
        self.assertEqual(self.pedido(cliente=cliente)._dcasa_contra_entrega_motivo(), '')

    def test_si_la_ubicacion_se_borra_despues_de_elegir_no_se_confirma(self):
        cliente = self.sin_ubicacion()
        cliente._dcasa_poner_escrita(referencia='Casa verde')
        orden = self.pedido(cliente=cliente)
        tx = self.transaccion(orden)
        cliente.write({'dcasa_ubic_origen': False})
        tx._set_pending()
        tx._post_process()
        self.assertEqual((tx.state, orden.state), ('cancel', 'draft'))

    def test_el_chofer_ve_cuanto_cobrar_solo_si_es_contra_entrega(self):
        Entrega = self.env['dcasa.ubicacion.entrega']
        contra = self.pedido_confirmado()
        normal = self.pedido()
        normal.action_confirm()
        self.assertEqual(Entrega._de_la_venta(contra)._para_el_chofer()['cobrar'],
            'Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 219, self.env.company.currency_id))
        self.assertEqual(Entrega._de_la_venta(normal)._para_el_chofer()['cobrar'], '')

    def test_el_bloque_del_chofer_en_la_nota_trae_el_monto(self):
        contra = self.pedido_confirmado()
        normal = self.pedido()
        normal.action_confirm()
        for orden, dice in ((contra, True), (normal, False)):
            self.env['dcasa.ubicacion.entrega']._de_la_venta(orden)
            html = self.env['ir.qweb']._render('dcasa_ubicacion.bloque_chofer', {'registro': self.salida(orden)})
            self.assertEqual('Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 219,
                self.env.company.currency_id) in html, dice)


@tagged('post_install', '-at_install')
class TestContraEntregaPaginaDelChofer(base.ContraEntregaComun, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar()

    def test_la_pagina_del_chofer_dice_cuanto_cobrar(self):
        contra = self.pedido_confirmado()
        normal = self.pedido()
        normal.action_confirm()
        self.env.flush_all()
        for orden, dice in ((contra, True), (normal, False)):
            token = self.env['dcasa.ubicacion.entrega']._de_la_venta(orden).sudo().token
            self.env.flush_all()
            pagina = self.url_open(f'/entrega/{token}')
            self.assertEqual(pagina.status_code, 200)
            self.assertEqual('Cobrar al entregar: ' + monto_como_en_la_tienda(self.env, 219,
                self.env.company.currency_id) in pagina.text, dice)
            self.assertNotIn('37.77', pagina.text, 'ni el costo')
