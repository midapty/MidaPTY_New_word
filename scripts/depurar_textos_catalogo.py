# ruff: noqa: F821  (`env` lo inyecta `odoo-bin shell`)
"""Quita de las descripciones de la tienda los textos del PROVEEDOR (DROPI, «al mayor», correos, teléfonos y sus
políticas de cambios y garantía) y arregla o quita las imágenes de ruta relativa rotas.

Sirve para una base que YA tiene el catálogo cargado (por ejemplo el volcado real ``db_catalogo_midapty.dump``), donde
la carga normal no vuelve a tocar lo que existe. Es reversible y queda registrado: Productos › Textos del proveedor
quitados (botón «Deshacer»). Lo que queda sin descripción se marca «Falta escribir la descripción» para que la dueña la
escriba.

ORDEN para el volcado real: primero actualizar los módulos (``-u dcasa_base,dcasa_catalogo,...``): la migración de
``dcasa_base`` 19.0.1.14.0 renombra los códigos públicos ``DC-`` a ``MP-`` y, sin ella, el cliente vería ``DC-``.
Después este script::

    CATALOGO_FOTOS=fuentes/catalogo_tommalo odoo-bin shell -d <base> --addons-path=... \
        < scripts/depurar_textos_catalogo.py

``CATALOGO_FOTOS`` es la carpeta donde están las imágenes a las que apuntan las rutas relativas; sin ella (o si el
archivo no está) la imagen rota se quita en vez de publicarse. Imprime solo conteos.
"""
import os

from odoo.addons.dcasa_catalogo.depuracion import depurar_descripciones

resumen = depurar_descripciones(env, os.environ.get('CATALOGO_FOTOS'))
env.cr.commit()
for clave, valor in resumen.items():
    print(f'  {clave}: {len(valor) if isinstance(valor, list) else valor}')
if resumen['vacias']:
    print('Sin descripción (la dueña debe escribirla):', ', '.join(resumen['vacias'][:20]))
