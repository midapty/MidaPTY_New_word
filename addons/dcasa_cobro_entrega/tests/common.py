"""Lo de siempre en las pruebas del cobro del chofer: un pedido contra entrega con repartidor, las dos pasarelas
FALSAS (Yappy y Tilopay, con claves inventadas: ni red ni dinero real) y las llamadas HTTP como las hace el celular."""
import json
import re
from unittest.mock import patch

import requests

from odoo.addons.dcasa_cobro_entrega.models import ajustes
from odoo.addons.dcasa_envios.controllers import choferes
from odoo.addons.dcasa_pago_tilopay.models import tilopay_api as api_tilopay
from odoo.addons.dcasa_pago_tilopay.tests import common as tilopay_comun
from odoo.addons.dcasa_pago_yappy.models import yappy_api as api_yappy
from odoo.addons.dcasa_pago_yappy.tests import common as yappy_comun
from odoo.addons.website_dcasa.tests import test_contra_entrega as base

TOTAL = 219.0       # 2 × 100 + ITBMS 7 % + 5 de envío (ver ``ContraEntregaComun.pedido``)


class Pasarelas:
    """Yappy y Tilopay de mentira a la vez (los dos hablan por ``requests.post``): cada llamada va al que le toca."""

    def __init__(self):
        self.yappy = yappy_comun.YappyFalso()
        self.tilopay = tilopay_comun.SimuladorTilopay()
        self._parche = None

    def __call__(self, url, **kwargs):
        if url.startswith(api_tilopay.HOST):
            return self.tilopay(url, **kwargs)
        return self.yappy(url, **kwargs)

    def __enter__(self):
        self._parche = patch.object(requests, 'post', side_effect=self)
        self._parche.start()
        return self

    def __exit__(self, *exc):
        self._parche.stop()
        return False


class CobroComun(base.ContraEntregaComun):
    """Mixin: ``cls.preparar_cobro()`` en ``setUpClass``; las pasarelas y las claves de mentira en ``setUp``."""

    @classmethod
    def preparar_cobro(cls):
        cls.preparar()
        Transportista = cls.env['dcasa.transportista']
        cls.uno = Transportista.create({'name': 'Repartidor Uno', 'tipo': 'externo'})
        cls.dos = Transportista.create({'name': 'Repartidor Dos', 'tipo': 'externo'})
        cls.yappy_prov = cls.env.ref('dcasa_pago_yappy.payment_provider_yappy')
        cls.tilopay_prov = cls.env.ref('dcasa_pago_tilopay.payment_provider_tilopay')
        for proveedor in (cls.yappy_prov, cls.tilopay_prov):
            proveedor.state = 'test'
            proveedor.is_published = True

    def setUp(self):
        super().setUp()
        # Los topes por conexión se cuentan en memoria y todas las pruebas llegan de la misma IP.
        choferes._ventanas.clear()
        self.addCleanup(choferes._ventanas.clear)
        self.addCleanup(yappy_comun.entorno().start().stop)
        self.addCleanup(tilopay_comun.entorno().start().stop)
        api_tilopay.olvidar_tokens()
        self.addCleanup(api_tilopay.olvidar_tokens)
        api_tilopay.olvidar_movimientos()
        self.addCleanup(api_tilopay.olvidar_movimientos)

    def encender(self, **parametros):
        Param = self.env['ir.config_parameter'].sudo()
        Param.set_param(ajustes.PARAM_ACTIVO, 'True')
        for nombre, valor in parametros.items():
            Param.set_param(f'dcasa_cobro_entrega.{nombre}', str(valor))

    def apagar(self):
        self.env['ir.config_parameter'].sudo().set_param(ajustes.PARAM_ACTIVO, 'False')

    def asignar(self, transportista=None, **kw):
        """Un pedido contra entrega confirmado por el equipo, con su salida asignada al repartidor."""
        orden = self.pedido_confirmado(**kw)
        self.salida(orden).dcasa_transportista_id = transportista or self.uno
        orden.with_user(self.equipo).action_dcasa_confirmar_contra_entrega()
        self.env.flush_all()
        return orden

    def entrega_de(self, orden):
        return self.env['dcasa.ubicacion.entrega'].sudo().search([('order_id', '=', orden.id)], limit=1)

    def cobros(self, orden):
        return self.env['dcasa.cobro.entrega'].sudo().search([('order_id', '=', orden.id)], order='id')


