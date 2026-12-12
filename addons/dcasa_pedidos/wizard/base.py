"""Lo común de los asistentes de los botones del pedido: el pedido al que sirven, el motivo obligatorio, el resumen
previo, el rechazo claro y el arranque seguro (motivo, permiso y candado antes de tocar nada). Solo métodos privados:
lo único público de cada asistente es su botón «Confirmar»."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError


class AsistentePedido(models.AbstractModel):
    _name = 'dcasa.pedido.asistente'
    _description = 'Base de los asistentes de los botones del pedido'

    order_id = fields.Many2one('sale.order', 'Pedido', required=True, readonly=True, ondelete='cascade')
    currency_id = fields.Many2one(related='order_id.currency_id')
    motivo = fields.Text('Motivo', help='Obligatorio: queda escrito en la línea de tiempo del pedido.')
    estado = fields.Selection([('nuevo', 'Por confirmar'), ('hecho', 'Hecho')], default='nuevo', readonly=True)
    bloqueo = fields.Text('No se puede', compute='_compute_resumen',
                          help='Por qué este botón no puede hacer lo pedido (vacío si sí puede).')
    resumen = fields.Html('Qué va a pasar', compute='_compute_resumen', sanitize=False)

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        orden = self.env.context.get('default_order_id')
        if orden:
            self.env['sale.order'].browse(orden).check_access('write')
        return valores

    @api.depends('order_id')
    def _compute_resumen(self):
        for asistente in self:
            asistente.bloqueo, lineas = asistente._armar()
            asistente.resumen = asistente._html(lineas)

    def _armar(self):
        """``(bloqueo, [renglones del resumen])``. Lo escribe cada asistente."""
        return '', []

    def _html(self, renglones):
        """Los renglones del resumen: cada uno es ``(etiqueta, texto)`` o un texto suelto."""
        partes = Markup('')
        for renglon in renglones:
            if isinstance(renglon, tuple):
                partes += Markup('<li><b>%s</b> %s</li>') % renglon
            elif renglon:
                partes += Markup('<li>%s</li>') % renglon
        return Markup('<ul class="mb-0">%s</ul>') % partes if partes else Markup('')

    def _arrancar(self):
        """Antes de tocar nada: no repetir, motivo, permiso del equipo y candado del pedido (el doble clic y dos
        personas a la vez hacen UNA sola vez lo mismo). Devuelve el motivo limpio."""
        self.ensure_one()
        if self.estado == 'hecho':
            raise UserError(self.env._('Esto ya se hizo. Cierra esta ventana y mira la línea de tiempo del pedido.'))
        motivo = (self.motivo or '').strip()
        if len(motivo) < 3:
            raise UserError(self.env._('Escribe el motivo: queda anotado en el pedido.'))
        self.order_id._dcasa_exigir_equipo()
        self.order_id._dcasa_tomar()
        if self.estado == 'hecho':
            raise UserError(self.env._('Esto ya se hizo. Cierra esta ventana y mira la línea de tiempo del pedido.'))
        return motivo

    def _terminar(self):
        self.write({'estado': 'hecho'})
        return {'type': 'ir.actions.act_window_close'}

    def _exigir_sin_bloqueo(self):
        bloqueo, _renglones = self._armar()
        if bloqueo:
            raise UserError(bloqueo)
