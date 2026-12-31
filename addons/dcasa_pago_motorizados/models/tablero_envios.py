"""Las cifras y la lista del tablero de Envíos (``dcasa_interfaz`` › ``data/tableros.json``, sección «envios»).

Pedido del dueño (2026-12-31): al entrar a Envíos, ver de una vez cuánto cuestan los envíos y cuánto se le debe a cada
chofer. Los números son los mismos de «Pago a los choferes» (``dcasa.chofer.panel``): una sola cuenta, dos lugares.
Quien no puede ver ese dinero no ve cifras ni lista (el panel lo exige en el servidor).
"""
from odoo import models
from odoo.exceptions import AccessError

from ..motor import periodos

MENU_PAGO = 'dcasa_envio_zonas.menu_motorizado'


class DcasaTableroSeccion(models.AbstractModel):
    _inherit = 'dcasa.tablero.seccion'

    def _envios_del_panel(self, periodo):
        try:
            return self.env['dcasa.chofer.panel'].datos(periodo)
        except AccessError:
            return None

    def _cifras_envios(self, menu_de):
        menu = menu_de(MENU_PAGO)
        mes = self._envios_del_panel(periodos.MES) if menu else None
        if not mes:
            return []
        total = mes['total']
        rango = f"Del {mes['desde']} al {mes['hasta']}"

        def cifra(clave, titulo, icono, valor, detalle, formato='moneda'):
            return {'clave': clave, 'titulo': titulo, 'icono': icono, 'formato': formato, 'valor': valor,
                    'detalle': detalle, 'menu_id': menu.id}

        return [
            cifra('se_debe', 'Se les debe a los choferes', 'fa-hourglass-half', total['se_debe'], 'Hasta hoy'),
            cifra('costo', 'Costo de los envíos', 'fa-truck', total['costo'], rango),
            cifra('pagado', 'Ya pagado', 'fa-check-circle', total['pagado'], rango),
            cifra('entregados', 'Entregas hechas', 'fa-cube', total['entregados'],
                  f"{total['devueltos']} devuelta{'' if total['devueltos'] == 1 else 's'} · {rango.lower()}", 'numero'),
        ]

    def _lista_envios(self, menu_de):
        menu = menu_de(MENU_PAGO)
        mes = self._envios_del_panel(periodos.MES) if menu else None
        if not mes:
            return None
        filas = [{
            'nombre': fila['nombre'], 'valor': fila['se_debe'],
            'detalle': f"{fila['entregados']} entrega{'' if fila['entregados'] == 1 else 's'} este mes"
                       f" · se le paga {fila['cada'].lower()}",
        } for fila in mes['choferes'][:8]]
        return {
            'titulo': 'Lo que se le debe a cada chofer', 'ver': 'Ver todo y pagar', 'menu_id': menu.id,
            'nota': '', 'filas': filas,
            'vacio': 'Todavía no hay choferes. Agrega el primero en «Choferes».' if not mes['hay_choferes']
                     else 'Ningún chofer tiene movimientos este mes.',
        }