class HttpCobro(CobroComun):
    """Lo de HTTP: abrir el enlace del repartidor (pone la cookie), mirar la página del QR y mandar los POST."""

    def como(self, transportista):
        """El celular de este repartidor: abre su enlace y se queda con la cookie."""
        self.opener.cookies.clear()
        respuesta = self.url_open(f'/repartidor/{transportista.sudo().token}')
        self.assertEqual(respuesta.status_code, 200)
        return respuesta

    def sin_cookie(self):
        self.opener.cookies.clear()

    def qr(self, orden):
        return self.url_open(f'/entrega/{self.entrega_de(orden).token}')

    def ruta(self, orden, resto=''):
        return f'/entrega/{self.entrega_de(orden).token}/cobro/{resto}'

    def csrf(self, orden, metodo='tarjeta'):
        pagina = self.url_open(self.ruta(orden, metodo), allow_redirects=False)
        self.assertEqual(pagina.status_code, 200, pagina.text[:300])
        encontrado = re.search(r'name="dcasa-csrf" content="([^"]+)"', pagina.text) \
            or re.search(r'content="([^"]+)" name="dcasa-csrf"', pagina.text)
        self.assertTrue(encontrado, 'la pantalla trae el token CSRF')
        return encontrado.group(1)

    def post(self, url, cuerpo=None, csrf=None, cabeceras=None, crudo=None):
        """Un POST JSON de la propia página (``Sec-Fetch-Site: same-origin``)."""
        headers = {'Content-Type': 'application/json', 'Sec-Fetch-Site': 'same-origin'}
        headers.update(cabeceras or {})
        headers = {k: v for k, v in headers.items() if v is not None}
        datos = dict(cuerpo or {})
        if csrf is not None:
            datos['csrf'] = csrf
        return self.url_open(url, data=crudo if crudo is not None else json.dumps(datos), headers=headers)

    def abrir_cobro(self, orden, metodo, celular=None):
        """El camino completo del chofer: pantalla → ``nuevo`` (y, con Yappy, ``iniciar``). Devuelve el cobro."""
        token = self.csrf(orden, metodo)
        respuesta = self.post(self.ruta(orden, 'nuevo'), {'metodo': metodo}, csrf=token)
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        cobro = self.cobros(orden)[-1]
        if metodo == 'yappy':
            iniciado = self.post(self.ruta(orden, f'{cobro.codigo}/yappy/iniciar'),
                                 {'celular': celular or yappy_comun.CELULAR}, csrf=token)
            self.assertEqual(iniciado.status_code, 200, iniciado.text)
            self.assertTrue(iniciado.json()['ok'], iniciado.text)
        self.env.invalidate_all()
        return cobro

    def estado(self, orden, cobro):
        respuesta = self.url_open(self.ruta(orden, f'{cobro.codigo}/estado'))
        self.assertEqual(respuesta.status_code, 200, respuesta.text)
        self.env.invalidate_all()
        return respuesta.json()

    # --- el dinero, como lo entregan las pasarelas -----------------------------------------------------------------

    def aviso_yappy(self, tx, estado):
        aviso, motivo = api_yappy.verificar_aviso(
            api_yappy.credenciales(), yappy_comun.aviso_de(tx.dcasa_yappy_orden, estado))
        self.assertIsNotNone(aviso, motivo)
        resultado = tx._dcasa_yappy_aplicar_aviso(aviso)
        self.env.flush_all()
        return resultado

    def sin_espera(self, tx):
        """Que Tilopay pueda volver a preguntarse ya (el tope real es de una pregunta cada 5 s por transacción)."""
        self.env.cr.execute('UPDATE payment_transaction SET dcasa_tilopay_consulta = NULL WHERE id = %s', [tx.id])
        self.env.invalidate_all()
