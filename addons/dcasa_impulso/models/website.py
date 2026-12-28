"""Lo que la tienda de impulso sabe del sitio. Cada cifra sale de datos reales; si no hay dato, no hay nada que mostrar.

* Cuenta regresiva: solo con una fecha de fin guardada (la de la campaña, o la de un anuncio). La hora que se compara es
  la del servidor (``/impulso/hora``), nunca la del celular.
* Ahorro: precio de LISTA del producto contra el precio que cobra la tarifa del visitante. El «precio de comparación»
  de Odoo (``compare_list_price``) es un número que alguien escribe a mano y no se usa.
* Existencias: solo la etiqueta de ``dcasa_base.disponibilidad`` (nunca la cifra).
* Estrellas: solo opiniones publicadas (``dcasa.resena``).
"""
from datetime import timedelta

import pytz

from odoo import fields, models
from odoo.addons.dcasa_base.disponibilidad import POCAS, etiqueta_existencias
from odoo.addons.website_dcasa.models.black_weekend import _MESES
from odoo.addons.website_dcasa.models.campana import limites_utc
from odoo.fields import Domain
from odoo.http import request

ZONA = pytz.timezone('America/Panama')
_MEMO = '_dcasa_impulso_memo'


def texto_fin(momento_utc):
    """«14 de diciembre, 11:59 p. m.» (hora de Panamá) para quien no tenga JavaScript."""
    local = pytz.utc.localize(momento_utc).astimezone(ZONA)
    hora = local.hour % 12 or 12
    return (f"{local.day} de {_MESES[local.month - 1]}, {hora}:{local.minute:02d} "
            f"{'a. m.' if local.hour < 12 else 'p. m.'}")


def iso_utc(momento_utc):
    return momento_utc.strftime('%Y-%m-%dT%H:%M:%SZ')


