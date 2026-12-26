"""Pegar la lista de tarifas de un servicio: una por renglón, «Provincia; Lugar; Precio; 3 días; Estado». El
reparto propio puede llevar además «por viaje» y «pago 4.50» (lo del motorizado)."""
import re

from odoo import api, fields, models
from odoo.exceptions import UserError

from .tarifa import ESTADOS, ORIGENES, SERVICIOS, normal

PRECIO = re.compile(r'^(?:B/\.|US\$|\$)?\s*(\d{1,4}(?:[.,]\d{1,2})?)$')
DIAS = re.compile(r'^(\d{1,2}) d[ií]as?$', re.IGNORECASE)
PAGO = re.compile(r'^pago (.+)$', re.IGNORECASE)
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
        """``[(provincia, lugar, valores)]`` de la lista, o un aviso con los renglones que no sirven."""
        provincias = {normal(p.name): p for p in self.env['website']._dcasa_zonas_provincias()}
        filas, malos = {}, []
        for numero, renglon in enumerate((texto or '').splitlines(), start=1):
            if not renglon.strip():
                continue
            partes = [p.strip() for p in re.split(r'[;\t]', renglon)]
            viaje = 'por viaje' in map(normal, partes)
            pagos = [p for p in partes if PAGO.match(p)]
            partes = [p for p in partes if normal(p) != 'por viaje' and p not in pagos]
            pago = PRECIO.match(PAGO.match(pagos[0]).group(1).strip()) if len(pagos) == 1 else None
            provincia = provincias.get(normal(partes[0]))
            estado = PALABRAS.get(normal(partes[-1]))       # «por confirmar», «sin cobertura»; sin nada, se ofrece
            if estado:
                partes = partes[:-1]
                ultima = partes[-1] if partes else ''
                if estado == 'no' and ultima and not PRECIO.match(ultima) and not DIAS.match(ultima):
                    partes.append('')       # «Provincia; sin cobertura» o «Provincia; Lugar; sin cobertura»
            tarda = DIAS.match(partes[-1]) if partes else None
            if tarda:
                partes = partes[:-1]
            precio = PRECIO.match(partes[-1]) if len(partes) in (2, 3) else None
            monto = float(precio.group(1).replace(',', '.')) if precio else 0.0
            distrito = partes[1] if len(partes) == 3 else ''
            llave = (provincia, normal(distrito))
            sin_precio = monto <= 0 and (estado != 'no' or partes[-1])
            if not provincia or llave in filas or (pagos and not pago) or sin_precio:
                malos.append(f'{numero}: {renglon.strip()[:80]}')
                continue
            filas[llave] = (provincia, distrito, {
                'precio': monto, 'estado': estado or 'si', 'dias': int(tarda.group(1)) if tarda else 0, 'viaje': viaje,
                'pago': float(pago.group(1).replace(',', '.')) if pago else 0.0})
        if malos:
            raise UserError(self.env._('No se cargó nada. Revisa estos renglones (provincia que no existe, precio que '
                                       'no sirve o lugar repetido):\n%s', '\n'.join(malos[:20])))
        return list(filas.values())

    @api.model
    def _guardar(self, servicio, origen, texto):
        """Actualiza las tarifas que ya existen y agrega las nuevas; las que no vienen en la lista se quedan. Devuelve
        ``(nuevas, actualizadas)``."""
        Tarifa = self.env['dcasa.envio.zona.tarifa']
        Tarifa.check_access('write')
        origen = 'todos' if servicio == 'propio' else origen
        filas = self._leer(texto)
        actuales = {(t.state_id, t.distrito_llave or ''): t for t in Tarifa.search(
            [('servicio', '=', servicio), ('origen', '=', origen)])}
        nuevas = []
        for provincia, distrito, valores in filas:
            actual = actuales.get((provincia, normal(distrito)))
            if actual:
                actual.write(valores)
            else:
                nuevas.append({'servicio': servicio, 'origen': origen, 'state_id': provincia.id,
                               'distrito': distrito, **valores})
        Tarifa.create(nuevas)
        return len(nuevas), len(filas) - len(nuevas)

    def action_cargar(self):
        self.ensure_one()
        self._guardar(self.servicio, self.origen, self.texto)
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_envio_zonas.accion_tarifas')
