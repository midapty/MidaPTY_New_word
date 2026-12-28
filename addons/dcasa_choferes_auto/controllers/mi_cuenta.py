"""«Mi cuenta» del chofer (``GET /choferes/mi-cuenta``): su saldo, lo que se le debe, el efectivo que tiene que
entregar, lo que generó este mes y los pagos que ya recibió (decisión del dueño, 2026-12-21).

Misma puerta que el resto de ``/choferes`` (su sesión con celular y PIN, el tope por IP y las cabeceras sin caché): no
hay otra manera de llegar. Solo muestra lo de ESE chofer y solo lo que deja ``dcasa.chofer._mi_cuenta``.
"""

from odoo import http
from odoo.addons.dcasa_choferes.controllers.main import RAIZ, MisEntregas, _cuentas, _limite, _pagina, _tope


class MisEntregasConCuenta(MisEntregas):
    @http.route(RAIZ + '/mi-cuenta', type='http', auth='public', methods=['GET'])
    def mi_cuenta(self, **_parametros):
        chofer, salida = self._con_sesion()
        if salida:
            return salida
        if _limite():
            return _tope(chofer)
        return _pagina('dcasa_choferes_auto.chofer_mi_cuenta', {
            'chofer': chofer, 'cuenta': chofer._mi_cuenta(), 'pestana': 'cuenta', 'cuentas': _cuentas(chofer)})
