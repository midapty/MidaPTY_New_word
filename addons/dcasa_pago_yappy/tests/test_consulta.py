"""La consulta de pagos de Yappy (solo lectura): recupera el cobro cuyo aviso se perdió, y ante la duda no paga."""
import hashlib
import hmac
import threading
import time
from contextlib import contextmanager
from datetime import UTC, date, datetime
from unittest.mock import patch
from urllib.parse import urlsplit

import requests

from odoo.addons.dcasa_pago_yappy.models import yappy_api as api
from odoo.addons.dcasa_pago_yappy.models import yappy_consulta as consulta
from odoo.addons.dcasa_pago_yappy.tests.common import RespuestaFalsa, YappyFalso, entorno
from odoo.addons.dcasa_pago_yappy.tests.test_dinero_revision import BaseDinero
from odoo.tests import TransactionCase, tagged

API_KEY = 'APIKEY-INVENTADA-0001'
CLAVE = 'SECRET-INVENTADA-0002'
SEMILLA = 'SEMILLA-INVENTADA-0003'
TOKEN = 'tok-consulta-inventado-0004'
CLAVES = {'YAPPY_API_KEY': API_KEY, 'YAPPY_API_CLAVE_SECRETA': CLAVE, 'YAPPY_API_SEMILLA': SEMILLA}


def movimiento(orden, monto, **cambios):
    """Un movimiento como el del ejemplo del manual oficial."""
    datos = {
        'id': f'ABCDE-{orden}', 'number': '94821', 'registration_date': '2026-12-31T10:00:55.000Z', 'type': 'TXN-ECOM',
        'role': 'CREDIT', 'charge': {'amount': monto, 'currency': 'USD'}, 'description': f'Por pedido: {orden}',
        'bill_description': None, 'status': 'COMPLETED',
        'debitor': {'alias': '+50760000101', 'complete_name': 'Persona Secreta'}}
    datos.update(cambios)
    return datos


class ConsultaFalsa:
    """Contesta como el manual de Integraciones. ``firma``: con qué clave exige el código; ``bearer``: si exige la
    palabra; ``falla``: ``'red'`` | ``'http500'`` | ``'html'``; ``paginas``: listas de movimientos."""

    def __init__(self, *movimientos):
        self.paginas = [list(movimientos)]
        self.firma, self.bearer, self.falla, self.fecha_mala = SEMILLA, False, None, None
        self.pagina_rara = False
        self.http_de_lista = {}      # {número de llamada a la lista, desde 1: HTTP de error}
        self.forma = None      # la única (``consulta.Forma``) que entiende; ``None``: cualquiera
        self.http_de_entrada = None
        self.token = TOKEN
        self.llamadas = []

    def rutas(self):
        return [ruta for ruta, _cuerpo in self.llamadas]

    def _estado(self, codigo, http=200, **cuerpo):
        return RespuestaFalsa(http, {'status': {'code': codigo, 'description': 'x'}, **cuerpo})

    def __call__(self, url, json=None, headers=None, timeout=None, allow_redirects=True, **kwargs):
        assert url.startswith(consulta.HOSTS[api.PRUEBA]), url
        assert timeout, 'toda llamada lleva un tiempo de espera'
        assert not allow_redirects, 'las claves no siguen a una redirección'
        assert (headers['api-key'], headers['secret-key']) == (API_KEY, CLAVE)
        ruta = urlsplit(url).path
        ficha = bool(headers.get('client-ip') and headers.get('channel'))
        assert ficha or ruta == consulta.RUTA_MOVIMIENTOS, 'obligatorias al entrar'
        self.llamadas.append((ruta, json['body']))
        if self.falla == 'red':
            raise requests.exceptions.ConnectionError('caído')
        if self.falla == 'http500':
            return self._estado('YP-9999', 500)
        if self.falla == 'html':
            return RespuestaFalsa(200, b'<html>no es json</html>')
        if ruta == consulta.RUTA_SESION:
            if self.http_de_entrada:
                return RespuestaFalsa(self.http_de_entrada, {'message': 'x'})
            hoy = datetime.now(UTC).strftime('%Y-%m-%d')
            bueno = hmac.new(self.firma.encode(), f'{API_KEY}{hoy}'.encode(), hashlib.sha256).hexdigest()
            if json['body']['code'] != bueno:
                return self._estado('YP-0006', 400)
            return self._estado('YP-0000', body={'token': self.token, 'state': 'OPEN'})
        assert ruta == consulta.RUTA_MOVIMIENTOS, ruta
        http = self.http_de_lista.get(self.rutas().count(ruta))
        if http:
            return self._estado('YP-9999', http)
        if headers.get('Authorization') != (f'Bearer {TOKEN}' if self.bearer else TOKEN):
            return self._estado('YP-0002', 401)
        pagina = json['body']['pagination']
        if self.fecha_mala == pagina['end_date']:
            return self._estado('YP-0010', 400)
        if self.pagina_rara:
            return self._estado('YP-0000', body={'transactions': self.paginas[0]})
        assert not pagina.get('token') or pagina['has_next_page'] is True
        if self.forma and (ficha != self.forma.ficha or (
                not pagina.get('token') and pagina.get('has_next_page') is not self.forma.hay_mas)):
            return self._estado('YP-0002', 400)
        cual = int(pagina.get('token') or 0)
        if not self.paginas[cual]:
            return self._estado('YP-0001')
        sigue = cual + 1 < len(self.paginas)
        return self._estado('YP-0000', body={
            'pagination': {'has_next_page': sigue, 'token': str(cual + 1) if sigue else None},
            'transactions': self.paginas[cual]})


