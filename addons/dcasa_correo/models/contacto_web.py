"""Un mensaje del formulario de contacto del sitio: su etiqueta y el aviso al correo de la tienda.

* La etiqueta «Contacto del sitio web» se busca por nombre y, si no existe, se crea.
* El aviso va SOLO al correo de la empresa (clase ``contacto`` de la política: nunca a un cliente) y sale aunque los
  correos a clientes estén apagados, como la prueba. Sin correo de la empresa no se manda nada.
* Lo que escribió la persona viaja como texto (escapado): nunca como HTML.
* Tope: ``TOPE_POR_HORA`` avisos por hora. Pasado el tope los mensajes se guardan igual, sin aviso (un robot llenando
  el formulario no llena el buzón ni gasta el cupo del correo).
"""
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import fields, models
from odoo.tools import email_normalize

from . import politica

ETIQUETA = 'Contacto del sitio web'
TOPE_POR_HORA = 30


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    def _dcasa_etiqueta_contacto_web(self):
        Etiqueta = self.env['crm.tag'].sudo()
        return Etiqueta.search([('name', '=', ETIQUETA)], limit=1) or Etiqueta.create({'name': ETIQUETA})

    def _dcasa_contacto_del_sitio(self):
        """Etiqueta la oportunidad y avisa al correo de la tienda. Devuelve el ``mail.mail`` (vacío si no se mandó)."""
        self.ensure_one()
        etiqueta = self._dcasa_etiqueta_contacto_web()
        self.sudo().tag_ids = [(4, etiqueta.id)]
        Correo = self.env['mail.mail'].sudo()
        empresa = self.company_id or self.env.company
        destino = email_normalize(empresa.sudo().email or '')
        if not destino:
            return Correo
        hace_una_hora = fields.Datetime.now() - timedelta(hours=1)
        recientes = self.sudo().with_context(active_test=False).search_count(
            [('tag_ids', 'in', etiqueta.ids), ('create_date', '>=', hace_una_hora)])
        if recientes > TOPE_POR_HORA:
            return Correo
        filas = [('Nombre', self.contact_name or self.partner_name), ('Teléfono', self.phone),
                 ('Correo', self.email_from), ('Asunto', self.name)]
        cuerpo = Markup('<p>Alguien escribió por el formulario de contacto del sitio web.</p>')
        cuerpo += Markup('<p>%s</p>') % Markup('<br/>').join(
            Markup('<strong>%s:</strong> %s') % (rotulo, valor) for rotulo, valor in filas if valor)
        mensaje = (self.description and str(self.description)) or ''
        if mensaje:
            # ``description`` es HTML que Odoo ya limpió al guardarlo; aquí va como lo guardó.
            cuerpo += Markup('<p><strong>Mensaje:</strong></p>') + Markup('<div>%s</div>') % Markup(mensaje)
        cuerpo += Markup('<p>Quedó guardado en el sistema con la etiqueta «%s». Para contestarle, escríbele a su '
                         'correo o a su teléfono.</p>') % escape(ETIQUETA)
        correo = Correo.create({
            'subject': f'{ETIQUETA}: {(self.name or "").strip()[:120] or "sin asunto"}',
            'body_html': cuerpo,
            'email_to': destino,
            'email_from': self.env['dcasa.correo'].sudo()._remitente_formateado(),
            'headers': repr({politica.CABECERA_CORREO: politica.CLASE_CONTACTO}),
            'auto_delete': True,
        })
        return correo
