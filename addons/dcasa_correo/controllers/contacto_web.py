"""El formulario de contacto del sitio (/contactus) avisa al correo de la tienda.

Odoo guarda cada mensaje del formulario como una oportunidad (website_crm) y no avisa a nadie. Aquí, después de
guardarla, se le pone la etiqueta «Contacto del sitio web» y se manda un aviso al correo de la tienda
(``crm.lead._dcasa_contacto_del_sitio``). Si el aviso falla, el mensaje del cliente queda guardado igual.
"""
import logging

from odoo.addons.website.controllers import form

_logger = logging.getLogger(__name__)


class WebsiteForm(form.WebsiteForm):

    def insert_record(self, request, model_sudo, values, custom, meta=None):
        record_id = super().insert_record(request, model_sudo, values, custom, meta=meta)
        if model_sudo.model == 'crm.lead' and record_id:
            try:
                with request.env.cr.savepoint():
                    request.env['crm.lead'].sudo().browse(record_id)._dcasa_contacto_del_sitio()
            except Exception:
                _logger.exception('DCASA_CORREO no se pudo avisar del contacto del sitio (oportunidad %s)', record_id)
        return record_id
