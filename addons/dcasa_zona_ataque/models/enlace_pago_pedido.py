"""«Enlace de pago» en la cotización (auditoría de comodidad, 2027-01-01).

Hasta hoy el enlace único (``/mi-compra``, ``compra_cliente.py``) solo se sacaba desde el chat del cliente
(Conversaciones o la Zona): con la cotización abierta había que ir a buscar su conversación. «Enviar por WhatsApp» de
la cotización manda otra cosa (la página del portal). Este botón saca EL MISMO enlace desde el pedido y abre WhatsApp
con el mensaje escrito, como «Enviar por WhatsApp».

No trae reglas nuevas: quién puede (la persona de la Zona siempre; la vendedora con «Enlace de pago para las
vendedoras» encendido y solo en una venta que puede editar; un agente de IA nunca), qué hace falta y cuándo sale el
enlace único o el de siempre (una venta ya confirmada) lo deciden ``dcasa.enlace.pago`` y ``dcasa.compra.enlace``.
Una zona sin tarifa pide leer y confirmar un aviso: eso sigue en el chat (aquí se dice y no sale nada).
"""
from odoo import models
from odoo.addons.dcasa_base import whatsapp
from odoo.addons.dcasa_socios.models import reglas as RSOC
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import formatLang


class SaleOrderEnlaceDePagoDesdeElPedido(models.Model):
    _inherit = 'sale.order'

    def action_dcasa_enlace_de_pago(self):
        """Saca el enlace de pago de ESTA venta y abre WhatsApp con el mensaje para su cliente."""
        self.ensure_one()
        self.check_access('write')
        usuario = self.env.user
        if usuario._brian_es_agente():
            raise AccessError(self.env._('El enlace de pago desde el pedido lo saca una persona.'))
        if not usuario.has_group('dcasa_zona_ataque.group_za_persona'):
            self.env['dcasa.conversacion']._exigir_enlace_pago_encendido()
        celular = RSOC.celular_normal(self.partner_id.phone or self.partner_id.dcasa_celular)
        if not RSOC.celular_valido(celular):
            raise UserError(self.env._(
                '%s no tiene un celular de Panamá anotado. Escríbelo en el contacto (8 números, como 6123-4567).',
                self.partner_id.display_name))
        Reglas, Compra = self.env['dcasa.enlace.pago'], self.env['dcasa.compra.enlace']
        Reglas._exigir_cobrable(self)
        faltantes = Reglas._faltantes(self)
        if Compra._sirve_para(self, usuario, faltantes):
            Reglas._exigir_que_se_envie(self)
            if self.sudo()._dcasa_aparte_por_confirmar():
                raise UserError(self.env._(
                    '%s Confírmalo desde el chat del cliente, con «Enlace de pago»: desde aquí no salió nada.',
                    Reglas._aviso_sin_tarifa(self)))
            url = Compra._para(self, usuario)._url()
            frase = (self.env._('Completa aquí los datos que faltan y págala directo, sin crear cuenta:') if faltantes
                     else self.env._('Revísala y págala aquí directo, sin crear cuenta:'))
        else:
            url = Reglas._enlace_listo(self)
            frase = self.env._('Págala aquí directo, sin crear cuenta:')
        self.env['dcasa.envio.reglas']._tiene_el_enlace(self)
        tipo = self.env._('cotización') if self.state in ('draft', 'sent') else self.env._('orden')
        texto = self.env._(
            'Hola %(nombre)s, te comparto tu %(tipo)s %(numero)s de %(empresa)s por %(total)s. %(frase)s %(enlace)s',
            nombre=(self.partner_id.name or '').split()[0], tipo=tipo, numero=self.name,
            empresa=self.company_id.name, frase=frase, enlace=url,
            total=formatLang(self.env, self.amount_total, currency_obj=self.currency_id))
        self.sudo().message_post(body=self.env._(
            'Enlace de pago (total) sacado por %(quien)s desde el pedido, para mandarlo por WhatsApp.',
            quien=usuario.name), subtype_xmlid='mail.mt_note')
        self.env['dcasa.za.evento']._anotar(
            None, 'nota', 'pantalla', self.env._('Sacó el enlace de pago de %s desde el pedido.', self.name), usuario,
            cliente=self.sudo().partner_id, datos={'orden_id': self.id, 'desde': 'pedido'})
        if self.state == 'draft':
            self.action_quotation_sent()
        return {'type': 'ir.actions.act_url', 'url': whatsapp.enlace(f'507{celular}', texto), 'target': 'new'}
