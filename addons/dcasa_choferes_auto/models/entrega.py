"""La entrega del chofer y su enlace de repartidor se mueven juntos (un solo sitio manda: la entrega del chofer).

* El chofer **toma o recibe** una entrega → la salida de bodega queda con SU transportista: así el pedido sale en su
  enlace ``/repartidor/<secreto>`` y, si es contra entrega, puede cobrar desde ahí (``dcasa_cobro_entrega``).
* La **suelta** → la salida se libera, salvo que ya tenga efectivo anotado o un cobro con Yappy o tarjeta (entonces se
  queda con él: ese dinero tiene dueño).
* Pasar un pedido con efectivo anotado a OTRO chofer no se deja: primero se corrige el libro del efectivo.
* Un pedido contra entrega que Caja le asigna a un chofer (en el campo «Transportista» de la salida) nace como entrega
  tomada de ese chofer, así aparece en su lista, en su estado de cuenta y en las alertas (``picking.py``).
"""

import logging

from odoo import api, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

NO_SINCRONIZAR = 'dcasa_choferes_auto_no_sincronizar'


class DcasaChoferEntregaAuto(models.Model):
    _inherit = 'dcasa.chofer.entrega'

    def _transicion(self, a, de, *, chofer_de=None, chofer_a=None, **resto):
        if (
            a == 'tomada'
            and de == 'tomada'
            and chofer_de
            and chofer_a
            and chofer_de != chofer_a
            and not self.env.context.get(NO_SINCRONIZAR)
        ):
            self._exigir_sin_dinero_en_mano(chofer_de)
        resultado = super()._transicion(a, de, chofer_de=chofer_de, chofer_a=chofer_a, **resto)
        if not self.env.context.get(NO_SINCRONIZAR):
            self._seguir_con_el_transportista(a, de, chofer_de, chofer_a)
        return resultado

    def _dinero_en_mano(self):
        """Lo que impide cambiar de transportista a la salida: efectivo anotado o un cobro con Yappy o tarjeta."""
        self.ensure_one()
        picking = self.picking_id.sudo()
        orden = self.order_id.sudo()
        return picking._dcasa_efectivo_vivo() or orden._dcasa_cobro_en_curso() or orden._dcasa_cobro_con_dinero()

    def _exigir_sin_dinero_en_mano(self, chofer_de):
        self.ensure_one()
        if (
            self._dinero_en_mano()
            and self.picking_id.sudo().dcasa_transportista_id == chofer_de.sudo().transportista_id
        ):
            raise UserError(
                self.env._(
                    'El pedido %(pedido)s ya tiene efectivo o un cobro anotado con %(chofer)s. Primero corrige o '
                    'cierra '
                    'ese dinero (en el pedido, «Efectivo» o «Cobros del chofer») y luego pásalo a otro chofer.',
                    pedido=self.order_id.name,
                    chofer=chofer_de.name,
                )
            )

    def _seguir_con_el_transportista(self, a, de, chofer_de, chofer_a):
        """Alinea ``dcasa_transportista_id`` de la salida con el chofer de esta entrega."""
        self.ensure_one()
        picking = self.picking_id.sudo().with_context(**{NO_SINCRONIZAR: True})
        if a == 'tomada' and chofer_a:
            transportista = chofer_a.sudo().transportista_id
            if transportista and picking.dcasa_transportista_id != transportista:
                if picking._dcasa_efectivo_vivo():
                    _logger.warning(
                        'Choferes: %s ya tiene efectivo con otro transportista; no se cambia.', picking.name
                    )
                    return
                picking.write({'dcasa_transportista_id': transportista.id})
        elif a == 'disponible' and de == 'tomada' and chofer_de:
            transportista = chofer_de.sudo().transportista_id
            if transportista and picking.dcasa_transportista_id == transportista and not self._dinero_en_mano():
                picking.write({'dcasa_transportista_id': False})

    def _recibir_en_bodega(self, nota='', usuario=None):
        """El chofer que lo regresó deja de ser el transportista de la salida (si no tiene dinero anotado): ya no puede
        anotar ni cobrar nada de ese pedido."""
        self.ensure_one()
        entrega = self.sudo()
        chofer = entrega.regresa_chofer_id if entrega._regresa_a_la_tienda() else entrega.regresa_chofer_id.browse()
        resultado = super()._recibir_en_bodega(nota=nota, usuario=usuario)
        if chofer and entrega.estado == 'disponible':
            entrega._seguir_con_el_transportista('disponible', 'tomada', chofer, None)
        return resultado

    @api.model
    def _sincronizar_en_serio(self):
        resultado = super()._sincronizar_en_serio()
        self._asegurar_de_contra_entrega()
        return resultado

    @api.model
    def _asegurar_de_contra_entrega(self):
        """Los pedidos contra entrega que ya llevan el transportista de un chofer activo y no tienen su entrega, la
        reciben (tomada por ese chofer). Se repite sin dañar: también la corre el cron cada 5 minutos."""
        transportistas = (
            self.env['dcasa.chofer']
            .sudo()
            .search([('estado', '=', 'activo'), ('transportista_id', '!=', False)])
            .transportista_id
        )
        if not transportistas:
            return self.env['stock.picking']
        salidas = (
            self.env['stock.picking']
            .sudo()
            .search(
                [
                    ('dcasa_transportista_id', 'in', transportistas.ids),
                    ('picking_type_code', '=', 'outgoing'),
                    ('state', '!=', 'cancel'),
                    ('sale_id.dcasa_contra_entrega', '=', True),
                    ('sale_id.state', '=', 'sale'),
                    ('sale_id.dcasa_contra_entrega_por_confirmar', '=', False),
                ]
            )
        )
        con_entrega = set(self.sudo().search([('picking_id', 'in', salidas.ids)]).picking_id.ids)
        faltan = salidas.filtered(
            lambda s: s.id not in con_entrega and (s.state != 'done' or s.sale_id._dcasa_por_cobrar() > 0)
        )
        faltan._seguir_al_transportista()
        return faltan
