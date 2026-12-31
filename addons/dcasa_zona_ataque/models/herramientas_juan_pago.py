"""``enlace_de_pago``: Juan le manda solo al cliente el enlace para pagar su cotización (pedido del dueño, 2026-12-31).

Es el MISMO enlace del equipo («El cliente completa sus datos y paga», ``compra_cliente.py``): el cliente lo abre sin
crear cuenta, escribe lo que falta, dice si retira o marca su casa, ve el total con su envío y paga. Las reglas del
cobro no se repiten aquí: viven en ``dcasa.enlace.pago`` y ``dcasa.compra.enlace``. Lo propio de Juan:

* **Interruptor** en Ajustes de Juan («Juan manda el enlace de pago»), ENCENDIDO de fábrica (decisión del dueño).
  No depende de los interruptores de la Zona. Apagado, Juan pasa a una persona y sus enlaces dejan de abrir.
* **Solo cotizaciones que Juan armó en este chat.** La que ajustó una persona la cobra una persona.
* **Nunca sin saber la entrega:** a las personas el envío que falta solo se les avisa; Juan no tiene a nadie que lea
  ese aviso, así que su enlace no deja pagar hasta que el cliente diga cómo se entrega y el envío esté sumado.
* **No confirma ni cobra nada:** manda un enlace. El pago lo confirma el sistema o Caja.

El resultado lleva ``frase_para_el_cliente`` con el enlace; si el modelo la olvida, el Worker la agrega
(``juan/src/motor/herramientas.ts``)."""
from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.registro import herramienta
from odoo.addons.dcasa_conversaciones.models.herramientas_juan import GRUPOS, PREFIJO
from odoo.exceptions import UserError

from .compra_cliente import LO_COMPLETA_EL_CLIENTE
from .enlace_pago_vigencia import dia_y_hora
from .pago_cobro import dinero

PASA = 'Llama a pasar_a_vendedora con «quiere pagar» en el motivo y dile al cliente lo que esa herramienta indique.'
MAX_PARA_PREGUNTAR = 5


def _no(motivo, instruccion, **extra):
    """Un «no» de negocio: el modelo recibe el motivo y qué hacer. No salió ningún enlace."""
    return {'enviado': False, 'motivo': motivo, 'instruccion': f'{instruccion} No hay enlace: no digas que lo mandas.',
            **extra}


class JuanAjustesEnlacePago(models.Model):
    _inherit = 'dcasa.juan.ajustes'

    enlace_pago_automatico = fields.Boolean(
        'Juan manda el enlace de pago', default=True, tracking=True,
        help='Encendido (de fábrica): cuando el cliente quiere pagar la cotización que Juan le armó, Juan le manda el '
             'enlace. El cliente completa sus datos y su entrega, ve el total y paga con lo que esté encendido (Yappy, '
             'tarjeta…). Lo que ajustó una persona, lo que va a un lugar sin precio de envío o lo que se agotó pasa a '
             'una persona. Apagado: el pago lo atiende siempre una persona y los enlaces que ya mandó dejan de abrir.')


class CompraEnlaceDeJuan(models.Model):
    _inherit = 'dcasa.compra.enlace'

    de_juan = fields.Boolean('Lo mandó Juan', readonly=True)

    @api.private
    def _abre(self):
        return super()._abre() or bool(
            self.sudo().de_juan and self.env['dcasa.juan.ajustes'].sudo().obtener().enlace_pago_automatico)

    @api.private
    def _faltan(self):
        """Nadie del equipo revisó esta venta: si no se sabe cómo se entrega, el cliente lo dice antes de pagar."""
        codigos = super()._faltan()
        enlace = self.sudo()
        if enlace.de_juan and not self.env['dcasa.envio.reglas'].sudo()._opcion(enlace.orden_id) \
                and 'entrega' not in codigos:
            codigos.append('entrega')
        return codigos


