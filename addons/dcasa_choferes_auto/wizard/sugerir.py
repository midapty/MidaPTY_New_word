"""«Asignar entregas»: el sistema propone quién lleva cada entrega lista (por zona y por carga) y la persona la acepta
con un clic. Cada fila se puede cambiar o quitar antes de aceptar.

Entran dos clases de entregas:

* las **disponibles** de ``dcasa_choferes`` (pedido pagado y salida lista): se asignan como siempre (``_asignar``);
* los pedidos **contra entrega** listos en bodega que todavía no tienen transportista: se les pone el enlace del chofer
  (y de ahí nace su entrega tomada, ``models/picking.py``).

La regla de reparto está en ``motor/sugerir.py`` (Python puro, con sus pruebas).
"""

import logging

from odoo import api, fields, models
from odoo.addons.dcasa_choferes.models.entrega import exigir_asignador
from odoo.exceptions import UserError

from ..motor import sugerir

_logger = logging.getLogger(__name__)


class DcasaChoferSugerencia(models.TransientModel):
    _name = 'dcasa.chofer.sugerencia'
    _description = 'Asignar entregas: la sugerencia'

    def _compute_display_name(self):
        for registro in self:
            registro.display_name = self.env._('Asignar entregas')

    linea_ids = fields.One2many('dcasa.chofer.sugerencia.linea', 'sugerencia_id', 'Entregas')
    resumen = fields.Text('Resumen', readonly=True)
    hay_choferes = fields.Boolean(readonly=True)

    # ------------------------------------------------------------------------
    # Armar la sugerencia
    # ------------------------------------------------------------------------

    @api.model
    def _candidatas(self):
        """Lo que se puede asignar hoy: ``[{'id', 'kind', 'registro', 'nombre', 'zona', 'km'}]``."""
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        Entrega._sincronizar_si_hace_falta()
        candidatas = []
        for entrega in Entrega.search([('estado', '=', 'disponible')]):
            candidatas.append(
                {
                    'id': f'e{entrega.id}',
                    'kind': 'entrega',
                    'registro': entrega,
                    'nombre': entrega.name,
                    'zona': entrega._zona_txt(),
                    'km': entrega._km_valor(),
                }
            )
        salidas = (
            self.env['stock.picking']
            .sudo()
            .search(
                [
                    ('picking_type_code', '=', 'outgoing'),
                    ('state', '=', 'assigned'),
                    ('dcasa_transportista_id', '=', False),
                    ('sale_id.dcasa_contra_entrega', '=', True),
                    ('sale_id.state', '=', 'sale'),
                    ('sale_id.dcasa_contra_entrega_por_confirmar', '=', False),
                ]
            )
        )
        con_fila = set(Entrega.search([('picking_id', 'in', salidas.ids)]).picking_id.ids)
        for salida in salidas.filtered(lambda s: s.id not in con_fila):
            destino = salida.sale_id.partner_shipping_id or salida.sale_id.partner_id
            candidatas.append(
                {
                    'id': f's{salida.id}',
                    'kind': 'salida',
                    'registro': salida,
                    'nombre': salida.sale_id.name,
                    'zona': destino._dcasa_ubic_donde() or destino.city or '',
                    'km': destino.dcasa_ubic_lugar_id.km or 0.0,
                }
            )
        return candidatas

    @api.model
    def _choferes_para_asignar(self):
        choferes = (
            self.env['dcasa.chofer']
            .sudo()
            .search([('estado', '=', 'activo'), ('transportista_id', '!=', False)], order='name, id')
        )
        tope = self.env['dcasa.chofer.ajustes']._tope_pedidos_vigente()
        return choferes, [{'id': c.id, 'zonas': c.zonas or '', 'carga': c.tomadas, 'tope': tope} for c in choferes]

    @api.model
    def default_get(self, campos):
        valores = super().default_get(campos)
        if (
            not self.env.su
            and not self.env.user.has_group('dcasa_base.group_gerencia')
            and not self.env.user.has_group('base.group_system')
            and not self.env.user.has_group('dcasa_zona_ataque.group_za_persona')
        ):
            return valores
        valores.update(self._armar())
        return valores

    @api.model
    def _armar(self):
        candidatas = self._candidatas()
        choferes, datos = self._choferes_para_asignar()
        asignadas, sin = sugerir.sugerir([{'id': c['id'], 'zona': c['zona'], 'km': c['km']} for c in candidatas], datos)
        por_id = {c['id']: c for c in candidatas}
        lineas = []
        for a in asignadas:
            c = por_id[a['entrega']]
            lineas.append(
                (
                    0,
                    0,
                    {
                        'clave': c['id'],
                        'kind': c['kind'],
                        'nombre': c['nombre'],
                        'zona': c['zona'],
                        'km': c['km'],
                        'chofer_id': a['chofer'],
                        'motivo': sugerir.MOTIVOS[a['motivo']],
                        'incluir': True,
                    },
                )
            )
        for s in sin:
            c = por_id[s['entrega']]
            lineas.append(
                (
                    0,
                    0,
                    {
                        'clave': c['id'],
                        'kind': c['kind'],
                        'nombre': c['nombre'],
                        'zona': c['zona'],
                        'km': c['km'],
                        'chofer_id': False,
                        'motivo': sugerir.NO_SE_ASIGNO[s['razon']],
                        'incluir': False,
                    },
                )
            )
        if not candidatas:
            resumen = self.env._('No hay entregas listas para asignar ahora.')
        elif not choferes:
            resumen = self.env._('No hay choferes activos con su enlace: da de alta uno en Envíos › Choferes.')
        else:
            resumen = self.env._(
                '%(n)s entregas listas y %(c)s choferes activos. Revisa y toca «Asignar todo».',
                n=len(candidatas),
                c=len(choferes),
            )
        return {'linea_ids': lineas, 'resumen': resumen, 'hay_choferes': bool(choferes)}

    def action_recalcular(self):
        exigir_asignador(self.env)
        self.ensure_one()
        valores = self._armar()
        self.linea_ids.unlink()
        self.write(valores)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Asignar entregas'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # ------------------------------------------------------------------------
    # Aceptar
    # ------------------------------------------------------------------------

    def action_asignar(self):
        """Asigna las filas marcadas. Una que ya cambió (otro chofer la tomó, la cancelaron) no frena a las demás."""
        exigir_asignador(self.env)
        self.ensure_one()
        hechas, fallidas = 0, []
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        for linea in self.linea_ids.filtered(lambda ln: ln.incluir and ln.chofer_id):
            try:
                with self.env.cr.savepoint():
                    linea._asignar_a(Entrega)
                hechas += 1
            except UserError as error:
                fallidas.append(f'{linea.nombre}: {error.args[0]}')
        if not hechas and not fallidas:
            raise UserError(self.env._('No hay nada marcado para asignar.'))
        mensaje = self.env._('Asigné %s entregas.', hechas)
        if fallidas:
            mensaje += ' ' + self.env._('No pude con %(n)s: %(detalle)s', n=len(fallidas), detalle=' | '.join(fallidas))
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('Entregas asignadas'),
                'message': mensaje,
                'sticky': bool(fallidas),
                'type': 'warning' if fallidas else 'success',
                'next': {
                    'type': 'ir.actions.act_window',
                    'res_model': 'dcasa.chofer.entrega',
                    'view_mode': 'list,form',
                    'name': self.env._('Entregas de los choferes'),
                    'views': [(False, 'list'), (False, 'form')],
                },
            },
        }