class Website(models.Model):
    _inherit = 'website'

    # ------------------------------------------------------------------ ajustes
    def _impulso_memo(self):
        if request:
            if not hasattr(request, _MEMO):
                setattr(request, _MEMO, {})
            return getattr(request, _MEMO)
        return {}

    def _impulso(self):
        """El ajuste de este sitio (sudo: lo lee el visitante); vacío si no existe."""
        sitio = self if len(self) == 1 else self.get_current_website()
        memo = self._impulso_memo()
        clave = ('ajuste', sitio.id)
        if clave not in memo:
            memo[clave] = self.env['dcasa.impulso'].sudo().search([('website_id', '=', sitio.id)], limit=1)
        return memo[clave]

    def _impulso_foto_prioridad(self):
        """Prioridad de carga de la foto de la siguiente tarjeta de la portada, en el orden en que se pintan.

        La primera tarjeta es la imagen LCP de la portada (el hero de texto no tiene foto): ``'high'`` (carga ansiosa y
        ``fetchpriority="high"``). Las tres siguientes (la primera fila en el celular y en la computadora) también
        cargan
        ansiosas. El resto, perezoso (``''``). Sin petición web (tests, correos) no hay contador: todas perezosas.
        Con el carrusel de fotos arriba, la LCP es la foto del carrusel (se precarga desde el <head>): las tarjetas
        quedan debajo del pliegue y todas perezosas.
        """
        if not request:
            return ''
        memo = self._impulso_memo()
        if 'hero_con_fotos' not in memo:
            memo['hero_con_fotos'] = bool(self._dcasa_hero_carrusel()) if hasattr(self,
                '_dcasa_hero_carrusel') else False
        if memo['hero_con_fotos']:
            return ''
        n = memo.get('fotos_vistas', 0)
        memo['fotos_vistas'] = n + 1
        return 'high' if n == 0 else 'eager' if n < 4 else ''

    def _impulso_on(self, componente=None):
        """¿Está encendido el interruptor general y, si se dice, el componente?"""
        ajuste = self._impulso()
        if not (ajuste and ajuste.activo):
            return False
        if componente is None:
            return True
        return bool(ajuste['usar_' + componente])

    def _impulso_ficha_volumen(self):
        """¿La ficha muestra los botones de cantidad con su precio?"""
        return self._impulso_on('volumen')

    # ------------------------------------------------------------------ campaña y reloj real
    def _impulso_campana(self):
        """``{'nombre', 'frase', 'fin' (UTC naive), 'fin_iso', 'fin_texto', 'ver'}`` si hay una campaña activa AHORA con
        fecha de fin real; si no, ``None`` (sin fecha de fin no hay reloj)."""
        if not self._dcasa_black_weekend_activo():
            return None
        ventana = self._dcasa_bw_ventana()
        if not (ventana['valida'] and ventana['fin']):
            return None
        _desde, hasta = limites_utc(ventana['fin'], ventana['fin'])
        if hasta <= fields.Datetime.now():
            return None
        return {
            'nombre': self._dcasa_campana_nombre(), 'frase': self._dcasa_campana_frase(), 'fin': hasta,
            'fin_iso': iso_utc(hasta), 'fin_texto': texto_fin(hasta),
        }

    def _impulso_reloj(self, momento_utc):
        if not momento_utc or momento_utc <= fields.Datetime.now():
            return None
        return {'fin_iso': iso_utc(momento_utc), 'fin_texto': texto_fin(momento_utc)}

    def _impulso_anuncios(self):
        """Los anuncios que se ven ahora: ``[{'texto', 'enlace', 'reloj' | None}]`` (máximo 3, solo con dato real)."""
        ajuste = self._impulso()
        salida = []
        if self._dcasa_envio_gratis_activo():
            # Ajustes › Sitio web › «Envío gratis en todo Panamá»: se anuncia aunque la tienda de impulso esté apagada.
            salida.append({'texto': self.env._('Envío gratis en todo Panamá'), 'enlace': '/shop', 'reloj': None})
        if not (self._impulso_on('anuncios')):
            return salida
        ahora = fields.Datetime.now()
        for anuncio in ajuste.anuncio_ids.filtered('activo'):
            if anuncio.tipo == 'texto':
                if not (anuncio.texto or '').strip():
                    continue
                if anuncio.fin and anuncio.fin <= ahora:
                    continue
                reloj = self._impulso_reloj(anuncio.fin) if (anuncio.con_reloj and anuncio.fin) else None
                salida.append({'texto': anuncio.texto.strip(), 'enlace': anuncio.enlace or '', 'reloj': reloj})
            elif anuncio.tipo == 'campana':
                campana = self._impulso_campana()
                if not campana:
                    continue
                texto = campana['nombre'] + (f" · {campana['frase']}" if campana['frase'] else '')
                reloj = {k: campana[k] for k in ('fin_iso', 'fin_texto')} if anuncio.con_reloj else None
                salida.append({'texto': texto, 'enlace': anuncio.enlace or '/promociones', 'reloj': reloj})
            elif anuncio.tipo == 'envio':
                umbral = self._impulso_umbral_envio()
                if not umbral:
                    continue
                monto = self.currency_id.format(umbral['monto'])
                salida.append({'texto': self.env._('Envío gratis en compras de más de %s', monto),
                               'enlace': anuncio.enlace or '/shop', 'reloj': None})
        return salida[:3]

    # ------------------------------------------------------------------ envío gratis
    def _impulso_umbral_envio(self):
        """``{'monto', 'mide'}`` si hay un umbral real (el de Ajustes, o el mínimo de la promoción de envío vigente
        si el módulo de envíos existe y la dueña dejó el monto en 0); si no, ``None``."""
        ajuste = self._impulso()
        if not (self._impulso_on('envio_gratis') or self._impulso_on('anuncios')):
            return None
        if self._dcasa_envio_gratis_activo():
            return None     # ya es gratis siempre: «gratis desde $X» lo contradice
        if ajuste.envio_gratis_desde > 0:
            return {'monto': ajuste.envio_gratis_desde, 'mide': 'sin_itbms'}
        if 'dcasa.envio.promocion' in self.env:
            promo = self.env['dcasa.envio.promocion']._vigente()
            if promo and promo.minimo > 0:
                return {'monto': promo.minimo, 'mide': promo.mide}
        return None

    # ------------------------------------------------------------------ precios y tarjetas
    def _impulso_ahorro(self, plantilla, precio_cobrado, variante=None):
        """``{'lista', 'ahorro', 'pct'}`` si el precio de LISTA es mayor que el que cobra la tarifa; si no, ``None``."""
        base = (variante or plantilla)
        moneda = self.currency_id
        lista = base.currency_id._convert(
            base.lst_price if variante else base.list_price, moneda, self.company_id, fields.Date.context_today(self),
            round=False)
        if request and hasattr(request, 'fiscal_position'):
            impuestos = plantilla.sudo().taxes_id._filter_taxes_by_company(self.env.company)
            lista = plantilla._apply_taxes_to_price(
                lista, moneda, impuestos, request.fiscal_position.map_tax(impuestos), base, website=self)
        if moneda.compare_amounts(lista, precio_cobrado) <= 0:
            return None
        ahorro = lista - precio_cobrado
        pct = int(round(ahorro * 100 / lista)) if lista else 0
        return {'lista': lista, 'ahorro': ahorro, 'pct': pct} if pct >= 1 else None

    def _dcasa_hero_dias_novedad(self):
        """La etiqueta «Novedades» del hero (website_dcasa) usa los mismos días que la sección «Nuevos» de esta portada
        («Días que un producto cuenta como nuevo»); sin ajuste guardado, los de fábrica de la portada."""
        return self._impulso().dias_nuevos or super()._dcasa_hero_dias_novedad()

    def _dcasa_hero_extra(self, producto, precio):
        """El ahorro REAL en el carrusel de la portada (website_dcasa): precio de lista contra lo que cobra la tarifa,
        igual
        que en las tarjetas. Solo con las tarjetas encendidas, con un precio único (con «Desde» no hay un solo precio
        que comparar) y si de verdad hay diferencia; si no, nada."""
        extra = super()._dcasa_hero_extra(producto, precio)
        if (precio['precio'] and not precio['desde'] and self._impulso_on('tarjetas')
                and request and hasattr(request, 'pricelist')):
            ahorro = self._impulso_ahorro(producto, precio['precio'])
            if ahorro:
                extra['ahorro'] = ahorro
        return extra

    def _impulso_estrellas(self, plantillas):
        """``{plantilla_id: (promedio, total)}`` solo de opiniones publicadas."""
        if not plantillas:
            return {}
        grupos = self.env['dcasa.resena'].sudo()._read_group(
            [('product_tmpl_id', 'in', plantillas.ids), ('estado', '=', 'aprobada')],
            ['product_tmpl_id'], ['__count', 'estrellas:sum'])
        return {p.id: (suma / total, total) for p, total, suma in grupos if total}

    def _impulso_libres(self, variante):
        """Unidades libres de la variante (mismas medidas que la ficha) o ``None`` si no controla inventario."""
        variante = variante.sudo()
        if not (variante.is_storable if 'is_storable' in variante._fields else False):
            return None
        return variante.free_qty

    def _impulso_existencias(self, producto):
        """«pocas» solo si el inventario real lo dice; si no, ``''``. Nunca devuelve la cifra."""
        if not (self._impulso_on('stock_bajo') and self._impulso().inventario_confiable):
            return ''   # sin «mi inventario está al día» no se afirma nada de existencias
        variantes = producto.sudo().product_variant_ids
        if len(variantes) != 1:
            return ''
        libres = self._impulso_libres(variantes)
        if libres is None:
            return ''
        return POCAS if etiqueta_existencias(libres) == POCAS else ''

    def _impulso_sello(self):
        ajuste = self._impulso()
        umbral = self._impulso_umbral_envio() if self._impulso_on('envio_gratis') else None
        if umbral:
            return self.env._('Envío gratis desde %s', self.currency_id.format(umbral['monto']))
        return (ajuste.sello_texto or '').strip()

    def _impulso_items(self, plantillas):
        """Datos de tarjeta por producto, con el MISMO precio que cobra la tienda (tarifa del visitante)."""
        plantillas = plantillas.exists()
        if not plantillas:
            return []
        con_tarifa = bool(request) and hasattr(request, 'pricelist')
        precios = plantillas._get_sales_prices(self) if con_tarifa else {}
        moneda = (request.pricelist.currency_id if con_tarifa else None) or self.currency_id
        acceso = con_tarifa and self.has_ecommerce_access()
        estrellas = self._impulso_estrellas(plantillas) if self._impulso_on('tarjetas') else {}
        sello = self._impulso_sello() if self._impulso_on('tarjetas') else ''
        urgencia = self._impulso_on('tarjetas') and self._impulso_on('insignias')
        nuevos = self._impulso_nuevos_ids(plantillas) if urgencia else set()
        ranking = self._impulso_top_ids() if urgencia else set()
        rapidos = (self._impulso_rapidos(plantillas)
                   if (self._impulso_on('tarjetas') and self._impulso_on('vende_rapido')) else {})
        del_dia = self._impulso_diaria_ids() if self._impulso_on('tarjetas') else set()
        items = []
        for p in plantillas:
            precio = precios.get(p.id, {}).get('price_reduce', p.list_price)
            ahorro = self._impulso_ahorro(p, precio) if (con_tarifa and self._impulso_on('tarjetas')) else None
            promedio, total = estrellas.get(p.id, (0, 0))
            items.append({
                'producto': p, 'variante': p.product_variant_id, 'precio': precio, 'moneda': moneda,
                'precio_visible': bool(precio or not self.prevent_zero_price_sale),
                'directo': bool(acceso and self._dcasa_compra_directa(p, precio)),
                'ahorro': ahorro, 'estrellas': int(promedio + 0.5) if total else 0, 'promedio': promedio,
                'opiniones': total, 'sello': sello, 'pocas': self._impulso_existencias(p),
                'combo_ahorro': p._impulso_ahorro_combo(self) if p.type == 'combo' else None,
                'nuevo': p.id in nuevos, 'mas_vendido': p.id in ranking, 'vendidas': rapidos.get(p.id, 0),
                'oferta_diaria': bool(p.id in del_dia and ahorro),
                'promo': p._impulso_promo(self) if self._impulso_on('promos') else None,
                'fin': self._impulso_fin_regla(p) if (ahorro and con_tarifa and self._impulso_on('tarjetas')) else None,
            })
        return items

    def _impulso_datos_lote(self, plantillas, plantilla):
        """Para las tarjetas de /shop: calcula toda la página de una vez y la guarda en la petición."""
        memo = self._impulso_memo()
        clave = ('tarjetas', tuple(plantillas.ids) if plantillas else ())
        if clave not in memo:
            memo[clave] = {i['producto'].id: i for i in self._impulso_items(plantillas or plantilla)}
        datos = memo[clave].get(plantilla.id)
        if datos is None:
            datos = memo.setdefault(('uno', plantilla.id), (self._impulso_items(plantilla) or [None])[0])
        return datos

    # ------------------------------------------------------------------ urgencia: insignias con datos reales
    def _impulso_nuevos_ids(self, plantillas):
        """Ids de los productos creados en los últimos días configurados (la fecha de creación es real)."""
        desde = fields.Datetime.now() - timedelta(days=self._impulso().dias_nuevos)
        return {p.id for p in plantillas.sudo() if p.create_date and p.create_date >= desde and p.type != 'combo'}

    def _impulso_ranking(self):
        """``[(plantilla_id, unidades)]`` de lo más vendido (pedidos confirmados del sitio en los días configurados)."""
        memo = self._impulso_memo()
        if ('ranking', self.id) not in memo:
            ajuste = self._impulso()
            desde = fields.Datetime.now() - timedelta(days=ajuste.dias_mas_vendidos)
            grupos = self.env['sale.order.line'].sudo()._read_group(
                [('state', 'in', ('sale', 'done')), ('order_id.date_order', '>=', desde),
                 ('order_id.website_id', '=', self.id), ('product_id', '!=', False), ('is_delivery', '=', False),
                 ('dcasa_promo_id', '=', False)],
                ['product_id'], ['product_uom_qty:sum'], order='product_uom_qty:sum desc', limit=120)
            suma = {}
            for producto, unidades in grupos:
                suma[producto.product_tmpl_id.id] = suma.get(producto.product_tmpl_id.id, 0) + unidades
            memo[('ranking', self.id)] = sorted(suma.items(), key=lambda par: -par[1])
        return memo[('ranking', self.id)]

    def _impulso_top_ids(self):
        """Los que llevan la insignia «Más vendido»: entre los primeros y con las unidades mínimas reales."""
        ajuste = self._impulso()
        if ajuste.minimo_mas_vendido <= 0:
            return set()
        return {pid for pid, unidades in self._impulso_ranking()[:ajuste.max_por_seccion]
                if unidades >= ajuste.minimo_mas_vendido}

    def _impulso_rapidos(self, plantillas):
        """``{plantilla_id: unidades}`` de los que vendieron al menos lo configurado en los días configurados."""
        ajuste = self._impulso()
        desde = fields.Datetime.now() - timedelta(days=ajuste.vende_rapido_dias)
        productos = plantillas.sudo().product_variant_ids
        if not productos:
            return {}
        grupos = self.env['sale.order.line'].sudo()._read_group(
            [('product_id', 'in', productos.ids), ('state', 'in', ('sale', 'done')), ('order_id.date_order', '>=',
                desde),
             ('order_id.website_id', '=', self.id), ('dcasa_promo_id', '=', False)],
            ['product_id'], ['product_uom_qty:sum'])
        suma = {}
        for producto, unidades in grupos:
            suma[producto.product_tmpl_id.id] = suma.get(producto.product_tmpl_id.id, 0) + unidades
        return {pid: int(u) for pid, u in suma.items() if u >= ajuste.vende_rapido_unidades}

    def _impulso_diaria_ids(self):
        """Los productos que tienen HOY la oferta del día (vacío si está apagada)."""
        if not self._impulso_on('oferta_diaria'):
            return set()
        memo = self._impulso_memo()
        if ('diaria', self.id) not in memo:
            memo[('diaria', self.id)] = set(self._impulso()._oferta_diaria_de_hoy().ids)
        return memo[('diaria', self.id)]

    def _impulso_fin_regla(self, plantilla):
        """El reloj de la regla de tarifa que rebaja HOY este producto, si esa regla tiene fecha de fin real."""
        from odoo.http import request as peticion
        try:
            variante = plantilla.sudo().product_variant_id
            _precio, regla_id = peticion.pricelist.sudo()._get_product_price_rule(
                product=variante, quantity=1, uom=variante.uom_id, currency=self.currency_id)
        except Exception:   # un adorno nunca rompe la página
            return None
        regla = self.env['product.pricelist.item'].sudo().browse(regla_id) if regla_id else None
        return self._impulso_reloj(regla.date_end) if regla and regla.date_end else None

    def _impulso_oferta_diaria(self):
        """``(items, reloj)`` de la oferta del día: solo los que de verdad tienen la rebaja para este visitante."""
        if not self._impulso_on('oferta_diaria'):
            return [], None
        ids = self._impulso_diaria_ids()
        if not ids:
            return [], None
        plantillas = self.env['product.template'].browse(sorted(ids)).filtered('website_published')
        items = [i for i in self._impulso_items(plantillas) if i['ahorro']]
        return items, (self._impulso_reloj(self._impulso()._oferta_diaria_fin()) if items else None)

    # ------------------------------------------------------------------ secciones de la portada
    def _impulso_limite(self):
        return self._impulso().max_por_seccion or 8

    def _impulso_ofertas(self):
        """Productos de la campaña activa con un precio de oferta REAL (menor que el de lista), con el reloj de la
        campaña. ``[]`` si no hay campaña con fecha de fin."""
        campana = self._impulso_campana()
        if not campana:
            return [], None
        base = self._dcasa_bw_productos(limit=self._impulso_limite() * 2)
        plantillas = self.env['product.template'].browse([i['producto'].id for i in base])
        items = [i for i in self._impulso_items(plantillas) if i['ahorro']]
        if self._impulso().mostrar_progreso:
            progreso = self._impulso_progreso([i['producto'] for i in items])
            for item in items:
                item['progreso'] = progreso.get(item['producto'].id)
        return items[:self._impulso_limite()], campana

    def _impulso_progreso(self, plantillas):
        """``{plantilla_id: % vendido}`` con ventas confirmadas desde el inicio de la campaña y existencias libres
        reales. Sin inventario controlado o sin ventas, el producto no sale en el diccionario."""
        ventana = self._dcasa_bw_ventana()
        if not ventana['inicio']:
            return {}
        desde, _hasta = limites_utc(ventana['inicio'], ventana['inicio'])
        salida = {}
        Linea = self.env['sale.order.line'].sudo()
        for p in plantillas:
            variantes = p.sudo().product_variant_ids
            if len(variantes) != 1 or self._impulso_libres(variantes) is None:
                continue
            [(vendidas,)] = Linea._read_group(
                [('product_id', '=', variantes.id), ('state', 'in', ('sale', 'done')), ('order_id.date_order', '>=',
                    desde)],
                aggregates=['product_uom_qty:sum'])
            libres = self._impulso_libres(variantes)
            if (vendidas or 0) > 0 and libres > 0:
                salida[p.id] = int(round(vendidas * 100 / (vendidas + libres)))
        return salida

    def _impulso_mas_vendidos(self):
        """Los publicados con más unidades vendidas (pedidos confirmados) en los últimos días configurados."""
        ajuste = self._impulso()
        desde = fields.Datetime.now() - timedelta(days=ajuste.dias_mas_vendidos)
        grupos = self.env['sale.order.line'].sudo()._read_group(
            [('state', 'in', ('sale', 'done')), ('order_id.date_order', '>=', desde),
             ('order_id.website_id', '=', self.id), ('product_id', '!=', False), ('is_delivery', '=', False),
             ('dcasa_promo_id', '=', False)],
            ['product_id'], ['product_uom_qty:sum'], order='product_uom_qty:sum desc', limit=120)
        ids = []
        for prod, _suma in grupos:
            if prod.product_tmpl_id.id not in ids:
                ids.append(prod.product_tmpl_id.id)
        publicados = self.env['product.template'].search(Domain.AND([self._dcasa_dominio_publicado(), [('id', 'in',
            ids)]]))
        ordenados = publicados.sorted(key=lambda p: ids.index(p.id))[:self._impulso_limite()]
        return self._impulso_items(ordenados)

    def _impulso_promos_items(self):
        """Tarjetas de los productos que alcanzan las promos «Lleva N, paga M» vigentes."""
        promos = self.env['dcasa.impulso.promo']._vigentes_del_sitio(self)
        if not promos:
            return []
        Plantilla = self.env['product.template']
        elegidas = Plantilla
        for promo in promos:
            if promo.alcance == 'productos':
                candidatas = promo.producto_ids
            elif promo.alcance == 'categorias':
                candidatas = Plantilla.search(Domain.AND([self._dcasa_dominio_publicado(), [
                    ('public_categ_ids', 'child_of', promo.categoria_ids.ids)]]), limit=60)
            else:
                candidatas = Plantilla.search(self._dcasa_dominio_publicado(), order='website_sequence asc', limit=60)
            elegidas |= promo._plantillas_que_alcanza(candidatas).filtered('website_published')
        return self._impulso_items(elegidas[:self._impulso_limite()])

    def _impulso_nuevos(self):
        ajuste = self._impulso()
        desde = fields.Datetime.now() - timedelta(days=ajuste.dias_nuevos)
        productos = self.env['product.template'].search(
            Domain.AND([self._dcasa_dominio_publicado(), [('create_date', '>=', desde), ('type', '!=', 'combo')]]),
            order='create_date desc, id desc', limit=self._impulso_limite())
        return self._impulso_items(productos)

    def _impulso_combos(self):
        productos = self.env['product.template'].search(
            Domain.AND([self._dcasa_dominio_publicado(), [('type', '=', 'combo')]]),
            order='website_sequence asc, id desc', limit=self._impulso_limite())
        return self._impulso_items(productos)

    def _impulso_chips(self):
        """Categorías de la tienda con algo publicado, su ícono y cuántos productos hay (dato real)."""
        chips = []
        for categoria in self.env['product.public.category'].sudo().search([('parent_id', '=', False)],
            order='sequence, id'):
            cantidad = self.env['product.template'].sudo().search_count(Domain.AND([
                self._dcasa_dominio_publicado(), [('public_categ_ids', 'child_of', categoria.id)]]))
            if cantidad:
                chips.append({'nombre': categoria.name, 'icono': categoria.dcasa_icono or 'fa-tag',
                    'cantidad': cantidad,
                              'url': f"/shop/category/{self.env['ir.http']._slug(categoria)}"})
        return chips

    def _impulso_banners(self):
        """Banners vigentes: el de la campaña (con su reloj) y los que escribió la dueña."""
        ajuste = self._impulso()
        hoy = fields.Date.context_today(self.with_context(tz='America/Panama'))
        salida = []
        campana = self._impulso_campana()
        if campana:
            salida.append({'titulo': campana['nombre'], 'subtitulo': campana['frase'],
                'boton': self.env._('Ver las ofertas'),
                           'enlace': '/promociones', 'estilo': 'marino', 'imagen': False, 'reloj': campana, 'id': 0})
        for banner in ajuste.banner_ids.filtered('activo'):
            if (banner.desde and banner.desde > hoy) or (banner.hasta and banner.hasta < hoy):
                continue
            salida.append({'titulo': banner.titulo, 'subtitulo': banner.subtitulo, 'boton': banner.boton or '',
                           'enlace': banner.enlace, 'estilo': banner.estilo, 'imagen': bool(banner.imagen),
                           'reloj': None, 'id': banner.id})
        return salida[:5]

    # ------------------------------------------------------------------ cualquier pantalla: la oferta de turno
    def _impulso_oferta_de_turno(self):
        """Para el carrito, el pago, la confirmación y Mi cuenta: la campaña viva con su reloj y, si hay, lo más
        vendido para seguir comprando. Todo con datos reales; vacío si no hay nada."""
        if not self._impulso_on():
            return None
        campana = self._impulso_campana()
        umbral = self._impulso_umbral_envio()
        if not (campana or umbral):
            return None
        return {'campana': campana, 'umbral': umbral}
