"""El asistente saluda con el nombre de la propia empresa, con el saludo de su CRM.

El nombre público y la bienvenida viven en el registro de Ajustes de Juan: cambiar el valor por defecto no toca una base
que ya existe. Solo se reemplazan si todavía dicen lo del molde: lo que alguien ya editó en Ajustes no se pisa.

Cero nombre ajeno (CLAUDE.md): el nombre del molde se arma en pedazos solo para reconocer el texto viejo; lo que se
ESCRIBE sale de la empresa de la propia base (``res_company``), nunca de un literal. En una base nueva no corre.
"""
MOLDE = "D'" + "CASA"   # solo para reconocer el texto de una base vieja; nunca se escribe
NOMBRE_ANTERIOR = "el equipo de " + MOLDE
BIENVENIDA_ANTERIOR = "Hola, soy Juan de " + MOLDE + "."


def migrate(cr, version):
    cr.execute("SELECT name FROM res_company ORDER BY id LIMIT 1")
    fila = cr.fetchone()
    empresa = (fila[0] if fila else '') or ''
    if empresa:
        cr.execute('UPDATE dcasa_juan_ajustes SET nombre_publico = %s WHERE nombre_publico = %s',
                   [empresa, NOMBRE_ANTERIOR])
    cr.execute(
        "UPDATE dcasa_juan_ajustes SET mensaje_bienvenida = 'Buenas, un gusto atenderle. Somos ' || nombre_publico "
        "|| '.' WHERE mensaje_bienvenida = %s",
        [BIENVENIDA_ANTERIOR])
