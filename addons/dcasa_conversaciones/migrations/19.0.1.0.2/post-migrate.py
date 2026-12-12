"""El saludo de bienvenida deja de presentar al asistente por nombre propio (2026-10-09, noche).

El saludo vive en el registro de ajustes, así que cambiar el valor por defecto no toca una base que ya existe. Solo se
reemplaza si todavía es el texto anterior: lo que alguien ya editó en Ajustes no se pisa.

Cero nombre ajeno (CLAUDE.md): el nombre del molde se arma en pedazos solo para reconocer el texto viejo; lo que se
ESCRIBE lleva el ``nombre_publico`` de la propia base.
"""
MOLDE = "D'" + "CASA"   # solo para reconocer el texto de una base vieja; nunca se escribe
BIENVENIDA_ANTERIOR = (
    "Hola, soy el asistente automático de " + MOLDE + ". Si prefieres hablar con una persona, escríbeme "
    "*persona* y te atiende una vendedora."
)


def migrate(cr, version):
    cr.execute(
        "UPDATE dcasa_juan_ajustes SET mensaje_bienvenida = 'Hola, somos ' || nombre_publico || '.' "
        "WHERE mensaje_bienvenida = %s",
        [BIENVENIDA_ANTERIOR])
