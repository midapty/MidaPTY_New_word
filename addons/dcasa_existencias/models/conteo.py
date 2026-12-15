"""«Hacer inventario»: el asistente simple del primer conteo (y de cada conteo después).

El problema: con las existencias en cero, el «Inventario físico» de Odoo sale VACÍO (Odoo borra al abrir los renglones
en cero) y no hay forma cómoda de contar 700 variantes. Aquí Gerencia:

1. Elige qué contar: **por categoría** o **la lista completa** (todas las variantes, una fila cada una) y la ubicación.
2. Cuenta en una lista con buscador y escribe la **cantidad contada** (o marca «No hay» cuando es cero), o baja la hoja
   de cálculo, la llena y la **importa**.
3. Mira la **vista previa de diferencias** (qué cambia, de cuánto a cuánto) y recién ahí **aplica**.

Lo que se aplica pasa por el «Inventario físico» de Odoo (``stock.quant`` en modo inventario), así que queda el
movimiento de ajuste, la bitácora de bodega (con el motivo) y el valor del inventario. Lo que NO se contó no se toca.
Solo Gerencia (administradores de Inventario): igual que el resto de los ajustes a mano.
"""
import base64
import io

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import float_is_zero

from .bitacora import GRUPO_AJUSTA

MAXIMO_CANTIDAD = 100000     # una cantidad mayor es un error de dedo, no un conteo
MODOS = [
    ('lista', 'Toda la lista (todas las variantes)'),
    ('categoria', 'Solo algunas categorías'),
]
ESTADOS = [('preparar', 'Por preparar'), ('contando', 'Contando'), ('aplicado', 'Aplicado')]


