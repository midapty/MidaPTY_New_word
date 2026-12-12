from odoo import api, models


class DcasaCierreMes(models.Model):
    _inherit = 'dcasa.cierre.mes'

    @api.model
    def _chequeo(self, inicio, fin, company=None):
        pasos = super()._chequeo(inicio, fin, company)
        company = company or self.env.company
        if not self.env.user.has_group('account.group_account_user') and not self.env.su:
            return pasos
        lineas = self.env['dcasa.cuadre']._cuadre(inicio, fin, company)
        mal = [ln for ln in lineas if not ln['ok']]
        pasos.append({
            'codigo': 'cuadre', 'nombre': 'Ventas, caja, clientes y choferes cuadran entre sí', 'bloquea': False,
            'detalle': ('Todo cuadra (%s revisiones)' % len(lineas)) if not mal else
                       'No cuadra: ' + '; '.join(f"{ln['nombre']} ({ln['dif']:+.2f})" for ln in mal),
            'estado': 'aviso' if mal else 'listo', 'modelo': False, 'dominio': [],
        })
        return pasos
