"""Cuándo lleva la página el píxel de TikTok: encendido, con un ID válido, con el aviso de cookies, en producción, a
quien no es del personal y nunca en una página con datos de la persona. Las mismas reglas de Google Analytics
(``website_dcasa/models/analitica.py``). Aun así, el navegador no descarga nada hasta que la persona acepta.
"""
import re

from odoo import api, fields, models
from odoo.addons.website_dcasa.models.analitica import es_produccion, pagina_sin_analitica
from odoo.addons.website_dcasa.models.analitica_eventos import id_de_item
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools.json import scriptsafe as json_scriptsafe

# La dirección de entrega está a la vista en estas páginas.
RUTAS_DE_PAGO = re.compile(
    r'^(?:/[a-z]{2}(?:_[a-z]{2})?)?/shop/(?:checkout|extra_info|payment|confirmation)(?:/|$)', re.IGNORECASE)
RE_PIXEL = re.compile(r'^[A-Z0-9]{15,25}$')


def pagina_sin_tiktok(httprequest):
    return bool(RUTAS_DE_PAGO.match(httprequest.path or '')) or pagina_sin_analitica(httprequest)


class Website(models.Model):
    _inherit = 'website'

    tiktok_pixel_id = fields.Char('ID del píxel de TikTok')
    tiktok_pixel_activo = fields.Boolean('Píxel de TikTok encendido')
    tiktok_ventas = fields.Boolean('Avisar a TikTok las ventas pagadas')

    @api.constrains('tiktok_pixel_id', 'tiktok_pixel_activo', 'tiktok_ventas')
    def _check_tiktok(self):
        for sitio in self:
            if sitio.tiktok_pixel_id and not RE_PIXEL.match(sitio.tiktok_pixel_id):
                raise ValidationError(self.env._(
                    'El ID del píxel de TikTok son unas 20 letras mayúsculas y números, sin espacios. Cópialo otra vez '
                    'desde TikTok Ads Manager › Eventos.'))
            if sitio.tiktok_pixel_activo and not sitio.tiktok_pixel_id:
                raise ValidationError(self.env._('Para encender TikTok, primero pega el ID del píxel.'))
            if sitio.tiktok_ventas and not sitio.tiktok_pixel_activo:
                raise ValidationError(self.env._('Para avisar las ventas, enciende también el píxel de TikTok.'))

    def _tiktok_guardar(self, pixel_id, activo, ventas=False):
        """Lo que guarda la pantalla de Ajustes. Al encenderlo se enciende el aviso de cookies: sin él nadie acepta."""
        self.ensure_one()
        valores = {'tiktok_pixel_id': (pixel_id or '').strip().upper() or False, 'tiktok_pixel_activo': activo,
                   'tiktok_ventas': bool(activo and ventas)}
        if all((self[campo] or False) == valor for campo, valor in valores.items()):
            return
        if activo and not self.cookies_bar:
            valores['cookies_bar'] = True
        self.write(valores)
        if 'dcasa.tienda.pendiente' in self.env:
            self.env['dcasa.tienda.pendiente']._dcasa_marcar([0], 'tiktok')

    def _tiktok_del_sitio(self):
        """El ID si el sitio lo tiene encendido para esta visita, sin mirar la página; si no, ``None``."""
        self.ensure_one()
        if not (self.tiktok_pixel_activo and self.tiktok_pixel_id and self.cookies_bar and es_produccion()):
            return None
        return None if request and request.env.user._is_internal() else self.tiktok_pixel_id

    def _tiktok_html(self):
        pixel = self._tiktok_del_sitio()
        return None if pixel and request and pagina_sin_tiktok(request.httprequest) else pixel

    def _tiktok_referer_corto(self):
        """En una página con datos de la persona, que la siguiente no reciba su dirección como «de dónde vino»."""
        return bool(request and pagina_sin_tiktok(request.httprequest) and self._tiktok_del_sitio())


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def _tiktok_producto(self, combination_info):
        """El producto que se está viendo, en JSON, con el mismo id que manda el carrito al agregarlo."""
        return json_scriptsafe.dumps({
            'id': id_de_item(self), 'nombre': self._dcasa_nombre_cliente(),
            'precio': round(combination_info['price'] or 0.0, 2), 'moneda': combination_info['currency'].name})
