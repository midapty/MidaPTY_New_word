from odoo import api, fields, models
from odoo.exceptions import AccessError

# Lo que mueve el dinero de la tienda: precio de venta y costo. La vendedora edita el producto (nombre, descripción,
# fotos, medidas, publicarlo u ocultarlo) pero estas cifras solo las cambia quien controla la tienda.
CAMPOS_SOLO_GERENCIA = frozenset({'list_price', 'lst_price', 'standard_price', 'dcasa_precio_revendedor'})
# Los tres precios de cada variante (decisión de la persona dueña, 2026-11-29):
#   * Costo (``standard_price``): lo que cuesta cada unidad traída de China. Lo llena Gerencia; al cargar queda vacío.
#   * Precio para revendedores (``dcasa_precio_revendedor``): informativo, para llevar Dropi y la tienda ordenados.
#   * Precio de venta (``lst_price``): el público; el único que ven clientes y vendedores.
# El costo y el precio para revendedores solo se VEN con el mecanismo de «costo cerrado» (models/costos_cerrados.py:
# Gerencia, administradores y quienes controlan la tienda) y solo los cambian Gerencia y administradores (abajo): ni
# la web, el chat de la tienda, Juan, los documentos del cliente ni los vendedores los traen. No se usa ``groups=``
# en el campo de Odoo porque Inventario y Contabilidad leen el costo dentro de sus procesos (ver costos_cerrados.py).
GRUPOS_QUE_CAMBIAN_PRECIOS = ('product.group_product_manager', 'base.group_system')


def _puede_cambiar_precios(env):
    return env.su or any(env.user.has_group(grupo) for grupo in GRUPOS_QUE_CAMBIAN_PRECIOS)


# Lista blanca de lo que escribe quien NO controla la tienda (la Vendedora, Caja, bodega: Odoo les da escritura sobre
# el producto por Inventario). Todo lo demás (archivar, sacar de la tienda, el impuesto, la categoría, el código
# interno, el peso...) es de Gerencia y los administradores. Decisión pendiente de la dueña: si quiere abrir otro campo,
# se agrega aquí y en docs/PERMISOS.md.
#   * Nombre y descripciones, para corregir un texto.
#   * Las fotos (ver dcasa_marketing: la vendedora y Marketing cambian fotos, decisión de la dueña 2026-10-22).
#   * El código de barras: el Escáner de bodega pega y quita etiquetas (dcasa_barras; el historial lo anota).
#   * El tipo de combo que sugiere el nombre: la pantalla lo manda al renombrar, y dcasa_catalogo
#     (``_dcasa_exigir_gerencia_combo``) solo deja pasar el tipo que sale del nombre o el que ya tenía.
CAMPOS_QUE_ESCRIBE_QUIEN_NO_CONTROLA = frozenset({
    'name', 'description', 'description_sale', 'description_ecommerce', 'barcode',
    'image_1920', 'product_template_image_ids', 'product_variant_image_ids', 'dcasa_tipo_combo',
})
# Lo que Odoo escribe solo (chatter y actividades, imágenes derivadas): no es un cambio hecho a mano.
PREFIJOS_TECNICOS = ('message_', 'activity_', 'image_')
GRUPOS_QUE_ESCRIBEN_TODO = ('product.group_product_manager', 'base.group_system')


