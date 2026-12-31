"""«Productos en gráficos» (pedido del dueño, 2026-12-31): «Lo más vendido», «Lo que más deja» y «Lo que no se mueve»
en barras fáciles de leer, en vez de la tabla dinámica.

Los números son **los mismos** de las tablas de siempre (que siguen ahí, en «Ver la tabla completa»): cada vista usa el
dominio de su acción y las mismas fechas de sus filtros («Esta semana», «Este mes», «Últimos 30 días», «Últimos 90
días»). «Lo que no se mueve» usa la misma lista de ``product.product.dcasa_accion_sin_movimiento``.

Solo Gerencia y los administradores (``_ve_utilidad``): el servidor lo exige en cada llamada. Solo lectura.
"""
from datetime import timedelta

from dateutil.relativedelta import MO, relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError

FILAS_A_LA_VISTA = 15
VISTAS = ('vendido', 'margen', 'quieto')
PERIODOS = ('semana', 'este_mes', 'ultimos_30', 'ultimos_90')
DIAS_QUIETO = (30, 90, 180)
PERIODO_DE_FABRICA = {'vendido': 'este_mes', 'margen': 'ultimos_90', 'quieto': '90'}
ACCION_DE_LA_TABLA = {
    'vendido': 'dcasa_interfaz.accion_mas_vendido',
    'margen': 'dcasa_interfaz.accion_mejor_margen',
    'quieto': 'dcasa_interfaz.accion_sin_movimiento',
}
# Los mismos dominios de las acciones de views/estadisticas_views.xml (una prueba los compara).
DOMINIO_VENDIDO = [('dcasa_fecha_venta', '!=', False), ('product_id.type', '!=', 'service'),
                   ('is_downpayment', '=', False), ('display_type', '=', False)]
DOMINIO_MARGEN = [('dcasa_fecha_venta', '!=', False), ('dcasa_es_ganancia', '=', True), ('dcasa_sin_costo', '=', False)]


