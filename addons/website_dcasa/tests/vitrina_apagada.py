"""Las pruebas de la portada, la ficha y la tienda de ANTES del rediseño (las de este módulo y de la tienda de impulso y
el catálogo) prueban ese diseño: con ``dcasa_vitrina`` instalado, lo apagan primero (Sitio web › Ajustes › Vitrina
nueva). El diseño nuevo tiene sus propias pruebas en ``dcasa_vitrina/tests``."""


def apagar_vitrina(env):
    Website = env['website']
    if 'dcasa_vitrina_activa' in Website._fields:
        Website.search([]).write({'dcasa_vitrina_activa': False})
