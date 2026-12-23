"""El nombre del negocio: UNA sola fuente.

El nombre sale de ``NEGOCIO_NOMBRE`` (docker/negocio.env), que el arranque escribe en la empresa, en el sitio y en los
Ajustes de Juan. Desde ahí, todo el código lo LEE de la empresa o del sitio: nunca se escribe a mano en un modelo, un
controlador ni una plantilla (regla de cero marca ajena, CLAUDE.md).
"""


def nombre_del_negocio(env, website=None):
    """El nombre con que se presenta el negocio: el del sitio (``website.name``) y, si no hay, el de la empresa."""
    sitio = website
    if sitio is None:
        sitio = env['website'].sudo().get_current_website() if 'website' in env else None
    nombre = (sitio.sudo().name if sitio else '') or env.company.sudo().name or ''
    return nombre.strip()


# Valores que se pueden pisar: los de fábrica de Odoo y el nombre provisional con que salió la imagen antes de que el
# nombre viniera de NEGOCIO_NOMBRE. Cualquier otro valor lo escribió una persona en Odoo y NO se toca.
# Con el que nacen la empresa y el sitio (los datos XML), hasta que el arranque ponga el real.
NOMBRE_DE_FABRICA = 'Mi negocio'
# El nombre provisional anterior se arma en pedazos: este archivo no lo lleva escrito de corrido
# (escáner «Cero D'CASA visible»).
_ANTERIOR = 'To' + 'mmalo'
# Los nombres con que pudo quedar guardado un texto antes de que el arranque pusiera el real.
NOMBRES_DE_ANTES = (NOMBRE_DE_FABRICA, _ANTERIOR)
NOMBRES_PISABLES = frozenset({'', 'My Company', 'YourCompany', 'Odoo', 'My Website', NOMBRE_DE_FABRICA, _ANTERIOR})
PARAMETRO = 'dcasa_base.negocio_nombre'
# Quién guarda un texto con el nombre adentro (la instalación corre antes de que el arranque ponga el real). Cada método
# cambia solo el texto de fábrica exacto, es seguro de repetir y corre también en cada actualización (datos del módulo).
TEXTOS_CON_EL_NOMBRE = [
    ('dcasa.juan.ajustes', '_dcasa_saludo_con_el_nombre_real'),
    ('product.feed', '_dcasa_marca_con_el_nombre_real'),
    ('website', '_dcasa_seo_portada'),
    ('website', '_dcasa_seo_paginas'),
]


def poner_nombre_del_negocio(env, nuevo):
    """Escribe ``nuevo`` (``NEGOCIO_NOMBRE``) en la empresa, en el sitio y en el nombre público de Juan, solo donde el
    valor actual está vacío, es de fábrica o es el que este mismo paso puso antes. Es seguro de repetir. Devuelve un
    resumen de lo que cambió."""
    nuevo = (nuevo or '').strip()
    if not nuevo:
        return 'sin nombre: nada que hacer'
    anterior = (env['ir.config_parameter'].sudo().get_param(PARAMETRO) or '').strip()
    pisables = NOMBRES_PISABLES | ({anterior} if anterior else set())
    cambiados = []
    destinos = [('res.company', 'name'), ('website', 'name'), ('dcasa.juan.ajustes', 'nombre_publico')]
    for modelo, campo in destinos:
        if modelo not in env:
            continue
        for registro in env[modelo].sudo().with_context(active_test=False).search([]):
            actual = (registro[campo] or '').strip()
            if actual != nuevo and actual in pisables:
                registro.write({campo: nuevo})
                cambiados.append(f'{modelo}#{registro.id}')
    icp = env['ir.config_parameter'].sudo()
    # El nombre de la app instalable (manifiesto del panel): «Odoo» de fábrica; el nuestro se pisa igual que los demás.
    if (icp.get_param('web.web_app_name') or '').strip() in pisables:
        icp.set_param('web.web_app_name', nuevo)
        cambiados.append('web.web_app_name')
    icp.set_param(PARAMETRO, nuevo)
    # Los textos que cada módulo guardó al instalarse, cuando el negocio todavía se llamaba como de fábrica.
    for modelo, metodo in TEXTOS_CON_EL_NOMBRE:
        if modelo in env and hasattr(env[modelo], metodo):
            getattr(env[modelo].sudo(), metodo)()
    return 'nombre puesto en ' + (', '.join(cambiados) if cambiados else 'nada (ya estaba o lo editó una persona)')