class DcasaConteo(models.Model):
    _name = 'dcasa.conteo'
    _description = 'Hacer inventario: un conteo'
    _order = 'id desc'

    name = fields.Char('Nombre', required=True, default=lambda self: self._nombre_por_defecto())
    state = fields.Selection(ESTADOS, 'Etapa', default='preparar', required=True, readonly=True)
    modo = fields.Selection(MODOS, 'Qué vas a contar', default='lista', required=True)
    categoria_ids = fields.Many2many('product.category', string='Categorías')
    ubicacion_id = fields.Many2one(
        'stock.location', 'Ubicación', required=True, domain="[('usage', '=', 'internal')]",
        default=lambda self: self._ubicacion_por_defecto(),
        help='Dónde está lo que cuentas (la bodega o la tienda). Cada fila puede cambiarla.')
    company_id = fields.Many2one('res.company', required=True, readonly=True, default=lambda self: self.env.company)
    linea_ids = fields.One2many('dcasa.conteo.linea', 'conteo_id', 'Productos')
    total = fields.Integer('Variantes en la lista', compute='_compute_cifras')
    contadas = fields.Integer('Ya contadas', compute='_compute_cifras')
    sin_contar = fields.Integer('Sin contar', compute='_compute_cifras')
    cambian = fields.Integer('Cambian al aplicar', compute='_compute_cifras')
    aplicado_el = fields.Datetime('Aplicado el', readonly=True)
    aplicado_por_id = fields.Many2one('res.users', 'Aplicado por', readonly=True)
    resumen = fields.Text('Resultado', readonly=True)

    @api.model
    def _nombre_por_defecto(self):
        return self.env._('Inventario del %s', fields.Date.context_today(self).strftime('%d/%m/%Y'))

    @api.model
    def _ubicacion_por_defecto(self):
        almacen = self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1)
        return almacen.lot_stock_id

    # ------------------------------------------------------------------
    # Permisos
    # ------------------------------------------------------------------
    @api.model
    def _exigir_gerencia(self):
        if not self.env.su and not self.env.user.has_group(GRUPO_AJUSTA):
            raise AccessError(self.env._('Solo Gerencia hace el inventario: pídele a Gerencia que lo haga.'))

    @api.model_create_multi
    def create(self, vals_list):
        self._exigir_gerencia()
        return super().create(vals_list)

    def write(self, vals):
        self._exigir_gerencia()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _no_borrar_aplicado(self):
        if any(c.state == 'aplicado' for c in self):
            raise UserError(self.env._('Un inventario ya aplicado no se borra: queda como historial.'))

    # ------------------------------------------------------------------
    # Cifras
    # ------------------------------------------------------------------
    @api.depends('linea_ids.contado', 'linea_ids.diferencia')
    def _compute_cifras(self):
        for conteo in self:
            lineas = conteo.linea_ids
            contadas = lineas.filtered('contado')
            conteo.total = len(lineas)
            conteo.contadas = len(contadas)
            conteo.sin_contar = len(lineas) - len(contadas)
            conteo.cambian = len(contadas.filtered(lambda ln: not float_is_zero(ln.diferencia, precision_digits=4)))

    # ------------------------------------------------------------------
    # Entrada: abrir el asistente (menú y botón del Inicio)
    # ------------------------------------------------------------------
    @api.model
    def action_abrir(self):
        """«Hacer inventario»: sigue el conteo que quedó a medias, o abre uno nuevo."""
        self._exigir_gerencia()
        conteo = self.search([('state', '!=', 'aplicado'), ('company_id', '=', self.env.company.id)], limit=1)
        if not conteo:
            conteo = self.create({})
        return conteo._accion_form()

    def _accion_form(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current', 'name': self.env._('Hacer inventario')}

    # ------------------------------------------------------------------
    # Paso 1: preparar la lista
    # ------------------------------------------------------------------
    def _dominio_productos(self):
        self.ensure_one()
        dominio = [('is_storable', '=', True), ('active', '=', True), ('company_id', 'in', [False, self.company_id.id])]
        if self.modo == 'categoria':
            dominio.append(('categ_id', 'child_of', self.categoria_ids.ids))
        return dominio

    def action_preparar(self):
        """Crea una fila por cada variante que lleva inventario (de las categorías elegidas, o todas)."""
        self.ensure_one()
        self._exigir_gerencia()
        if self.state != 'preparar':
            raise UserError(self.env._('Este inventario ya está preparado.'))
        if self.modo == 'categoria' and not self.categoria_ids:
            raise UserError(self.env._('Elige al menos una categoría, o cambia a «Toda la lista».'))
        productos = self.env['product.product'].search(self._dominio_productos())
        con_lote = productos.filtered(lambda p: p.tracking != 'none')
        productos -= con_lote
        if not productos:
            raise UserError(self.env._('No encontré productos que lleven inventario para contar con ese filtro.'))
        existencias = self._existencias(productos, self.ubicacion_id)
        self.env['dcasa.conteo.linea'].create([{
            'conteo_id': self.id,
            'producto_id': p.id,
            'nombre': p.display_name,
            'referencia': p.default_code or '',
            'categoria_id': p.categ_id.id,
            'categoria_nombre': p.categ_id.complete_name or '',
            'ubicacion_id': self.ubicacion_id.id,
            'en_sistema': existencias.get((p.id, self.ubicacion_id.id), 0.0),
        } for p in productos])
        self.state = 'contando'
        if con_lote:
            self.resumen = self.env._('No entraron %s producto(s) que se controlan por lote o serie: cuéntalos en '
                                      'Inventario › Inventario físico.', len(con_lote))
        return self.action_abrir_lista()

    @api.model
    def _existencias(self, productos, ubicacion):
        """{(producto_id, ubicacion_id): unidades} de lo que dice el sistema en esa ubicación (y las de adentro)."""
        grupos = self.env['stock.quant']._read_group(
            [('product_id', 'in', productos.ids), ('location_id', 'child_of', ubicacion.ids)],
            ['product_id', 'location_id'], ['quantity:sum'])
        resultado = {}
        for producto, lugar, cantidad in grupos:
            resultado[(producto.id, lugar.id)] = cantidad
        return resultado

    # ------------------------------------------------------------------
    # Paso 2: contar
    # ------------------------------------------------------------------
    def action_abrir_lista(self):
        """La lista para contar: con buscador por nombre o código y filtros «Sin contar» y «Con diferencia»."""
        self.ensure_one()
        self._exigir_gerencia()
        self._refrescar_sistema()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'dcasa.conteo.linea', 'name': self.name,
            'views': [(self.env.ref('dcasa_existencias.conteo_linea_list').id, 'list')],
            'search_view_id': [self.env.ref('dcasa_existencias.conteo_linea_search').id, 'search'],
            'domain': [('conteo_id', '=', self.id)],
            'context': {'default_conteo_id': self.id, 'search_default_sin_contar': 1, 'create': 0, 'delete': 0},
            'target': 'current',
        }

    def _refrescar_sistema(self):
        """Pone al día «Lo que dice el sistema» de cada fila (por si hubo ventas o entradas mientras contabas)."""
        for conteo in self.filtered(lambda c: c.state != 'aplicado'):
            lineas = conteo.linea_ids
            existencias = {}
            for ubicacion in lineas.ubicacion_id:
                productos = lineas.filtered(lambda ln, u=ubicacion: ln.ubicacion_id == u).producto_id
                existencias.update(self._existencias(productos, ubicacion))
            for linea in lineas:
                nuevo = existencias.get((linea.producto_id.id, linea.ubicacion_id.id), 0.0)
                if nuevo != linea.en_sistema:
                    linea.en_sistema = nuevo

    # ------------------------------------------------------------------
    # Paso 3: vista previa de diferencias y aplicar
    # ------------------------------------------------------------------
    def action_ver_diferencias(self):
        """La vista previa: qué cambia y de cuánto a cuánto. No toca ninguna existencia."""
        self.ensure_one()
        self._exigir_gerencia()
        if self.state != 'contando':
            raise UserError(self.env._('Este inventario no está en conteo.'))
        if not self.contadas:
            raise UserError(self.env._('Todavía no contaste nada: escribe la cantidad contada de algún producto '
                                       '(o importa la hoja) y vuelve a esta pantalla.'))
        self._refrescar_sistema()
        asistente = self.env['dcasa.conteo.aplicar'].create({'conteo_id': self.id})
        return {'type': 'ir.actions.act_window', 'res_model': asistente._name, 'res_id': asistente.id,
                'views': [(False, 'form')], 'target': 'new', 'name': self.env._('Diferencias del inventario')}

    def _aplicar(self, motivo):
        """Aplica el conteo: lo contado reemplaza lo que dice el sistema. Devuelve (cambiaron, iguales, saltadas)."""
        self.ensure_one()
        self._exigir_gerencia()
        if self.state != 'contando':
            raise UserError(self.env._('Este inventario no se puede aplicar: ya está aplicado o no se preparó.'))
        motivo = (motivo or '').strip()
        if not motivo:
            raise UserError(self.env._('Escribe el motivo del inventario (por ejemplo: «primer inventario»): queda '
                                       'en la bitácora de bodega.'))
        self._refrescar_sistema()
        Quant = self.env['stock.quant']
        cambian, iguales, saltadas = self.env['dcasa.conteo.linea'], 0, []
        for linea in self.linea_ids.filtered('contado'):
            if float_is_zero(linea.diferencia, precision_digits=4):
                iguales += 1
                continue
            quants = Quant.search([('product_id', '=', linea.producto_id.id),
                                   ('location_id', '=', linea.ubicacion_id.id)])
            if len(quants) > 1:
                saltadas.append(linea)
                linea.nota = self.env._('Tiene varias líneas de existencia: cuéntalo en Inventario › Inventario '
                                        'físico.')
                continue
            cambian |= linea
        if cambian:
            Quant = Quant.with_context(inventory_mode=True, inventory_name=motivo, dcasa_motivo=motivo,
                                       dcasa_origen='conteo')
            quants = Quant.create([{
                'product_id': ln.producto_id.id, 'location_id': ln.ubicacion_id.id,
                'inventory_quantity': ln.cuenta,
            } for ln in cambian])
            quants.action_apply_inventory()
        sin_contar = self.sin_contar
        resumen = self.env._(
            'Cambiaron %(cambiaron)s, quedaron igual %(iguales)s, sin contar %(sin)s (no se tocan)%(saltadas)s.',
            cambiaron=len(cambian), iguales=iguales, sin=sin_contar,
            saltadas=(self.env._(', saltadas %s', len(saltadas)) if saltadas else ''))
        self.write({'state': 'aplicado', 'aplicado_el': fields.Datetime.now(), 'aplicado_por_id': self.env.uid,
                    'resumen': resumen})
        return len(cambian), iguales, len(saltadas)

    # ------------------------------------------------------------------
    # Hoja de cálculo
    # ------------------------------------------------------------------
    def action_descargar_hoja(self):
        """Baja la hoja de cálculo con todas las filas: se llena la columna «Cantidad contada» y se importa."""
        self.ensure_one()
        self._exigir_gerencia()
        import xlsxwriter  # noqa: PLC0415 (como el exportar de Odoo: solo se carga al usarlo)
        salida = io.BytesIO()
        libro = xlsxwriter.Workbook(salida, {'in_memory': True, 'strings_to_formulas': False, 'strings_to_urls': False})
        hoja = libro.add_worksheet('Inventario')
        negrita = libro.add_format({'bold': True, 'bg_color': '#F3E3A6', 'border': 1})
        escribir = hoja.write_string
        columnas = ENCABEZADOS_HOJA
        for i, titulo in enumerate(columnas):
            escribir(0, i, titulo, negrita)
        for n, linea in enumerate(self.linea_ids.sorted(lambda ln: (ln.categoria_nombre or '', ln.nombre or '', ln.id)),
                                  start=1):
            escribir(n, 0, linea.referencia or '')
            escribir(n, 1, linea.nombre or '')
            escribir(n, 2, linea.categoria_nombre or '')
            escribir(n, 3, linea.ubicacion_id.complete_name or '')
            hoja.write_number(n, 4, linea.en_sistema)
            if linea.contado:
                hoja.write_number(n, 5, linea.cuenta)
        hoja.set_column(0, 0, 18)
        hoja.set_column(1, 1, 50)
        hoja.set_column(2, 3, 22)
        hoja.set_column(4, 5, 16)
        hoja.freeze_panes(1, 0)
        libro.close()
        adjunto = self.env['ir.attachment'].create({
            'name': 'hoja_de_inventario.xlsx', 'raw': salida.getvalue(), 'res_model': self._name, 'res_id': self.id,
            'type': 'binary',
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
        return {'type': 'ir.actions.act_url', 'url': f'/web/content/{adjunto.id}?download=true', 'target': 'self'}

    def action_importar_hoja(self):
        self.ensure_one()
        self._exigir_gerencia()
        if self.state != 'contando':
            raise UserError(self.env._('Primero prepara la lista del inventario.'))
        asistente = self.env['dcasa.conteo.importar'].create({'conteo_id': self.id})
        return {'type': 'ir.actions.act_window', 'res_model': asistente._name, 'res_id': asistente.id,
                'views': [(False, 'form')], 'target': 'new', 'name': self.env._('Importar la hoja contada')}

    def action_empezar_de_nuevo(self):
        """Borra la lista preparada (solo si aún no se aplicó) para elegir otra vez qué contar."""
        self.ensure_one()
        self._exigir_gerencia()
        if self.state == 'aplicado':
            raise UserError(self.env._('Un inventario ya aplicado no se cambia.'))
        self.linea_ids.unlink()
        self.state = 'preparar'
        return self._accion_form()


ENCABEZADOS_HOJA = ('Código', 'Producto', 'Categoría', 'Ubicación', 'En el sistema', 'Cantidad contada')


class DcasaConteoLinea(models.Model):
    _name = 'dcasa.conteo.linea'
    _description = 'Hacer inventario: una variante'
    _order = 'categoria_nombre, nombre, id'

    conteo_id = fields.Many2one('dcasa.conteo', required=True, ondelete='cascade', index=True)
    state = fields.Selection(related='conteo_id.state')
    producto_id = fields.Many2one('product.product', 'Producto', required=True, index=True, ondelete='cascade')
    nombre = fields.Char('Producto')
    referencia = fields.Char('Código')
    categoria_id = fields.Many2one('product.category', 'Categoría')
    categoria_nombre = fields.Char('Categoría (texto)')
    ubicacion_id = fields.Many2one('stock.location', 'Ubicación', required=True, domain="[('usage', '=', 'internal')]")
    en_sistema = fields.Float('Dice el sistema', digits='Product Unit', readonly=True)
    contada = fields.Float('Cantidad contada', digits='Product Unit',
                           help='Escribe lo que contaste. Si no hay ninguno, marca «No hay» (así el cero cuenta).')
    no_hay = fields.Boolean('No hay', help='Contaste y no hay ninguno: la cantidad es 0.')
    contado = fields.Boolean('Contado', compute='_compute_cuenta', store=True)
    cuenta = fields.Float('Cuenta', compute='_compute_cuenta', store=True, digits='Product Unit')
    diferencia = fields.Float('Diferencia', compute='_compute_cuenta', store=True, digits='Product Unit')
    nota = fields.Char('Nota', readonly=True)

    @api.depends('contada', 'no_hay', 'en_sistema')
    def _compute_cuenta(self):
        for linea in self:
            linea.contado = bool(linea.contada) or linea.no_hay
            linea.cuenta = linea.contada if linea.contado else 0.0
            linea.diferencia = (linea.cuenta - linea.en_sistema) if linea.contado else 0.0

    @api.constrains('contada')
    def _check_contada(self):
        for linea in self:
            if linea.contada < 0 or linea.contada > MAXIMO_CANTIDAD:
                raise ValidationError(self.env._('La cantidad contada de «%(p)s» debe estar entre 0 y %(max)s.',
                                                 p=linea.nombre, max=f'{MAXIMO_CANTIDAD:,}'))
            unidad = linea.producto_id.uom_id
            if unidad and unidad.compare(linea.contada, unidad.round(linea.contada)) != 0:
                raise ValidationError(self.env._('«%(p)s» se cuenta en %(u)s enteras: no admite decimales.',
                                                 p=linea.nombre, u=unidad.name))

    @api.onchange('contada')
    def _onchange_contada(self):
        if self.contada:
            self.no_hay = False

    @api.onchange('no_hay')
    def _onchange_no_hay(self):
        if self.no_hay:
            self.contada = 0.0

    @api.model_create_multi
    def create(self, vals_list):
        self.env['dcasa.conteo']._exigir_gerencia()
        return super().create(vals_list)

    def write(self, vals):
        self.env['dcasa.conteo']._exigir_gerencia()
        if any(ln.conteo_id.state == 'aplicado' for ln in self) and \
                set(vals) & {'contada', 'no_hay', 'ubicacion_id', 'producto_id'}:
            raise UserError(self.env._('Un inventario ya aplicado no se cambia.'))
        return super().write(vals)

    @api.model
    def _hoja_de(self, contenido, nombre=''):
        """Las filas de una hoja (xlsx o csv) como listas de texto/números. Sin celdas con fórmulas evaluadas."""
        nombre = (nombre or '').lower()
        if nombre.endswith('.csv') or not contenido[:2] == b'PK':
            import csv  # noqa: PLC0415
            for codificacion in ('utf-8-sig', 'latin-1'):
                try:
                    texto = contenido.decode(codificacion)
                    break
                except UnicodeDecodeError:
                    continue
            primera = texto.splitlines()[0] if texto.strip() else ''
            separador = ';' if primera.count(';') > primera.count(',') else ','
            return [fila for fila in csv.reader(io.StringIO(texto), delimiter=separador)]
        try:
            import openpyxl  # noqa: PLC0415
            libro = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
        except Exception as error:  # noqa: BLE001 (cualquier archivo roto: se dice en español, sin el texto técnico)
            raise UserError(self.env._('No pude leer el archivo. Sube la hoja que bajaste de «Descargar la hoja» '
                                       '(.xlsx) o un .csv.')) from error
        hoja = libro.worksheets[0]
        return [list(fila) for fila in hoja.iter_rows(values_only=True)]


def _base64_a_bytes(valor):
    return base64.b64decode(valor) if valor else b''
