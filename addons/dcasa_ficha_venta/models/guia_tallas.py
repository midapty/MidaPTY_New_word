"""Guías de tallas: una tabla que Gerencia escribe o pega de Excel, para unos productos o para categorías enteras."""
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class DcasaGuiaTalla(models.Model):
    _name = 'dcasa.guia.talla'
    _description = 'Guía de tallas'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    active = fields.Boolean('Activa', default=True)
    name = fields.Char('Nombre', required=True, translate=True, help='Por ejemplo «Fajas». Lo ve el cliente.')
    tabla = fields.Text(
        'Tabla de medidas', required=True,
        help='Una fila por renglón y las columnas separadas con | (o pega la tabla desde Excel). La primera fila son '
             'los títulos. Copia las medidas del fabricante: el sistema no trae ninguna.')
    consejo = fields.Text('Cómo medirse', translate=True)
    producto_ids = fields.Many2many('product.template', 'dcasa_guia_talla_producto_rel', 'guia_id', 'producto_id',
                                    string='Productos')
    categoria_ids = fields.Many2many('product.public.category', 'dcasa_guia_talla_categoria_rel', 'guia_id',
                                     'categoria_id', string='Categorías')

    def _filas(self):
        """``[[celda, …], …]``: la primera fila son los títulos."""
        self.ensure_one()
        return [[celda.strip() for celda in re.split(r'[|\t]', renglon.strip().strip('|'))]
                for renglon in (self.tabla or '').splitlines() if renglon.strip()]

    @api.constrains('tabla')
    def _check_tabla(self):
        for guia in self:
            filas = guia._filas()
            if len(filas) < 2 or len(filas[0]) < 2:
                raise ValidationError(self.env._(
                    'La tabla necesita los títulos y al menos una talla, con dos columnas o más separadas con |.'))
            for numero, fila in enumerate(filas, 1):
                if len(fila) != len(filas[0]):
                    raise ValidationError(self.env._(
                        'La fila %(fila)s tiene %(tiene)s columnas y los títulos tienen %(debe)s.',
                        fila=numero, tiene=len(fila), debe=len(filas[0])))

    @api.model
    def _avisar_borde(self):
        self.env['dcasa.impulso'].sudo().search([], limit=1)._avisar_borde()

    @api.model_create_multi
    def create(self, vals_list):
        guias = super().create(vals_list)
        self._avisar_borde()
        return guias

    def write(self, vals):
        resultado = super().write(vals)
        self._avisar_borde()
        return resultado

    def unlink(self):
        resultado = super().unlink()
        self._avisar_borde()
        return resultado


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _guia_de_tallas(self, website):
        """La guía de este producto: la suya propia o, si no tiene, la primera de sus categorías."""
        self.ensure_one()
        Guia = self.env['dcasa.guia.talla'].sudo()
        if not website._impulso_on('guia_tallas'):
            return Guia
        categorias = self.sudo().public_categ_ids.parents_and_self
        return Guia.search([('producto_ids', 'in', self.ids)], limit=1) \
            or Guia.search([('categoria_ids', 'in', categorias.ids)], limit=1)
