# ruff: noqa: F821  (`env` lo inyecta `odoo-bin shell`)
"""Carga un catálogo en el FORMATO DE ORIGEN (``productos[]`` con producto_id, sku, nombre, tipo, descripcion_html,
categoria, precio_sugerido, stock_total, imagenes, variantes) en la base, sin publicar, sin existencias y sin costo.

El catálogo REAL de Tommalo no está en este repositorio (es público): se da la ruta por variable de entorno.
Con el archivo de EJEMPLO (inventado) sirve para ensayar::

    CATALOGO_ORIGEN=scripts/ejemplo_origen_tommalo.json odoo-bin shell -d <base> --addons-path=... \
        < scripts/cargar_catalogo_origen.py

``CATALOGO_FOTOS`` es la carpeta con las imágenes que nombra ``imagenes`` (opcional). Reglas y supuestos:
``addons/dcasa_catalogo/origen.py``. Imprime el resumen (creados, sin precio, sin categoría, fotos pendientes).
"""
import json
import os

from odoo.addons.dcasa_catalogo.origen import cargar_origen

ruta = os.environ.get('CATALOGO_ORIGEN')
if not ruta:
    raise SystemExit('✖ Falta CATALOGO_ORIGEN (la ruta del JSON de origen).')
with open(ruta, encoding='utf-8') as archivo:
    origen = json.load(archivo)

resumen = cargar_origen(env, origen, os.environ.get('CATALOGO_FOTOS'))
env.cr.commit()
print('Catálogo de origen cargado (sin publicar, sin existencias, sin costo):')
for clave, valor in resumen.items():
    print(f'  {clave}: {valor}')
