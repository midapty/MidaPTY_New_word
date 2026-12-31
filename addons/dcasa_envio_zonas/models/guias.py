"""El archivo de guías para la empresa de mensajería (docs/ENVIO_POR_PROVINCIA.md › Las guías).

La empresa no ha dado su servicio web: Odoo arma el CSV de su «Guías por base de datos», separado por punto y coma, y
una persona lo sube al panel. Aquí no se entra al panel con el usuario de nadie. Cuando haya servicio web, el sitio es
``dcasa.transportista._api_crear_guia``.

Al archivo solo entra lo que Gerencia aprobó (``responsable.py``) y una sola vez: una guía de más se cobra.
"""
import base64
import csv
import io
import unicodedata

from odoo import api, fields, models
from odoo.addons.website_dcasa.models.transportista import _tomar_filas
from odoo.exceptions import UserError

from .responsable import APROBAR, PERMISO

# El último título trae un punto de ejemplo: va tal cual (visto en el panel el 2026-12-31).
GEO = 'GEOLOCALICAZION (lat:9.0244204, lng:-79.4857185)'
# Los títulos de la plantilla del panel, en su orden (vistos el 2026-12-23 y comprobados el 2026-12-31).
COLUMNAS = [
    'OP', 'OFICINA', 'CUENTA', 'FACTURA', 'NOMBRE', 'DIRECCION', 'EMPRESA', 'CEDULA', 'TELEFONO', 'CORREGIMIENTO',
    'PROVINCIA', 'DISTRITO', 'KILOS', 'PIEZAS', 'VOLUMEN', 'DICE CONTENER', 'CAUX1', 'CAUX2', 'CAUX3',
    'VALOR DECLARADO', 'ALTO', 'ANCHO', 'FONDO', 'SOBREPORTE SI/NO', 'RECAUDAR', 'correo_destinatario',
    'fecha Programada de Entrega (AAAA-MM-DD)', GEO,
]
# Como llama el panel a las comarcas; las demás provincias se llaman igual, en mayúsculas y sin tildes.
PROVINCIAS_DEL_PANEL = {'NB': 'COMARCA NGOBE BUGLE', 'KY': 'COMARCA KUNA YALA', 'EM': 'COMARCA EMBERA'}