def _exigir_lista_blanca(env, vals):
    """Quien no es Gerencia ni administrador solo escribe los campos de la lista blanca (``AccessError`` si no).

    El servidor lo exige aunque la pantalla no muestre el campo: un RPC a mano (``write``) por el mismo camino de la
    Vendedora quedaba abierto (auditoría de seguridad, M1)."""
    if env.su or any(env.user.has_group(grupo) for grupo in GRUPOS_QUE_ESCRIBEN_TODO):
        return
    ajenos = sorted(campo for campo in vals if campo not in CAMPOS_QUE_ESCRIBE_QUIEN_NO_CONTROLA
                    and not campo.startswith(PREFIJOS_TECNICOS))
    if ajenos:
        raise AccessError(env._(
            'Solo Gerencia cambia ese dato del producto (%(campo)s). Tú puedes cambiar el nombre, la descripción, '
            'las fotos y la etiqueta.', campo=ajenos[0]))


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    dcasa_precio_revendedor = fields.Float(
        'Precio para revendedores', compute='_compute_dcasa_precio_revendedor',
        inverse='_set_dcasa_precio_revendedor', digits='Product Price',
        help='Informativo: el precio al que se les vende a las tiendas revendedoras (el de Dropi). Solo Gerencia.')

    @api.depends('product_variant_ids.dcasa_precio_revendedor')
    def _compute_dcasa_precio_revendedor(self):
        for plantilla in self:
            variantes = plantilla.product_variant_ids
            plantilla.dcasa_precio_revendedor = variantes.dcasa_precio_revendedor if len(variantes) == 1 else 0.0

    def _set_dcasa_precio_revendedor(self):
        for plantilla in self:
            if len(plantilla.product_variant_ids) == 1:
                plantilla.product_variant_ids.dcasa_precio_revendedor = plantilla.dcasa_precio_revendedor

    @api.model_create_multi
    def create(self, vals_list):
        """El precio para revendedores de un producto nuevo se pone en su variante cuando ya existe (como Odoo con el
        costo): el inverso de arriba corre antes de que haya variantes."""
        if any('dcasa_precio_revendedor' in vals for vals in vals_list) and not _puede_cambiar_precios(self.env):
            raise AccessError(self.env._('Solo Gerencia cambia los precios y los costos de los productos.'))
        precios = [vals.pop('dcasa_precio_revendedor', None) for vals in vals_list]
        plantillas = super().create(vals_list)
        for plantilla, precio in zip(plantillas, precios, strict=True):
            if precio:
                plantilla.product_variant_ids[:1].dcasa_precio_revendedor = precio
        return plantillas

    def write(self, vals):
        if CAMPOS_SOLO_GERENCIA.intersection(vals) and not _puede_cambiar_precios(self.env):
            raise AccessError(self.env._('Solo Gerencia cambia los precios y los costos de los productos.'))
        _exigir_lista_blanca(self.env, vals)
        return super().write(vals)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    dcasa_precio_revendedor = fields.Float(
        'Precio para revendedores', digits='Product Price',
        help='Informativo: el precio al que se les vende a las tiendas revendedoras (el de Dropi). Solo Gerencia.')
    dcasa_ganancia = fields.Float(
        'Ganancia por unidad', compute='_compute_dcasa_ganancia', digits='Product Price',
        help='Precio de venta (sin el ITBMS si ya lo trae adentro) menos costo. Vacía mientras el costo no esté puesto '
             '(no se calcula contra cero).')
    dcasa_margen = fields.Float(
        'Margen %', compute='_compute_dcasa_ganancia', digits=(16, 1),
        help='Ganancia entre el precio de venta, en %. Vacío mientras el costo no esté puesto.')

    def _dcasa_precio_sin_itbms(self):
        """Lo que le queda a la tienda del precio de venta: si trae el ITBMS adentro, se le quita (ese 7 % es de la DGI,
        no ganancia); si se suma aparte o no se cobra, es el precio tal cual."""
        self.ensure_one()
        incluidos = self.sudo().taxes_id._filter_taxes_by_company(self.env.company).filtered('price_include')
        if not (incluidos and self.lst_price):
            return self.lst_price
        return incluidos.compute_all(self.lst_price, currency=self.env.company.currency_id, quantity=1.0,
                                     product=self)['total_excluded']

    @api.depends('lst_price', 'standard_price', 'taxes_id')
    def _compute_dcasa_ganancia(self):
        for variante in self:
            precio = variante._dcasa_precio_sin_itbms()
            if variante.standard_price and precio:
                variante.dcasa_ganancia = precio - variante.standard_price
                variante.dcasa_margen = 100.0 * variante.dcasa_ganancia / precio
            else:
                variante.dcasa_ganancia = 0.0
                variante.dcasa_margen = 0.0

    def write(self, vals):
        if CAMPOS_SOLO_GERENCIA.intersection(vals) and not _puede_cambiar_precios(self.env):
            raise AccessError(self.env._('Solo Gerencia cambia los precios y los costos de los productos.'))
        _exigir_lista_blanca(self.env, vals)
        return super().write(vals)
