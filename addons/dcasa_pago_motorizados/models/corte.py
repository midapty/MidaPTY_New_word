"""Lo que se le debe a cada motorizado hoy: una fila por motorizado, partida en «hasta el corte» y «después del corte».

Es una vista: nada se guarda por período. Por eso cambiar la frecuencia solo mueve la fecha del corte; lo pagado sigue
pagado y lo que quedó sin pagar de cortes anteriores sale en el corte de hoy.
"""
from odoo import api, fields, models, tools
from odoo.exceptions import UserError

from ..motor import cortes
from . import pago
from .frecuencia import ZONA, exigir_quien_paga

CAMBIO = 'La cuenta cambió desde que abriste la ventana: ciérrala y vuelve a mirar. No marqué nada como pagado.'
HASTA = [('corte', 'Lo que se le debe hasta el corte'), ('todo', 'Todo lo que lleva hasta ahora')]


class MotorizadoCorte(models.Model):
    _name = 'dcasa.motorizado.corte'
    _description = 'Lo que se le debe a un motorizado'
    _auto = False
    _order = 'chofer_id'
    _rec_name = 'chofer_id'
    _depends = {'dcasa.envio.motorizado': ['chofer_id', 'company_id', 'pagado_el']}

    chofer_id = fields.Many2one('dcasa.chofer', 'Motorizado', readonly=True)
    chofer_nombre = fields.Char(related='chofer_id.name', string='Nombre del motorizado')
    company_id = fields.Many2one('res.company', 'Empresa', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cada = fields.Selection(cortes.FRECUENCIAS, 'Se le paga', compute='_compute_cuenta')
    corte = fields.Date('Corte', compute='_compute_cuenta')
    proximo = fields.Date('Próximo corte', compute='_compute_cuenta')
    entregados = fields.Integer('Entregados', compute='_compute_cuenta')
    intentos = fields.Integer('No pudo entregar', compute='_compute_cuenta')
    monto = fields.Monetary('Hasta el corte', compute='_compute_cuenta')
    monto_despues = fields.Monetary('Después del corte', compute='_compute_cuenta')
    monto_todo = fields.Monetary('Todo', compute='_compute_cuenta')
    efectivo = fields.Monetary('Efectivo por entregar', compute='_compute_cuenta',
                               help='Lo que cobró en la puerta y todavía no entregó. No se descuenta aquí.')
    en_espera = fields.Integer('En espera: el cliente no ha pagado', compute='_compute_cuenta',
                               help='Paquetes entregados que el cliente todavía debe. Entran aquí cuando se registre '
                                    'su pago.')
    por_otro_lado = fields.Integer('Van por «Envíos por pagar»', compute='_compute_cuenta')

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE VIEW {self._table} AS (
                SELECT MIN(id) AS id, chofer_id, company_id
                  FROM dcasa_envio_motorizado
                 WHERE pagado_el IS NULL
              GROUP BY chofer_id, company_id)""")

    @api.model
    def _hoy(self):
        return fields.Date.context_today(self.with_context(tz=ZONA))

    @api.depends('chofer_id', 'company_id')
    def _compute_cuenta(self):
        Libro = self.env['dcasa.envio.motorizado'].sudo()
        hoy = self._hoy()
        for fila in self:
            chofer = fila.chofer_id.sudo()
            cada, cierra = chofer._motorizado_frecuencia()
            corte = cortes.ultimo_corte(hoy, cada, cierra)
            todos = Libro._sin_pagar(chofer, fila.company_id)
            espera = todos._en_espera()
            renglones = todos - espera
            al_corte = renglones._hasta(corte)
            pendiente = chofer.with_company(fila.company_id)._cuenta_pendiente()
            fila.update({
                'cada': cada, 'corte': corte, 'proximo': cortes.proximo_corte(hoy, cada, cierra),
                'entregados': al_corte._contar('entregado'), 'intentos': al_corte._contar('intento'),
                'monto': sum(al_corte.mapped('monto')), 'monto_todo': sum(renglones.mapped('monto')),
                'monto_despues': sum((renglones - al_corte).mapped('monto')),
                'efectivo': sum(i['monto'] for i in pendiente['efectivo']),
                'en_espera': espera._contar('entregado'),
                'por_otro_lado': Libro.search_count([
                    ('chofer_id', '=', chofer.id), ('company_id', '=', fila.company_id.id),
                    ('pagado_el', '=', False)]) - len(todos)})

    def action_pagar(self):
        """Abre la ventana con lo que la persona va a confirmar. La ventana es la que marca pagado."""
        self.ensure_one()
        exigir_quien_paga(self.env)
        self.check_access('read')
        renglones = self.env['dcasa.envio.motorizado']._por_pagar(self.chofer_id, self.company_id)
        al_corte = renglones._hasta(self.corte)
        if self.monto_todo <= 0 and self.monto <= 0:
            raise UserError(self.env._('No hay nada que pagarle. Si quedó debiendo, se descuenta del próximo pago.'))
        ventana = self.env['dcasa.motorizado.pagar'].create({
            'chofer_id': self.chofer_id.id, 'company_id': self.company_id.id, 'corte': self.corte,
            'corte_ids': al_corte.ids, 'todo_ids': renglones.ids, 'efectivo': self.efectivo,
            'hasta': 'corte' if self.monto > 0 else 'todo'})
        return {'type': 'ir.actions.act_window', 'name': self.env._('Marcar pagado'), 'res_model': ventana._name,
                'res_id': ventana.id, 'view_mode': 'form', 'target': 'new'}

    def action_ver_paquetes(self):
        self.ensure_one()
        self.check_access('read')
        return {'type': 'ir.actions.act_window', 'name': self.env._('Paquetes sin pagar'),
                'res_model': 'dcasa.envio.motorizado', 'view_mode': 'list',
                'domain': [('chofer_id', '=', self.chofer_id.id), ('company_id', '=', self.company_id.id),
                           ('pagado_el', '=', False)]}

    def action_frecuencia(self):
        self.ensure_one()
        exigir_quien_paga(self.env)
        return {'type': 'ir.actions.act_window', 'name': self.env._('Cada cuánto se le paga'),
                'res_model': 'dcasa.motorizado.frecuencia', 'view_mode': 'form', 'target': 'new',
                'context': {'default_chofer_id': self.chofer_id.id}}


class MotorizadoPagar(models.TransientModel):
    """La ventana guarda los renglones que la persona vio. Al confirmar se marcan esos y ningún otro: lo que se entregue
    mientras tanto queda para después, y si algo de lo visto se pagó o se deshizo, no se marca nada."""
    _name = 'dcasa.motorizado.pagar'
    _description = 'Marcar pagado a un motorizado'

    chofer_id = fields.Many2one('dcasa.chofer', 'Motorizado', required=True, readonly=True, ondelete='cascade')
    company_id = fields.Many2one('res.company', 'Empresa', required=True, readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    corte = fields.Date('Corte', required=True, readonly=True)
    corte_ids = fields.Many2many('dcasa.envio.motorizado', 'dcasa_motorizado_pagar_corte_rel', readonly=True,
                                 string='Paquetes del corte')
    todo_ids = fields.Many2many('dcasa.envio.motorizado', 'dcasa_motorizado_pagar_todo_rel', readonly=True,
                                string='Todos los paquetes')
    hasta = fields.Selection(HASTA, 'Qué se le paga', required=True, default='corte')
    monto = fields.Monetary('Se le paga', compute='_compute_monto')
    entregados = fields.Integer('Entregados', compute='_compute_monto')
    intentos = fields.Integer('No pudo entregar', compute='_compute_monto')
    efectivo = fields.Monetary('Efectivo por entregar', readonly=True)
    nota = fields.Char('Nota', help='Por ejemplo, el número de la transferencia.')

    def _compute_display_name(self):
        for ventana in self:
            ventana.display_name = self.env._('Marcar pagado')

    def _vistos(self):
        self.ensure_one()
        ventana = self.sudo()
        return (ventana.corte_ids if self.hasta == 'corte' else ventana.todo_ids)._origin

    @api.depends('hasta', 'corte_ids', 'todo_ids')
    def _compute_monto(self):
        for ventana in self:
            vistos = ventana._vistos()
            ventana.update({'monto': sum(vistos.mapped('monto')), 'entregados': vistos._contar('entregado'),
                            'intentos': vistos._contar('intento')})

    def action_pagar(self):
        self.ensure_one()
        exigir_quien_paga(self.env)
        self.company_id.check_access('read')
        vistos = self._vistos()
        ahora = self.env['dcasa.envio.motorizado']._por_pagar(self.chofer_id, self.company_id)
        nuevos = ahora - vistos
        if self.hasta == 'corte':
            nuevos = nuevos._hasta(self.corte)
        if not vistos or vistos - ahora or any(r.monto < 0 for r in nuevos):
            raise UserError(self.env._(CAMBIO))
        if self.currency_id.compare_amounts(self.monto, 0) <= 0:
            raise UserError(self.env._('No hay nada que pagarle. Si quedó debiendo, se descuenta del próximo pago.'))
        vistos.sudo(False).action_marcar_pagado()
        vistos.pago_id.with_context(**{pago.PERMISO: pago.ESCRIBIR}).write(
            {'corte': self.corte if self.hasta == 'corte' else False, 'nota': self.nota})
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
