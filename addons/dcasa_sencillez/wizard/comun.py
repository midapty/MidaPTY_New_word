# ruff: noqa: E501
"""Lo común de «Devolver o cambiar» y «Anular o corregir»: el resumen «Qué va a pasar» y el aviso a Gerencia.
Solo métodos privados: lo único público de cada asistente son sus botones."""
from markupsafe import Markup

from odoo import models

RESUMEN_ACTIVIDAD = 'Devolver, cambiar o anular'


class SencillezComun(models.AbstractModel):
    _name = 'dcasa.sencillez.comun'
    _description = 'Base de «Devolver o cambiar» y «Anular o corregir»'

    def _html(self, renglones):
        """Los renglones del resumen: cada uno es ``(etiqueta, texto)`` o un texto suelto."""
        partes = Markup('')
        for renglon in renglones:
            if isinstance(renglon, tuple):
                partes += Markup('<li><b>%s</b> %s</li>') % renglon
            elif renglon:
                partes += Markup('<li>%s</li>') % renglon
        return Markup('<ul class="mb-0">%s</ul>') % partes if partes else Markup('')

    def _avisar_gerencia(self, orden, texto):
        """Una actividad para Gerencia (o quien administra): alguien del equipo pide hacer esto. No repite la abierta."""
        resumen = self.env._(RESUMEN_ACTIVIDAD)
        Usuarios = self.env['res.users'].sudo()
        destino = Usuarios
        for xmlid in ('dcasa_base.group_gerencia', 'base.group_system'):
            grupo = self.env.ref(xmlid, raise_if_not_found=False)
            if grupo:
                destino = Usuarios.search([
                    ('share', '=', False), ('active', '=', True), ('all_group_ids', 'in', grupo.ids)])
                if destino:
                    break
        orden = orden.sudo()
        hechos = 0
        for usuario in destino:
            if self.env['mail.activity'].sudo().search_count([
                    ('res_model', '=', 'sale.order'), ('res_id', '=', orden.id), ('user_id', '=', usuario.id),
                    ('summary', '=', resumen)], limit=1):
                continue
            orden.activity_schedule('mail.mail_activity_data_todo', summary=resumen,
                                    note=Markup('<p>%s</p>') % texto, user_id=usuario.id)
            hechos += 1
        return hechos

    def _aviso_listo(self, titulo, mensaje, siguiente=None, tipo='success'):
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': titulo, 'message': mensaje, 'type': tipo, 'sticky': False,
            'next': siguiente or {'type': 'ir.actions.act_window_close'}}}

    def _abrir_pedido(self, orden):
        return {'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': orden.id,
                'view_mode': 'form', 'views': [[False, 'form']], 'target': 'current'}