class DcasaChoferSugerenciaLinea(models.TransientModel):
    _name = 'dcasa.chofer.sugerencia.linea'
    _description = 'Una entrega de la sugerencia'
    _order = 'km, id'

    sugerencia_id = fields.Many2one('dcasa.chofer.sugerencia', required=True, ondelete='cascade')
    clave = fields.Char(readonly=True)
    kind = fields.Selection([('entrega', 'Entrega'), ('salida', 'Contra entrega')], readonly=True)
    nombre = fields.Char('Pedido', readonly=True)
    zona = fields.Char('Zona', readonly=True)
    km = fields.Float('Km', readonly=True)
    chofer_id = fields.Many2one(
        'dcasa.chofer', 'Chofer', domain=[('estado', '=', 'activo'), ('transportista_id', '!=', False)]
    )
    motivo = fields.Char('Por qué', readonly=True)
    incluir = fields.Boolean('Asignar', default=True)

    def _asignar_a(self, Entrega):
        self.ensure_one()
        clave = self.clave or ''
        if clave[:1] not in ('e', 's') or not clave[1:].isdigit():
            raise UserError(self.env._('Esta fila perdió sus datos. Vuelve a calcular con «Volver a calcular».'))
        numero = int(clave[1:])
        if clave[0] == 'e':
            entrega = Entrega.browse(numero).exists()
            if not entrega:
                raise UserError(self.env._('Esa entrega ya no existe: vuelve a calcular.'))
            if entrega.estado != 'disponible':
                raise UserError(self.env._('Esa entrega ya cambió: vuelve a calcular.'))
            entrega._asignar(self.chofer_id, self.env._('Asignación sugerida.'))
            return
        salida = self.env['stock.picking'].sudo().browse(numero).exists()
        if not salida or salida.dcasa_transportista_id or salida.state != 'assigned':
            raise UserError(self.env._('Ese pedido ya cambió: vuelve a calcular.'))
        salida.write({'dcasa_transportista_id': self.chofer_id.sudo().transportista_id.id})
        if not Entrega.search_count([('picking_id', '=', salida.id), ('chofer_id', '=', self.chofer_id.id)]):
            raise UserError(self.env._('No pude dejarlo en la lista del chofer.'))