class ConClaves:
    def setUp(self):
        super().setUp()
        self.addCleanup(entorno(**CLAVES).start().stop)
        memoria = patch.dict(consulta._MEMORIA, {'pausa_hasta': 0.0, 'forma': None})
        memoria.start()
        self.addCleanup(memoria.stop)

    @contextmanager
    def yappy(self, *movimientos):
        falsa = ConsultaFalsa(*movimientos)
        with patch.object(requests, 'post', side_effect=falsa):
            yield falsa

    def cliente(self):
        return consulta.Cliente(consulta.credenciales())


@tagged('post_install', '-at_install')
class TestClienteDeLaConsulta(ConClaves, TransactionCase):

    def test_la_firma_es_la_del_ejemplo_publicado(self):
        self.assertEqual(
            consulta.codigo_de_sesion('30170525-6ba7-4606-98e3-1391f38662d3', '2025-07-07', 'UKEUY-90122904'),
            'f957f8b8f9664832e6051e3389864682624a8e2b9aaf4dd80fb2aaea7af58940')

    def test_la_fecha_de_la_noche_prueba_las_dos(self):
        noche = datetime(2026, 12, 31, 2, 0, tzinfo=UTC)      # 9 de la noche del 30 en Panamá
        self.assertEqual(consulta.fechas_de_hoy(noche), ['2026-12-31', '2026-12-30'])
        self.assertEqual(consulta.fechas_de_hoy(datetime(2026, 12, 31, 15, 0, tzinfo=UTC)), ['2026-12-31'])

    def test_sirve_con_cualquiera_de_las_dos_lecturas_del_manual(self):
        for firma in (SEMILLA, CLAVE):
            for bearer in (False, True):
                with self.subTest(firma=firma, bearer=bearer), self.yappy(movimiento('S1AAAAA', 1.02)) as falsa:
                    falsa.firma, falsa.bearer = firma, bearer
                    leidos = self.cliente().movimientos(date(2026, 12, 30))
                    self.assertEqual([m.monto for m in leidos], [consulta.Decimal('1.02')])

    def test_encuentra_la_forma_de_pedir_que_yappy_entiende_y_la_recuerda(self):
        for forma in consulta.FORMAS:
            with self.subTest(forma=forma), self.yappy() as falsa:
                consulta._MEMORIA['forma'] = None
                falsa.forma, falsa.bearer = forma, forma.bearer
                falsa.paginas = [[movimiento('S1AAAAA', 1)], [movimiento('S2BBBBB', 2)]]
                self.assertEqual(len(self.cliente().movimientos(date(2026, 12, 30))), 2)
                self.assertEqual(consulta.numero_de_forma(), consulta.FORMAS.index(forma) + 1)
                falsa.llamadas.clear()
                self.cliente().movimientos(date(2026, 12, 30))
                self.assertEqual(len(falsa.llamadas), 3, 'entrar y dos páginas, sin volver a tantear')
                self.assertFalse(consulta.en_pausa())

    def test_si_ninguna_forma_sirve_lo_dice_sin_culpar_a_las_claves_y_descansa(self):
        with self.yappy() as falsa, self.assertRaises(api.ErrorYappy) as error:
            falsa.forma = consulta.Forma('ninguna', True, False)
            self.cliente().movimientos(date(2026, 12, 30))
        self.assertEqual(error.exception.tipo, 'respuesta')
        self.assertIn('historial, 1: 400 YP-0002, 2: 401 YP-0002', error.exception.codigo)
        self.assertEqual(falsa.rutas().count(consulta.RUTA_MOVIMIENTOS), len(consulta.FORMAS))
        self.assertNotIn(TOKEN, error.exception.codigo)
        self.assertTrue(consulta.en_pausa())

    def test_un_error_al_tantear_no_corta_la_busqueda(self):
        with self.yappy(movimiento('S1AAAAA', 1)) as falsa:
            falsa.http_de_lista = {1: 500, 2: 500}
            self.assertEqual(len(self.cliente().movimientos(date(2026, 12, 30))), 1)
            self.assertEqual(consulta.numero_de_forma(), 3)
            for http, cuantas in ((500, len(consulta.FORMAS)), (429, 1)):
                consulta._MEMORIA['forma'] = None
                falsa.llamadas.clear()
                falsa.http_de_lista = dict.fromkeys(range(1, 9), http)
                with self.assertRaises(api.ErrorYappy) as error:
                    self.cliente().movimientos(date(2026, 12, 30))
                self.assertEqual((error.exception.tipo, len(falsa.llamadas) - 1), ('red', cuantas))
                self.assertFalse(consulta.en_pausa(), 'caído no es un «no»')

    def test_una_pagina_siguiente_que_falla_no_olvida_la_forma_ni_descansa(self):
        with self.yappy() as falsa:
            falsa.paginas = [[movimiento('S1AAAAA', 1)], [movimiento('S2BBBBB', 2)]]
            for http in (400, 500):
                falsa.llamadas.clear()
                falsa.http_de_lista = {2: http}
                with self.subTest(http=http), self.assertRaises(api.ErrorYappy):
                    self.cliente().movimientos(date(2026, 12, 30))
                self.assertEqual(consulta.numero_de_forma(), 1)
                self.assertFalse(consulta.en_pausa())

    def test_con_la_forma_sabida_una_fecha_mala_no_vuelve_a_tantear(self):
        hoy = datetime.now(UTC).strftime('%Y-%m-%d')
        with self.yappy(movimiento('S1AAAAA', 1)) as falsa, \
                patch.object(consulta, 'fechas_de_hoy', return_value=[hoy, '2026-01-01']):
            consulta._MEMORIA['forma'] = consulta.FORMAS[0]
            falsa.fecha_mala = hoy
            self.cliente().movimientos(date(2026, 1, 1))
            self.assertEqual(falsa.rutas().count(consulta.RUTA_MOVIMIENTOS), 2)

    def test_probar_solo_lee_la_primera_pagina(self):
        with self.yappy() as falsa:
            falsa.paginas = [[movimiento(f'S{n}AAAAA', 1)] for n in range(consulta.MAX_PAGINAS + 2)]
            self.assertTrue(self.cliente().probar())
            self.assertEqual(len(falsa.llamadas), 2)

    def test_lee_todas_las_paginas_y_una_lista_a_medias_es_un_error(self):
        with self.yappy() as falsa:
            falsa.paginas = [[movimiento('S1AAAAA', 1)], [movimiento('S1AAAAA', 1), movimiento('S2BBBBB', 2)]]
            self.assertEqual(len(self.cliente().movimientos(date(2026, 12, 30))), 2)
            with self.assertRaises(api.ErrorYappy):
                self.cliente().movimientos(date(2026, 12, 30), paginas=1)

    def test_sin_movimientos_es_una_lista_vacia(self):
        with self.yappy():
            self.assertEqual(self.cliente().movimientos(date(2026, 12, 30)), [])

    def test_si_no_acepta_la_fecha_de_manana_usa_la_de_panama(self):
        with self.yappy(movimiento('S1AAAAA', 1)) as falsa, \
                patch.object(consulta, 'fechas_de_hoy', return_value=[
                    datetime.now(UTC).strftime('%Y-%m-%d'), '2026-01-01']):
            falsa.fecha_mala = datetime.now(UTC).strftime('%Y-%m-%d')
            self.assertEqual(len(self.cliente().movimientos(date(2026, 1, 1))), 1)
            with patch.object(consulta, 'fechas_de_hoy', return_value=[falsa.fecha_mala]), \
                    self.assertRaises(api.ErrorYappy) as error:
                self.cliente().movimientos(date(2026, 1, 1))
        self.assertIn('400 YP-0010', error.exception.codigo)

    def test_claves_malas_descansan_y_no_se_insiste(self):
        with self.yappy() as falsa:
            falsa.firma = 'otra'
            with self.assertRaises(api.ErrorYappy) as error:
                self.cliente().movimientos(date(2026, 12, 30))
        self.assertEqual(error.exception.tipo, 'comercio')
        self.assertTrue(consulta.en_pausa())

    def test_dice_el_numero_http_y_no_culpa_a_las_claves_de_una_direccion_mala(self):
        for http, tipo, cuantas in ((403, 'comercio', None), (401, 'comercio', None), (404, 'respuesta', 1)):
            with self.subTest(http=http), self.yappy() as falsa:
                consulta.olvidar_la_pausa()
                falsa.http_de_entrada = http
                with self.assertRaises(api.ErrorYappy) as error:
                    self.cliente().movimientos(date(2026, 12, 30))
                self.assertEqual((error.exception.tipo, error.exception.codigo), (tipo, f'HTTP {http} · x'))
                self.assertEqual(consulta.en_pausa(), tipo == 'comercio')
                if cuantas:
                    self.assertEqual(len(falsa.llamadas), cuantas)

    def test_el_token_dentro_de_otro_token_tambien_vale(self):
        with self.yappy(movimiento('S1AAAAA', 1)) as falsa:
            falsa.token = {'token': TOKEN}
            self.assertEqual(len(self.cliente().movimientos(date(2026, 12, 30))), 1)
            falsa.token = None
            with self.assertRaises(api.ErrorYappy) as error:
                self.cliente().entrar()
        self.assertEqual(error.exception.tipo, 'respuesta', 'un «bien» sin token no es culpa de las claves')

    def test_lo_que_dijo_yappy_se_ve_sin_ninguna_clave(self):
        cliente = self.cliente()
        cliente._http, cliente._token = 403, 'tokencorto'
        cliente._anotar_lo_dicho({'message': f'no tokencorto {CLAVE} {SEMILLA} {"a" * 64}'})
        cliente._anotar_lo_dicho(None)
        self.assertEqual(cliente._dicho[1], 'HTTP 403 · no son datos')
        for secreto in ('tokencorto', CLAVE, SEMILLA, 'a' * 64):
            self.assertNotIn(secreto, cliente._dicho[0])

    def test_lo_que_no_se_entiende_es_un_error(self):
        for raro in ({'charge': {}}, 'texto', None):
            with self.subTest(raro=raro), self.yappy(raro), self.assertRaises(api.ErrorYappy):
                self.cliente().movimientos(date(2026, 12, 30))

    def test_el_codigo_no_conoce_el_servicio_de_devolver_dinero(self):
        self.assertEqual({consulta.RUTA_SESION, consulta.RUTA_MOVIMIENTOS},
                         {valor for nombre, valor in vars(consulta).items() if nombre.startswith('RUTA_')})

    def test_solo_un_cobro_exacto_vale(self):
        def ver(*crudos, orden='S1AAAAA', monto=10.5):
            return consulta.cobro_de_la_orden([consulta.leer_movimiento(c) for c in crudos], orden, monto)
        bueno = movimiento('S1AAAAA', 10.50)
        self.assertEqual(ver(bueno)[0].id, 'ABCDE-S1AAAAA')
        self.assertTrue(ver({**bueno, 'description': None, 'bill_description': 'Por pedido: s1aaaaa.'})[0])
        self.assertEqual(ver(movimiento('S1AAAAAX', 10.50)), (None, None), 'un pedazo de otra orden no es la orden')
        for cambios in ({'status': 'PENDING'}, {'status': 'REVERSED'}, {'status': None}, {'status': {'a': 1}},
                        {'role': 'DEBIT'}, {'type': 'TXN-M2M'}, {'type': None},
                        {'charge': {'amount': 10.49, 'currency': 'USD'}},
                        {'charge': {'amount': 'NaN', 'currency': 'USD'}}, {'charge': None},
                        {'charge': {'amount': 10.50, 'currency': 'PAB'}}):
            with self.subTest(cambios=cambios):
                cobro, motivo = ver({**bueno, **cambios})
                self.assertIsNone(cobro)
                self.assertTrue(motivo)
        self.assertIsNone(ver(bueno, {**bueno, 'id': 'OTRO', 'role': 'DEBIT'})[0], 'una devolución deja dudas')
        self.assertIsNone(ver(bueno, movimiento('X', 10.50, role='DEBIT', description='Devolución'))[0])
        self.assertTrue(ver(bueno, movimiento('X', 3, role='DEBIT', description='Devolución'))[0])

    def test_una_pagina_llena_que_no_dice_si_hay_mas_es_un_error(self):
        with self.yappy(movimiento('S1AAAAA', 1), movimiento('S2BBBBB', 1)) as falsa:
            falsa.pagina_rara = True
            self.assertEqual(len(self.cliente().movimientos(date(2026, 12, 30), limite=3)), 2)
            with self.assertRaises(api.ErrorYappy):
                self.cliente().movimientos(date(2026, 12, 30), limite=2)

    def test_una_pagina_siguiente_sin_datos_es_una_lista_a_medias(self):
        with self.yappy() as falsa, self.assertRaises(api.ErrorYappy):
            falsa.paginas = [[movimiento('S1AAAAA', 1)], []]
            self.cliente().movimientos(date(2026, 12, 30))

    def test_una_respuesta_a_goteo_no_cuelga_la_tarea(self):
        soltar = threading.Event()
        self.addCleanup(soltar.set)
        with patch.object(requests, 'post', side_effect=lambda *a, **k: soltar.wait(20)), \
                patch.object(consulta, 'PLAZO_TOTAL', 0.2):
            inicio = time.monotonic()
            with self.assertRaises(api.ErrorYappy) as error:
                self.cliente().movimientos(date(2026, 12, 30))
        self.assertLess(time.monotonic() - inicio, 5)
        self.assertEqual((error.exception.tipo, api.llamadas_en_vuelo()), ('red', 0))


