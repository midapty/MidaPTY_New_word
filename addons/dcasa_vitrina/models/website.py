"""Lo que arma la portada de la vitrina: categorías con foto, novedades, una sección por categoría y los beneficios.

Todo sale del catálogo y de los Ajustes (nada escrito a mano): los productos publicados de cada categoría, su foto real,
su precio de la tarifa del visitante y sus insignias reales (``website._impulso_items``: «Nuevo», «Quedan pocas», «-X %»
solo con datos que existen). Los productos con existencias van primero; los agotados, al final.
"""
import re

from odoo import fields, models
from odoo.addons.website_dcasa.models.website import CATEGORIAS_PORTADA
from odoo.fields import Domain

from ..limpieza import nombre_sin_codigo

# Palabras que no dicen qué es el producto.
_VACIAS = frozenset('para como unidades unidad pack paquete set juego color talla tamaño piezas pieza pares'.split())


def _palabras(nombre):
    texto = nombre_sin_codigo(nombre or '').lower()
    return {p for p in re.findall(r'[a-záéíóúñü]{4,}', texto) if p not in _VACIAS}


class Website(models.Model):
    _inherit = 'website'

    dcasa_vitrina_activa = fields.Boolean(
        'Vitrina nueva', default=True,
        help='Encendida: la portada por categorías, la tarjeta única, la ficha de venta y los nombres sin la '
             'referencia del proveedor. Apagada: el sitio vuelve a verse como antes del rediseño.')

    # ------------------------------------------------------------------ productos
    def _vitrina_buscar(self, dominio, limit, order='website_sequence asc, id desc', excluir=None):
        """Publicados del dominio, con foto, primero los que tienen existencias. Devuelve plantillas."""
        self.ensure_one()
        dominio = Domain.AND([self._dcasa_dominio_publicado(), dominio, [('image_128', '!=', False)]])
        if excluir:
            dominio = Domain.AND([dominio, [('id', 'not in', excluir.ids)]])
        Plantilla = self.env['product.template']
        candidatos = Plantilla.search(dominio, limit=limit * 3, order=order)
        con, sin = Plantilla, Plantilla
        for plantilla in candidatos:
            if plantilla._dcasa_disponibilidad_ficha()['estado'] == 'agotado':
                sin |= plantilla
            else:
                con |= plantilla
        return (con | sin)[:limit]

    def _vitrina_items(self, plantillas):
        return self._impulso_items(plantillas) if plantillas else []

    def _vitrina_novedades(self, limit=10):
        return self._vitrina_items(self._vitrina_buscar([], limit, order='create_date desc, id desc'))

    def _vitrina_estrellas(self, limit=3):
        """«Nuestros favoritos»: los productos marcados como estrella (hasta 3), primero los que tienen existencias,
        cada uno con su frase y sus viñetas reales. Sin ninguno marcado, la sección no sale."""
        self.ensure_one()
        plantillas = self._vitrina_buscar([('dcasa_estrella', '=', True)], limit)
        return [dict(item, estrella=item['producto']._vitrina_estrella()) for item in self._vitrina_items(plantillas)]

    def _vitrina_secciones(self, limit=10):
        """Una sección por categoría de la portada con productos: nombre, enlace, cuántos hay y sus productos."""
        self.ensure_one()
        secciones = []
        for clave, _nombre in CATEGORIAS_PORTADA:
            categoria = self._dcasa_categoria(clave)
            if not categoria:
                continue
            plantillas = self._vitrina_buscar([('public_categ_ids', 'child_of', categoria.sudo().id)], limit)
            if not plantillas:
                continue
            secciones.append({
                'clave': clave, 'nombre': categoria.sudo().name, 'url': self._dcasa_categoria_url(clave),
                'cantidad': self._dcasa_categoria_cantidad(clave), 'items': self._vitrina_items(plantillas),
                'portada': self._vitrina_foto_pareja(plantillas),
            })
        return secciones

    def _vitrina_relacionados(self, producto, limit=10):
        """«También te puede gustar»: primero las alternativas que el equipo eligió en el producto; después, de la misma
        categoría principal, los que más se parecen por el nombre (comparten palabras: «faja» con «faja»), y entre
        iguales, los que tienen existencias. Sin el producto que se está viendo."""
        self.ensure_one()
        alternativas = producto.alternative_product_ids.filtered_domain(self._dcasa_dominio_publicado())
        categoria = producto._vitrina_categoria()
        dominio = [('public_categ_ids', 'child_of', categoria.id)] if categoria else []
        propias = _palabras(producto.name)
        # Los que comparten una palabra del nombre (las 3 más largas), y después el resto de la categoría.
        claves = sorted(propias, key=len, reverse=True)[:3]
        parecidos = self._vitrina_buscar(
            Domain.AND([dominio, Domain.OR([[('name', 'ilike', clave)] for clave in claves])]), limit,
            excluir=producto | alternativas) if claves else self.env['product.template']
        candidatos = parecidos | self._vitrina_buscar(dominio, limit, excluir=producto | alternativas | parecidos)
        orden = {p.id: i for i, p in enumerate(candidatos)}   # _vitrina_buscar ya puso primero lo que hay
        candidatos = candidatos.sorted(lambda p: (-len(propias & _palabras(p.name)), orden[p.id]))
        return self._vitrina_items((alternativas | candidatos)[:limit])

    @staticmethod
    def _vitrina_foto_pareja(plantillas):
        """La primera con la foto de fondo blanco (para que la portada se vea pareja); si ninguna, la primera."""
        return next((p for p in plantillas if p.dcasa_foto_fondo_limpio), plantillas[:1])

    # ------------------------------------------------------------------ hero
    def _vitrina_hero_categorias(self, secciones, limit=3):
        """Las categorías que van en el hero, cada una con UNA foto de fondo blanco: dice de un vistazo qué vende la
        tienda (la auditoría: «una sola idea arriba», en vez de 4 productos sin relación entre sí)."""
        return [s for s in secciones if s['portada']][:limit]

    @staticmethod
    def _vitrina_hero_lista(categorias):
        """«Belleza, hogar y salud»: los nombres reales de las categorías del hero, como una frase."""
        nombres = [c['nombre'] for c in categorias]
        if not nombres:
            return ''
        frase = nombres[0] if len(nombres) == 1 else ', '.join(nombres[:-1]) + ' y ' + nombres[-1]
        return frase[:1].upper() + frase[1:].lower()

    # ------------------------------------------------------------------ beneficios
    def _vitrina_beneficios(self):
        """Solo lo que es verdad hoy: la entrega a domicilio (la tienda vende en línea), las formas de pago habilitadas
        y WhatsApp si hay número. Sin dato, la pieza no sale."""
        self.ensure_one()
        gratis = self._dcasa_envio_gratis_activo()
        beneficios = [{'icono': 'fa-truck', 'titulo': 'Envío gratis' if gratis else 'Entrega a domicilio',
                       'texto': 'En todo Panamá' if gratis else self.dcasa_zonas_entrega or 'En Panamá'}]
        pagos = self._dcasa_metodos_pago_a_la_vista()
        if pagos:
            contra = next((p for p in pagos if 'contra' in p.lower()), None)
            if contra:
                beneficios.append({'icono': 'fa-money', 'titulo': contra, 'texto': 'Pagas cuando lo recibes'})
            otros = [p for p in pagos if p != contra]
            if otros:
                beneficios.append({'icono': 'fa-credit-card', 'titulo': 'Formas de pago', 'texto': ', '.join(otros)})
        if self._dcasa_whatsapp_numero():
            beneficios.append({'icono': 'fa-whatsapp', 'titulo': 'Te ayudamos', 'texto': 'Escríbenos por WhatsApp',
                               'url': self._dcasa_whatsapp_url()})
        return beneficios