def plano(texto):
    """``texto`` para una celda: sin tildes, sin saltos ni punto y coma, y sin que Excel lo lea como fórmula."""
    ascii_ = unicodedata.normalize('NFKD', str(texto or '')).encode('ascii', 'ignore').decode()
    return ' '.join(ascii_.replace(';', ',').replace('"', '').split()).lstrip('=+-@ ')


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _dcasa_guia_destino(self):
        """``(corregimiento, provincia)`` como los escribe el panel, o ``('', '')`` si su lugar no está en las
        tarifas."""
        self.ensure_one()
        orden = self.sale_id
        tarifa = orden._dcasa_zona_tarifa(orden.carrier_id) if orden.carrier_id.dcasa_zona_mensajeria else None
        if not tarifa or not tarifa.distrito:
            return '', ''
        lugar, provincia = plano(tarifa.distrito).upper(), tarifa.state_id
        if (provincia.code, lugar) == ('8', 'PANAMA'):
            lugar = 'CIUDAD DE PANAMA'
        return lugar, PROVINCIAS_DEL_PANEL.get(provincia.code) or plano(provincia.name).upper()

    def _dcasa_guia_motivo(self):
        """``''`` si la entrega puede ir en el archivo; si no, por qué no."""
        self.ensure_one()
        orden = self.sale_id
        if motivo := self._dcasa_mensajeria_motivo():
            return motivo
        if not self.dcasa_guia_aprobada_el:
            return self.env._('Falta que Gerencia apruebe el envío.')
        if self.dcasa_guia_archivo:
            return self.env._('Ya salió en un archivo de guías. Si hay que repetirlo, Gerencia quita la aprobación y '
                              'la da otra vez.')
        if orden.carrier_id.dcasa_zona_agencia:
            return self.env._('Es un retiro en agencia: el archivo no tiene dónde decirlo. Haz la guía a '
                               'mano en el panel.')
        if self.dcasa_guia:
            return self.env._('Ya tiene la guía %s.', self.dcasa_guia)
        if len(orden.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel')) > 1:
            return self.env._('El pedido sale en varias entregas: haz las guías a mano para no cobrar dos veces.')
        destino = self.partner_id
        if not (destino.phone and destino.street and all(self._dcasa_guia_destino())):
            return self.env._('Falta el teléfono, la dirección o un lugar que esté en las tarifas de la mensajería.')
        return ''


class EnvioGuias(models.TransientModel):
    _name = 'dcasa.envio.guias'
    _description = 'Archivo de guías para la mensajería'

    linea_ids = fields.One2many('dcasa.envio.guias.linea', 'archivo_id', 'Entregas')
    transportista_id = fields.Many2one(
        'dcasa.transportista', 'Transportista', domain="[('tipo', '=', 'empresa')]",
        help='Se anota en las entregas que todavía no tienen quien las lleve.')
    archivo = fields.Binary('Archivo', readonly=True, attachment=False)
    nombre = fields.Char(readonly=True)

    def _compute_display_name(self):
        self.display_name = self.env._('Archivo de guías')

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        if 'linea_ids' in fields_list and self.env.context.get('active_model') == 'stock.picking':
            entregas = self.env['stock.picking'].browse(self.env.context.get('active_ids') or []).exists()
            entregas.check_access('read')
            lineas = []
            for entrega in entregas:
                motivo = entrega.sudo()._dcasa_guia_motivo()
                productos = entrega.move_ids.product_id.mapped('name')
                lineas.append(fields.Command.create({
                    'picking_id': entrega.id, 'incluir': not motivo,
                    'kilos': entrega.shipping_weight or entrega.weight, 'contenido': ', '.join(productos)[:100]}))
            valores['linea_ids'] = lineas
        return valores

    def action_crear(self):
        """Arma el CSV con lo marcado y anota en cada entrega que ya salió. El servidor revisa todo otra vez."""
        self.ensure_one()
        lineas = self.linea_ids.filtered('incluir')
        if self.archivo:
            raise UserError(self.env._('Este archivo ya se creó: descárgalo.'))
        if not lineas:
            raise UserError(self.env._('Marca al menos una entrega.'))
        entregas = lineas.picking_id
        entregas.check_access('write')
        _tomar_filas(entregas.sudo())       # dos personas a la vez no sacan dos guías del mismo paquete
        problemas = []
        for linea in lineas:
            motivo = linea.picking_id.sudo()._dcasa_guia_motivo()
            if not motivo and (linea.kilos <= 0 or linea.piezas < 1 or not plano(linea.contenido)):
                motivo = self.env._('Escribe el peso, las piezas y qué contiene.')
            if motivo:
                problemas.append(f'{linea.picking_id.origin or linea.picking_id.name}: {motivo}')
        if len(entregas) != len(lineas):
            problemas.append(self.env._('Hay una entrega repetida.'))
        if problemas:
            raise UserError('\n'.join(problemas))
        salida = io.StringIO()
        hoja = csv.writer(salida, delimiter=';', lineterminator='\r\n')
        hoja.writerow(COLUMNAS)
        hoja.writerows([fila.get(columna, '') for columna in COLUMNAS] for fila in (ln._fila() for ln in lineas))
        ahora = fields.Datetime.now()
        self.write({'archivo': base64.b64encode(salida.getvalue().encode('ascii')),
                    'nombre': f'guias_{fields.Datetime.context_timestamp(self, ahora):%Y%m%d_%H%M}.csv'})
        entregas.sudo().with_context(**{PERMISO: APROBAR}).write({'dcasa_guia_archivo': ahora})
        for entrega in entregas:
            entrega.message_post(body=self.env._('Salió en el archivo de guías %s.', self.nombre),
                                 subtype_xmlid='mail.mt_note')
        if self.transportista_id:
            entregas.filtered(lambda p: not p.dcasa_transportista_id).dcasa_transportista_id = self.transportista_id
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new', 'name': self.env._('Archivo de guías')}


class EnvioGuiasLinea(models.TransientModel):
    _name = 'dcasa.envio.guias.linea'
    _description = 'Una entrega del archivo de guías'

    archivo_id = fields.Many2one('dcasa.envio.guias', required=True, ondelete='cascade')
    picking_id = fields.Many2one('stock.picking', 'Entrega', required=True, ondelete='cascade')
    pedido = fields.Char('Pedido', related='picking_id.origin')
    incluir = fields.Boolean('Incluir')
    kilos = fields.Float('Peso (kg)', digits=(10, 2))
    piezas = fields.Integer('Piezas', default=1)
    alto = fields.Float('Alto (cm)', digits=(10, 1))
    ancho = fields.Float('Ancho (cm)', digits=(10, 1))
    fondo = fields.Float('Fondo (cm)', digits=(10, 1))
    contenido = fields.Char('Qué contiene', size=100)
    aviso = fields.Char('Aviso', compute='_compute_aviso')

    @api.depends('picking_id')
    def _compute_aviso(self):
        for linea in self:
            linea.aviso = linea.picking_id.sudo()._dcasa_guia_motivo() if linea.picking_id else ''

    def _fila(self):
        self.ensure_one()
        entrega = self.picking_id.sudo()
        orden, destino = entrega.sale_id, entrega.partner_id
        corregimiento, provincia = entrega._dcasa_guia_destino()
        mercancia = sum(orden.order_line.filtered(lambda ln: not ln.is_delivery).mapped('price_total'))
        punto = destino._dcasa_ubic_punto()
        direccion = ', '.join(p for p in (destino.street, destino.street2, destino.dcasa_barriada,
                                          destino.dcasa_referencia) if p)
        fila = {
            'FACTURA': orden.name, 'NOMBRE': destino.dcasa_recibe or destino.name, 'DIRECCION': direccion,
            'EMPRESA': destino.parent_id.name if destino.parent_id.is_company else '',
            'CEDULA': orden.partner_id.vat, 'CORREGIMIENTO': corregimiento, 'PROVINCIA': provincia,
            'DISTRITO': (destino.dcasa_distrito or '').upper(), 'DICE CONTENER': self.contenido,
            'SOBREPORTE SI/NO': 'NO', 'correo_destinatario': destino.email or orden.partner_id.email,
        }
        fila = {columna: plano(valor) for columna, valor in fila.items()}
        fila.update({
            'TELEFONO': plano(destino.phone.replace('+', '')), 'KILOS': f'{self.kilos:.2f}', 'PIEZAS': str(self.piezas),
            'VALOR DECLARADO': f'{mercancia:.2f}',
            'RECAUDAR': f'{orden._dcasa_debia_en_efectivo() if orden.dcasa_contra_entrega else 0:.2f}',
            **{columna: f'{valor:g}' for columna, valor in (
                ('ALTO', self.alto), ('ANCHO', self.ancho), ('FONDO', self.fondo)) if valor > 0}})
        if punto:
            fila[GEO] = f'lat:{punto[0]:.6f}, lng:{punto[1]:.6f}'
        return fila


class EnvioGuiasRevisar(models.TransientModel):
    _name = 'dcasa.envio.guias.revisar'
    _description = 'Revisar las guías del panel contra los pedidos'

    texto = fields.Text('Las guías del panel', required=True)
    resultado = fields.Text('Lo que encontré', readonly=True)

    def _compute_display_name(self):
        self.display_name = self.env._('Revisar las guías')

    def action_revisar(self):
        """Compara las guías del panel («Guía» o «Guía; Pedido» por renglón) con los pedidos. Con el pedido, anota la
        guía en su entrega si está aprobada y no tiene otra. Lo que no cuadra lo dice; no lo arregla."""
        self.ensure_one()
        Picking = self.env['stock.picking']
        Picking.check_access('write')
        anotadas, sin_pedido, no_cuadran, vistas = [], [], [], set()
        for renglon in self.texto.splitlines():
            guia, _sep, pedido = (plano(p) for p in renglon.replace('\t', ';').partition(';'))
            if not guia or guia in vistas:
                continue
            vistas.add(guia)
            con_esa = Picking.search([('dcasa_guia', '=', guia), ('picking_type_code', '=', 'outgoing')])
            entregas = Picking.search([
                ('sale_id.name', '=', pedido), ('picking_type_code', '=', 'outgoing'), ('state', '!=', 'cancel'),
                ('sale_id.carrier_id.dcasa_zona_mensajeria', '=', True)]) if pedido else Picking
            if con_esa:
                if len(con_esa) > 1 or (pedido and con_esa.sale_id.name != pedido):
                    no_cuadran.append(self.env._('%(guia)s está en %(pedidos)s y el panel dice %(panel)s', guia=guia,
                                                 pedidos=', '.join(con_esa.sale_id.mapped('name')),
                                                 panel=pedido or self.env._('un solo envío')))
            elif len(entregas) == 1 and entregas.dcasa_guia_aprobada_el and not entregas.dcasa_guia:
                entregas.dcasa_guia = guia
                anotadas.append(f'{guia}: {pedido}')
            elif entregas:
                no_cuadran.append(self.env._('%(guia)s: %(pedido)s no está aprobado, tiene otra guía o sale en varias '
                                             'entregas', guia=guia, pedido=pedido))
            else:
                sin_pedido.append(f'{guia} ({pedido})' if pedido else guia)
        pendientes = Picking.search([('dcasa_guia_aprobada_el', '!=', False), ('dcasa_guia', '=', False),
                                     ('state', '!=', 'cancel')])
        partes = [
            (self.env._('GUÍAS QUE NO SON DE NINGÚN PEDIDO'), sin_pedido),
            (self.env._('NO CUADRAN'), no_cuadran),
            (self.env._('APROBADOS SIN GUÍA'), pendientes.mapped(lambda p: p.origin or p.name)),
            (self.env._('Guías que anoté ahora'), anotadas),
        ]
        self.resultado = '\n\n'.join(
            f'{titulo} ({len(lista)})' + ''.join(f'\n- {cosa}' for cosa in lista) for titulo, lista in partes)
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'target': 'new', 'name': self.env._('Revisar las guías')}
