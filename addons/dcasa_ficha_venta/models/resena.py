"""La foto del cliente en su opinión.

La foto se vuelve a guardar desde cero (JPEG, sin los datos escondidos de la cámara, como la ubicación) y se publica
solo con la opinión aprobada. Gerencia puede publicar la opinión y dejar la foto fuera.
"""
import base64
import io
import threading

from PIL import Image, ImageOps, UnidentifiedImageError

from odoo import fields, models
from odoo.exceptions import AccessError, UserError

PESO_MAXIMO = 12 * 1024 * 1024
PIXELES_MAXIMOS = 60_000_000          # JPEG: se abre ya reducido
PIXELES_MAXIMOS_SIN_REDUCIR = 24_000_000   # PNG, WEBP y JPEG progresivo: enteros en la memoria
LADO_MAXIMO = 1280
FORMATOS = ('JPEG', 'PNG', 'WEBP')
UNA_A_LA_VEZ = threading.Lock()


def limpiar_foto(contenido):
    """La foto en JPEG, derecha, de 1280 px como mucho y sin metadatos. ``ValueError`` si no es una foto que sirva."""
    if not contenido or len(contenido) > PESO_MAXIMO:
        raise ValueError
    try:
        with UNA_A_LA_VEZ, Image.open(io.BytesIO(contenido), formats=FORMATOS) as foto:
            # MPO: el JPEG de los celulares que guardan dos fotos en una.
            reducible = foto.format in ('JPEG', 'MPO') and not foto.info.get('progressive')
            if foto.width * foto.height > (PIXELES_MAXIMOS if reducible else PIXELES_MAXIMOS_SIN_REDUCIR):
                raise ValueError
            foto.draft('RGB', (LADO_MAXIMO, LADO_MAXIMO))
            # Primero chica y después derecha y con transparencia: cada paso hace otra copia en la memoria.
            limpia = foto.convert('RGBA') if foto.mode == 'P' else foto
            limpia.thumbnail((LADO_MAXIMO, LADO_MAXIMO))
            limpia = ImageOps.exif_transpose(limpia).convert('RGBA')
    except (UnidentifiedImageError, OSError, SyntaxError, MemoryError, Image.DecompressionBombError) as error:
        raise ValueError from error
    fondo = Image.new('RGB', limpia.size, 'white')
    fondo.paste(limpia, mask=limpia.getchannel('A'))
    salida = io.BytesIO()
    fondo.save(salida, 'JPEG', quality=85, optimize=True)
    return salida.getvalue()


class DcasaResena(models.Model):
    _inherit = 'dcasa.resena'

    foto = fields.Image('Foto del cliente', readonly=True, max_width=LADO_MAXIMO, max_height=LADO_MAXIMO)
    foto_oculta = fields.Boolean('No publicar la foto', readonly=True)

    def _poner_foto(self, contenido):
        """La foto que sube el cliente con su opinión recién escrita."""
        self.ensure_one()
        try:
            limpia = limpiar_foto(contenido)
        except ValueError:
            raise UserError(self.env._(
                'No pudimos usar esa foto. Prueba con una en JPG o PNG de menos de 12 MB.')) from None
        self.sudo().foto = base64.b64encode(limpia)

    def action_foto(self):
        """Botón «No publicar la foto» / «Publicar la foto»."""
        usuario = self.env.user
        if not (usuario.has_group('dcasa_base.group_gerencia') or usuario.has_group('base.group_system')):
            raise AccessError(self.env._('Solo Gerencia o un administrador decide si se publica la foto.'))
        self.check_access('read')
        # sudo: el grupo ya se comprobó; nadie más escribe en una opinión.
        for resena in self.sudo():
            resena.foto_oculta = not resena.foto_oculta
        self._dcasa_renovar_fichas(self.product_tmpl_id)

    def _foto_publicada(self):
        self.ensure_one()
        return bool(self.estado == 'aprobada' and self.foto and not self.foto_oculta
                    and self.env['website'].get_current_website()._impulso_on('resena_foto'))

    def _dcasa_publicadas(self, plantilla):
        datos = super()._dcasa_publicadas(plantilla)
        if self.env['website'].get_current_website()._impulso_on('resena_foto'):
            for opinion in datos['opiniones']:
                if opinion['resena']._foto_publicada():
                    opinion['foto'] = f"/opinion/foto/{opinion['resena'].id}"
        return datos
