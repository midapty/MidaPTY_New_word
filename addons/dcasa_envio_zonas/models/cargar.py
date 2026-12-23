"""Pegar la lista de tarifas de un servicio: una por renglón, «Provincia; Lugar; Precio; 3 días; Estado»."""
import re

from odoo import api, fields, models
from odoo.exceptions import UserError

from .tarifa import ESTADOS, ORIGENES, SERVICIOS, normal

PRECIO = re.compile(r'^(?:B/\.|US\$|\$)?\s*(\d{1,4}(?:[.,]\d{1,2})?)$')
DIAS = re.compile(r'^(\d{1,2}) d[ií]as?$', re.IGNORECASE)
PALABRAS = {normal(nombre): estado for estado, nombre in ESTADOS}


class EnvioZonaCargar(models.TransientModel):
    _name = 'dcasa.envio.zona.cargar'
    _description = 'Pegar tarifas de envío por provincia'

    servicio = fields.Selection(SERVICIOS, 'Quién lo lleva', required=True, default='mensajeria')
    origen = fields.Selection(ORIGENES, 'Sale de', required=True, default='colon')
    texto = fields.Text('La lista', required=True)

    def _compute_display_name(self):
        self.display_name = self.env._('Pegar una lista de tarifas')

    @api.model
    def _leer(self, texto):
        """``[(provincia, lugar, precio, estado, dias)]`` de la lista, o un aviso con los renglones que no sirven."""
        provincias = {normal(p.name): p for p in self.env['website']._dcasa_zonas_provincias()}
        filas, malos = {}, []
        for numero, renglon in enumerate((texto or '').splitlines(), start=1):
            if not renglon.strip():
                continue
            partes = [p.strip() for p in re.split(r'[;\t]', renglon)]
            provincia = provincias.get(normal(partes[0]))
            estado = PALABRAS.get(normal(partes[-1]))       # «por confirmar», «sin cobertura»; sin nada, se ofrece
            if estado:
                partes = partes[:-1] + ([''] if estado == 'no' and len(partes) == 3 else [])
            tarda = DIAS.match(partes[-1])
            if tarda:
                partes = partes[:-1]
            precio = PRECIO.match(partes[-1]) if len(partes) in (2, 3) else None
            monto = float(precio.group(1).replace(',', '.')) if precio else 0.0
            distrito = partes[1] if len(partes) == 3 else ''
            llave = (provincia, normal(distrito))
            if not provincia or llave in filas or (monto <= 0 and (estado != 'no' or partes[-1])):
                malos.append(f'{numero}: {renglon.strip()[:80]}')
                continue
            filas[llave] = (provincia, distrito, monto, estado or 'si', int(tarda.group(1)) if tarda else 0)
        if malos:
            raise UserError(self.env._('No se cargó nada. Revisa estos renglones (provincia que no existe, precio que '
                                       'no sirve o lugar repetido):\n%s', '\n'.join(malos[:20])))
        return list(filas.values())

    def action_cargar(self):
        """Actualiza las tarifas que ya existen y agrega las nuevas; las que no vienen en la lista se quedan."""
        self.ensure_one()
        Tarifa = self.env['dcasa.envio.zona.tarifa']
        Tarifa.check_access('write')
        origen = 'todos' if self.servicio == 'propio' else self.origen
        for provincia, distrito, precio, estado, dias in self._leer(self.texto):
            actual = Tarifa.search([('servicio', '=', self.servicio), ('origen', '=', origen),
                                    ('state_id', '=', provincia.id),
                                    ('distrito_llave', '=', normal(distrito))], limit=1)
            if actual:
                actual.write({'precio': precio, 'estado': estado, 'dias': dias})
            else:
                Tarifa.create({'servicio': self.servicio, 'origen': origen, 'state_id': provincia.id,
                               'distrito': distrito, 'precio': precio, 'estado': estado, 'dias': dias})
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_envio_zonas.accion_tarifas')
