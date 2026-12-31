"""El pedido y el cobro del chofer: cuándo se puede abrir un cobro, el candado del pedido y lo que un cobro en curso
impide (anular el pedido, «No se entregó», que lo agarre el cron de vencimiento, editar sus líneas).

Una sola puerta para el dinero doble en los DOS sentidos:

* efectivo anotado → tarjeta: el cobro no se abre si el libro del efectivo ya tiene dinero de este pedido
  (``_dcasa_cobro_motivo``); y si el efectivo se anota con un cobro abierto o pagado, ``efectivo.py`` lo rechaza;
* tarjeta/Yappy → efectivo: lo mismo al revés. Y si aun así llegan los dos (carrera), el cobro pasa a «revisión».

El candado del pedido es un ``UPDATE`` que no cambia nada (``_dcasa_cobro_tomar``), igual que el de Yappy: quien llega
después espera a que el primero termine y, como PostgreSQL trabaja con una foto tomada al empezar, en vez de contar con
datos viejos recibe «no pude serializar» y Odoo repite la petición ENTERA con una foto nueva. Un ``SELECT … FOR UPDATE``
solo esperaría y contaría con la foto vieja (no vería el efectivo recién anotado).
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from . import ajustes

CAMPOS_QUE_CAMBIAN_EL_PRECIO = ('product_id', 'product_uom_qty', 'price_unit', 'discount', 'tax_ids', 'product_uom_id',
                                'display_type')
CLAVE_PERMITIR_EDITAR = 'dcasa_cobro_entrega_permitir_editar'


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_cobro_tomar(self):
        """Toma el pedido para esta operación (ver la nota del módulo). Sirve igual para abrir un cobro que para anotar
        efectivo: los dos pasan por aquí, así que uno de los dos gana y el otro ve lo que hizo."""
        ids = tuple(self.ids)
        if ids:
            self.env.cr.execute('UPDATE sale_order SET write_date = write_date WHERE id IN %s', [ids])
            self.invalidate_recordset()

    def _dcasa_cobro_efectivo_anotado(self):
        """Lo que el libro del efectivo tiene anotado de este pedido (cobrado, ya con sus correcciones)."""
        self.ensure_one()
        return sum(self.env['dcasa.efectivo.movimiento'].sudo().search(
            [('order_id', '=', self.id), ('tipo', '=', 'cobrado')]).mapped('monto'))

    def _dcasa_cobro_abiertos(self):
        """Los cobros del chofer de este pedido que siguen abiertos (sin cerrar: incluye los que esperan revisión)."""
        self.ensure_one()
        return self.env['dcasa.cobro.entrega'].sudo().search([
            ('order_id', '=', self.id),
            '|', ('cerrado_el', '=', False), '&', ('estado', '=', 'revision'), ('revisado_el', '=', False)])

    def _dcasa_cobro_en_curso(self):
        return bool(self._dcasa_cobro_abiertos())

    def _dcasa_cobro_con_dinero(self):
        """¿Hay un cobro del chofer pagado o esperando revisión (dinero que entró por Yappy o tarjeta)? Una revisión que
        una persona ya resolvió y cuya transacción no quedó como pagada (se devolvió ese dinero) no cuenta: si no, el
        pedido no se podría cobrar nunca más."""
        self.ensure_one()
        return bool(self.env['dcasa.cobro.entrega'].sudo().search_count(
            [('order_id', '=', self.id), '|', ('estado', '=', 'pagado'), '&', ('estado', '=', 'revision'),
             '|', ('revisado_el', '=', False), ('transaction_id.state', 'in', ('authorized', 'done'))], limit=1))

    def _dcasa_cobro_salida_de(self, transportista):
        """La salida de bodega de este pedido que lleva ESE transportista, o vacío. También la que Bodega ya validó: lo
        normal es que la mercancía salga del inventario ANTES de que el chofer llegue a la puerta y cobre."""
        self.ensure_one()
        salidas = self.sudo().picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state != 'cancel'
            and p.dcasa_transportista_id == transportista)
        return (salidas.filtered(lambda p: p.state != 'done') or salidas)[:1]

    def _dcasa_cobro_es_saldo(self):
        """¿Lo que falta es justo el saldo del pedido que ya pagó su abono en línea, y nadie lo ha cobrado? Entonces el
        chofer lo puede cobrar con Yappy o tarjeta por ese monto (lo comprueba la pasarela con la misma función)."""
        self.ensure_one()
        orden = self.sudo()
        falta = orden._dcasa_por_cobrar()
        moneda = orden.currency_id
        return (moneda.compare_amounts(falta, 0) > 0 and moneda.compare_amounts(falta, orden.amount_total) < 0
                and moneda.compare_amounts(orden._dcasa_cobro_efectivo_anotado(), 0) == 0
                and not orden._dcasa_cobro_con_dinero() and orden._dcasa_es_el_saldo(falta))

    def _dcasa_cobro_motivo(self, transportista):
        """``''`` si ESE transportista puede abrir un cobro en este pedido ahora; si no, por qué no (en palabras
        sencillas,
        sin datos de nadie). Se evalúa en el servidor cada vez: lo que diga el navegador no cuenta."""
        self.ensure_one()
        orden = self.sudo()
        env = self.env
        if not ajustes.activo(env):
            return env._('El cobro con Yappy o tarjeta no está encendido.')
        if not orden.dcasa_contra_entrega or orden.state != 'sale':
            return env._('Este pedido no se cobra contra entrega o ya no está vigente.')
        if orden.dcasa_contra_entrega_por_confirmar:
            return env._('Este pedido todavía no está confirmado por el equipo: avisa a Caja.')
        if not orden._dcasa_cobro_salida_de(transportista):
            return env._('Este pedido no está en tu entrega.')
        moneda = orden.currency_id
        if moneda.name != 'USD':
            return env._('Yappy y la tarjeta solo cobran en dólares.')
        if moneda.compare_amounts(orden.amount_total, 0) <= 0:
            return env._('El pedido no tiene nada que cobrar.')
        # Nada cobrado todavía: ni factura pagada, ni pasarela, ni EFECTIVO en el libro, ni otro cobro del chofer con
        # dinero. «Cobrar al entregar» = total − ya cobrado: aquí tiene que ser el total completo o, con el abono pagado
        # en línea, exactamente el saldo.
        es_saldo = orden._dcasa_cobro_es_saldo()
        if not es_saldo and moneda.compare_amounts(orden._dcasa_por_cobrar(), orden.amount_total) < 0 \
                and moneda.compare_amounts(orden._dcasa_por_cobrar(), 0) > 0 \
                and moneda.compare_amounts(orden._dcasa_cobro_efectivo_anotado(), 0) == 0 \
                and not orden._dcasa_cobro_con_dinero():
            return env._('Este pedido ya tiene un abono registrado por Caja. El botón no cobra el resto: cobra lo '
                         'que falta en efectivo con «Anoté el efectivo», o avisa a Caja.')
        if not es_saldo and (
                moneda.compare_amounts(orden._dcasa_por_cobrar(), orden.amount_total) != 0
                or moneda.compare_amounts(orden._dcasa_cobro_efectivo_anotado(), 0) != 0
                or orden.transaction_ids.filtered(lambda t: t.state in ('authorized', 'done'))
                or orden._dcasa_cobro_con_dinero()):
            return env._('Ya hay un cobro en este pedido: avisa a Caja.')
        if orden._dcasa_cobro_en_curso():
            return env._('Ya hay un cobro abierto en este pedido.')
        Cobro = env['dcasa.cobro.entrega'].sudo()
        if Cobro.search_count([('order_id', '=', orden.id), ('estado', 'in', ('fallido', 'anulado'))]) \
                >= ajustes.max_intentos_por_pedido(env):
            return env._('Ya se intentó varias veces en este pedido: llama a Caja.')
        hace_una_hora = fields.Datetime.now() - timedelta(hours=1)
        if Cobro.search_count([('transportista_id', '=', transportista.id), ('create_date', '>=', hace_una_hora)]) \
                >= ajustes.max_cobros_por_hora(env):
            return env._('Abriste muchos cobros seguidos: espera un rato o llama a Caja.')
        return ''

    def _dcasa_cobro_metodos(self):
        """Qué métodos se pueden ofrecer ahora (``{'yappy': bool, 'tarjeta': bool}``): la pasarela tiene que estar
        «ofrecible» y, como el chofer no es del equipo, no puede ser una de uso interno (modo de prueba sin publicar
        o en
        producción), igual que en la tienda. La tarjeta pide el correo del cliente (Tilopay lo exige)."""
        self.ensure_one()
        orden = self.sudo()
        yappy = self.env.ref('dcasa_pago_yappy.payment_provider_yappy', raise_if_not_found=False)
        tilopay = self.env.ref('dcasa_pago_tilopay.payment_provider_tilopay', raise_if_not_found=False)
        con_yappy = bool(yappy) and yappy.sudo()._dcasa_yappy_ofrecible() \
            and not yappy.sudo()._dcasa_yappy_solo_para_el_equipo()
        con_tarjeta = bool(tilopay) and tilopay.sudo()._dcasa_tilopay_ofrecible() \
            and not tilopay.sudo()._dcasa_tilopay_solo_para_el_equipo() and bool(orden.partner_invoice_id.email)
        return {'yappy': con_yappy, 'tarjeta': con_tarjeta}

    # --- Lo que un cobro en curso impide -----------------------------------------------------------------------------

    def _dcasa_cobro_exigir_sin_cobro_en_curso(self, que):
        for orden in self:
            if orden.id and orden._dcasa_cobro_en_curso():
                raise UserError(self.env._(
                    'El pedido %(pedido)s tiene un cobro con Yappy o tarjeta en curso: no se puede %(que)s hasta que '
                    'termine (o Caja lo revise).', pedido=orden.name, que=que))

    def _dcasa_contra_entrega_tiene_movimiento(self):
        """Un cobro del chofer abierto o con dinero cuenta como movimiento: el cron de vencimiento no anula el pedido
        mientras el cliente está aprobando."""
        return super()._dcasa_contra_entrega_tiene_movimiento() or self._dcasa_cobro_en_curso() \
            or self._dcasa_cobro_con_dinero()

    def action_dcasa_no_se_entrego(self):
        # El permiso primero: lo de abajo corre con sudo (candado del pedido, búsqueda de cobros) y sus mensajes de
        # error nombran el pedido; nada de eso es para quien no es del equipo ni puede escribir ese pedido.
        self._dcasa_exigir_persona_del_equipo()
        self.sudo()._dcasa_cobro_tomar()
        self._dcasa_cobro_exigir_sin_cobro_en_curso(self.env._('marcar «No se entregó»'))
        for orden in self:
            if orden._dcasa_cobro_con_dinero():
                raise UserError(self.env._(
                    'El pedido %s ya tiene un cobro con Yappy o tarjeta: devuelve lo cobrado antes de marcar «No se '
                    'entregó».', orden.name))
        return super().action_dcasa_no_se_entrego()

    def _action_cancel(self):
        if not self.env.context.get(CLAVE_PERMITIR_EDITAR):
            self._dcasa_cobro_exigir_sin_cobro_en_curso(self.env._('anular'))
        return super()._action_cancel()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    def _dcasa_cobro_exigir_pedido_libre(self, pedidos):
        if self.env.context.get(CLAVE_PERMITIR_EDITAR):
            return
        # Un cobro solo existe en un pedido confirmado: el carrito de la tienda (borrador) no paga ni una consulta.
        confirmados = pedidos.filtered(lambda orden: orden.id and orden.state == 'sale')
        confirmados._dcasa_cobro_exigir_sin_cobro_en_curso(self.env._('cambiar sus productos o precios'))

    @api.model_create_multi
    def create(self, vals_list):
        pedidos = self.env['sale.order'].browse([v['order_id'] for v in vals_list if v.get('order_id')])
        self._dcasa_cobro_exigir_pedido_libre(pedidos)
        return super().create(vals_list)

    def write(self, vals):
        if any(campo in vals for campo in CAMPOS_QUE_CAMBIAN_EL_PRECIO):
            self._dcasa_cobro_exigir_pedido_libre(self.order_id)
        return super().write(vals)

    def unlink(self):
        self._dcasa_cobro_exigir_pedido_libre(self.order_id)
        return super().unlink()
