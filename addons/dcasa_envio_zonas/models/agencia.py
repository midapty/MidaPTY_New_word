"""Las agencias de la empresa de mensajería donde el cliente puede retirar. El catálogo no viene en el código:
Gerencia lo carga desde un Excel. Al cliente solo le salen las que están en «Se muestra», y esas
tienen dirección y teléfono."""
import base64
import binascii
import io
import zipfile

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .tarifa import normal

TIPOS = [('cds', 'Agencia propia'), ('agente', 'Agente autorizado')]
COLUMNAS = {'agencia': 'name', 'tipo': 'tipo', 'provincia': 'provincia', 'lugar': 'lugar', 'direccion': 'direccion',
            'telefono': 'telefono', 'horario': 'horario', 'acepta recaudo': 'recaudo', 'estado': 'estado'}
OBLIGATORIAS = {'name', 'tipo', 'provincia', 'lugar', 'estado'}
MAX_BYTES = 2 * 1024 * 1024
MAX_FILAS = 2000


def llave_de_lugar(texto):
    llave = normal(texto)
    return 'panama' if llave == 'ciudad de panama' else llave


class EnvioAgencia(models.Model):
    _name = 'dcasa.envio.agencia'
    _description = 'Agencia de la empresa de mensajería'
    _order = 'state_id, lugar, name'

    name = fields.Char('Agencia', required=True)
    tipo = fields.Selection(TIPOS, 'Tipo', required=True, default='cds')
    state_id = fields.Many2one('res.country.state', 'Provincia', required=True, ondelete='restrict',
                               domain="[('country_id.code', '=', 'PA')]")
    lugar = fields.Char('Lugar', required=True, help='Como sale en las tarifas de la mensajería.')
    lugar_llave = fields.Char(compute='_compute_lugar_llave', store=True)
    direccion = fields.Char('Dirección')
    telefono = fields.Char('Teléfono')
    horario = fields.Char('Horario')
    recaudo = fields.Boolean('Acepta recaudo', help='Un agente autorizado no cobra pedidos contra entrega.')
    estado = fields.Selection([('si', 'Se muestra'), ('confirmar', 'Por confirmar')], 'Estado', required=True,
                              default='confirmar', help='Solo «Se muestra» le sale al cliente.')

    _unica = models.Constraint('UNIQUE(name)', 'Ya hay una agencia con ese nombre.')

    @api.depends('lugar')
    def _compute_lugar_llave(self):
        for agencia in self:
            agencia.lugar_llave = llave_de_lugar(agencia.lugar)

    @api.constrains('estado', 'direccion', 'telefono')
    def _check_estado(self):
        for agencia in self:
            if agencia.estado == 'si' and not (agencia.direccion and agencia.telefono):
                raise ValidationError(self.env._('%s no se puede mostrar sin dirección y teléfono.', agencia.name))

    @api.constrains('tipo', 'recaudo')
    def _check_recaudo(self):
        if any(agencia.tipo == 'agente' and agencia.recaudo for agencia in self):
            raise ValidationError(self.env._('Un agente autorizado no acepta recaudo.'))

    @api.model
    def _del_lugar(self, provincia, lugares):
        """La única agencia que se muestra en el primero de los ``lugares`` que tenga alguna; con varias, ninguna."""
        for llave in map(llave_de_lugar, lugares):
            halladas = self.sudo().search([('state_id', '=', provincia.id), ('lugar_llave', '=', llave),
                                           ('estado', '=', 'si')])
            if halladas:
                return halladas if len(halladas) == 1 else self.browse()
        return self.browse()

    def _como_llegar(self):
        self.ensure_one()
        telefono = self.env._('tel. %s', self.telefono)
        return ', '.join(p for p in (self.name, self.direccion, telefono, self.horario) if p)


class EnvioAgenciaCargar(models.TransientModel):
    _name = 'dcasa.envio.agencia.cargar'
    _description = 'Cargar agencias de la mensajería desde Excel'

    archivo = fields.Binary('Archivo (xlsx)', required=True, attachment=False)

    def _compute_display_name(self):
        self.display_name = self.env._('Cargar las agencias')

    def _filas(self):
        from openpyxl import load_workbook  # noqa: PLC0415
        try:
            datos = base64.b64decode(self.archivo or b'', validate=True)
            if not datos or len(datos) > MAX_BYTES:
                raise ValueError
            hoja = load_workbook(io.BytesIO(datos), read_only=True, data_only=True).worksheets[0]
            filas = [[str(c).strip() if c is not None else '' for c in fila]
                     for fila in hoja.iter_rows(values_only=True, max_row=MAX_FILAS)]
        except (ValueError, KeyError, IndexError, OSError, binascii.Error, zipfile.BadZipFile) as error:
            raise UserError(self.env._('No se pudo leer el archivo: tiene que ser un Excel (.xlsx) de hasta 2 MB.')) \
                from error
        titulos = [COLUMNAS.get(normal(titulo)) for titulo in (filas[0] if filas else [])]
        if faltan := OBLIGATORIAS - set(titulos):
            nombres = ', '.join(sorted(titulo for titulo, campo in COLUMNAS.items() if campo in faltan))
            raise UserError(self.env._('Al Excel le faltan estas columnas: %s.', nombres))
        return [dict(zip(titulos, fila, strict=False)) for fila in filas[1:] if any(fila)]

    def action_cargar(self):
        """Actualiza las agencias que ya existen (por su nombre) y agrega las nuevas. Con una fila mala no se carga
        nada."""
        self.ensure_one()
        Agencia = self.env['dcasa.envio.agencia']
        Agencia.check_access('write')
        provincias = {normal(p.name): p.id for p in self.env['website']._dcasa_zonas_provincias()}
        tipos = {normal(nombre): valor for valor, nombre in TIPOS}
        listas, malas = {}, []
        for numero, fila in enumerate(self._filas(), start=2):
            valores = {campo: fila.get(campo) or False
                       for campo in ('name', 'lugar', 'direccion', 'telefono', 'horario')}
            valores.update(tipo=tipos.get(normal(fila['tipo'])), state_id=provincias.get(normal(fila['provincia'])),
                           recaudo=normal(fila.get('recaudo')) == 'si',
                           estado={'se muestra': 'si', 'por confirmar': 'confirmar'}.get(normal(fila['estado'])))
            completa = all(valores[c] for c in ('name', 'lugar', 'tipo', 'state_id', 'estado'))
            if not completa or valores['name'] in listas:
                malas.append(f"{numero}: {fila['name'][:60]}")
                continue
            listas[valores['name']] = valores
        if malas or not listas:
            raise UserError(self.env._('No se cargó nada. Revisa estas filas (falta un dato, la provincia o el estado '
                                       'no existe, o la agencia está repetida):\n%s', '\n'.join(malas[:20])))
        actuales = {a.name: a for a in Agencia.search([('name', 'in', list(listas))])}
        for nombre, valores in listas.items():
            if nombre in actuales:
                actuales[nombre].write(valores)
        Agencia.create([valores for nombre, valores in listas.items() if nombre not in actuales])
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_envio_zonas.accion_agencias')
