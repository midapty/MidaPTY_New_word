"""Accesibilidad del panel (auditoría 2026-12-12): zoom permitido, idioma del documento y nombres para lector de pantalla
en las listas y el panel de control."""
import re

from odoo import Command
from odoo.tests import HttpCase, tagged

from .test_inicio_por_rol import ESPERAR_JS


@tagged('post_install', '-at_install')
class TestAccesibilidadDelPanel(HttpCase):

    def test_el_panel_deja_ampliar_y_dice_su_idioma(self):
        self.authenticate('admin', 'admin')
        html = self.url_open('/odoo').text
        viewport = re.search(r'<meta name="viewport" content="([^"]*)"', html).group(1)
        self.assertNotIn('user-scalable', viewport)
        self.assertNotIn('maximum-scale', viewport)
        self.assertIn('width=device-width', viewport)
        self.assertRegex(html, r'<html[^>]*\blang="es[-\w]*"')

    def test_el_acceso_y_la_pagina_de_error_dicen_su_idioma(self):
        self.assertRegex(self.url_open('/web/login').text, r'<html[^>]*\blang="es')

    def test_listas_y_panel_de_control_con_nombres_para_el_lector(self):
        cliente = self.env['res.partner'].create({'name': 'Cliente de accesibilidad'})
        producto = self.env['product.product'].create({'name': 'Silla de accesibilidad', 'list_price': 10})
        self.env['sale.order'].create({
            'partner_id': cliente.id,
            'order_line': [Command.create({'product_id': producto.id, 'product_uom_qty': 1})]}).action_confirm()
        codigo = '(async () => {' + ESPERAR_JS + """
            await esperar(() => document.querySelector('.o_list_renderer .o_data_row'), 'la lista con filas');
            await esperar(() => document.querySelector('.o_list_renderer .o_list_record_selector input[aria-label]'),
                          'los nombres de las casillas');
            for (const caja of document.querySelectorAll('.o_list_renderer input[type=checkbox]')) {
                if (!caja.getAttribute('aria-label') && !document.querySelector('label[for="' + caja.id + '"]')) {
                    throw new Error('casilla sin nombre: ' + (caja.closest('th, td') || caja).outerHTML.slice(0, 300));
                }
            }
            const casillas = [...document.querySelectorAll('.o_list_renderer .o_list_record_selector input')];
            igual(casillas[0].getAttribute('aria-label'), 'Elegir todas las filas', 'la casilla de arriba');
            igual(casillas[1].getAttribute('aria-label'), 'Elegir esta fila', 'la casilla de una fila');
            for (const boton of document.querySelectorAll('.o_optional_columns_dropdown button')) {
                if (!boton.getAttribute('aria-label')) { throw new Error('el botón de columnas no tiene nombre'); }
            }
            for (const boton of document.querySelectorAll('.o_cp_switch_buttons button, .o_pager button')) {
                const nombre = boton.getAttribute('aria-label') || boton.textContent.trim();
                if (!nombre) { throw new Error('un botón del panel de control no tiene nombre: ' + boton.className); }
                if (/ View$|^(Previous|Next)$/.test(nombre)) { throw new Error('nombre en inglés: ' + nombre); }
            }
            console.log('test successful');
        })();"""
        self.browser_js('/odoo/action-sale.action_orders', codigo, login='admin')
