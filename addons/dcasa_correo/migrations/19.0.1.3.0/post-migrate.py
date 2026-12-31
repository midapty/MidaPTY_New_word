"""«Recibimos tu pedido» queda encendido en la base que ya tenía el correo (en una nueva lo hace el post_init_hook). No
manda nada por sí solo: siguen mandando la clave de Resend, el interruptor general y ``DCASA_ENTORNO=produccion``."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    ICP = api.Environment(cr, SUPERUSER_ID, {})['ir.config_parameter']
    if not ICP.get_param('dcasa_correo.pedido_recibido'):
        ICP.set_param('dcasa_correo.pedido_recibido', 'True')
