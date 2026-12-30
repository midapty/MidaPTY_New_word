"""Juan corrige la MISMA cotización cuando el cliente cambia su pedido, arma otra solo si la quiere aparte y, si no está
claro, pregunta (decisión de la persona dueña, 2026-12-28). Lo que se está cobrando o tocó una persona no se corrige
sola."""
import re
from unittest.mock import patch

from odoo import Command
from odoo.tests import tagged

from ..models.herramientas_juan_cotizacion_corregir import MAX_CORRECCIONES
from .test_cotizacion_automatica import CotizarCase
from .test_envios_juan import EnviosJuanCase


class CorregirCase(CotizarCase):

    def notas(self, orden):
        return ' '.join(re.sub(r'<[^>]+>', ' ', cuerpo or '') for cuerpo in orden.message_ids.mapped('body'))

    def productos(self, orden):
        lineas = orden.order_line.filtered(lambda linea: not linea.display_type and not linea._dcasa_es_envio())
        return sorted((linea.product_id.default_code, linea.product_uom_qty) for linea in lineas)

    def envejecer(self, orden, intervalo):
        self.env.cr.execute("UPDATE sale_order SET create_date = create_date - interval %s WHERE id = %s",
                            [intervalo, orden.id])
        self.env.invalidate_all()


@tagged('post_install', '-at_install')
class TestCorregirLaMisma(CorregirCase):

    def test_el_esquema_declara_corrige_y_aparte_sin_exigirlos(self):
        catalogo = {t['name']: t for t in self.env['brian.herramientas'].with_user(self.juan).catalogo()}
        esquema = catalogo['juan_cotizar']['input_schema']
        self.assertEqual(esquema['properties']['corrige']['type'], 'string')
        self.assertEqual(esquema['properties']['aparte']['type'], 'boolean')
        self.assertEqual(esquema['required'], ['lineas'])

    def test_sin_decir_si_cambia_o_es_aparte_no_arma_nada_y_manda_a_decidir_o_preguntar(self):
        primera = self.cotizar({'codigo': 'ZZ-ESPEJO', 'cantidad': 2})
        avisos = len(self.avisos_con_pdf())
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'})
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'hay_abierta'))
        for palabra in ('«corrige»', '«aparte»', 'pregúntale una sola vez'):
            self.assertIn(palabra, datos['mensaje'])
        (abierta,) = datos['abiertas']
        self.assertEqual(abierta['numero'], primera['cotizacion']['numero'])
        self.assertIn('Zzespejo Gris', abierta['productos'])
        self.assertEqual(abierta['total_texto'], primera['cotizacion']['total_texto'])
        # No se tocó nada ni salió otro PDF.
        (orden,) = self.ordenes()
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 2.0)])
        self.assertEqual(len(self.avisos_con_pdf()), avisos)

    def test_corrige_la_misma_conserva_el_numero_y_deja_escrito_lo_que_llevaba(self):
        primera = self.cotizar({'codigo': 'ZZ-ESPEJO', 'cantidad': 2})
        numero = primera['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero.lower())
        (orden,) = self.ordenes()
        self.assertTrue(datos['creada'])
        self.assertTrue(datos['corregida'])
        self.assertFalse(datos['reutilizada'])
        self.assertEqual(datos['cotizacion']['numero'], numero)
        self.assertEqual(self.productos(orden), [('ZZ-LAMPARA', 1.0)])
        self.assertAlmostEqual(orden.amount_untaxed, 349.99)
        self.assertAlmostEqual(datos['cotizacion']['total'], orden.amount_total)
        self.assertTrue(orden.dcasa_juan_corregida_en)
        self.assertEqual(orden.state, 'sent')
        notas = self.notas(orden)
        self.assertIn('Antes llevaba:', notas)
        self.assertIn('2 × Zzespejo Gris', notas)
        self.assertIn('Ahora lleva:', notas)
        self.assertIn('1 × Zzcama Roble Grande', notas)
        self.assertIn('reemplaza', datos['nota'])
        self.assertTrue(datos['documento']['url'])
        self.assertIn('CORRIGIÓ', self.avisos_con_pdf()[-1].texto)

    def test_se_puede_corregir_varias_veces_y_siempre_es_la_misma(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        self.assertTrue(self.cotizar({'codigo': 'ZZ-ESPEJO', 'cantidad': 3}, corrige=numero)['corregida'])
        self.assertTrue(self.cotizar({'codigo': 'ZZ-MESA'}, {'codigo': 'ZZ-LAMPARA'}, corrige=numero)['corregida'])
        (orden,) = self.ordenes()
        self.assertEqual(self.productos(orden), [('ZZ-LAMPARA', 1.0), ('ZZ-MESA', 1.0)])

    def test_aparte_arma_otra_y_la_anterior_queda_como_estaba(self):
        primera = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        segunda = self.cotizar({'codigo': 'ZZ-MESA'}, aparte=True)
        self.assertTrue(segunda['creada'])
        self.assertFalse(segunda['corregida'])
        self.assertNotEqual(segunda['cotizacion']['numero'], primera['cotizacion']['numero'])
        vieja, nueva = self.ordenes()
        self.assertEqual(self.productos(vieja), [('ZZ-ESPEJO', 1.0)])
        self.assertEqual(self.productos(nueva), [('ZZ-MESA', 1.0)])
        self.assertFalse(vieja.dcasa_juan_corregida_en)

    def test_con_dos_abiertas_hay_que_decir_cual_se_corrige(self):
        primera = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        segunda = self.cotizar({'codigo': 'ZZ-MESA'}, aparte=True)['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-MESA', 'cantidad': 4})
        self.assertEqual(datos['motivo'], 'hay_abierta')
        self.assertEqual({a['numero'] for a in datos['abiertas']}, {primera, segunda})
        self.assertTrue(self.cotizar({'codigo': 'ZZ-MESA', 'cantidad': 4}, corrige=segunda)['corregida'])
        vieja, nueva = self.ordenes()
        self.assertEqual(self.productos(vieja), [('ZZ-ESPEJO', 1.0)])
        self.assertEqual(self.productos(nueva), [('ZZ-MESA', 4.0)])

    def test_un_numero_que_no_es_suyo_no_corrige_nada(self):
        self.cotizar({'codigo': 'ZZ-ESPEJO'})
        otra = self.conversacion(nombre='Otra', id_externo='50769990002')
        ajena = self.cotizar({'codigo': 'ZZ-MESA'}, conv=otra)['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=ajena)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'no_es_esa'))
        self.assertEqual(len(datos['abiertas']), 1)
        self.assertEqual(self.productos(self.ordenes(otra)), [('ZZ-MESA', 1.0)])
        self.assertEqual(self.productos(self.ordenes()), [('ZZ-ESPEJO', 1.0)])

    def test_corrige_y_aparte_a_la_vez_es_un_error_que_el_modelo_puede_arreglar(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        error = self.error('cotizar', {'lineas': [{'codigo': 'ZZ-LAMPARA'}], 'corrige': numero, 'aparte': True})
        self.assertIn('no las dos', str(error))

    def test_sin_ninguna_abierta_corrige_explica_y_no_arma(self):
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'}, corrige='S99999')
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'no_hay_que_corregir'))
        self.assertFalse(self.ordenes())


@tagged('post_install', '-at_install')
class TestLoQueNoSeCorrigeSola(CorregirCase):

    def test_con_un_pago_en_curso_no_se_toca_y_lo_nuevo_va_aparte(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        # El de Yappy (dcasa_pago_yappy), como las pruebas del candado: otros métodos piden más datos al nacer.
        proveedor = self.env.ref('dcasa_pago_yappy.payment_provider_yappy', raise_if_not_found=False)
        metodo = self.env.ref('dcasa_pago_yappy.payment_method_yappy', raise_if_not_found=False)
        if not proveedor or not metodo:
            self.skipTest('No hay un proveedor de pago para crear la transacción.')
        tx = self.env['payment.transaction'].sudo().create({
            'provider_id': proveedor.id, 'payment_method_id': metodo.id, 'operation': 'online_direct',
            'amount': orden.amount_total, 'currency_id': orden.currency_id.id, 'partner_id': orden.partner_id.id,
            'reference': 'TEST-CORREGIR-1', 'sale_order_ids': [Command.set(orden.ids)]})
        tx._set_pending()
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'se_esta_pagando'))
        self.assertIn('«aparte»', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])
        # Sin decir nada: la que se está pagando no cuenta como «abierta para corregir»; lo nuevo es otra cotización.
        otra = self.cotizar({'codigo': 'ZZ-LAMPARA'})
        self.assertTrue(otra['creada'])
        self.assertNotEqual(otra['cotizacion']['numero'], numero)
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])

    def test_la_de_antes_de_este_cambio_con_el_precio_a_mano_tampoco_se_toca(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.assertTrue(orden.dcasa_juan_huella)
        orden.dcasa_juan_huella = False       # como las que ya existían
        self.assertEqual(self.cotizar({'codigo': 'ZZ-MESA'}, corrige=numero)['corregida'], True)
        orden.dcasa_juan_huella = False
        orden.order_line.price_unit = 50.0
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'la_ajusto_una_vendedora'))

    def test_con_un_enlace_de_pago_vigente_no_se_toca(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        if 'dcasa_enlace_vence' not in orden._fields:
            self.skipTest('El enlace de pago con vencimiento es de dcasa_zona_ataque.')
        self.env.cr.execute("UPDATE sale_order SET dcasa_enlace_vence = now() at time zone 'utc' + interval '3 hours' "
                            "WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'se_esta_pagando'))
        self.assertIn('enlace de pago', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])
        # Vencido el enlace, vuelve a poderse corregir.
        self.env.cr.execute("UPDATE sale_order SET dcasa_enlace_vence = now() at time zone 'utc' - interval '1 hour' "
                            "WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        self.assertTrue(self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)['corregida'])

    def test_con_una_clave_de_descuento_pendiente_no_se_toca(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.env.cr.execute(
            "INSERT INTO dcasa_descuento_autorizacion (order_id, estado, solicitante_id, tipo, motivo, create_date) "
            "VALUES (%s, 'pendiente', %s, 'porcentaje', 'prueba', now())", [orden.id, self.env.uid])
        self.env.invalidate_all()
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual(datos['motivo'], 'la_ajusto_una_vendedora')
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])

    def test_la_que_ajusto_una_persona_no_la_cambia_juan(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        orden.order_line.filtered(lambda linea: linea.product_id.default_code == 'ZZ-ESPEJO').price_unit = 700.0
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'la_ajusto_una_vendedora'))
        self.assertIn('pasar_a_vendedora', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])
        self.assertAlmostEqual(orden.amount_untaxed, 700.0)

    def test_la_identica_que_ajusto_una_persona_se_manda_tal_cual_con_su_precio(self):
        self.cotizar({'codigo': 'ZZ-ESPEJO'})
        (orden,) = self.ordenes()
        orden.order_line.filtered(lambda linea: linea.product_id.default_code == 'ZZ-ESPEJO').price_unit = 700.0
        self.envejecer(orden, '3 days')
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        self.assertTrue(datos['reutilizada'])
        self.assertFalse(datos['corregida'])
        self.assertEqual(self.ordenes(), orden)
        self.assertAlmostEqual(orden.amount_untaxed, 700.0, msg='el precio que dio la vendedora no se pisa')

    def test_la_confirmada_o_la_vencida_no_cuentan_como_abiertas(self):
        self.cotizar({'codigo': 'ZZ-ESPEJO'})
        (orden,) = self.ordenes()
        self.env.cr.execute("UPDATE sale_order SET validity_date = CURRENT_DATE - 5 WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        nueva = self.cotizar({'codigo': 'ZZ-LAMPARA'})
        self.assertTrue(nueva['creada'], 'con la anterior vencida no hay nada que corregir: se arma otra')
        self.assertEqual(len(self.ordenes()), 2)


@tagged('post_install', '-at_install')
class TestLoQueEncontroLaRevision(CorregirCase):
    """Los hallazgos de la revisión independiente del 2026-12-28, cada uno con su prueba."""

    def test_corregir_no_le_sube_el_precio_a_lo_que_el_cliente_no_cambio(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        lineas = orden.order_line.ids
        self.espejo.list_price = 900.0
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'}, {'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'cambio_el_precio'))
        self.assertIn('pasar_a_vendedora', datos['mensaje'])
        self.assertEqual(orden.order_line.ids, lineas, 'el intento se deshizo entero')
        self.assertAlmostEqual(orden.amount_untaxed, 800.0)
        self.assertFalse(orden.dcasa_juan_corregida_en)
        # Si bajó, sí: nadie pierde.
        self.espejo.list_price = 700.0
        self.assertTrue(self.cotizar({'codigo': 'ZZ-ESPEJO'}, {'codigo': 'ZZ-LAMPARA'}, corrige=numero)['corregida'])
        self.assertAlmostEqual(orden.amount_untaxed, 700.0 + 349.99)

    def test_si_cambia_la_cantidad_de_ese_producto_va_al_precio_de_hoy(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.espejo.list_price = 900.0
        self.assertTrue(self.cotizar({'codigo': 'ZZ-ESPEJO', 'cantidad': 2}, corrige=numero)['corregida'])
        self.assertAlmostEqual(orden.amount_untaxed, 1800.0)

    def test_con_un_envio_que_puso_una_persona_no_la_cambia_juan(self):
        numero = self.cotizar({'codigo': 'ZZ-MESA'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        Linea = type(orden.order_line)
        with patch.object(Linea, '_dcasa_envio_ajeno', lambda linea: True):
            datos = self.cotizar({'codigo': 'ZZ-ESPEJO', 'cantidad': 3}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'la_ajusto_una_vendedora'))
        self.assertEqual(self.productos(orden), [('ZZ-MESA', 1.0)])

    def test_las_correcciones_de_una_cotizacion_tienen_tope(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        for vez in range(MAX_CORRECCIONES):
            self.assertTrue(self.cotizar({'codigo': 'ZZ-ESPEJO', 'cantidad': 2 + vez % 2}, corrige=numero)['corregida'])
        pasada = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((pasada['creada'], pasada['motivo']), (False, 'tope_de_correcciones'))
        self.assertIn('pasar_a_vendedora', pasada['mensaje'])
        (orden,) = self.ordenes()
        self.assertEqual(orden.dcasa_juan_correcciones, MAX_CORRECCIONES)

    def test_corregir_una_hacia_lo_que_ya_es_otra_abierta_no_deja_dos_iguales(self):
        primera = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        segunda = self.cotizar({'codigo': 'ZZ-MESA'}, aparte=True)['cotizacion']['numero']
        datos = self.cotizar({'codigo': 'ZZ-MESA'}, corrige=primera)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'ya_hay_otra_igual'))
        self.assertIn(segunda, datos['mensaje'])
        vieja, nueva = self.ordenes()
        self.assertEqual((self.productos(vieja), self.productos(nueva)), ([('ZZ-ESPEJO', 1.0)], [('ZZ-MESA', 1.0)]))

    def test_la_identica_de_otro_dia_sin_cambio_de_precio_no_rehace_sus_lineas(self):
        self.cotizar({'codigo': 'ZZ-ESPEJO'})
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        lineas = orden.order_line.ids
        self.assertTrue(self.cotizar({'codigo': 'ZZ-ESPEJO'})['reutilizada'])
        self.assertTrue(self.cotizar({'codigo': 'ZZ-ESPEJO'})['reutilizada'])
        self.assertEqual(orden.order_line.ids, lineas)

    def test_al_mandar_la_corregida_se_borra_el_total_que_tenia_el_cliente(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        if 'dcasa_envio_total_enviado' not in orden._fields:
            self.skipTest('«Total que tiene el cliente» es de dcasa_zona_ataque.')
        orden.sudo().dcasa_envio_total_enviado = 123.45
        self.assertTrue(self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)['corregida'])
        self.assertFalse(orden.dcasa_envio_total_enviado)

    def test_si_al_corregir_no_sale_el_pdf_el_aviso_dice_que_el_cliente_tiene_el_anterior(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        self.pdf.return_value = (b'<html>no es pdf</html>', 'html')
        datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual(datos['motivo'], 'sin_pdf')
        self.assertTrue(self.conv.mensaje_ids.filtered(
            lambda m: m.tipo == 'aviso' and 'todavía tiene el anterior' in m.texto))


@tagged('post_install', '-at_install')
class TestElCandadoComunDeLaTienda(CorregirCase):
    """Corregir usa el mismo candado y el mismo freno que la Zona, Brian y «¿Cómo se entrega?» (``dcasa_base``)."""

    def test_corregir_toma_el_candado_antes_de_cambiar_las_lineas(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        tomadas, original = [], type(orden)._dcasa_apartar_para_cobro

        def anotar(ventas):
            # En ese momento la cotización todavía lleva lo de antes: el candado va primero.
            tomadas.append((ventas.ids, self.productos(ventas)))
            return original(ventas)

        with patch.object(type(orden), '_dcasa_apartar_para_cobro', anotar):
            self.assertTrue(self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)['corregida'])
        self.assertEqual(tomadas, [(orden.ids, [('ZZ-ESPEJO', 1.0)])])

    def test_pedida_otra_vez_porque_odoo_tardo_es_la_misma_y_espera_a_la_primera(self):
        """El Worker repite ``cotizar`` una vez si Odoo tardó: la segunda reutiliza la primera (no hay dos) y antes de
        decidir toma el candado de la conversación, así una segunda que llega mientras corre la primera la espera."""
        primera = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        consultas, original = [], type(self.env.cr).execute

        def anotar(cr, consulta, *args, **kwargs):
            consultas.append(str(consulta))
            return original(cr, consulta, *args, **kwargs)

        with patch.object(type(self.env.cr), 'execute', anotar):
            segunda = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        self.assertTrue(segunda['reutilizada'])
        self.assertEqual(segunda['cotizacion']['numero'], primera['cotizacion']['numero'])
        self.assertEqual(len(self.ordenes()), 1)
        self.assertTrue(any(c.startswith('UPDATE dcasa_conversacion SET write_date = write_date') for c in consultas))

    def test_con_el_freno_comun_puesto_no_se_toca(self):
        """Lo que frena a los demás (un comprobante en Caja, un pago en camino) frena también a Juan."""
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        with patch.object(type(orden), '_dcasa_freno_de_correccion', lambda ventas: 'Caja está revisando su pago.'):
            datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
            self.assertEqual((datos['creada'], datos['motivo']), (False, 'se_esta_pagando'))
            # Sin decir nada, lo nuevo va en otra: la que se está cobrando no cuenta como «abierta para corregir».
            otra = self.cotizar({'codigo': 'ZZ-LAMPARA'})
        self.assertTrue(otra['creada'])
        self.assertNotEqual(otra['cotizacion']['numero'], numero)
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])

    def test_si_el_freno_aparece_con_el_candado_ya_tomado_no_se_corrige(self):
        """Entre decidir y escribir entró el cobro: con el candado se vuelve a mirar y no se cambia nada."""
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        Orden, freno = type(orden), []
        original = Orden._dcasa_apartar_para_cobro

        def apartar(ventas):
            freno.append('Caja está revisando su pago.')
            return original(ventas)

        with patch.object(Orden, '_dcasa_apartar_para_cobro', apartar), \
                patch.object(Orden, '_dcasa_freno_de_correccion', lambda ventas: freno[0] if freno else ''):
            datos = self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertEqual((datos['creada'], datos['motivo']), (False, 'se_esta_pagando'))
        self.assertIn('pasar_a_vendedora', datos['mensaje'])
        self.assertEqual(self.productos(orden), [('ZZ-ESPEJO', 1.0)])


