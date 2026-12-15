from odoo import api, models


class MailTemplate(models.Model):
    _inherit = 'mail.template'

    @api.model
    def _dcasa_copiar_redaccion(self, origen_xmlid, destino_xmlid):
        """Pone el asunto, el cuerpo y la descripción de una plantilla nuestra sobre otra de Odoo, igual en todos los
        idiomas activos. Odoo guarda de fábrica sus plantillas en «usted» (y su traducción); un dato de otro módulo no
        la
        puede reescribir, y una traducción vieja seguiría mandando en el idioma de la tienda."""
        origen = self.env.ref(origen_xmlid, raise_if_not_found=False)
        destino = self.env.ref(destino_xmlid, raise_if_not_found=False)
        if not origen or not destino:
            return
        base = origen.with_context(lang='en_US')
        valores = {'subject': base.subject, 'body_html': base.body_html, 'description': base.description}
        idiomas = {'en_US'} | {codigo for codigo, _nombre in self.env['res.lang'].get_installed()}
        for idioma in sorted(idiomas):
            destino.with_context(lang=idioma).write(valores)
