"""Lo que ve el motorizado en su celular y el aviso a quien paga."""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_choferes_auto.models.chofer import moneda_txt
from odoo.addons.dcasa_envios.models.por_pagar import puede_pagar

from ..motor import cortes
from .frecuencia import ZONA
from .libro import inicio_del_dia

_logger = logging.getLogger(__name__)

AVISO = 'dcasa_pago_motorizados.actividad_pagar_motorizados'
MAX_PAGOS = 10
DIAS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')


class DcasaChofer(models.Model):
    _inherit = 'dcasa.chofer'

    def _debe_por_paquete(self):
        self.ensure_one()
        Libro = self.env['dcasa.envio.motorizado'].sudo()
        empresas = self.env.companies
        sin_pagar = [(r.entrega_id.name, r.create_date, r.monto)
                     for empresa in empresas for r in Libro._por_pagar(self, empresa)._sin_deshechos()]
        hechos = self.env['dcasa.motorizado.pago'].sudo().search(
            [('chofer_id', '=', self.id), ('company_id', 'in', empresas.ids)], limit=MAX_PAGOS)
        pagos = [(self.env._('Pago de la tienda'), pago.pagado_el, pago.monto) for pago in hechos]
        primero = fields.Date.context_today(self.with_context(tz=ZONA)).replace(day=1)
        del_mes = Libro.search([('chofer_id', '=', self.id), ('company_id', 'in', empresas.ids),
                                ('create_date', '>=', inicio_del_dia(primero))])
        del_mes -= del_mes._por_otro_lado()
        return sin_pagar, pagos, sum(del_mes.mapped('monto')), del_mes._contar('entregado')

    def _cuando_le_pagan(self):
        cada, cierra = self._motorizado_frecuencia()
        return {
            cortes.DIA: self.env._('La cuenta se cierra todos los días.'),
            cortes.SEMANA: self.env._('La cuenta se cierra cada semana, el %s.', DIAS[cierra]),
            cortes.QUINCENA: self.env._('La cuenta se cierra el 15 y el último día del mes.'),
            cortes.MES: self.env._('La cuenta se cierra el último día del mes.'),
        }[cada]

    @api.model
    def _cron_alertas(self):
        quedaron = super()._cron_alertas()
        try:
            with self.env.cr.savepoint():
                self._alerta_pagar_motorizados()
        except Exception:  # noqa: BLE001 - un aviso que falla no frena a los demás
            _logger.exception('Motorizados: no se pudo armar el aviso de a quién se le paga.')
        return quedaron

    @api.model
    def _alerta_pagar_motorizados(self):
        """A quién se le paga hoy y cuánto. Se pone al cerrar un corte y se quita solo al marcarlo pagado."""
        ficha = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        if not ficha:
            return 0
        lineas = [self.env._('%(quien)s: %(monto)s hasta el corte del %(corte)s.', quien=fila.chofer_id.name,
                             monto=moneda_txt(self.env, fila.monto), corte=fila.corte.strftime('%d/%m/%Y'))
                  for fila in self.env['dcasa.motorizado.corte'].sudo().search([]) if fila.monto > 0]
        internos = self.env['res.users'].sudo().search([('share', '=', False)])
        quienes = internos.filtered(lambda u: puede_pagar(u) and not u._brian_es_agente())
        return self._poner_o_quitar_alerta(ficha, AVISO, self.env._('Pagar a los motorizados'), lineas, quienes)
