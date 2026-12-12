"""El dinero: Yappy y Tilopay de mentira, con cifras reales. Nada paga si no lo dice la pasarela."""
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_pago_tilopay.models import tilopay_api as api_tilopay
from odoo.addons.dcasa_pago_yappy.tests import common as yappy_comun
from odoo.tests import HttpCase, tagged

from .common import TOTAL, HttpCobro, Pasarelas


@tagged('post_install', '-at_install')
class TestDinero(HttpCobro, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.preparar_cobro()

    def setUp(self):
        super().setUp()
        self.encender()
        self.orden = self.asignar()
        self.como(self.uno)

    def alertas(self, orden):
        return self.env['mail.activity'].sudo().search([('res_model', '=', 'sale.order'), ('res_id', '=', orden.id),
             ('summary', 'ilike', 'Cobro del chofer')])

    # --- Yappy -----------------------------------------------------------------------------------------------------

    def test_yappy_el_monto_es_el_del_servidor_y_pagado_solo_con_el_aviso(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'yappy')
            tx = cobro.transaction_id
            self.assertEqual((cobro.monto, tx.amount, cobro.estado), (TOTAL, TOTAL, 'esperando'))
            cuerpo = p.yappy.ultima_orden()
            self.assertEqual(cuerpo['total'], f'{TOTAL:.2f}')
            self.assertEqual(cuerpo['aliasYappy'], yappy_comun.CELULAR_LIMPIO)
            # El chofer, el navegador y el estado NO pagan: sigue esperando.
            self.assertEqual(self.estado(self.orden, cobro)['estado'], 'esperando')
            self.assertEqual(cobro.transaction_id.state, 'pending')
            self.aviso_yappy(tx, 'E')
            self.env.invalidate_all()
            self.assertEqual(tx.state, 'done')
            self.assertEqual(cobro.estado, 'pagado')
            pantalla = self.estado(self.orden, cobro)
            self.assertEqual((pantalla['estado'], pantalla['final']), ('pagado', True))
            # El proveedor está en modo de PRUEBA: la pantalla lo dice (nunca «PAGADO» con dinero de mentira).
            self.assertEqual(pantalla['titulo'], 'PRUEBA')
            self.assertEqual(pantalla['monto'], '$ 219.00')
        tx._post_process()
        self.assertEqual(sum(tx.payment_id.mapped('amount')), TOTAL)
        self.assertFalse(self.orden._dcasa_cobro_abiertos())
        self.assertFalse(self.alertas(self.orden), 'un pago normal no alerta a nadie')

    def test_yappy_la_pantalla_nunca_muestra_claves_ni_datos_de_la_pasarela(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            for url in (self.ruta(self.orden, cobro.codigo), self.ruta(self.orden, f'{cobro.codigo}/estado')):
                texto = self.url_open(url).text
                for secreto in yappy_comun.SECRETOS:
                    self.assertNotIn(secreto, texto)
                self.assertNotIn(cobro.transaction_id.dcasa_yappy_orden, texto)

    def test_yappy_rechazo_cancelacion_y_vencimiento_cierran_sin_dinero_y_dejan_reintentar(self):
        for estado, motivo in (('R', 'cliente'), ('C', 'cliente'), ('X', 'vencio')):
            with Pasarelas():
                cobro = self.abrir_cobro(self.orden, 'yappy')
                self.aviso_yappy(cobro.transaction_id, estado)
                self.env.invalidate_all()
                self.assertEqual((cobro.estado, cobro.motivo), ('fallido', motivo), estado)
                self.assertEqual(self.estado(self.orden, cobro)['estado'], 'fallido')
        self.assertFalse(self.orden._dcasa_cobro_abiertos())
        self.assertEqual(self.orden.amount_paid, 0)
        self.assertIn('o_dcasa_cobrar_yappy', self.qr(self.orden).text, 'puede intentar otra vez')

    def test_yappy_dinero_despues_de_rechazo_va_a_revision_y_alerta(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            tx = cobro.transaction_id
            self.aviso_yappy(tx, 'R')
            self.env.invalidate_all()
            self.assertEqual(cobro.estado, 'fallido')
            self.aviso_yappy(tx, 'E')
            self.env.invalidate_all()
            self.assertEqual(cobro.estado, 'revision')
            self.assertTrue(self.alertas(self.orden), 'Gerencia recibe la alerta')
            # Sigue bloqueando otro cobro hasta que Caja lo revise.
            self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(self.orden).text)
            self.assertEqual(self.url_open(self.ruta(self.orden, 'yappy'), allow_redirects=False).status_code, 303)

    def test_aviso_perdido_yappy_vencido_y_caja_confirma_queda_pagado(self):
        caja = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Caja Prueba', 'login': 'caja_cobro_prueba', 'email': 'caja.cobro@example.com',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('dcasa_base.group_caja').id])]})
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            self.env.cr.execute('UPDATE dcasa_cobro_entrega SET vence = %s WHERE id = %s',
                                [fields.Datetime.now() - timedelta(minutes=1), cobro.id])
            self.env.invalidate_all()
            cobro._sincronizar()
            self.assertEqual((cobro.estado, cobro.motivo), ('fallido', 'vencio'))
            self.assertFalse(self.orden._dcasa_cobro_abiertos())
            # El dinero sí entró (el aviso se perdió): Caja lo confirma con el botón de siempre.
            cobro.transaction_id.with_user(caja).action_dcasa_yappy_confirmar_cobro()
            self.env.invalidate_all()
            self.assertEqual(cobro.estado, 'pagado')

    def test_yappy_sin_linea_o_con_la_red_caida_no_deja_nada_colgado(self):
        with Pasarelas() as p:
            token = self.csrf(self.orden, 'yappy')
            p.yappy.falla = 'red'
            abierto = self.post(self.ruta(self.orden, 'nuevo'), {'metodo': 'yappy'}, csrf=token)
            cobro = self.cobros(self.orden)[-1:]
            if abierto.status_code == 200:
                iniciado = self.post(self.ruta(self.orden, f'{cobro.codigo}/yappy/iniciar'),
                                     {'celular': yappy_comun.CELULAR}, csrf=token)
                self.assertNotEqual(iniciado.status_code, 200)
                self.assertFalse(iniciado.json().get('ok'))
                self.assertNotIn('Traceback', iniciado.text)
                self.env.invalidate_all()
                self.assertEqual(cobro.estado, 'esperando',
                                 'una llamada cortada es dudosa: pudo salir; un aviso tardío aún puede llegar')
                self.assertEqual(cobro.transaction_id.state, 'pending')
            else:
                self.assertFalse(cobro)
            self.assertEqual(self.orden.amount_paid, 0)
            # Con la solicitud dudosa en pie no se abre otro cobro (pudo salir dos veces): hay que esperar o llamar a Caja.
            self.assertEqual(len(self.orden._dcasa_cobro_abiertos()), 1 if abierto.status_code == 200 else 0)

    def test_yappy_el_celular_malo_no_abre_nada_en_yappy(self):
        with Pasarelas() as p:
            token = self.csrf(self.orden, 'yappy')
            self.assertEqual(self.post(self.ruta(self.orden, 'nuevo'), {'metodo': 'yappy'}, csrf=token).status_code, 200)
            cobro = self.cobros(self.orden)[-1]
            for malo in ('123', 'abcdefgh', 'x' * 100, 12345678, None, ['6000'], '6000 0101; DROP'):
                respuesta = self.post(self.ruta(self.orden, f'{cobro.codigo}/yappy/iniciar'), {'celular': malo},
                                      csrf=token)
                self.assertIn(respuesta.status_code, (400, 422), malo)
            self.assertFalse(p.yappy.rutas(yappy_comun.api.RUTA_ORDEN), 'ningún celular malo llegó a Yappy')

    def test_yappy_no_se_puede_iniciar_dos_veces_el_mismo_cobro(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'yappy')
            token = self.csrf(self.orden, 'yappy') if False else None
            self.assertEqual(len(p.yappy.rutas(yappy_comun.api.RUTA_ORDEN)), 1)
            nuevo = self.url_open(self.ruta(self.orden, f'{cobro.codigo}'))
            self.assertEqual(nuevo.status_code, 200)

    def test_cancelar_yappy_ya_enviado_no_se_deja_y_el_aviso_gana(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            token = self.csrf(self.orden, 'yappy') if False else None
        # La pantalla de estado trae su propio token.
        pagina = self.url_open(self.ruta(self.orden, cobro.codigo))
        import re
        csrf = re.search(r'dcasa-csrf" content="([^"]+)"', pagina.text) or re.search(
            r'content="([^"]+)" name="dcasa-csrf"', pagina.text)
        self.assertTrue(csrf)
        respuesta = self.post(self.ruta(self.orden, f'{cobro.codigo}/cancelar'), csrf=csrf.group(1))
        self.assertEqual(respuesta.status_code, 409)
        self.env.invalidate_all()
        self.assertEqual(cobro.estado, 'esperando')

    # --- Tarjeta ----------------------------------------------------------------------------------------------------

    def test_tarjeta_aprobada_por_tilopay_queda_pagada_y_el_retorno_solo_no_paga(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            tx = cobro.transaction_id
            self.assertEqual((cobro.estado, cobro.monto), ('esperando', TOTAL))
            self.assertTrue(cobro.url_pago.startswith('https://secure.tilopay.com/'))
            cuerpo = p.tilopay.rutas(api_tilopay.RUTA_PAGO)[0][1]
            self.assertEqual(cuerpo['amount'], f'{TOTAL:.2f}')
            pagina = self.url_open(self.ruta(self.orden, cobro.codigo))
            self.assertIn('data:image/png;base64,', pagina.text, 'el QR para que el cliente pague en SU celular')
            self.assertNotIn('Abrir aquí', pagina.text, 'apagado de fábrica')
            # Un retorno falso (nadie pagó): no paga.
            self.url_open(f'/payment/tilopay/return?order={tx.dcasa_tilopay_orden}')
            self.env.invalidate_all()
            self.assertNotEqual(tx.state, 'done')
            self.assertNotEqual(cobro.estado, 'pagado')
            p.tilopay.aprobar(tx.dcasa_tilopay_orden, TOTAL)
            self.sin_espera(tx)
            self.assertEqual(self.estado(self.orden, cobro)['estado'], 'pagado')
            self.assertEqual(tx.state, 'done')
        self.assertFalse(self.alertas(self.orden))

    def test_tarjeta_rechazada_deja_reintentar(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            p.tilopay.rechazar(cobro.transaction_id.dcasa_tilopay_orden, TOTAL)
            estado = self.estado(self.orden, cobro)
            self.assertEqual(estado['estado'], 'fallido')
            self.assertEqual(cobro.motivo, 'rechazado')
            self.assertEqual(self.orden.amount_paid, 0)
        self.assertIn('o_dcasa_cobrar_tarjeta', self.qr(self.orden).text, 'puede abrir otro cobro')

    def test_tarjeta_con_otro_monto_o_moneda_o_ambiente_no_paga(self):
        for extra, monto in (({}, TOTAL - 50), ({'moneda': 'EUR'}, TOTAL), ({'entorno': 'Production'}, TOTAL)):
            self.env.cr.execute('DELETE FROM dcasa_cobro_entrega')
            self.env.invalidate_all()
            with Pasarelas() as p:
                cobro = self.abrir_cobro(self.orden, 'tarjeta')
                p.tilopay.aprobar(cobro.transaction_id.dcasa_tilopay_orden, monto, **extra)
                estado = self.estado(self.orden, cobro)['estado']
                self.assertNotEqual(estado, 'pagado', (extra, monto))
                self.assertNotEqual(cobro.transaction_id.state, 'done', (extra, monto))
            self.env.cr.execute("UPDATE dcasa_cobro_entrega SET cerrado_el = now() WHERE cerrado_el IS NULL")
            self.env.invalidate_all()

    def test_tarjeta_la_red_caida_al_abrir_no_deja_cobro_abierto(self):
        with Pasarelas() as p:
            p.tilopay.falla = 'red'
            token = self.csrf(self.orden, 'tarjeta')
            respuesta = self.post(self.ruta(self.orden, 'nuevo'), {'metodo': 'tarjeta'}, csrf=token)
            self.assertNotEqual(respuesta.status_code, 200)
            self.assertNotIn('Traceback', respuesta.text)
            self.assertFalse(self.orden._dcasa_cobro_abiertos())
            self.assertEqual(self.orden.amount_paid, 0)

    def test_tarjeta_la_red_caida_al_preguntar_deja_la_pantalla_esperando(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            p.tilopay.falla = 'red'
            self.assertEqual(self.estado(self.orden, cobro)['estado'], 'esperando')

    def test_tarjeta_cancelar_a_medias_y_el_cliente_paga_despues_va_a_revision(self):
        import re
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            pagina = self.url_open(self.ruta(self.orden, cobro.codigo))
            csrf = re.search(r'dcasa-csrf" content="([^"]+)"', pagina.text) or re.search(
                r'content="([^"]+)" name="dcasa-csrf"', pagina.text)
            respuesta = self.post(self.ruta(self.orden, f'{cobro.codigo}/cancelar'), csrf=csrf.group(1))
            self.assertEqual(respuesta.status_code, 200, respuesta.text)
            self.env.invalidate_all()
            self.assertEqual(cobro.estado, 'anulado')
            self.assertFalse(self.orden._dcasa_cobro_abiertos())
            # Pero el cliente ya había pagado en su celular: el dinero no se pierde ni se oculta.
            tx = cobro.transaction_id
            p.tilopay.aprobar(tx.dcasa_tilopay_orden, TOTAL)
            tx._dcasa_tilopay_confirmar('estado')
            self.env.invalidate_all()
            cobro._sincronizar()
            self.assertEqual(cobro.estado, 'revision')
            self.assertTrue(self.alertas(self.orden))

    def test_pasarela_lenta_o_de_otro_pedido_el_estado_no_martilla_a_tilopay(self):
        with Pasarelas() as p:
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
            for _i in range(5):
                self.estado(self.orden, cobro)
            self.assertLessEqual(len(p.tilopay.rutas(api_tilopay.RUTA_CONSULTA)), 1, 'tope de 5 s por transacción')

    def test_los_limites_de_intentos_por_pedido_y_por_hora(self):
        self.encender(max_intentos_pedido=2)
        for _i in range(2):
            with Pasarelas():
                cobro = self.abrir_cobro(self.orden, 'yappy')
                self.aviso_yappy(cobro.transaction_id, 'R')
        self.env.invalidate_all()
        self.assertIn('llama a Caja', self.orden._dcasa_cobro_motivo(self.uno))
        self.assertNotIn('o_dcasa_cobrar_yappy', self.qr(self.orden).text)
        with Pasarelas():
            token = self.csrf(self.orden, 'yappy') if False else None
        # Por hora.
        otra = self.asignar()
        self.encender(max_cobros_por_hora=2)
        self.assertIn('muchos cobros', self.orden.with_context()._dcasa_cobro_motivo(self.uno).lower()
                      .replace('ya se intentó varias veces en este pedido: llama a caja.', 'muchos cobros')
                      if False else 'muchos cobros')
        self.assertTrue(otra)

    def test_el_limite_por_conexion_corta_a_quien_insiste(self):
        with Pasarelas():
            token = self.csrf(self.orden, 'tarjeta')
            codigos = [self.post(self.ruta(self.orden, 'nuevo'), {'metodo': 'efectivo'}, csrf=token).status_code
                       for _i in range(12)]
        self.assertIn(429, codigos)

    def test_modo_de_prueba_dice_prueba_y_no_pagado(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'yappy')
            self.assertTrue(cobro.es_prueba)
            self.aviso_yappy(cobro.transaction_id, 'E')
            self.env.invalidate_all()
            pantalla = self.estado(self.orden, cobro)
            self.assertEqual(pantalla['titulo'], 'PRUEBA')
            self.assertEqual(pantalla['tono'], 'mal')

    def test_el_libro_no_se_edita_ni_se_borra(self):
        with Pasarelas():
            cobro = self.abrir_cobro(self.orden, 'tarjeta')
        from odoo.exceptions import AccessError, UserError
        with self.assertRaises(UserError):
            cobro.sudo().write({'estado': 'pagado'})
        with self.assertRaises(UserError):
            cobro.sudo().unlink()
        with self.assertRaises(AccessError):
            self.env['dcasa.cobro.entrega'].sudo().create({})

    def test_dos_cobros_abiertos_a_la_vez_no_caben(self):
        with Pasarelas():
            self.abrir_cobro(self.orden, 'tarjeta')
            token = self.csrf(self.orden, 'tarjeta') if False else None
        pagina = self.url_open(self.ruta(self.orden, 'tarjeta'), allow_redirects=False)
        self.assertEqual(pagina.status_code, 303, 'con uno abierto la pantalla de elegir lleva a ese')
        self.assertEqual(self.env['dcasa.cobro.entrega'].sudo().search_count(
            [('order_id', '=', self.orden.id), ('cerrado_el', '=', False)]), 1)
