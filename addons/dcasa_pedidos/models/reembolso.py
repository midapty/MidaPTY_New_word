"""El libro de reembolsos de un pedido: una fila por cada vez que se le devuelve (o se deja por devolver) dinero a un
cliente. No se edita ni se borra desde la pantalla ni por RPC: solo lo escriben los asistentes de este módulo.

Sirve para tres cosas que importan con el dinero:

* **Nunca dos veces lo mismo**: una nota de crédito aparece una sola vez por pedido (restricción de la base de datos) y
  un pedido cancelado «sin factura» tiene a lo más UNA fila de dinero por devolver (índice único parcial).
* **Tope**: lo que se devuelve en dinero (sumando todas las filas) nunca pasa de lo que el pedido cobró.
* **Pendiente visible**: una fila «Reembolso pendiente» es dinero que ya se le debe al cliente y todavía no salió; el
  pedido lo muestra y Gerencia recibe una actividad.

El dinero se mueve en contabilidad con las notas de crédito y los pagos de siempre; esto es el rastro y el candado.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# Llave interna (un objeto, no ``True``): el contexto que llega por RPC es JSON y nunca puede traerla.
CLAVE_ESCRIBIR = 'dcasa_pedidos_escribir_reembolso'
ESCRIBIR = object()
TOLERANCIA = 0.005


class DcasaReembolso(models.Model):
    _name = 'dcasa.reembolso'
    _description = 'Reembolso de un pedido (libro: no se edita ni se borra)'
    _order = 'id desc'
    _rec_name = 'display_name'

    order_id = fields.Many2one('sale.order', 'Pedido', required=True, readonly=True, index=True, ondelete='restrict')
    nota_id = fields.Many2one(
        'account.move', 'Nota de crédito', readonly=True, index='btree_not_null', ondelete='restrict',
        help='La nota de crédito de este reembolso. Vacía cuando se cancela un pedido cobrado que no tiene factura.')
    pago_id = fields.Many2one(
        'account.payment', 'Pago de salida', readonly=True, ondelete='restrict',
        help='El pago con que salió el dinero (cuando ya se devolvió).')
    company_id = fields.Many2one(related='order_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='order_id.currency_id', store=True)
    monto = fields.Monetary('Valor de la nota de crédito', required=True, readonly=True, currency_field='currency_id',
                            help='Lo que la nota de crédito le baja a la venta (productos, envío e ITBMS).')
    monto_dinero = fields.Monetary(
        'Dinero a devolver', required=True, readonly=True, currency_field='currency_id',
        help='La parte que es dinero ya cobrado (lo demás solo baja lo que el cliente todavía debía).')
    estado = fields.Selection(
        [('por_devolver', 'Reembolso pendiente'), ('devuelto', 'Dinero devuelto'),
         ('sin_dinero', 'Sin dinero que devolver')],
        'Estado', required=True, readonly=True, index=True, default='por_devolver')
    motivo = fields.Text('Motivo', required=True, readonly=True)
    referencia = fields.Char('Referencia de la devolución', readonly=True,
                             help='Número de la pasarela, del banco o del recibo con que se devolvió el dinero.')
    usuario_id = fields.Many2one('res.users', 'Lo pidió', required=True, readonly=True,
                                 default=lambda self: self.env.user)
    fecha = fields.Datetime('Cuándo', required=True, readonly=True, default=fields.Datetime.now)
    devuelto_por_id = fields.Many2one('res.users', 'Devolvió el dinero', readonly=True)
    devuelto_el = fields.Datetime('Dinero devuelto el', readonly=True)

    _nota_unica_por_pedido = models.Constraint(
        'UNIQUE(order_id, nota_id)', 'Esa nota de crédito ya está en los reembolsos de este pedido.')
    _montos_validos = models.Constraint(
        'CHECK(monto > 0 AND monto_dinero >= 0 AND monto_dinero <= monto)',
        'El reembolso tiene que ser mayor que cero y el dinero a devolver no puede pasar de la nota.')

    def init(self):
        # Un pedido cancelado «sin factura» (dinero de la pasarela por devolver) tiene una sola fila sin nota.
        self.env.cr.execute(
            'CREATE UNIQUE INDEX IF NOT EXISTS dcasa_reembolso_sin_nota_unico ON dcasa_reembolso (order_id) '
            'WHERE nota_id IS NULL')

    @api.depends('order_id.name', 'monto', 'estado')
    def _compute_display_name(self):
        for fila in self:
            estado = dict(self._fields['estado'].selection).get(fila.estado, '')
            fila.display_name = f"{fila.order_id.name or ''} · {estado}"

    # --- Solo escriben los asistentes ------------------------------------------------------------------------------

    def _dcasa_escribe_el_sistema(self):
        return self.env.context.get(CLAVE_ESCRIBIR) is ESCRIBIR

    @api.model_create_multi
    def create(self, vals_list):
        if not self._dcasa_escribe_el_sistema():
            raise AccessError(self.env._('Los reembolsos se registran con los botones del pedido, no a mano.'))
        filas = super().create(vals_list)
        filas._dcasa_exigir_tope()
        return filas

    def write(self, vals):
        if not self._dcasa_escribe_el_sistema():
            raise UserError(self.env._('El libro de reembolsos no se edita: usa los botones del pedido.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('El libro de reembolsos no se borra.'))

    def _dcasa_exigir_tope(self):
        """Lo que se devuelve en dinero, sumando TODAS las filas del pedido, no pasa de lo que el pedido cobró."""
        for orden in self.order_id.sudo():
            cobrado = orden._dcasa_dinero()['cobrado']
            devuelto = sum(orden.dcasa_reembolso_ids.sudo().mapped('monto_dinero'))
            if devuelto > cobrado + TOLERANCIA:
                raise UserError(self.env._(
                    'No se puede devolver más de lo que se cobró en el pedido %(pedido)s: cobrado %(cobrado).2f y '
                    'ya reembolsado o por reembolsar %(devuelto).2f.',
                    pedido=orden.name, cobrado=cobrado, devuelto=devuelto))
