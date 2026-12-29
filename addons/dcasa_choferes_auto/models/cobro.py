"""Cuando el chofer cobra con Yappy o tarjeta desde el QR, la entrega queda hecha sola y el QR se cierra."""

import logging
from datetime import timedelta

from odoo import fields, models
from odoo.addons.dcasa_cobro_entrega.models.cobro import METODOS
from odoo.addons.dcasa_ubicacion.models.entrega import DIAS_MAXIMOS

_logger = logging.getLogger(__name__)

# Después de entregar y cobrar todo, el QR sigue abierto este rato (el chofer aún ve su pantalla de «Pagado» y la
# puede recargar); pasado el rato, quien tenga el papel ya no ve nombre, teléfono ni dirección. Es un punto de partida.
HORAS_QR_TRAS_ENTREGAR = 1


class CobroEntregaChofer(models.Model):
    _inherit = 'dcasa.cobro.entrega'

    def _cerrar_pagado(self):
        resultado = super()._cerrar_pagado()
        self._dar_por_entregada_del_chofer()
        return resultado

    def _dar_por_entregada_del_chofer(self):
        """Pagó en la puerta: la entrega del chofer (el de ESE enlace) pasa a «Entregada», con su línea en el libro. Si
        el enlace no es de un chofer, o no hay entrega, no hace nada. Nunca hace fallar el cobro. No valida la salida de
        bodega: eso lo sigue haciendo Bodega (la entrega queda en «Esperando» en la liquidación hasta entonces)."""
        Chofer = self.env['dcasa.chofer'].sudo()
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        for cobro in self.sudo():
            try:
                with self.env.cr.savepoint():
                    chofer = Chofer.search([('transportista_id', '=', cobro.transportista_id.id)], limit=1)
                    salida = cobro.picking_id
                    if not (chofer and salida and chofer.estado == 'activo'):
                        continue
                    salida._seguir_al_transportista()
                    if Entrega.search_count(
                        [('order_id', '=', cobro.order_id.id), ('chofer_id', '=', chofer.id), ('estado', '=', 'tomada')]
                    ) > 1:
                        continue  # lleva el pedido en dos viajes: él dice cuál entregó
                    entrega = Entrega.search([('picking_id', '=', salida.id)], limit=1)
                    if entrega and entrega.estado == 'tomada' and entrega.chofer_id == chofer:
                        entrega._marcar(
                            chofer,
                            'entregada',
                            nota=self.env._(
                                'Cobrado con %s en la puerta: se dio por entregado.', dict(METODOS)[cobro.metodo]
                            ),
                        )
            except Exception:  # noqa: BLE001 - el cobro ya está pagado: esto no lo puede tumbar
                _logger.exception('Choferes: no pude dar por entregado el cobro %s.', cobro.id)


class UbicacionEntregaChofer(models.Model):
    _inherit = 'dcasa.ubicacion.entrega'

    def _abierta(self):
        abierta = super()._abierta()
        orden = self.sudo().order_id
        if not abierta:
            # Bodega la validó hace días, pero el chofer todavía la lleva y falta cobrarla: la necesita para cobrar.
            return bool(
                orden.dcasa_contra_entrega
                and orden.state == 'sale'
                and orden.date_order
                and orden.date_order > fields.Datetime.now() - timedelta(days=DIAS_MAXIMOS)
                and orden._dcasa_por_cobrar() > 0
                and self.env['dcasa.chofer.entrega']
                .sudo()
                .search_count([('order_id', '=', orden.id), ('estado', '=', 'tomada')], limit=1)
            )
        entrega = (
            self.env['dcasa.chofer.entrega']
            .sudo()
            .search([('order_id', '=', orden.id), ('estado', '=', 'entregada')], limit=1)
        )
        if (
            entrega
            and entrega.cerrada_el
            and entrega.cerrada_el < fields.Datetime.now() - timedelta(hours=HORAS_QR_TRAS_ENTREGAR)
            and orden.currency_id.compare_amounts(orden._dcasa_por_cobrar(), 0) <= 0
        ):
            return False  # entregado y pagado completo: el papel ya no sirve para ver la casa del cliente
        return True
