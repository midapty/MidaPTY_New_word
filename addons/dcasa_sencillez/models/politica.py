# ruff: noqa: E501
"""Las reglas de devoluciones y cambios: de la DUEÑA (con su abogada), no del programa.

Nada de aquí inventa una política. De fábrica el plazo está en 0 (= «sin plazo definido»: no se revisa), el envío no se
devuelve y los motivos que vienen son una PROPUESTA que se cambia, se apaga o se borra desde el menú. Las pantallas de
«Devolver o cambiar» y «Anular o corregir» leen estas reglas cada vez; cambiarlas no necesita programador.
"""
from odoo import api, fields, models


class DevolucionMotivo(models.Model):
    _name = 'dcasa.devolucion.motivo'
    _description = 'Motivo de una devolución o cambio'
    _order = 'sequence, id'

    name = fields.Char('Motivo', required=True, translate=True)
    sequence = fields.Integer('Orden', default=10)
    active = fields.Boolean('Se ofrece', default=True)
    vuelve_a_la_bodega = fields.Boolean(
        'El producto vuelve a la bodega', default=True,
        help='Si la persona elige este motivo, la pantalla deja marcado que el producto vuelve a la bodega. Con '
             'motivos como «llegó dañado» la dueña puede decidir que NO vuelve (se puede cambiar en la pantalla).')
    pide_detalle = fields.Boolean('Pide escribir qué pasó', default=False)
    es_propuesta = fields.Boolean(
        'Es una propuesta', default=False, readonly=True,
        help='Los motivos que vienen de fábrica son una propuesta: la dueña los acepta, los cambia o los quita.')


class DevolucionPolitica(models.Model):
    _name = 'dcasa.devolucion.politica'
    _description = 'Reglas de devoluciones y cambios (de la dueña)'
    _rec_name = 'company_id'

    company_id = fields.Many2one('res.company', 'Empresa', required=True, default=lambda s: s.env.company, index=True)
    plazo_dias = fields.Integer(
        'Plazo para devolver o cambiar (días)', default=0,
        help='0 = todavía no hay plazo definido: no se revisa nada. Lo decide la dueña con su abogada.')
    plazo_desde = fields.Selection(
        [('entrega', 'Desde que se le entregó al cliente'), ('factura', 'Desde la fecha de la factura')],
        'El plazo cuenta', default='entrega', required=True)
    plazo_modo = fields.Selection(
        [('avisar', 'Solo avisar si ya pasó'), ('bloquear', 'No dejar seguir si ya pasó')],
        'Si ya pasó el plazo', default='avisar', required=True)
    reembolsar_envio = fields.Boolean(
        'Se devuelve también lo cobrado por el envío', default=False,
        help='Apagado: al devolver un producto no se devuelve el envío (el envío no es venta de la tienda). Lo decide la '
             'dueña. «Anular o corregir» sí devuelve todo, porque la venta se deshace completa.')
    texto = fields.Text(
        'Lo que debe leer quien atiende', default='',
        help='Un aviso con las reglas de la tienda (por ejemplo, en qué estado debe venir el producto). Sale en las '
             'pantallas de devolver o cambiar. Vacío = no sale nada.')

    _una_por_empresa = models.Constraint('UNIQUE(company_id)', 'Cada empresa tiene una sola hoja de reglas.')

    @api.model
    def _de_la_empresa(self, empresa=None):
        """La hoja de reglas de la empresa; si todavía no existe se crea con los valores de fábrica (vacíos)."""
        empresa = empresa or self.env.company
        hoja = self.sudo().search([('company_id', '=', empresa.id)], limit=1)
        return hoja or self.sudo().create({'company_id': empresa.id})
