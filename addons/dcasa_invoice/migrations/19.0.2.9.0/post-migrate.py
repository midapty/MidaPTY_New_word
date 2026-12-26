"""Garantía y cambios: 3 meses de garantía, la legal de los bienes nuevos en Panamá (artículo 21 del Decreto
Ejecutivo 46 de 2009, desde la entrega), y 7 días para cambios (dueño, 2026-12-26), adaptados a ropa íntima, fajas y
cosméticos. Salen en la factura, la cotización y la página de Términos, y se cambian en un solo lugar:
Ajustes › Empresas › Documentos de la tienda. Lo que ya esté escrito no se toca.
"""
from odoo import SUPERUSER_ID, api

TEXTOS = {
    'dcasa_factura_garantia': (
        'Tus productos tienen garantía de 3 meses desde la entrega contra defectos de fábrica. No cubre golpes, '
        'humedad ni mal uso. Escríbenos con tu factura y fotos del detalle y lo resolvemos.'),
    'dcasa_factura_cambios': (
        'Puedes cambiar tu compra dentro de los 7 días siguientes a la entrega, con la factura, el producto sin uso y '
        'en su empaque original. Por higiene, la ropa íntima, las fajas y los cosméticos solo se cambian con su '
        'empaque cerrado, salvo defecto de fábrica. Si llegó dañado o nos equivocamos, nosotros pagamos el envío del '
        'cambio; en los demás casos lo acordamos contigo.'),
}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for empresa in env['res.company'].search([]):
        faltan = {campo: texto for campo, texto in TEXTOS.items() if not (empresa[campo] or '').strip()}
        if faltan:
            empresa.write(faltan)
