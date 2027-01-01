"""El aviso de la hora de corte ahora sabe del sábado, del domingo y de los «Días sin envíos» (2027-01-01).

La frase de fábrica de antes decía «al día siguiente», que un sábado por la tarde no es verdad: donde el sitio todavía
la tiene TAL CUAL (nadie la editó), se cambia por la nueva, que dice el día en que sale de verdad (``{dia}``). Un texto
escrito por la dueña no se toca. La hora de corte tampoco: los campos nuevos nacen vacíos (sábado = la misma hora) y
«Avisar también antes de la hora» encendido.
"""
from odoo import SUPERUSER_ID, api
from odoo.addons.website_dcasa.models.hora_corte import TEXTO_DE_FABRICA_VIEJO, TEXTO_DESPUES


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['website'].with_context(active_test=False).search(
        [('dcasa_hora_corte_texto', '=', TEXTO_DE_FABRICA_VIEJO)]).write({'dcasa_hora_corte_texto': TEXTO_DESPUES})
