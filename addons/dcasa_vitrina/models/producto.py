"""El nombre y la descripción que ve el cliente en la vitrina (limpieza.py), solo en las páginas del sitio.

Por dentro nada cambia: el nombre guardado conserva su referencia (la usan el equipo, Juan, las facturas y Dropi) y la
descripción guardada es la del catálogo. Aquí solo se ordena lo que se PINTA en una página del sitio.
"""
import base64
import binascii

from odoo import api, fields, models
from odoo.addons.dcasa_base.nombres import nombre_para_cliente
from odoo.addons.website_dcasa.models.nombres_cliente import CAMPOS_NOMBRE, pagina_del_cliente
from odoo.http import request

from ..fotos import fondo_limpio
from ..limpieza import frase_corta, nombre_sin_codigo, ordenar_descripcion

PRODUCTOS = frozenset({'product.template', 'product.product'})


def vitrina_en_pagina():
    """Una página del sitio con la vitrina encendida (Sitio web › Ajustes › Vitrina nueva)."""
    if not pagina_del_cliente():
        return False
    sitio = getattr(request, 'website', None)
    return bool(sitio) and bool(sitio.dcasa_vitrina_activa)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    dcasa_foto_fondo_limpio = fields.Boolean(
        'Foto con fondo blanco', compute='_compute_dcasa_foto_fondo_limpio', store=True,
        help='La foto principal tiene el fondo blanco y liso. La portada la prefiere para que las fotos se vean '
             'parejas.')

    dcasa_estrella = fields.Boolean(
        'Producto estrella',
        help='Sale en «Nuestros favoritos» de la portada (hasta 3) y su ficha se ve más grande, con lo más importante '
             'arriba. Márcalo en tus productos con mejores fotos y descripción.')

    @api.depends('image_128')
    def _compute_dcasa_foto_fondo_limpio(self):
        for plantilla in self:
            try:
                datos = base64.b64decode(plantilla.image_128) if plantilla.image_128 else b''
            except (binascii.Error, ValueError):
                datos = b''
            plantilla.dcasa_foto_fondo_limpio = fondo_limpio(datos)

    def _dcasa_nombre_cliente(self):
        nombre = super()._dcasa_nombre_cliente()
        return nombre_sin_codigo(nombre) if vitrina_en_pagina() else nombre

    def _vitrina_descripcion(self):
        """``(Markup, puntos_clave)`` de la descripción de la tienda, ordenada (una vez por petición)."""
        self.ensure_one()
        return ordenar_descripcion(self.description_ecommerce, self.name)

    def _vitrina_detalles(self):
        """Filas ``(dato, valor)`` del pliegue «Detalles»: solo lo que el producto tiene escrito (nada inventado)."""
        self.ensure_one()
        filas = []
        if categoria := self._vitrina_categoria():
            filas.append((self.env._('Categoría'), categoria.name))
        if self.dcasa_medidas:
            filas.append((self.env._('Medidas'), self.dcasa_medidas))
        if self.weight:
            filas.append((self.env._('Peso'), f'{self.weight:g} {self.weight_uom_name or ""}'.strip()))
        return filas

    def _vitrina_estrella(self):
        """Lo que dice la tarjeta de un producto estrella: la primera frase de su descripción y hasta 3 de sus viñetas,
        tal como están escritas. Sin descripción, sale solo con el nombre y el precio."""
        self.ensure_one()
        descripcion, puntos = self._vitrina_descripcion()
        return {'frase': frase_corta(descripcion, self.name), 'puntos': puntos[:3]}

    def _vitrina_categoria(self):
        """La categoría principal del producto en la tienda (la de arriba del árbol), o vacía."""
        self.ensure_one()
        categoria = self.public_categ_ids[:1]
        while categoria.parent_id:
            categoria = categoria.parent_id
        return categoria


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _dcasa_nombre_cliente(self):
        nombre = super()._dcasa_nombre_cliente()
        return nombre_sin_codigo(nombre) if vitrina_en_pagina() else nombre


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _compute_name_short(self):
        """El carrito y el pago muestran el nombre sin la referencia del proveedor."""
        super()._compute_name_short()
        if vitrina_en_pagina():
            for linea in self:
                linea.name_short = nombre_sin_codigo(linea.name_short)


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _get_field(self, record, field_name, expression, tagName, field_options, values):
        atributos, contenido, forzar = super()._get_field(
            record, field_name, expression, tagName, field_options, values)
        if (contenido and record._name in PRODUCTOS and (record._name, field_name) in CAMPOS_NOMBRE
                and not field_options.get('inherit_branding') and not field_options.get('translate')
                and vitrina_en_pagina()):
            valor = record[field_name]
            if isinstance(valor, str) and valor:
                modelo = 'ir.qweb.field.' + field_options.get('type', '')
                conversor = self.env[modelo] if modelo in self.env else self.env['ir.qweb.field']
                contenido = conversor.value_to_html(nombre_sin_codigo(nombre_para_cliente(valor)), field_options)
        return atributos, contenido, forzar
