"""Los adjuntos de una factura, un pago o un documento electrónico ya publicados no se cambian ni se borran.

Odoo guarda ahí el PDF de la factura y a veces los comprobantes del pago. Quien puede escribir en la factura (la
Vendedora y Caja, por Facturación) podía cambiar el contenido de ese adjunto o borrarlo (auditoría de seguridad, M2).
Desde ahora solo Gerencia y los administradores, o el sistema (``sudo``: Odoo crea y regenera el PDF por dentro).

* «Publicado»: la factura publicada (``posted``), el pago que ya no es borrador, el documento electrónico que ya salió
  de borrador. Un borrador sigue siendo de quien lo trabaja.
* Subir un adjunto nuevo y bajar los que hay no cambia: solo cambiar el archivo, el nombre, a quién pertenece o
  borrarlo.
* Odoo ya cuida el rastro de auditoría de los PDF en las empresas con ese ajuste; esto lo exige siempre.

Pruebas: ``tests/test_seguridad_roles.py``.
"""
from odoo import models
from odoo.exceptions import AccessError

GRUPOS_QUE_CAMBIAN = ('dcasa_base.group_gerencia', 'base.group_system')
# Lo que cambia QUÉ es el adjunto o a QUIÉN pertenece. Lo demás (el token de un enlace, el contador de descargas) no.
CAMPOS_QUE_LO_CAMBIAN = frozenset({
    'raw', 'datas', 'db_datas', 'store_fname', 'name', 'mimetype', 'res_model', 'res_id', 'res_field', 'type', 'url',
})
# Modelo -> condición del registro que dice «ya está publicado».
PUBLICADO = {
    'account.move': [('state', '=', 'posted')],
    'account.payment': [('state', '!=', 'draft')],
    'dcasa.fe.documento': [('estado', '!=', 'borrador')],
}


class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _dcasa_de_documento_publicado(self):
        """Los adjuntos de estos (``self``) que cuelgan de un documento ya publicado."""
        env = self.env
        if env.su:
            return self.browse()
        por_modelo = {}
        for adjunto in self.sudo():
            if adjunto.res_model in PUBLICADO and adjunto.res_id:
                por_modelo.setdefault(adjunto.res_model, {})[adjunto.id] = adjunto.res_id
        elegidos = self.browse()
        for modelo, pares in por_modelo.items():
            if modelo not in env:
                continue
            publicados = set(env[modelo].sudo().search(
                [('id', 'in', list(set(pares.values())))] + PUBLICADO[modelo]).ids)
            elegidos |= self.browse([adjunto for adjunto, res_id in pares.items() if res_id in publicados])
        return elegidos

    def _dcasa_exigir_gerencia_si_publicado(self):
        if self.env.su or any(self.env.user.has_group(grupo) for grupo in GRUPOS_QUE_CAMBIAN):
            return
        if self._dcasa_de_documento_publicado():
            raise AccessError(self.env._(
                'Ese archivo es de un documento ya publicado (factura, cobro o documento electrónico): solo Gerencia '
                'puede cambiarlo o borrarlo.'))

    def write(self, vals):
        if CAMPOS_QUE_LO_CAMBIAN.intersection(vals):
            self._dcasa_exigir_gerencia_si_publicado()
        return super().write(vals)

    def unlink(self):
        self._dcasa_exigir_gerencia_si_publicado()
        return super().unlink()
