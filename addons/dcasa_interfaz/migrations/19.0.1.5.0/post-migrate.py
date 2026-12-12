"""La marca de fábrica del panel pasa de los grises provisionales a MidaPTY (azul marino y dorado claro).

Una base instalada con la fábrica anterior guarda en la empresa los colores de entonces, ``#262626`` y ``#D4D4D4``.
Con la fábrica nueva esos dos serían colores «propios» y el panel se pintaría de gris sobre la marca nueva: aquí pasan a
los de ahora (``#0F1E3D`` y ``#F3E3A6``). Un color que la empresa sí eligió no se toca; si con el cambio el par dejara de
leerse, la empresa vuelve entera a la marca de fábrica. La versión de la marca cambia para que los navegadores pidan lo
nuevo. Es seguro de repetir.
"""
import logging
import secrets

from odoo.addons.dcasa_interfaz.marca import colores as C

_logger = logging.getLogger(__name__)

GRISES_DE_ANTES = {'dcasa_panel_color_principal': ('#262626', C.FABRICA_PRINCIPAL),
                   'dcasa_panel_color_acento': ('#D4D4D4', C.FABRICA_ACENTO)}


def migrate(cr, version):
    cr.execute('SELECT id, dcasa_panel_color_principal, dcasa_panel_color_acento FROM res_company')
    for empresa, principal, acento in cr.fetchall():
        nuevo = {'dcasa_panel_color_principal': principal, 'dcasa_panel_color_acento': acento}
        for campo, (gris, de_ahora) in GRISES_DE_ANTES.items():
            if (nuevo[campo] or '').upper() in ('', gris):
                nuevo[campo] = de_ahora
        if C.problema_del_principal(nuevo['dcasa_panel_color_principal']) or C.problema_del_acento(
                nuevo['dcasa_panel_color_acento'], nuevo['dcasa_panel_color_principal']):
            nuevo = {campo: de_ahora for campo, (_gris, de_ahora) in GRISES_DE_ANTES.items()}
        if (nuevo['dcasa_panel_color_principal'], nuevo['dcasa_panel_color_acento']) == (principal, acento):
            continue
        cr.execute('UPDATE res_company SET dcasa_panel_color_principal = %s, dcasa_panel_color_acento = %s, '
                   'dcasa_panel_version = %s WHERE id = %s',
                   (nuevo['dcasa_panel_color_principal'], nuevo['dcasa_panel_color_acento'], secrets.token_hex(4),
                    empresa))
        _logger.info('Marca del panel: la empresa %s pasa de %s/%s a %s/%s (la fábrica ahora es MidaPTY).',
                     empresa, principal, acento, nuevo['dcasa_panel_color_principal'],
                     nuevo['dcasa_panel_color_acento'])