class BrianHerramientasJuanPago(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _j_formas_de_pago(self, conv, orden=None):
        """Con qué puede pagar en línea, como lo vería él en la página (nombres públicos, sin repetir)."""
        publico = self.env.ref('base.public_user')
        empresa = orden.company_id if orden else self.env.company
        proveedores = self.env['payment.provider'].with_user(publico).sudo()._get_compatible_providers(
            empresa.id, conv.partner_id.id, orden.amount_total if orden else 0.0,
            currency_id=(orden.currency_id if orden else empresa.currency_id).id,
            sale_order_id=orden.id if orden else None)
        return list(dict.fromkeys(proveedores.mapped('name')))

    @api.model
    def _j_orden_para_pagar(self, conv, cotizacion):
        """``(orden, None)`` o ``(vacía, respuesta)``."""
        vacia = self.env['sale.order']
        hoy = fields.Date.context_today(self)
        # Las de este chat y las que Juan le armó: el origen lleva el nombre de entonces, y el cliente lo cambia al
        # completar sus datos con el enlace.
        abiertas = (self._j_cotizaciones_de_la_conversacion(conv) | self._j_abiertas_de_juan(conv)).filtered(
            lambda o: not o.locked and o.amount_total > 0
            and (not o.validity_date or o.validity_date >= hoy)).sorted('id', reverse=True)
        numero = ' '.join(str(cotizacion or '').split()).upper()
        if numero:
            orden = abiertas.filtered(lambda o: (o.name or '').upper() == numero)
            if orden:
                return orden, None
        if not abiertas:
            return vacia, _no(
                'sin_cotizacion',
                'No tiene una cotización abierta en este chat. Si solo pregunta cómo se paga, dile que se paga con un '
                'enlace que tú le mandas por aquí. Si ya sabes qué quiere, arma la cotización con cotizar y vuelve a '
                'llamar; si no, pregúntale qué producto quiere.')
        if len(abiertas) == 1 and not numero:
            return abiertas, None
        return vacia, _no(
            'cual_cotizacion',
            'Pregúntale cuál quiere pagar (con su número y su total) y vuelve a llamar con cotizacion=<ese número>.',
            cotizaciones=self._j_cotizaciones_para_preguntar(abiertas[:MAX_PARA_PREGUNTAR]))

    @api.model
    def _j_direccion_del_mapa(self, orden):
        """Ya marcó su casa en el chat: la calle sale de ese punto, para no pedírsela otra vez en la página."""
        destino = orden.partner_shipping_id.sudo()
        if destino and not (destino.street or '').strip() and destino._dcasa_ubic_confiable():
            calle = destino.dcasa_ubic_direccion_mapa or destino.dcasa_barriada or destino.dcasa_corregimiento
            if calle:
                destino.street = calle

    @api.model
    def _j_preparar_el_envio(self, conv, orden):
        """Con el enlace ya creado y antes de mirar qué falta (``dcasa_envio_zonas`` pone el envío por provincia)."""

    @api.model
    def _j_por_que_no_se_paga(self, orden):
        """La respuesta si a esta cotización Juan no le saca enlace, o ``None``."""
        freno = self.env['dcasa.envio.reglas'].sudo()._freno(orden)
        if freno in ('pagada', 'confirmada', 'caja'):
            return _no('ya_pagada' if freno != 'caja' else 'en_revision',
                       'Ese pedido ya tiene un pago o un comprobante. No le confirmes el pago ni le pidas que pague '
                       'otra vez. ' + PASA)
        if freno == 'cerrada':
            return _no('cerrada', 'Esa cotización ya está cerrada. ' + PASA)
        if self._j_tocada_por_una_persona(orden):
            return _no('persona', 'Esa cotización la ajustó una persona del equipo: ella le manda el pago. ' + PASA)
        return None

    @herramienta(
        nombre=PREFIJO + 'enlace_de_pago',
        descripcion='El enlace para que el cliente pague en línea su cotización de ESTE chat. En la página completa '
                    'sus datos y su entrega, ve el total y paga, sin crear cuenta. Úsala cuando diga que lo quiere, '
                    'que quiere pagar o pregunte cómo pagar. Devuelve también las formas de pago que hay. No confirma '
                    'pagos.',
        parametros={'cotizacion': {'type': 'string', 'description': 'Solo si tiene más de una cotización abierta: el '
                                                                    'número de la que quiere pagar (p. ej. S00042).'}},
        nivel='construccion', categoria='ventas', grupos=GRUPOS,
        ejemplos=['«¿cómo puedo pagar?» → enlace_de_pago()',
                  '«la segunda, la S00042» → enlace_de_pago(cotizacion="S00042")'],
        privado=True,
    )
    def _juan_enlace_de_pago(self, cotizacion=None):
        conv = self._j_conversacion()
        if not self.env['dcasa.juan.ajustes'].obtener().enlace_pago_automatico:
            return _no('apagado', 'El pago lo atiende una persona del equipo. ' + PASA)
        if not conv.partner_id:
            return _no('sin_cliente', 'Todavía no hay ficha de este cliente. ' + PASA)
        orden, no = self._j_orden_para_pagar(conv, cotizacion)
        if no:
            return {**no, 'formas_de_pago': self._j_formas_de_pago(conv)}
        orden._dcasa_apartar_para_cobro()      # el mismo candado de corregir y cobrar
        orden.invalidate_recordset()
        no = self._j_por_que_no_se_paga(orden)
        if no:
            return no
        formas = self._j_formas_de_pago(conv, orden)
        if not formas:
            return _no('sin_forma_de_pago', 'Ahora mismo no hay cómo pagar en línea. ' + PASA)
        Pago = self.env['dcasa.enlace.pago'].sudo()
        try:
            Pago._exigir_que_se_envie(orden)
        except UserError:
            return _no('sin_cobertura', 'A ese lugar no se hacen envíos. Díselo y ofrécele otra dirección o retirarlo, '
                                        'si la tienda lo permite; si quiere seguir, ' + PASA[0].lower() + PASA[1:])
        if orden._dcasa_aparte_por_confirmar():
            return _no('envio_aparte', 'El envío a ese lugar se cotiza aparte: una persona le pone el precio antes de '
                                       'cobrar. ' + PASA)
        if self.env['dcasa.za.ajustes'].sudo().obtener().enlace_pago_frenar_agotados:
            agotados = orden._dcasa_enlace_agotados()
            if agotados:
                return _no('agotado', 'Algo de su cotización ya no alcanza en bodega («agotados»). Díselo con '
                                      'honestidad, sin decir cuántos quedan, y ofrécele algo parecido o pasarlo con '
                                      'una persona.',
                           agotados=[p.product_tmpl_id._dcasa_nombre_cliente() for p, _pide, _libres in agotados])
        self._j_direccion_del_mapa(orden)
        if {codigo for codigo, _frase in Pago._faltantes(orden)} - LO_COMPLETA_EL_CLIENTE:
            return _no('falta_algo_del_equipo', 'A este pedido le falta algo que solo puede poner una persona. ' + PASA)
        # A nombre de quien atiende (si hay alguien), nunca del usuario técnico: a esa persona le llegan las tareas.
        Compra = self.env['dcasa.compra.enlace']
        enlace = Compra._para(orden, conv.asignada_a or orden.user_id, conversacion=conv)
        enlace.write({'de_juan': True})
        self._j_preparar_el_envio(conv, orden)
        faltan = enlace._faltan()
        if 'envio' in faltan:
            return _no('falta_el_envio', 'Va a domicilio y el envío no está sumado. Súmalo con cotizar_envio y '
                                         'agregar_envio y vuelve a llamar; si no puedes, ' + PASA[0].lower() + PASA[1:])
        self.env['dcasa.envio.reglas'].sudo()._tiene_el_enlace(orden)
        return self._j_respuesta_del_enlace(conv, orden, enlace, faltan, formas)

    @api.model
    def _j_respuesta_del_enlace(self, conv, orden, enlace, faltan, formas):
        url, total, vence = enlace._url(), dinero(orden.amount_total), dia_y_hora(enlace.vence)
        por_definir = bool({'entrega', 'direccion'} & set(faltan))
        paso_2 = '2️⃣ Completa tus datos y tu entrega' if faltan else '2️⃣ Revisa tu pedido'
        paso_3 = '3️⃣ Mira el total con tu envío y toca «Pagar»' if por_definir else f'3️⃣ Toca «Pagar {total}»'
        frase = f'💳 Para pagar tu pedido {orden.name}:\n1️⃣ Abre este enlace: {url}\n{paso_2}\n{paso_3}\n' \
                f'Sirve hasta {vence}.'
        corte = orden._dcasa_aviso_hora_corte_texto()
        if corte:
            frase += f'\n{corte}'
        conv._aviso(self.env._('Juan le mandó al cliente el enlace para pagar la cotización %(n)s (hoy va por '
                               '%(total)s). Sirve hasta %(vence)s.', n=orden.name, total=total, vence=vence))
        orden.message_post(body=self.env._('Juan le mandó al cliente el enlace de pago por el chat. Total de ese '
                                           'momento: %s.', total), subtype_xmlid='mail.mt_note')
        return {
            'enviado': True, 'enlace': url, 'numero': orden.name, 'total_texto': total, 'vence_texto': vence,
            'formas_de_pago': formas, 'frase_para_el_cliente': frase,
            'instruccion': 'Mándale la frase tal cual, con el enlace y sus pasos. Si preguntó con qué se paga, dile '
                           'antes, en una línea, solo las de «formas_de_pago». No le pidas por el chat su cédula ni su '
                           'correo: los pone en esa página. No des el pago por recibido ni el pedido por confirmado: '
                           'eso lo confirma el sistema cuando paga.',
        }
