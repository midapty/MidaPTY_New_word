"""El libro de los motorizados (``dcasa_envio_zonas``) con su comprobante. El monto de cada paquete sale de ahí."""
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.addons.dcasa_envio_zonas.models import motorizado
from odoo.exceptions import UserError

from . import pago
from .frecuencia import ZONA, exigir_quien_paga


def inicio_del_dia(dia):
    """El instante (UTC, sin zona) en que empieza ese día en Panamá."""
    return pytz.timezone(ZONA).localize(datetime.combine(dia, time.min)).astimezone(pytz.utc).replace(tzinfo=None)


class EnvioMotorizado(models.Model):
    _inherit = 'dcasa.envio.motorizado'

    pago_id = fields.Many2one('dcasa.motorizado.pago', 'Comprobante', readonly=True, ondelete='restrict', index=True)
    # La ficha del motorizado es de Gerencia: contabilidad lo busca por su nombre.
    chofer_nombre = fields.Char(related='chofer_id.name', string='Nombre del motorizado')

    @api.model
    def _por_pagar(self, chofer, empresa):
        """Lo que ya se le puede pagar: sin lo que sigue en espera porque el cliente no ha pagado."""
        renglones = self._sin_pagar(chofer, empresa)
        return renglones - renglones._en_espera()

    @api.model
    def _sin_pagar(self, chofer, empresa):
        """Lo que se le debe por aquí. Un paquete cuyo envío está en «Envíos por pagar» se paga por allá."""
        renglones = self.sudo().search([('chofer_id', '=', chofer.id), ('company_id', '=', empresa.id),
                                        ('pagado_el', '=', False)], order='id')
        return renglones - renglones._por_otro_lado()

    def _de_entregas_sin_pagar(self):
        """Los «Entregado» y lo que los deshace, si no se han pagado. La visita sin entregar no entra."""
        return self.filtered(lambda r: r.tipo == 'entregado' or (
            r.tipo == 'deshecho' and r.anula_id.tipo == 'entregado' and not r.anula_id.pagado_el))

    def _en_espera(self):
        """Paquetes contra entrega cuyo cliente todavía no ha pagado: se le pagan al motorizado cuando pague."""
        candidatos = self._de_entregas_sin_pagar()
        deben = candidatos.order_id.filtered(lambda orden: orden._dcasa_falta_del_cliente())
        return candidatos.filtered(lambda r: r.order_id in deben)

    def _por_otro_lado(self):
        candidatos = self._de_entregas_sin_pagar()
        ventas = self.env['dcasa.envio.por.pagar'].sudo().search(
            [('orden_id', 'in', candidatos.order_id.ids)]).orden_id
        return candidatos.filtered(lambda r: r.order_id in ventas)

    def _hasta(self, corte):
        """Lo de ese corte. Lo que se deshizo se descuenta en cuanto se sabe, aunque el corte ya haya pasado."""
        limite = inicio_del_dia(corte + timedelta(days=1))
        return self.filtered(lambda r: r.create_date < limite or (
            r.anula_id and (r.anula_id.pagado_el or r.anula_id.create_date < limite)))

    def _sin_deshechos(self):
        """Sin los pares que se anulan entre sí."""
        return self.filtered(lambda r: r.anula_id not in self) - self.anula_id

    def _contar(self, tipo):
        return len(self._sin_deshechos().filtered(lambda r: r.tipo == tipo))

    def action_marcar_pagado(self):
        exigir_quien_paga(self.env)
        self.check_access('read')
        self.sudo()._exigir_cuenta_completa()
        resultado = super().action_marcar_pagado()
        self.sudo()._dar_comprobante()
        return resultado

    def _exigir_cuenta_completa(self):
        """Marcar unos renglones sueltos no puede dejar fuera un descuento ni pagar lo que va por otro lado."""
        if ajenos := self.filtered(lambda r: not r.pagado_el)._por_otro_lado():
            raise UserError(self.env._('Eso se paga por «Envíos por pagar», no por aquí: %s.',
                                       ', '.join(ajenos.mapped('display_name'))))
        en_espera = self.filtered(lambda r: not r.pagado_el)._en_espera()
        if en_espera and not self.env.user._dcasa_es_gerencia():
            raise UserError(self.env._(
                'El cliente todavía no ha pagado: %s. Registra ese pago primero; si hay que pagarle al motorizado de '
                'todos modos, lo hace Gerencia.', ', '.join(en_espera.mapped('display_name'))))
        for chofer, empresa in {(r.chofer_id, r.company_id) for r in self}:
            fuera = (self._sin_pagar(chofer, empresa) - self).filtered(
                lambda r: r.monto < 0 and (r.anula_id.pagado_el or r.anula_id in self))
            if fuera:
                raise UserError(self.env._('Falta descontarle: %s. Márcalo también.',
                                           ', '.join(fuera.mapped('display_name'))))

    def _dar_comprobante(self):
        Pago = self.env['dcasa.motorizado.pago'].with_context(**{pago.PERMISO: pago.ESCRIBIR})
        for (chofer, empresa), renglones in self.grouped(lambda r: (r.chofer_id, r.company_id)).items():
            comprobante = Pago.create({
                'chofer_id': chofer.id, 'company_id': empresa.id, 'monto': sum(renglones.mapped('monto')),
                'entregados': renglones._contar('entregado'), 'intentos': renglones._contar('intento'),
                'pagado_el': renglones[0].pagado_el, 'pagado_por': renglones[0].pagado_por.id})
            renglones.with_context(**{motorizado.PERMISO: motorizado.ESCRIBIR}).write({'pago_id': comprobante.id})
