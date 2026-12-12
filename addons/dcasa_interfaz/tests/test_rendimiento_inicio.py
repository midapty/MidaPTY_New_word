"""El Inicio debe costar las mismas consultas a la base sin importar cuántas facturas haya."""
from odoo.tests import tagged

from .test_inicio_por_rol import VentasCommon


@tagged('post_install', '-at_install')
class TestConsultasDelInicio(VentasCommon):

    def _contar(self, llamada):
        self.env.invalidate_all()
        with _Contador(self.env.cr) as c:
            llamada()
        return c.total

    def _vender(self, n):
        for _ in range(n):
            self.facturar(self.pedido())

    def test_obtener_datos_no_crece_con_las_facturas(self):
        tablero = self.env['dcasa.tablero']
        self._vender(3)
        pocas = self._contar(tablero.obtener_datos)
        self._vender(12)
        muchas = self._contar(tablero.obtener_datos)
        self.assertLessEqual(muchas, pocas + 3, 'Las consultas del Inicio crecen con las facturas (%s -> %s)' % (pocas, muchas))

    def test_ventas_del_periodo_no_crece_con_las_facturas(self):
        tablero = self.env['dcasa.tablero']
        self._vender(3)
        pocas = self._contar(lambda: tablero.ventas_del_periodo('hoy'))
        self._vender(12)
        muchas = self._contar(lambda: tablero.ventas_del_periodo('hoy'))
        self.assertLessEqual(muchas, pocas + 3, '%s -> %s' % (pocas, muchas))

    def test_lista_de_pedidos_no_crece_con_las_filas(self):
        Orden = self.env['sale.order']
        spec = {'name': {}, 'dcasa_variantes_txt': {}, 'amount_total': {}}
        for _ in range(4):
            self.pedido()
        self._contar(lambda: Orden.web_search_read([], spec, limit=80))
        pocas = self._contar(lambda: Orden.web_search_read([], spec, limit=80))
        for _ in range(20):
            self.pedido()
        muchas = self._contar(lambda: Orden.web_search_read([], spec, limit=80))
        self.assertLessEqual(muchas, pocas + 3, '%s -> %s' % (pocas, muchas))


class _Contador:
    def __init__(self, cr):
        self.cr, self.total = cr, 0

    def __enter__(self):
        self._antes = self.cr.sql_log_count
        return self

    def __exit__(self, *a):
        self.total = self.cr.sql_log_count - self._antes
