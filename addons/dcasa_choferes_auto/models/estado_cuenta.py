"""El estado de cuenta de un chofer: una pantalla con tres cuentas claras y el botón «Liquidar».

* **Efectivo que tiene que entregar** (lo que cobró de pedidos contra entrega y todavía no entregó a la tienda).
* **Lo que se le debe** (el envío de cada pedido que ya entregó; sale de los envíos por pagar: ni ventas ni gastos).
* **Saldo neto**: lo que se le debe menos el efectivo que tiene que entregar.

La pantalla es una foto de cuando se abrió (botón «Actualizar»); «Liquidar» vuelve a calcular todo por dentro con la
ficha
tomada, así que nunca liquida con una foto vieja.
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

from .chofer import exigir_el_dinero, frase_saldo, moneda_txt
from .liquidacion import exigir_para_liquidar


class DcasaChoferEstado(models.TransientModel):
    _name = 'dcasa.chofer.estado'
    _description = 'Estado de cuenta de un chofer'

    def _compute_display_name(self):
        for registro in self:
            registro.display_name = self.env._('Estado de cuenta: %s', registro.chofer_id.name or '')

    chofer_id = fields.Many2one('dcasa.chofer', 'Chofer', required=True, readonly=True, ondelete='cascade')
    currency_id = fields.Many2one('res.currency', default=lambda s: s.env.company.currency_id, readonly=True)
    efectivo_total = fields.Monetary('Efectivo que tiene que entregar', readonly=True)
    efectivo_recibido = fields.Monetary(
        'Efectivo que te entregó',
        help='Cuéntalo antes de liquidar, sin descontarle lo suyo. Si trae menos, lo que falte sigue a su nombre.',
    )
    debe_total = fields.Monetary('Se le debe', readonly=True)
    neto = fields.Monetary('Saldo neto', readonly=True)
    neto_frase = fields.Char('Saldo neto en palabras', readonly=True)
    hay_algo = fields.Boolean(readonly=True)
    avisos = fields.Text('Ojo', readonly=True)
    cuerpo = fields.Html('Detalle', readonly=True, sanitize=False)

    @api.model_create_multi
    def create(self, vals_list):
        exigir_el_dinero(self.env)
        estados = super().create(vals_list)
        estados._cargar()
        return estados

    def _cargar(self):
        for estado in self:
            pendiente = estado.chofer_id._cuenta_pendiente()
            moneda = self.env.company.currency_id
            efectivo = moneda.round(sum(i['monto'] for i in pendiente['efectivo']))
            debe = moneda.round(sum(i['monto'] for i in pendiente['envios']))
            texto = lambda monto: moneda_txt(self.env, monto)  # noqa: E731
            estado.write(
                {
                    'efectivo_total': efectivo,
                    'debe_total': debe,
                    'neto': moneda.round(debe - efectivo),
                    'neto_frase': frase_saldo(self.env, debe - efectivo),
                    'hay_algo': bool(pendiente['efectivo'] or pendiente['envios']),
                    'avisos': '\n'.join(pendiente['avisos']) or False,
                    'cuerpo': self.env['ir.qweb']._render(
                        'dcasa_choferes_auto.estado_cuerpo',
                        {
                            'efectivo': [
                                {'pedido': i['orden'].name, 'monto': texto(i['monto'])} for i in pendiente['efectivo']
                            ],
                            'envios': [
                                {
                                    'pedido': i['orden'].name,
                                    'monto': texto(i['monto']),
                                    'fecha': fields.Datetime.context_timestamp(self, i['fecha']).strftime('%d/%m/%Y')
                                    if i['fecha']
                                    else '',
                                }
                                for i in pendiente['envios']
                            ],
                            'bloqueados': [
                                {'pedido': b['orden'].name, 'motivo': b['motivo']} for b in pendiente['bloqueados']
                            ],
                            'esperando': [e.order_id.name for e in pendiente['esperando']],
                            'efectivo_txt': texto(efectivo),
                            'debe_txt': texto(debe),
                            'neto_txt': texto(abs(moneda.round(debe - efectivo))),
                            'neto_signo': (debe > efectivo) - (debe < efectivo),
                            'chofer': estado.chofer_id.name,
                            'forma_pago': dict(estado.chofer_id._fields['forma_pago'].selection).get(
                                estado.chofer_id.forma_pago
                            ),
                            'pago_dato': estado.chofer_id.pago_dato,
                        },
                    ),
                }
            )

    def action_actualizar(self):
        exigir_el_dinero(self.env)
        self._cargar()
        return True

    def action_liquidar(self):
        """«Liquidar»: anota el efectivo que entrega, le paga lo que se le debe y deja el comprobante."""
        self.ensure_one()
        exigir_para_liquidar(self.env)
        # Dos toques (o volver atrás y tocar otra vez): el segundo espera, y lo contado ya se usó.
        self.env.cr.execute('UPDATE dcasa_chofer_estado SET write_date = write_date WHERE id = %s', [self.id])
        self.invalidate_recordset()
        moneda = self.env.company.currency_id
        if moneda.compare_amounts(self.efectivo_total, 0) > 0 and moneda.is_zero(self.efectivo_recibido):
            raise UserError(
                self.env._(
                    'Cuenta el efectivo y escribe cuánto te entregó %(chofer)s (tiene que entregar %(total)s).',
                    chofer=self.chofer_id.name,
                    total=moneda_txt(self.env, self.efectivo_total),
                )
            )
        # Lo que se cobró después de abrir la pantalla no se da por recibido: se liquida lo contado.
        liquidacion = self.chofer_id._liquidar(recibido=self.efectivo_recibido)
        self.efectivo_recibido = 0
        self._cargar()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Liquidación %s', liquidacion.name),
            'res_model': 'dcasa.chofer.liquidacion',
            'res_id': liquidacion.id,
            'view_mode': 'form',
            'target': 'current',
        }