class DcasaTableroProductos(models.AbstractModel):
    _inherit = 'dcasa.tablero'

    @api.model
    def _desde_del_periodo(self, periodo):
        """El primer día de un periodo: igual que los filtros de la búsqueda de Estadísticas."""
        hoy = fields.Date.context_today(self)
        if periodo == 'semana':
            return hoy + relativedelta(days=-6, weekday=MO(0))
        if periodo == 'este_mes':
            return hoy.replace(day=1)
        return hoy - timedelta(days=30 if periodo == 'ultimos_30' else 90)

    @api.model
    def productos_en_graficos(self, vista='vendido', periodo=None):
        """Lo que pinta la pantalla «Productos en gráficos»: los periodos para elegir, tres números y las filas (una
        barra por producto, de mayor a menor)."""
        if not self._ve_utilidad():
            raise AccessError(self.env._('Las estadísticas del negocio son de Gerencia.'))
        if vista not in VISTAS:
            vista = 'vendido'
        _ = self.env._
        if vista == 'quieto':
            dias = int(periodo) if str(periodo).isdigit() and int(periodo) in DIAS_QUIETO else 90
            periodo = str(dias)
            periodos = [{'clave': str(d), 'nombre': _('%(dias)s días', dias=d)} for d in DIAS_QUIETO]
            cuerpo = self._productos_quietos(dias)
        else:
            if periodo not in PERIODOS:
                periodo = PERIODO_DE_FABRICA[vista]
            periodos = [
                {'clave': 'semana', 'nombre': _('Esta semana')},
                {'clave': 'este_mes', 'nombre': _('Este mes')},
                {'clave': 'ultimos_30', 'nombre': _('Últimos 30 días')},
                {'clave': 'ultimos_90', 'nombre': _('Últimos 90 días')},
            ]
            desde = self._desde_del_periodo(periodo)
            cuerpo = self._productos_vendidos(desde) if vista == 'vendido' else self._productos_margen(desde)
        moneda = self.env.company.currency_id
        return {
            'moneda': {'simbolo': moneda.symbol, 'antes': moneda.position == 'before'},
            'vista': vista, 'periodo': periodo, 'periodos': periodos,
            'tabla': ACCION_DE_LA_TABLA[vista],
            **cuerpo,
        }

    @api.model
    def _ficha_de_producto(self, producto):
        """Lo que la fila enseña de un producto: su nombre, su referencia y su tipo."""
        if not producto:
            return {'id': False, 'nombre': self.env._('Descuento'), 'detalle': ''}
        detalle = [d for d in (producto.default_code, producto.categ_id.name) if d]
        return {'id': producto.id, 'nombre': producto.display_name if not producto.default_code else producto.name,
                'detalle': ' · '.join(detalle)}

    @api.model
    def _productos_vendidos(self, desde):
        grupos = self.env['sale.order.line']._read_group(
            [*DOMINIO_VENDIDO, ('dcasa_fecha_venta', '>=', desde)], ['product_id'],
            ['product_uom_qty:sum', 'price_subtotal:sum'])
        grupos.sort(key=lambda g: (-g[1], -g[2], g[0].id))
        filas = [{**self._ficha_de_producto(producto), 'medida': unidades, 'unidades': unidades, 'vendido': vendido}
                 for producto, unidades, vendido in grupos[:FILAS_A_LA_VISTA]]
        return {
            'total': {'unidades': sum(g[1] for g in grupos), 'vendido': sum(g[2] for g in grupos),
                      'productos': len(grupos)},
            'filas': filas, 'hay_mas': max(0, len(grupos) - FILAS_A_LA_VISTA),
        }

    @api.model
    def _productos_margen(self, desde):
        grupos = self.env['sale.order.line']._read_group(
            [*DOMINIO_MARGEN, ('dcasa_fecha_venta', '>=', desde)], ['product_id'],
            ['dcasa_utilidad:sum', 'dcasa_venta_neta:sum', 'product_uom_qty:sum'])
        grupos.sort(key=lambda g: (-g[1], g[0].id))
        filas = [{**self._ficha_de_producto(producto), 'medida': abs(ganancia), 'negativo': ganancia < 0,
                  'ganancia': ganancia, 'vendido': venta, 'unidades': unidades}
                 for producto, ganancia, venta, unidades in grupos[:FILAS_A_LA_VISTA]]
        ganancia = sum(g[1] for g in grupos)
        venta = sum(g[2] for g in grupos)
        return {
            'total': {'ganancia': ganancia, 'vendido': venta,
                      'de_cada_cien': round(ganancia / venta * 100, 2) if venta else 0,
                      'productos': len(grupos)},
            'filas': filas, 'hay_mas': max(0, len(grupos) - FILAS_A_LA_VISTA),
        }

    @api.model
    def _productos_quietos(self, dias):
        """Los mismos productos de «Lo que no se mueve», con el dinero que tienen parado al costo (unidades × costo)."""
        accion = self.env['product.product'].dcasa_accion_sin_movimiento(dias)
        # El costo es de Gerencia: ya se revisó arriba quién mira.
        productos = self.env['product.product'].sudo().search(accion['domain'])
        datos = sorted(((p, p.qty_available, p.qty_available * p.standard_price) for p in productos),
                       key=lambda d: (-d[2], -d[1], d[0].id))
        con_existencias = self.env['product.product'].sudo().search_count(
            [('is_storable', '=', True), ('sale_ok', '=', True), ('qty_available', '>', 0)])
        filas = [{**self._ficha_de_producto(producto), 'medida': parado, 'unidades': unidades, 'parado': parado}
                 for producto, unidades, parado in datos[:FILAS_A_LA_VISTA]]
        return {
            'total': {'parado': sum(d[2] for d in datos), 'productos': len(datos), 'con_existencias': con_existencias,
                      'dias': dias},
            'filas': filas, 'hay_mas': max(0, len(datos) - FILAS_A_LA_VISTA),
        }
