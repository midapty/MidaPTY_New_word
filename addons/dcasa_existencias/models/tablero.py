"""El Inicio de Gerencia avisa cuando las mermas del mes pasan del tope (F6: 0.5 % de lo comprado)."""
from odoo import api, fields, models

from .bitacora import GRUPO_AJUSTA


class DcasaTablero(models.AbstractModel):
    _inherit = 'dcasa.tablero'

    @api.model
    def _dcasa_inventario_sin_empezar(self):
        """Todavía no hay ninguna existencia ni movimiento en bodega: el inventario aún no se ha hecho."""
        Quant = self.env['stock.quant'].sudo()
        if Quant.search_count([('location_id.usage', '=', 'internal'), ('quantity', '!=', 0)], limit=1):
            return False
        return not self.env['stock.move'].sudo().search_count([('state', '=', 'done')], limit=1)

    def _atencion(self, datos, hoy):
        resultado = super()._atencion(datos, hoy)
        if self.env.user.has_group(GRUPO_AJUSTA) and self._dcasa_inventario_sin_empezar():
            # El primer día «711 se agotan» y «711 sin costo» son ciertos pero asustan y tapan lo importante: se
            # cambian por UN solo estado con su botón (sin duplicar).
            claves = ('stock_bajo', 'productos_sin_costo', 'inventario_sin_empezar')
            datos['atencion'][:] = [a for a in datos['atencion'] if a['clave'] not in claves]
            datos['atencion'].insert(0, {
                'clave': 'inventario_sin_empezar', 'icono': 'fa-clipboard', 'cuenta': 0,
                'texto': self.env._('Aún sin inventario: empieza aquí'),
                'boton': self.env._('Hacer inventario'),
                'accion_xml': 'dcasa_existencias.accion_hacer_inventario',
                'accion': {'name': self.env._('Hacer inventario'), 'res_model': 'dcasa.conteo', 'domain': [],
                           'vista': 'list'},
            })
        if not self.env.user.has_group(GRUPO_AJUSTA):
            return resultado
        resumen = self.env['stock.scrap']._dcasa_resumen_mes(self.env.company, hoy or fields.Date.context_today(self))
        if resumen['pasa']:
            datos['atencion'].append({
                'clave': 'mermas_tope', 'icono': 'fa-exclamation-triangle', 'cuenta': resumen['cantidad'],
                'texto': self.env._('Las mermas del mes (%(total)s) pasan del %(tope)s %% de lo comprado',
                                    total=f'${resumen["total"]:,.2f}', tope=f'{resumen["tope"]:g}'),
                'accion': {'name': self.env._('Mermas del mes'), 'res_model': 'stock.scrap',
                           'domain': self.env['stock.scrap']._dcasa_dominio_mes(self.env.company, resumen['mes']),
                           'vista': 'list', 'vista_lista': self.env.ref('dcasa_existencias.merma_list').id},
            })
        return resultado
