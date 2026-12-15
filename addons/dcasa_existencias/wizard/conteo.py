"""Los dos asistentes de «Hacer inventario»: la vista previa de diferencias (y aplicar) y la importación de la hoja."""
import base64
import re
import unicodedata

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.bitacora import GRUPO_AJUSTA
from ..models.conteo import MAXIMO_CANTIDAD

COLUMNAS_CODIGO = ('codigo', 'codigo del producto', 'referencia', 'ref', 'sku', 'codigo de barras')
COLUMNAS_CANTIDAD = ('cantidad contada', 'contada', 'contado', 'cantidad', 'conteo')
MAX_PROBLEMAS = 30


def _norma(texto):
    texto = unicodedata.normalize('NFKD', str(texto or '').lower())
    texto = ''.join(c for c in texto if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', texto).split())


def _clave(codigo):
    return str(codigo or '').strip().upper()


class DcasaConteoAplicar(models.TransientModel):
    _name = 'dcasa.conteo.aplicar'
    _description = 'Hacer inventario: vista previa de diferencias'

    conteo_id = fields.Many2one('dcasa.conteo', required=True, ondelete='cascade')
    motivo = fields.Char('Motivo del inventario', required=True, default=lambda self: self.env._('Primer inventario'),
                         help='Queda en la bitácora de bodega junto a cada cambio.')
    linea_ids = fields.Many2many('dcasa.conteo.linea', compute='_compute_lineas', string='Lo que cambia')
    cambian = fields.Integer(compute='_compute_lineas')
    sin_contar = fields.Integer(related='conteo_id.sin_contar')
    suben = fields.Float('Unidades que suben', compute='_compute_lineas')
    bajan = fields.Float('Unidades que bajan', compute='_compute_lineas')

    @api.depends('conteo_id.linea_ids.diferencia', 'conteo_id.linea_ids.contado')
    def _compute_lineas(self):
        for a in self:
            cambian = a.conteo_id.linea_ids.filtered(lambda ln: ln.contado and ln.diferencia)
            a.linea_ids = cambian
            a.cambian = len(cambian)
            a.suben = sum(d for d in cambian.mapped('diferencia') if d > 0)
            a.bajan = -sum(d for d in cambian.mapped('diferencia') if d < 0)

    def action_aplicar(self):
        self.ensure_one()
        self.conteo_id._aplicar(self.motivo)
        return self.conteo_id._accion_form()


class DcasaConteoImportar(models.TransientModel):
    _name = 'dcasa.conteo.importar'
    _description = 'Hacer inventario: importar la hoja contada'

    conteo_id = fields.Many2one('dcasa.conteo', required=True, ondelete='cascade')
    archivo = fields.Binary('Hoja (xlsx o csv)', attachment=False)
    nombre = fields.Char('Nombre del archivo')
    hecho = fields.Boolean(readonly=True)
    resultado = fields.Text('Resultado', readonly=True)

    def action_importar(self):  # noqa: PLR0912, PLR0915  # importación en una sola pasada; no se parte
        self.ensure_one()
        if not self.env.su and not self.env.user.has_group(GRUPO_AJUSTA):
            raise UserError(self.env._('Solo Gerencia hace el inventario.'))
        if not self.archivo:
            raise UserError(self.env._('Elige la hoja que llenaste.'))
        conteo = self.conteo_id
        if conteo.state != 'contando':
            raise UserError(self.env._('Este inventario no está en conteo.'))
        filas = self.env['dcasa.conteo.linea']._hoja_de(base64.b64decode(self.archivo), self.nombre)
        encabezado = None
        for i, fila in enumerate(filas[:10]):
            normas = [_norma(c) for c in fila]
            ic = next((j for j, n in enumerate(normas) if n in COLUMNAS_CODIGO), None)
            iq = next((j for j, n in enumerate(normas) if n in COLUMNAS_CANTIDAD), None)
            if ic is not None and iq is not None:
                encabezado = (i, ic, iq)
                break
        if not encabezado:
            raise UserError(self.env._(
                'No encontré las columnas «Código» y «Cantidad contada». Usa la hoja que baja el botón '
                '«Descargar la hoja».'))
        inicio, ic, iq = encabezado
        por_codigo, repetidos_lista = {}, set()
        for linea in conteo.linea_ids:
            for clave in {_clave(linea.referencia), _clave(linea.producto_id.barcode)} - {''}:
                if clave in por_codigo and por_codigo[clave] != linea:
                    repetidos_lista.add(clave)
                por_codigo[clave] = linea
        vistos, valores, problemas = {}, {}, []
        for n, fila in enumerate(filas[inicio + 1:], start=inicio + 2):
            celdas = list(fila) + [None] * (max(ic, iq) + 1 - len(fila))
            codigo, bruto = _clave(celdas[ic]), celdas[iq]
            if not codigo and (bruto is None or str(bruto).strip() == ''):
                continue
            if bruto is None or str(bruto).strip() == '':
                continue  # sin cantidad: queda sin contar
            if not codigo:
                problemas.append(self.env._('Fila %s: tiene cantidad pero no código.', n))
                continue
            try:
                cantidad = float(str(bruto).strip().replace(',', '.')) if not isinstance(bruto, (int, float)) \
                    else float(bruto)
            except ValueError:
                problemas.append(self.env._('Fila %(n)s (%(c)s): «%(v)s» no es un número.', n=n, c=codigo, v=bruto))
                continue
            if cantidad < 0 or cantidad > MAXIMO_CANTIDAD or cantidad != int(cantidad):
                problemas.append(self.env._('Fila %(n)s (%(c)s): la cantidad debe ser un número entero entre 0 y '
                                            '%(m)s.', n=n, c=codigo, m=f'{MAXIMO_CANTIDAD:,}'))
                continue
            if codigo in repetidos_lista:
                problemas.append(self.env._('Fila %(n)s: el código %(c)s está en más de un producto de la lista; '
                                            'cuéntalo en la lista.', n=n, c=codigo))
                continue
            linea = por_codigo.get(codigo)
            if not linea:
                problemas.append(self.env._('Fila %(n)s: el código %(c)s no está en este inventario.', n=n, c=codigo))
                continue
            if linea.id in vistos:
                problemas.append(self.env._('Fila %(n)s: el código %(c)s aparece repetido (fila %(o)s); no lo cambié.',
                                            n=n, c=codigo, o=vistos[linea.id]))
                valores.pop(linea.id, None)
                continue
            vistos[linea.id] = n
            valores[linea.id] = int(cantidad)
        for linea_id, cantidad in valores.items():
            self.env['dcasa.conteo.linea'].browse(linea_id).write({'contada': cantidad, 'no_hay': cantidad == 0})
        texto = self.env._('Importé %s cantidades.', len(valores))
        if problemas:
            texto += ('\n' + self.env._('No pude usar %s fila(s):', len(problemas)) + '\n'
                      + '\n'.join(problemas[:MAX_PROBLEMAS]))
            if len(problemas) > MAX_PROBLEMAS:
                texto += '\n' + self.env._('… y %s más.', len(problemas) - MAX_PROBLEMAS)
        self.write({'hecho': True, 'resultado': texto})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(False, 'form')], 'target': 'new', 'name': self.env._('Importar la hoja contada')}

    def action_cerrar(self):
        return self.conteo_id.action_abrir_lista()
