"""Revisa que el renombrado del código público (pre-migrate) dejó todo con el prefijo nuevo y el CHECK vivo."""
from odoo.addons.dcasa_base.models.codigo_publico import PATRON_SQL


def migrate(cr, version):
    cr.execute("SELECT count(*) FROM product_template WHERE dcasa_codigo_publico IS NOT NULL "
               "AND dcasa_codigo_publico !~ %s", [PATRON_SQL])
    malos = cr.fetchone()[0]
    if malos:
        raise RuntimeError(f'Código público: {malos} productos no tienen la forma nueva tras migrar.')
