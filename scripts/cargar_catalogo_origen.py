# ruff: noqa: F821  (`env` lo inyecta `odoo-bin shell`)
"""Carga un catálogo en el FORMATO DE ORIGEN (``productos[]`` con producto_id, sku, nombre, tipo, descripcion_html,
categoria, precio_sugerido, imagenes[{archivo, rol, …}], variantes[{atributos: [{nombre, valor}], …}]) en la base,
sin existencias y sin costo.

El catálogo REAL está en ``fuentes/catalogo_tommalo/`` (repositorio privado; no entra en la imagen). Se corre desde la
computadora, con la base ya con ``dcasa_catalogo`` y ``website_dcasa`` instalados::

    CATALOGO_ORIGEN=fuentes/catalogo_tommalo/CATALOGO_COMPLETO.json CATALOGO_FOTOS=fuentes/catalogo_tommalo \
        odoo-bin shell -d <base> --addons-path=... < scripts/cargar_catalogo_origen.py

``CATALOGO_FOTOS`` es la carpeta a la que apuntan las rutas de ``archivo`` (opcional). ``CATALOGO_PUBLICAR=0`` deja
todo sin publicar (por defecto se publica lo que tiene precio de venta y foto). Imprime solo CONTEOS y las referencias
de lo que falta (sin precios ni datos del proveedor). Reglas y supuestos: ``addons/dcasa_catalogo/origen.py``.
"""
import json
import os

from odoo.addons.dcasa_catalogo.origen import cargar_origen

ruta = os.environ.get('CATALOGO_ORIGEN')
if not ruta:
    raise SystemExit('✖ Falta CATALOGO_ORIGEN (la ruta del JSON de origen).')
with open(ruta, encoding='utf-8') as archivo:
    origen = json.load(archivo)

publicar = os.environ.get('CATALOGO_PUBLICAR', '1') != '0'
resumen = cargar_origen(env, origen, os.environ.get('CATALOGO_FOTOS'), publicar=publicar)
env.cr.commit()
print(f'Catálogo de origen cargado (sin existencias, sin costo; publicar={publicar}):')
for clave, valor in resumen.items():
    if isinstance(valor, (list, dict)):
        detalle = f'  {list(valor)[:5]}' if valor else ''
        print(f'  {clave}: {len(valor)}{detalle}')
    else:
        print(f'  {clave}: {valor}')
if resumen['sin_precio']:
    print('Falta precio de venta (no se publican; referencias del origen):', ', '.join(resumen['sin_precio']))
