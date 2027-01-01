from odoo import api, fields, models
from odoo.addons.dcasa_base import ITBMS_INCLUIDO, ITBMS_NO, ITBMS_SUMADO, modo_itbms, poner_itbms
from odoo.exceptions import AccessError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    dcasa_whatsapp_number = fields.Char(related='website_id.dcasa_whatsapp_number', readonly=False)
    dcasa_pie_con_horario = fields.Boolean(related='website_id.dcasa_pie_con_horario', readonly=False)
    dcasa_plazo_entrega = fields.Text(related='website_id.dcasa_plazo_entrega', readonly=False)
    dcasa_hora_corte = fields.Float(related='website_id.dcasa_hora_corte', readonly=False)
    dcasa_hora_corte_texto = fields.Char(related='website_id.dcasa_hora_corte_texto', readonly=False)
    dcasa_hora_corte_sabado = fields.Float(related='website_id.dcasa_hora_corte_sabado', readonly=False)
    dcasa_dias_sin_envios = fields.Text(related='website_id.dcasa_dias_sin_envios', readonly=False)
    dcasa_hora_corte_avisar_antes = fields.Boolean(related='website_id.dcasa_hora_corte_avisar_antes', readonly=False)
    dcasa_hora_corte_texto_antes = fields.Char(related='website_id.dcasa_hora_corte_texto_antes', readonly=False)
    dcasa_hora_corte_texto_sin_envios = fields.Char(related='website_id.dcasa_hora_corte_texto_sin_envios',
                                                    readonly=False)
    dcasa_envio_gratis = fields.Boolean(related='website_id.dcasa_envio_gratis', readonly=False)
    dcasa_zonas_entrega = fields.Text(related='website_id.dcasa_zonas_entrega', readonly=False)
    dcasa_red_instagram = fields.Char('Instagram', related='website_id.social_instagram', readonly=False)
    dcasa_red_facebook = fields.Char('Facebook', related='website_id.social_facebook', readonly=False)
    dcasa_red_tiktok = fields.Char('TikTok', related='website_id.social_tiktok', readonly=False)
    dcasa_itbms = fields.Selection(
        [(ITBMS_NO, 'No se cobra: el cliente paga el precio que ve y no hay impuesto'),
         (ITBMS_SUMADO, 'Se suma al pagar: el 7 % va encima del precio que ve'),
         (ITBMS_INCLUIDO, 'Ya va en el precio: paga lo que ve y la factura separa el 7 %')],
        'ITBMS (7 %)', required=True, default=lambda self: modo_itbms(self.env))
    dcasa_apartado_dias = fields.Integer(
        'Días que se guarda un pedido de la tienda sin cobrar', config_parameter='website_dcasa.apartado_dias',
        default=7, help='Pasado ese plazo sin que el cliente lo reclame, el pedido se anula solo y el inventario '
                        'vuelve a quedar libre. 0 = nunca se anula solo.')
    dcasa_contra_entrega_tope = fields.Float(
        'Monto máximo para pagar contra entrega', config_parameter='website_dcasa.contra_entrega_tope',
        help='Un pedido que pasa de este monto no puede pagarse contra entrega. Vacío o 0 = sin tope (el monto lo '
             'decide la tienda).')
    dcasa_contra_entrega_dias = fields.Integer(
        'Días para confirmar un pedido contra entrega', config_parameter='website_dcasa.contra_entrega_dias',
        help='Un pedido contra entrega que sigue «por confirmar» pasado este plazo se anula solo y las existencias '
             'vuelven a quedar libres. Vacío o 0 = no vence (el plazo lo decide la tienda).')

    dcasa_web_pago_separar = fields.Selection(
        [('si', 'Sí: sale aparte como «Web: pago pendiente» y se avisa (recomendado)'),
         ('no', 'No: como antes, cuenta como compra')],
        'Separar las compras web sin pago', config_parameter='website_dcasa.web_pago_pendiente', default='si',
        help='Una compra de la tienda en línea que se confirmó (por ejemplo, con «Pago en la tienda») pero todavía '
             'no tiene dinero recibido no cuenta como compra pagada: en el Inicio sale aparte, en «Web: pago '
             'pendiente», y Caja, Gerencia y la Zona reciben un aviso cuando entra una. Con «No», todo queda como '
             'antes.')
    dcasa_invitado_con_dato_registrado = fields.Selection(
        [('si', 'Sí: sigue comprando; lo que escribe queda dentro de la ficha, sin enseñarle nada (recomendado)'),
         ('no', 'No: como antes, se le pide entrar con su cuenta')],
        'Comprar como invitado con un dato ya registrado',
        config_parameter='website_dcasa.invitado_con_dato_registrado', default='si',
        help='Quien compra en la tienda sin cuenta y escribe un celular, correo o RUC que ya tenemos (por ejemplo, '
             'porque escribió por WhatsApp). Con «Sí» no se le frena: lo que escribe queda en un contacto «Compra web '
             'sin cuenta» dentro de esa ficha, sin enseñarle nada de ella y sin cambiarla, y el pedido lleva una nota. '
             'Cuando compruebes que es la misma persona, en ese contacto tocas «Es la misma persona». Con «No», como '
             'antes: «Ese celular ya está registrado, entra con tu cuenta».')
    dcasa_web_sin_pago_horas = fields.Integer(
        'Horas para cancelar una compra web sin pago', config_parameter='website_dcasa.web_sin_pago_horas', default=0,
        help='0 = apagado (así viene). Con horas puestas, una tarea cada hora cancela la compra web que pasó ese '
             'tiempo sin pago y libera el inventario. Nunca cancela una con factura, con comprobante por validar, con '
             'un pago en curso o validado, con un posible pago o con la entrega hecha. Al guardar un número, las '
             'compras que ya pasaron esas horas se cancelan en la próxima corrida.')

    # --- Los ajustes de la tienda se guardan aunque nadie sea «Editor y diseñador» -------------------------------
    # Escribir en el sitio es de ese grupo, que aquí nadie tiene (el sitio se edita por código: dcasa_interfaz). Un
    # campo «related» a ``website_id`` se escribe como el usuario y diría «No tienes permiso para modificar registros
    # "Sitio web"». Los ``dcasa_*`` de esta pantalla (de este módulo y de los que le suman ajustes) se apartan y se
    # escriben con sudo; Ajustes ya es solo de administradores, y se vuelve a exigir aquí.

    @api.model
    def _dcasa_campo_del_sitio(self, nombre):
        """El campo de ``website`` al que escribe ese ajuste ``dcasa_*``, o ``None`` si no es uno de esos."""
        campo = self._fields.get(nombre)
        if not campo or not nombre.startswith('dcasa_') or campo.readonly or not campo.related:
            return None
        partes = campo.related.split('.')
        return partes[1] if len(partes) == 2 and partes[0] == 'website_id' else None

    def _dcasa_apartar_lo_del_sitio(self, valores):
        return {nombre: valores.pop(nombre) for nombre in list(valores) if self._dcasa_campo_del_sitio(nombre)}

    def _dcasa_guardar_en_el_sitio(self, apartado):
        if not apartado:
            return
        if not self.env.user.has_group('base.group_system'):
            raise AccessError(self.env._('Solo un administrador cambia los ajustes de la tienda.'))
        for ajustes in self:
            sitio = ajustes.website_id.sudo()
            cambios = {}
            for nombre, valor in apartado.items():
                del_sitio = self._dcasa_campo_del_sitio(nombre)
                campo = sitio._fields[del_sitio]
                if campo.relational or (sitio[del_sitio] or False) != (valor or False):
                    cambios[del_sitio] = valor
            if sitio and cambios:
                sitio.write(cambios)

    @api.model_create_multi
    def create(self, vals_list):
        apartados = [self._dcasa_apartar_lo_del_sitio(valores) for valores in vals_list]
        registros = super().create(vals_list)
        for ajustes, apartado in zip(registros, apartados, strict=True):
            ajustes._dcasa_guardar_en_el_sitio(apartado)
        return registros

    def write(self, vals):
        vals = dict(vals)
        apartado = self._dcasa_apartar_lo_del_sitio(vals)
        resultado = super().write(vals) if vals else True
        self._dcasa_guardar_en_el_sitio(apartado)
        return resultado

    @api.model
    def get_values(self):
        return dict(super().get_values(), dcasa_itbms=modo_itbms(self.env))

    def set_values(self):
        # Solo si cambió: guardar otra cosa en Ajustes no marca el ITBMS como «elegido a mano».
        super().set_values()
        if self.dcasa_itbms and self.dcasa_itbms != modo_itbms(self.env):
            if not self.env.user.has_group('base.group_system'):
                raise AccessError(self.env._('Solo un administrador cambia cómo lleva la tienda el ITBMS.'))
            # sudo: toca el impuesto de la empresa y de todos los productos; el grupo ya se exigió arriba.
            poner_itbms(self.sudo().env, self.dcasa_itbms, a_mano=True)

    def _add_missing_default_values(self, values):
        # «Google Merchant Center» (group_gmc_feed, de website_sale) es campo de grupo, así que default_get le da
        # valor, y a la vez related a website_id.enabled_gmc_src. Ese valor por defecto entra después del filtro de
        # create() que descarta lo que no cambió, y el ORM lo escribe en el sitio como el usuario aunque sea el
        # mismo: sin el grupo «Editor y diseñador» (nadie lo tiene, el sitio se edita por código: dcasa_interfaz)
        # ninguna pantalla de Ajustes se podía guardar. Si no cambia, no se escribe; si cambia, sigue igual que en
        # Odoo (y website_sale.set_values lo copia a todos los sitios).
        res = super()._add_missing_default_values(values)
        if 'group_gmc_feed' not in values and 'group_gmc_feed' in res:
            sitio = self.env['website'].browse(res.get('website_id'))
            if bool(res['group_gmc_feed']) == bool(sitio.enabled_gmc_src):
                del res['group_gmc_feed']
        return res
