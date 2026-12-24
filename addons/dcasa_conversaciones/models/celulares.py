"""Celulares de los canales: funciones PURAS que dicen de quién es un número.

El celular es la llave del cliente (``docs/SOCIOS.md``): un celular, una ficha. En WhatsApp el id
externo ES el celular (E.164 sin «+», p. ej. ``50760000001``). Reusa las reglas de Socios
(``dcasa_socios.models.reglas``) para los números de Panamá, pero con un cuidado: ``celular_normal``
de Socios se queda con los últimos 8 dígitos de cualquier número, y un número de otro país se
confundiría con uno de Panamá. Aquí solo se normaliza como de Panamá lo que de verdad lo es.
"""
import re

from odoo.addons.dcasa_socios.models import reglas as R

PREFIJO_PANAMA = '507'
# El identificador que Meta manda en vez del celular cuando el cliente de WhatsApp no lo muestra (BSUID): el país, un
# punto y hasta 128 letras o cifras («PA.13491208655302741918»; con «ENT.» si el negocio tiene un portafolio padre).
RE_ID_SIN_CELULAR = re.compile(r'[A-Z]{2}\.(?:ENT\.)?[A-Za-z0-9]{1,128}')


def es_id_sin_celular(texto):
    """¿Es el identificador de un cliente que no muestra su celular? Sus cifras NO son un número de nadie."""
    return isinstance(texto, str) and bool(RE_ID_SIN_CELULAR.fullmatch(texto))


def interpretar(texto):
    """Qué número es: ``('pa', '60000001')``, ``('intl', '13055551234')`` o ``(None, '')``.

    * Panamá: 8 dígitos que parecen un celular o teléfono de Panamá, con o sin el prefijo 507.
    * Otro país: 9 a 15 dígitos (E.164) que no son de Panamá; se guardan completos.
    * Cualquier otra cosa (muy corto, muy largo, un identificador de WhatsApp sin celular): ``(None, '')``.
    """
    if es_id_sin_celular(texto):
        return None, ''
    digitos = R.solo_digitos(texto)
    if len(digitos) == 11 and digitos.startswith(PREFIJO_PANAMA):
        nacional = digitos[3:]
        if R.celular_valido(nacional):
            return 'pa', nacional
    if len(digitos) == 8 and R.celular_valido(digitos):
        return 'pa', digitos
    if 9 <= len(digitos) <= 15:
        return 'intl', digitos
    return None, ''


def mismo_numero(a, b):
    """¿Son el mismo celular? Compara lo que cada uno es de verdad (Panamá con Panamá, etc.)."""
    tipo_a, valor_a = interpretar(a)
    tipo_b, valor_b = interpretar(b)
    return bool(tipo_a) and (tipo_a, valor_a) == (tipo_b, valor_b)


def para_mostrar(tipo, valor):
    """('pa', '60000001') → «+507 6000-0001» · ('intl', '13055551234') → «+13055551234»."""
    if tipo == 'pa':
        return f'+{PREFIJO_PANAMA} {R.celular_fmt(valor)}'
    return f'+{valor}' if valor else ''
