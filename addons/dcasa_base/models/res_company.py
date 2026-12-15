from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pa_dv = fields.Char(related='partner_id.l10n_pa_dv', readonly=False)

    def _dcasa_nombre_de_archivo(self, base, extension=''):
        """``cotizacion-<negocio>.pdf``: el nombre de un archivo que baja el cliente o la dueña, con el nombre de la
        empresa
        (leído de la ficha, nunca escrito a mano). Sin nombre usable, solo ``base`` (``cotizacion.pdf``)."""
        self.ensure_one()
        # Odoo 19 ya no trae ``odoo.tools.slugify``: el slug vive en ir.http.
        negocio = self.env['ir.http']._slugify(self.sudo().name or '')
        extension = ('.' + extension.lstrip('.')) if extension else ''
        return f'{base}-{negocio}{extension}' if negocio else f'{base}{extension}'
