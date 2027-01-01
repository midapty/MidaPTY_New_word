"""El tablero de entrada de cada sección del panel (Ventas, y después Envíos, Productos…).

Qué lleva cada uno vive en un solo archivo, ``data/tableros.json``: arriba las cifras del día, en medio «Espera por ti»
(lo que pide una acción, con su conteo) y abajo los botones grandes a cada herramienta de la sección. Aquí se lee, se
filtra por lo que la persona puede ver (los mismos menús que le deja ver Odoo) y se cuenta con sus permisos: nadie ve
el conteo de una lista que no puede abrir. No se inventa ninguna cifra: las de arriba son las mismas del Inicio
(``dcasa.tablero``) y los conteos salen del dominio de la acción de cada menú.
"""
import json
import logging

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools.misc import file_path
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)

RUTA_TABLEROS = 'dcasa_interfaz/data/tableros.json'


def leer_tableros():
    with open(file_path(RUTA_TABLEROS), encoding='utf-8') as archivo:
        return json.load(archivo)


class DcasaTableroSeccion(models.AbstractModel):
    _name = 'dcasa.tablero.seccion'
    _description = 'Tablero de entrada de una sección del panel'

    @api.model
    def datos(self, seccion):
        """Lo que pinta ``static/src/js/tablero_seccion.js``. Una sección que no existe devuelve ``False``."""
        if not self.env.user._is_internal():
            raise AccessError(self.env._('Los tableros del panel son solo para el equipo.'))
        definicion = leer_tableros()['secciones'].get(seccion)
        if not definicion:
            return False
        visibles = self.env['ir.ui.menu']._visible_menu_ids(False)
        moneda = self.env.company.currency_id

        def menu_de(xmlid):
            menu = self.env.ref(xmlid, raise_if_not_found=False)
            if not menu or menu._name != 'ir.ui.menu':
                return None
            # El menú y todas sus carpetas: Odoo da por visible una pantalla sin grupos aunque cuelgue de una carpeta
            # que la persona no ve (en el menú no llega a ella); aquí se abriría con un botón.
            menu = menu.sudo()
            rama = menu
            while rama:
                if rama.id not in visibles:
                    return None
                rama = rama.parent_id
            return menu

        principal = None
        if definicion.get('principal'):
            menu = menu_de(definicion['principal']['xmlid'])
            if menu:
                principal = {'menu_id': menu.id, 'titulo': definicion['principal'].get('titulo') or menu.name}

        espera = []
        for item in definicion.get('espera', []):
            menu = menu_de(item['xmlid'])
            cuenta = self._contar(menu) if menu else None
            if cuenta is None:
                continue
            espera.append({
                'clave': item['clave'], 'menu_id': menu.id, 'xmlid': item['xmlid'], 'cuenta': cuenta,
                'texto': item['uno'] if cuenta == 1 else item['varios'], 'al_dia': item.get('al_dia') or menu.name,
                'icono': item.get('icono') or 'fa-circle-o', 'tono': item.get('tono') or 'info',
            })

        herramientas = []
        for grupo in definicion.get('herramientas', []):
            items = []
            for item in grupo['items']:
                menu = menu_de(item['xmlid'])
                if menu:
                    items.append({'menu_id': menu.id, 'xmlid': item['xmlid'], 'titulo': item.get('titulo') or menu.name,
                                  'detalle': item.get('detalle') or '', 'icono': item.get('icono') or 'fa-circle-o'})
            if items:
                herramientas.append({'titulo': grupo['titulo'], 'items': items})

        cifras = self._de_la_seccion('cifras', definicion, menu_de) or []
        lista = self._de_la_seccion('lista', definicion, menu_de) or None
        return {
            'lista': lista,
            'seccion': seccion, 'titulo': definicion['titulo'], 'bajada': definicion.get('bajada') or '',
            'moneda': {'simbolo': moneda.symbol, 'antes': moneda.position == 'before'},
            'principal': principal, 'cifras': cifras, 'espera': espera, 'herramientas': herramientas,
        }

    def _de_la_seccion(self, que, definicion, menu_de):
        """Las cifras de arriba (``_cifras_<nombre>``) o la lista corta propia de la sección (``_lista_<nombre>``; en
        Envíos, lo que se le debe a cada chofer). Si falla, la persona no se queda sin sus herramientas."""
        metodo = getattr(self, f"_{que}_{definicion.get(que, '')}", None)
        if not metodo:
            return None
        try:
            return metodo(menu_de)
        except Exception:
            _logger.exception('Tablero de %s: no se pudo leer «%s»', definicion.get('titulo'), que)
            return None

    # ------------------------------------------------------------------
    # Conteos
    # ------------------------------------------------------------------

    def _contar(self, menu):
        """Cuántos registros muestra la lista de ese menú para quien mira: el dominio de la acción y, si la acción abre
        con un filtro puesto (``search_default_<filtro>``), también el de ese filtro. ``None`` si no es una lista, si la
        persona no puede leer ese modelo o si algo no se pudo evaluar (mejor sin conteo que con uno falso)."""
        accion = menu.action
        if not accion or accion._name != 'ir.actions.act_window' or accion.res_model not in self.env:
            return None
        Modelo = self.env[accion.res_model]
        if not Modelo.has_access('read'):
            return None
        try:
            contexto = dict(accion._get_eval_context(), context_today=lambda: fields.Date.context_today(self),
                            active_id=False, active_ids=[], allowed_company_ids=self.env.companies.ids)
            dominio = Domain(safe_eval(accion.domain or '[]', contexto))
            contexto_accion = safe_eval(accion.context or '{}', contexto)
            puestos = [clave[len('search_default_'):] for clave, valor in contexto_accion.items()
                       if clave.startswith('search_default_') and valor]
            if puestos:
                vista = Modelo.get_view(accion.search_view_id.id or False, 'search')
                arbol = etree.fromstring(vista['arch'])
                for nombre in puestos:
                    filtros = arbol.xpath("//filter[@name=$nombre]", nombre=nombre)
                    if not filtros or not filtros[0].get('domain'):
                        return None
                    dominio &= Domain(safe_eval(filtros[0].get('domain'), contexto))
            return Modelo.search_count(dominio)
        except Exception:
            _logger.exception('Tablero de sección: no se pudo contar «%s»', menu.name)
            return None

    # ------------------------------------------------------------------
    # Cifras de cada sección
    # ------------------------------------------------------------------

    def _cifras_ventas(self, menu_de):
        """Las mismas cifras del Inicio (una sola definición de «vendido», «cobrado» y «por cobrar»): lo vendido hoy,
        lo cobrado hoy, lo que falta por cobrar y la semana. Cada quien ve las que ve en su Inicio."""
        Tablero = self.env['dcasa.tablero']
        if not Tablero._puede('sale.order'):
            return []
        hoy = fields.Date.context_today(self)
        propio = Tablero._solo_lo_propio()
        permisos = Tablero._permisos(propio)
        datos = {'cifras': [], 'cobros': [], 'total_cobrado': 0.0, 'semana': [], 'top': []}
        Tablero._cifras_de_ventas(datos, hoy, propio)
        if permisos['ver_cobros']:
            Tablero._cobros_de_hoy(datos, hoy)
        por_clave = {c['clave']: c for c in datos['cifras']}

        def menu_id(xmlid):
            menu = menu_de(xmlid)
            return menu.id if menu else False

        cifras = []
        ventas = por_clave.get('ventas_hoy')
        if ventas:
            cifras.append({
                'clave': 'ventas_hoy', 'titulo': 'Vendido hoy', 'icono': 'fa-shopping-bag', 'formato': 'moneda',
                'valor': ventas['valor'],
                'detalle': ' · '.join(t for t in (ventas.get('detalle'), ventas.get('nota')) if t),
                'menu_id': menu_id('dcasa_base.menu_dcasa_ventas_hoy')})
        if permisos['ver_cobros']:
            formas = ' · '.join(c['forma'] for c in datos['cobros'])
            cifras.append({
                'clave': 'cobrado_hoy', 'titulo': 'Cobrado hoy', 'icono': 'fa-money', 'formato': 'moneda',
                'valor': datos['total_cobrado'], 'detalle': formas or 'Todavía sin cobros',
                'menu_id': menu_id('dcasa_base.menu_dcasa_cobros_hoy')})
        cifra = self._por_cobrar_en_pedidos(menu_de) if permisos['ver_cobros'] else None
        if cifra:
            cifras.append(cifra)
        if permisos['completo'] and datos['semana']:
            cifras.append({
                'clave': 'semana', 'titulo': 'Ventas de la semana', 'icono': 'fa-line-chart', 'formato': 'moneda',
                'valor': sum(dia['monto'] for dia in datos['semana']), 'detalle': 'Los últimos 7 días · sin ITBMS',
                'menu_id': menu_id('dcasa_interfaz.menu_dcasa_ventas_por_dia')})
        cotizaciones = por_clave.get('cotizaciones') or por_clave.get('mis_cotizaciones')
        if cotizaciones and not cifras[3:]:
            cifras.append({
                'clave': 'cotizaciones', 'titulo': cotizaciones['titulo'], 'icono': 'fa-file-o', 'formato': 'numero',
                'valor': cotizaciones['valor'], 'detalle': 'Propuestas que aún no son pedido',
                'menu_id': menu_id('sale.menu_sale_quotations')})
        return cifras

    def _por_cobrar_en_pedidos(self, menu_de):
        """Lo que falta por cobrar de los pedidos confirmados: la suma de la lista «Pedidos por cobrar» (su mismo
        dominio), para que la cifra y la lista digan lo mismo. Sin esa lista (módulo sin instalar o sin permiso), no
        hay cifra."""
        menu = menu_de('dcasa_sencillez.menu_por_cobrar')
        accion = menu.action if menu else None
        if not accion or accion._name != 'ir.actions.act_window' or accion.res_model != 'sale.order':
            return None
        pedidos = self.env['sale.order'].search(safe_eval(accion.domain or '[]', accion._get_eval_context()))
        cuantos = len(pedidos)
        return {
            'clave': 'por_cobrar', 'titulo': 'Por cobrar', 'icono': 'fa-hourglass-half', 'formato': 'moneda',
            'valor': sum(pedidos.mapped('dcasa_por_cobrar')),
            'detalle': f"{cuantos} pedido{'' if cuantos == 1 else 's'} · con ITBMS", 'menu_id': menu.id}
