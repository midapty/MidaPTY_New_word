from odoo import models
from odoo.http import request

# El nombre del error en español (Odoo lo saca de werkzeug, en inglés: «Internal Server Error», «Not Found»…). Sale en
# el
# título de la pestaña y en el encabezado de la página de error. Los códigos que no están aquí quedan como los da Odoo.
STATUS_EN_ESPANOL = {
    400: 'Solicitud no válida',
    401: 'Necesitas entrar para ver esto',
    403: 'No tienes acceso a esta página',
    404: 'Página no encontrada',
    405: 'Acción no permitida',
    408: 'Se agotó el tiempo de espera',
    410: 'Esta página ya no existe',
    413: 'El archivo es demasiado grande',
    414: 'La dirección es demasiado larga',
    422: 'No pudimos procesar esa solicitud',
    429: 'Demasiados intentos seguidos',
    500: 'Error del servidor',
    502: 'El servicio no responde',
    503: 'Servicio no disponible por ahora',
    504: 'Se agotó el tiempo de espera',
}


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _dispatch(cls, endpoint):
        """Antes de llegar a cualquier ruta (la búsqueda de la tienda, el autocompletar, el buscador del sitio, Mi
        cuenta…),
        los textos que mandó el visitante pierden el carácter nulo."""
        params = request.params
        if isinstance(params, dict) and params:
            limpios = sin_nul(params)
            params.clear()
            params.update(limpios)
        return super()._dispatch(endpoint)

    @classmethod
    def _get_exception_code_values(cls, exception):
        code, values = super()._get_exception_code_values(exception)
        if values.get('status_code') in STATUS_EN_ESPANOL:
            values['status_message'] = STATUS_EN_ESPANOL[values['status_code']]
        return code, values


def sin_nul(valor):
    """El mismo valor sin el carácter nulo (``\\x00``): PostgreSQL no lo acepta en un texto y una búsqueda con ``%00``
    daba error 500 (``GET /shop?search=%00``). Entra por cualquier campo de texto, solo o dentro de listas y
    diccionarios."""
    if isinstance(valor, str):
        return valor.replace('\x00', '') if '\x00' in valor else valor
    if isinstance(valor, list):
        return [sin_nul(v) for v in valor]
    if isinstance(valor, tuple):
        return tuple(sin_nul(v) for v in valor)
    if isinstance(valor, dict):
        return {sin_nul(k): sin_nul(v) for k, v in valor.items()}
    return valor
