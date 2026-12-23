import base64

from odoo import http
from odoo.addons.dcasa_mi_cuenta.controllers.main import OPINIONES, SESSION_AVISO, MiCuenta
from odoo.exceptions import UserError
from odoo.http import request

from ..models.resena import PESO_MAXIMO, limpiar_foto


class OpinionConFoto(MiCuenta):

    @http.route()
    def opiniones(self, **kwargs):
        archivo = request.httprequest.files.get('foto')
        kwargs.pop('foto', None)
        if (request.httprequest.method != 'POST' or not archivo or not archivo.filename
                or not request.website._impulso_on('resena_foto')):
            return super().opiniones(**kwargs)
        ficha = self._mc_con_sesion()[0]
        Resena = request.env['dcasa.resena']
        por_opinar = {str(plantilla.id) for plantilla in Resena._dcasa_por_resenar(ficha, request.website)}
        if str(kwargs.get('producto_id')) not in por_opinar:
            # No le toca opinar de eso (la tienda le dice por qué): su foto ni se abre.
            return super().opiniones(**kwargs)
        contenido = archivo.read(PESO_MAXIMO + 1)
        try:
            contenido = limpiar_foto(contenido)
        except ValueError:
            # Antes de guardar nada: la opinión se escribe una sola vez y no se podría completar después.
            request.session[SESSION_AVISO] = {
                'texto': 'No pudimos usar esa foto y tu opinión no se envió. Prueba con una foto en JPG o PNG de menos '
                         'de 12 MB, o envíala sin foto.', 'tipo': 'warning'}
            return request.redirect(OPINIONES)
        antes = Resena._dcasa_del_cliente(ficha)
        respuesta = super().opiniones(**kwargs)
        nueva = Resena._dcasa_del_cliente(ficha) - antes
        if len(nueva) == 1:
            try:
                nueva._poner_foto(contenido)
            except UserError as error:
                request.session[SESSION_AVISO] = {'texto': error.args[0], 'tipo': 'warning'}
        return respuesta

    @http.route('/opinion/foto/<int:resena_id>', type='http', auth='public', website=True, sitemap=False,
                readonly=True)
    def foto_de_opinion(self, resena_id, **kwargs):
        """La foto de una opinión ya publicada. Las demás no existen para el público."""
        resena = request.env['dcasa.resena'].sudo().browse(resena_id).exists()
        if not resena or not resena._foto_publicada():
            raise request.not_found()
        return request.make_response(base64.b64decode(resena.foto), [
            ('Content-Type', 'image/jpeg'), ('X-Content-Type-Options', 'nosniff'),
            ('Cache-Control', 'public, max-age=300')])
