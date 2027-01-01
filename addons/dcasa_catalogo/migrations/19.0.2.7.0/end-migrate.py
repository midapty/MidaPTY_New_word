"""Ordena los productos por categoría en la tienda (``categorias_tienda.py``): la piel, el cabello, la ropa y la joyería
dejan de estar todas en «Belleza». Es un «end»: las guías de tallas y las promociones que se amplían son de módulos que
cargan después. Se deshace con ``categorias_tienda.devolver(env)``."""
import logging

from odoo import SUPERUSER_ID, api
from odoo.addons.dcasa_catalogo.categorias_tienda import ordenar

_logger = logging.getLogger(__name__)

# Los íconos de los chips de la portada (dcasa_impulso los trae solo al instalarse).
ICONOS = {'ropa': 'fa-shopping-bag', 'joyeria': 'fa-diamond', 'juguetes': 'fa-gamepad'}


def migrate(cr, version):
    # Una categoría mal puesta no puede dejar la tienda sin arrancar.
    try:
        with cr.savepoint():
            env = api.Environment(cr, SUPERUSER_ID, {})
            ordenar(env)
            if 'dcasa_icono' in env['product.public.category']._fields:
                for clave, icono in ICONOS.items():
                    categoria = env.ref(f'website_dcasa.public_category_{clave}', raise_if_not_found=False)
                    if categoria and not categoria.dcasa_icono:
                        categoria.dcasa_icono = icono
    except Exception:  # noqa: BLE001
        _logger.exception('No se pudieron ordenar las categorías de la tienda: los productos quedan como estaban.')
