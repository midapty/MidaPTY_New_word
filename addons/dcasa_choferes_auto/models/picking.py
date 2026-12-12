"""Lo que Caja hace en la salida (poner un transportista) se refleja en la entrega del chofer."""

import logging

from odoo import models

from .entrega import NO_SINCRONIZAR

_logger = logging.getLogger(__name__)


class StockPickingChoferAuto(models.Model):
    _inherit = 'stock.picking'

    def write(self, vals):
        resultado = super().write(vals)
        if 'dcasa_transportista_id' in vals and not self.env.context.get(NO_SINCRONIZAR):
            self.filtered(lambda p: p.picking_type_code == 'outgoing')._seguir_al_transportista()
        return resultado

    def _seguir_al_transportista(self):
        """Si el transportista de la salida es el enlace de un chofer activo, el pedido contra entrega pasa a ser su
        entrega tomada; si se lo quitaron o se lo dieron a otro, el chofer lo suelta. Nunca hace fallar a quien
        escribe: un fallo se revierte solo para esa salida y queda en el registro."""
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        Chofer = self.env['dcasa.chofer'].sudo()
        for salida in self.sudo():
            try:
                with self.env.cr.savepoint():
                    transportista = salida.dcasa_transportista_id
                    chofer = (
                        Chofer.search([('transportista_id', '=', transportista.id)], limit=1)
                        if transportista
                        else Chofer
                    )
                    entrega = Entrega.search([('picking_id', '=', salida.id)], limit=1)
                    if chofer and chofer.estado == 'activo':
                        salida._dar_al_chofer(Entrega, entrega, chofer)
                    elif entrega and entrega.estado == 'tomada' and entrega.chofer_id.transportista_id != transportista:
                        entrega.with_context(**{NO_SINCRONIZAR: True})._soltar(
                            self.env._('Se le quitó el pedido al chofer desde la salida de bodega.'), origen='sistema'
                        )
            except Exception:  # noqa: BLE001 - no se tumba lo que hizo Caja
                _logger.exception('Choferes: no se pudo seguir al transportista de %s.', salida.name)

    def _dar_al_chofer(self, Entrega, entrega, chofer):
        self.ensure_one()
        orden = self.sale_id.sudo()
        if not entrega:
            if not (
                orden
                and orden.dcasa_contra_entrega
                and orden.state == 'sale'
                and not orden.dcasa_contra_entrega_por_confirmar
            ):
                return  # un pedido pagado sigue su camino de siempre (lo toma o se lo asignan)
            entrega = Entrega._crear_de(self)
        if entrega.estado == 'pendiente':
            entrega._transicion('disponible', 'pendiente', tipo='ofrece', origen='sistema')
        if entrega.estado in ('disponible', 'tomada') and entrega.chofer_id != chofer:
            usuario = self.env.user if not self.env.su else self.env['res.users']
            entrega.with_context(**{NO_SINCRONIZAR: True})._transicion(
                'tomada',
                entrega.estado,
                tipo='asigna',
                origen='sistema',
                chofer_de=entrega.chofer_id,
                chofer_a=chofer,
                usuario=usuario or None,
                nota=self.env._('Se le asignó desde la salida de bodega (transportista).'),
                aviso=self.env._('Esta entrega cambió mientras se asignaba: vuelve a mirarla.'),
            )


class SaleOrderChoferAuto(models.Model):
    _inherit = 'sale.order'

    def _dcasa_dar_por_confirmada(self):
        resultado = super()._dcasa_dar_por_confirmada()
        # Caja pudo asignar al chofer antes de confirmar el pedido: ahora sí sale en su lista.
        self.sudo().picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.dcasa_transportista_id
        )._seguir_al_transportista()
        return resultado