@tagged('post_install', '-at_install')
class TestCorregirConLaPromocionPorPares(CorregirCase):
    """La promoción por pares (``dcasa_catalogo``) parte las cajas en dos líneas: corregir la cantidad deja la misma
    cotización con el par y la suelta bien acomodados (3 cajas $55.00, 2 $35.00, 5 $90.00)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.crema = cls.env['product.template'].create({
            'name': 'ZZCREMA DE PRUEBA', 'default_code': 'ZZ-TOA', 'type': 'consu', 'is_storable': True,
            'sale_ok': True, 'is_published': True, 'list_price': 20.0, 'taxes_id': [Command.clear()],
            'public_categ_ids': [Command.set(cls.categoria.ids)]})
        cls.crema.product_variant_id.write({
            'dcasa_presentacion': 'Crema de prueba — caja de 12 cremas', 'dcasa_precio_par': 35.0})
        almacen = cls.env['stock.warehouse'].search([], limit=1)
        cls.stock._update_available_quantity(cls.crema.product_variant_id, almacen.lot_stock_id, 50)

    def lineas(self, datos):
        return [(x['cantidad'], x['precio_unitario_texto'], x.get('promocion')) for x in datos['cotizacion']['lineas']]

    def test_de_3_a_2_y_a_5_cajas_es_la_misma_con_el_par_y_la_suelta(self):
        codigo = self.crema.dcasa_codigo_publico
        par, suelta = 'Promoción: 2 cajas por $35.00', 'Caja suelta: precio normal'
        primera = self.cotizar({'codigo': codigo, 'cantidad': 3})
        numero = primera['cotizacion']['numero']
        self.assertEqual(primera['cotizacion']['total_texto'], '$55.00')
        # Sin decir si cambia o es aparte, no se arma otra: se decide o se pregunta.
        self.assertEqual(self.cotizar({'codigo': codigo, 'cantidad': 2})['motivo'], 'hay_abierta')
        dos = self.cotizar({'codigo': codigo, 'cantidad': 2}, corrige=numero)
        self.assertTrue(dos['corregida'])
        self.assertEqual((dos['cotizacion']['numero'], dos['cotizacion']['total_texto']), (numero, '$35.00'))
        self.assertEqual(self.lineas(dos), [(2, '$17.50', par)])
        cinco = self.cotizar({'codigo': codigo, 'cantidad': 5}, corrige=numero)
        self.assertTrue(cinco['corregida'])
        self.assertEqual((cinco['cotizacion']['numero'], cinco['cotizacion']['total_texto']), (numero, '$90.00'))
        self.assertEqual(self.lineas(cinco), [(4, '$17.50', par), (1, '$20.00', suelta)])
        (orden,) = self.ordenes()
        self.assertEqual(sum(orden.order_line.mapped('product_uom_qty')), 5)
        notas = self.notas(orden)
        self.assertIn('Antes llevaba:', notas)
        self.assertIn('$35.00', notas)
        # El acomodo por pares lo hizo el sistema, no una persona: se puede seguir corrigiendo.
        self.assertTrue(self.cotizar({'codigo': codigo, 'cantidad': 1}, corrige=numero)['corregida'])
        self.assertAlmostEqual(orden.amount_total, 20.0)

    def test_las_mismas_cajas_pedidas_otra_vez_no_corrigen_ni_duplican(self):
        codigo = self.crema.dcasa_codigo_publico
        self.cotizar({'codigo': codigo, 'cantidad': 3})
        otra = self.cotizar({'codigo': codigo, 'cantidad': 2}, {'codigo': codigo, 'cantidad': 1})
        self.assertTrue(otra['reutilizada'])
        self.assertFalse(otra['corregida'])
        self.assertEqual(len(self.ordenes()), 1)


@tagged('post_install', '-at_install')
class TestLaIdenticaALosPreciosDeHoy(CorregirCase):

    def test_la_identica_de_otro_dia_se_rearma_en_la_misma_si_hoy_sale_mas_barata(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        self.espejo.list_price = 700.0
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        self.assertEqual(self.ordenes(), orden, 'no se duplica')
        self.assertTrue(datos['reutilizada'])
        self.assertTrue(datos['corregida'], 'cambió el total: el cliente recibe el PDF que reemplaza al anterior')
        self.assertEqual(datos['cotizacion']['numero'], numero)
        self.assertAlmostEqual(orden.amount_untaxed, 700.0)
        self.assertIn('precios de hoy', self.notas(orden))

    def test_si_hoy_sale_mas_cara_se_manda_como_estaba_porque_subir_el_precio_lo_decide_una_persona(self):
        self.cotizar({'codigo': 'ZZ-ESPEJO'})
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        lineas = orden.order_line.ids
        self.espejo.list_price = 900.0
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        self.assertEqual(self.ordenes(), orden)
        self.assertTrue(datos['reutilizada'])
        self.assertFalse(datos['corregida'])
        self.assertAlmostEqual(orden.amount_untaxed, 800.0, msg='la cotización vigente conserva su precio')
        self.assertAlmostEqual(datos['cotizacion']['subtotal'], 800.0)
        self.assertEqual(orden.order_line.ids, lineas, 'el intento se deshizo entero')
        self.assertNotIn('precios de hoy', self.notas(orden))

    def test_corregir_no_acorta_la_fecha_que_alargo_alguien_del_equipo(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.env.cr.execute("UPDATE sale_order SET validity_date = CURRENT_DATE + 40 WHERE id = %s", [orden.id])
        self.env.invalidate_all()
        larga = orden.validity_date
        self.assertTrue(self.cotizar({'codigo': 'ZZ-LAMPARA'}, corrige=numero)['corregida'])
        self.assertEqual(orden.validity_date, larga)

    def test_si_el_precio_no_cambio_no_deja_nota_ni_dice_corregida(self):
        self.cotizar({'codigo': 'ZZ-ESPEJO'})
        (orden,) = self.ordenes()
        self.envejecer(orden, '2 days')
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'})
        self.assertTrue(datos['reutilizada'])
        self.assertFalse(datos['corregida'])
        self.assertNotIn('precios de hoy', self.notas(orden))
        self.assertFalse(orden.dcasa_juan_corregida_en)


@tagged('post_install', '-at_install')
class TestCorregirConElEnvio(EnviosJuanCase):

    def test_el_envio_se_queda_y_su_promocion_se_revisa_con_la_compra_nueva(self):
        numero = self.cotizar({'codigo': 'ZZ-ESPEJO'})['cotizacion']['numero']
        (orden,) = self.ordenes()
        self.sumar(self.costa)
        self.assertEqual(sorted(orden.order_line.filtered('is_delivery').mapped('price_unit')), [-45.0, 45.0])
        # De $800 a $90: la compra ya no llega al mínimo de la promoción. El envío sigue; la promoción se va.
        datos = self.cotizar({'codigo': 'ZZ-MESA'}, corrige=numero)
        self.assertTrue(datos['corregida'])
        self.assertEqual(datos['cotizacion']['numero'], numero)
        self.assertEqual(orden.order_line.filtered('is_delivery').mapped('price_unit'), [45.0])
        self.assertAlmostEqual(orden.amount_untaxed, 90.0 + 45.0)
        productos = orden.order_line.filtered(lambda linea: not linea.display_type and not linea._dcasa_es_envio())
        self.assertEqual(productos.mapped('product_id.default_code'), ['ZZ-MESA'])
        # De vuelta a una compra grande, con dos productos: la promoción vuelve, como en una cotización de hoy, y los
        # productos quedan juntos antes del envío (el PDF no los mezcla).
        datos = self.cotizar({'codigo': 'ZZ-ESPEJO'}, {'codigo': 'ZZ-LAMPARA'}, corrige=numero)
        self.assertTrue(datos['corregida'])
        self.assertEqual(sorted(orden.order_line.filtered('is_delivery').mapped('price_unit')), [-45.0, 45.0])
        self.assertAlmostEqual(orden.amount_untaxed, 800.0 + 349.99)
        en_orden = orden.order_line.sorted(lambda linea: (linea.sequence, linea.id))
        self.assertEqual([linea._dcasa_es_envio() for linea in en_orden], [False, False, True, True])