@tagged('post_install', '-at_install')
class TestLaConsultaRecuperaElCobro(ConClaves, BaseDinero):

    def setUp(self):
        super().setUp()
        with entorno(YAPPY_API_KEY=None):
            self.tarea()      # lo viejo de una base de desarrollo, fuera de la cuenta

    def tarea(self):
        return self.env['payment.transaction']._cron_dcasa_yappy_sin_aviso()

    def abierta(self, minutos=20, pedido=None):
        with YappyFalso() as yappy:
            tx, orden, _d = self.abrir(yappy, pedido)
        self.envejecer(tx, minutes=minutos)
        return tx, orden

    def test_paga_sola_una_sola_vez_y_dice_que_fue_la_consulta(self):
        tx, orden = self.abierta(minutos=8)
        pedido = tx.sale_order_ids
        with self.yappy(movimiento(orden, tx.amount), movimiento('OTRACOSA', 3)):
            self.assertEqual(self.tarea(), 0)
            self.assertEqual(tx.state, 'done')
            self.tarea()
        tx._post_process()
        self.assertEqual(pedido.state, 'sale')
        self.assertEqual(len(self.pagos_del_diario(pedido)), 1)
        self.assertFalse(self.actividades(pedido, 'sin aviso'))
        self.assertEqual(tx.dcasa_yappy_movimiento, f'ABCDE-{orden}')
        self.assertIn('consulta de pagos', tx.dcasa_yappy_avisos)
        self.assertIn('consulta de pagos', self.notas(pedido))
        self.assertFalse(tx.dcasa_yappy_estado, 'no se inventa un aviso que no llegó')
        self.aviso(tx, 'E')      # el aviso llega tarde: se anota y no cobra otra vez
        tx._post_process()
        self.assertEqual(len(self.pagos_del_diario(pedido)), 1)
        self.assertEqual(tx.dcasa_yappy_estado, 'E')

    def test_cierra_el_pendiente_que_ya_tenia_caja(self):
        tx, orden = self.abierta()
        with self.yappy() as falsa:
            self.assertEqual(self.tarea(), 1)
            actividad = self.actividades(tx.sale_order_ids, 'sin aviso')
            self.assertIn('no aparece ningún cobro', actividad[0].note)
            falsa.paginas = [[movimiento(orden, tx.amount)]]
            self.tarea()
        self.assertEqual(tx.state, 'done')
        self.assertFalse(self.actividades(tx.sale_order_ids, 'sin aviso'))

    def test_con_dudas_no_paga_y_caja_lo_lee(self):
        for cambios, texto in (({'charge': {'amount': 1, 'currency': 'USD'}}, 'el monto no es'),
                               ({'status': 'PENDING'}, 'no figura como completada'), ({'role': 'DEBIT'}, 'recibido')):
            with self.subTest(texto=texto):
                tx, orden = self.abierta()
                with self.yappy(movimiento(orden, tx.amount, **cambios)):
                    self.assertEqual(self.tarea(), 1)
                self.assertEqual(tx.state, 'pending')
                self.assertIn(texto, self.actividades(tx.sale_order_ids, 'sin aviso')[0].note)

    def test_un_cobro_que_nombra_dos_pedidos_no_paga_ninguno(self):
        """La descripción de un pago puede escribirla quien paga: un solo cobro no puede dejar pagados dos pedidos."""
        (uno, orden_uno), (dos, orden_dos) = self.abierta(), self.abierta()
        with self.yappy(movimiento(orden_uno, uno.amount, description=f'{orden_uno} {orden_dos}')):
            self.assertEqual(self.tarea(), 2)
        self.assertEqual((uno.state, dos.state), ('pending', 'pending'))

    def test_si_caja_ya_cerro_el_pendiente_no_paga_sola_y_le_avisa_una_vez(self):
        """Caja pudo devolver el dinero: el cobro viejo sigue «completado» en la lista."""
        tx, orden = self.abierta()
        pedido = tx.sale_order_ids
        with self.yappy() as falsa:
            self.tarea()
            self.actividades(pedido, 'sin aviso').action_feedback(feedback='Se devolvió')
            falsa.paginas = [[movimiento(orden, tx.amount)]]
            self.tarea()
            nuevas = self.actividades(pedido, 'sin aviso')
            self.assertIn('ya se había cerrado', nuevas[0].note)
            self.tarea()
        self.assertEqual(self.actividades(pedido, 'sin aviso'), nuevas, 'una vez por motivo')
        self.assertEqual(tx.state, 'pending')

    def test_una_duda_que_aparece_despues_del_pendiente_se_le_cuenta_a_caja(self):
        tx, orden = self.abierta()
        with self.yappy() as falsa:
            self.tarea()
            pendientes = self.actividades(tx.sale_order_ids, 'sin aviso')
            falsa.paginas = [[movimiento(orden, 1)]]
            self.tarea()
            self.tarea()
        self.assertEqual(self.actividades(tx.sale_order_ids, 'sin aviso'), pendientes, 'en el mismo pendiente')
        self.assertEqual(pendientes[0].note.count('el monto no es'), 1, 'una vez por motivo')

    def test_un_cobro_ya_usado_no_paga_otro_pedido(self):
        (uno, _o), (dos, orden) = self.abierta(), self.abierta()
        uno.dcasa_yappy_movimiento = f'ABCDE-{orden}'
        with self.yappy(movimiento(orden, dos.amount)):
            self.tarea()
        self.assertEqual(dos.state, 'pending')

    def test_pasa_por_las_mismas_comprobaciones_que_el_aviso(self):
        tx, orden = self.abierta()
        monto = tx.amount
        tx.sale_order_ids.order_line.product_uom_qty = 3      # el pedido cambió: el dinero no cuadra
        with self.yappy(movimiento(orden, monto)):
            self.tarea()
        self.assertEqual(tx.state, 'error')
        self.assertTrue(tx.dcasa_yappy_revision)

    def test_si_yappy_no_contesta_todo_sigue_como_antes(self):
        for falla in ('red', 'http500', 'html'):
            with self.subTest(falla=falla):
                tx, _orden = self.abierta()
                with self.yappy() as falsa:
                    falsa.falla = falla
                    self.assertEqual(self.tarea(), 1)
                self.assertEqual(tx.state, 'pending')

    def test_no_se_llama_a_yappy_si_no_hace_falta(self):
        with self.yappy() as falsa:
            self.tarea()      # nada abierto
            self.abierta(minutos=3)
        with self.yappy() as falsa:
            self.tarea()      # la clienta todavía está pagando
            self.assertEqual(falsa.llamadas, [])
            tx, _orden = self.abierta_sin_red(60 * 24 * 3)
            self.tarea()      # demasiado vieja: ya la tiene Caja
            self.assertEqual(falsa.llamadas, [])
            self.assertTrue(tx.dcasa_yappy_sin_aviso)
        self.abierta()
        with entorno(**{**CLAVES, 'YAPPY_API_SEMILLA': None}), self.yappy() as falsa:
            self.assertEqual(self.tarea(), 1)
            self.assertEqual(falsa.llamadas, [])

    def abierta_sin_red(self, minutos):
        tx = self.transaccion(self.pedido())
        tx.write({'dcasa_yappy_orden': 'S9VIEJA1', 'state': 'pending'})
        self.envejecer(tx, minutes=minutos)
        return tx, 'S9VIEJA1'

    def test_con_claves_malas_descansa(self):
        self.abierta()
        with self.yappy() as falsa:
            falsa.firma = 'otra'
            self.tarea()
            cuantas = len(falsa.llamadas)
            self.tarea()
            self.assertEqual(len(falsa.llamadas), cuantas)

    def test_ni_claves_ni_personas_en_los_registros_ni_en_la_transaccion(self):
        tx, orden = self.abierta()
        with self.assertLogs('odoo', level='INFO') as registro, self.yappy(movimiento(orden, tx.amount)):
            self.tarea()
        texto = '\n'.join(registro.output) + str(tx.read()[0]) + self.notas(tx.sale_order_ids)
        for secreto in (API_KEY, CLAVE, SEMILLA, TOKEN, 'Persona Secreta', '+50760000101'):
            self.assertNotIn(secreto, texto)

    def test_probar_conexion_dice_si_la_consulta_funciona(self):
        def probar(**cambios):
            boton, falsa = YappyFalso(), ConsultaFalsa()
            for nombre, valor in cambios.items():
                setattr(falsa, nombre, valor)
            def repartir(url, **kwargs):
                return (falsa if url.startswith(consulta.HOSTS[api.PRUEBA]) else boton)(url, **kwargs)
            with patch.object(requests, 'post', side_effect=repartir):
                return self.proveedor.action_dcasa_yappy_probar()['params']
        self.assertIn('Consulta de pagos: funciona', probar()['message'])
        self.assertIn('historial, 1: 400 YP-0002', probar(forma=consulta.Forma('ninguna', True, False))['message'])
        mal = probar(firma='otra')
        self.assertIn('no aceptó esas tres claves', mal['message'])
        self.assertTrue(mal['sticky'])
        self.assertIn('no se pudo hablar', probar(falla='http500')['message'])
        self.proveedor.invalidate_recordset()
        self.assertIn('Claves cargadas', self.proveedor.dcasa_yappy_consulta)
        with entorno(**{**CLAVES, 'YAPPY_API_SEMILLA': None}):
            self.proveedor.invalidate_recordset()
            self.assertIn('YAPPY_API_SEMILLA', self.proveedor.dcasa_yappy_consulta)
            self.assertNotIn(API_KEY, self.proveedor.dcasa_yappy_consulta)
            self.assertIn('faltan', probar()['message'])
