"""Las alertas en la campana (las actividades de Odoo): una por chofer y por tipo, para Gerencia.

* **Entrega sin cobrar**: el chofer marcó «Ya entregué» un pedido contra entrega y pasaron los minutos de los ajustes
  sin que haya efectivo anotado, ni Yappy ni tarjeta pagados.
* **Efectivo sin entregar**: cobró efectivo y pasaron las horas de los ajustes sin que lo haya entregado a la tienda.
* **Entrega atrasada**: lleva un pedido más horas de las de los ajustes sin cerrarlo, o ya pasó la fecha que se le
  prometió al cliente.
* **Día de pago** (en los ajustes de los choferes; decisión del dueño, 2026-12-21: a todos se les paga cada semana): el
  día que escogió Gerencia sale la lista de a quién se le paga y cuánto (lo que se le debe, el efectivo que tiene que
  entregar y el saldo). Se va actualizando hasta que ya no queda nada por liquidar, y entonces se quita sola.
* **Falta una cuenta** (en los ajustes de los choferes): sin la cuenta de «envíos por pagar» el envío se factura como
  venta (se infla la venta); sin el diario no se le puede pagar al chofer.

Cada alerta se **actualiza** (no se repite) mientras sigue siendo cierta, y **se quita sola** cuando se arregla. Corre
cada 15 minutos. Si alguien la marca como hecha y el problema sigue, vuelve a salir en la siguiente pasada.
"""

import logging
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.addons.dcasa_envios.models.por_pagar import puede_pagar
from odoo.addons.website_dcasa.models.transportista import es_de_caja

from .chofer import frase_saldo, moneda_txt

_logger = logging.getLogger(__name__)

TIPOS = {
    'sin_cobrar': 'dcasa_choferes_auto.actividad_sin_cobrar',
    'sin_rendir': 'dcasa_choferes_auto.actividad_sin_rendir',
    'atrasadas': 'dcasa_choferes_auto.actividad_atrasada',
    'config': 'dcasa_choferes_auto.actividad_falta_cuenta',
    'dia_pago': 'dcasa_choferes_auto.actividad_dia_pago',
}
MAX_LINEAS = 8
DIAS_HACIA_ATRAS = 14


def _resumen(env, tipo, chofer, cuantas):
    textos = {
        'sin_cobrar': env._('Entrega sin cobrar: %(chofer)s (%(n)s)', chofer=chofer, n=cuantas),
        'sin_rendir': env._('Efectivo sin entregar: %(chofer)s', chofer=chofer),
        'atrasadas': env._('Entregas atrasadas: %(chofer)s (%(n)s)', chofer=chofer, n=cuantas),
    }
    return textos[tipo][:200]


class DcasaChoferAlertas(models.Model):
    _inherit = 'dcasa.chofer'

    # ------------------------------------------------------------------------
    # Qué está mal (solo lee)
    # ------------------------------------------------------------------------

    def _alerta_sin_cobrar(self, minutos):
        """Líneas de texto de los pedidos entregados que siguen sin cobrar."""
        self.ensure_one()
        if minutos <= 0 or not self.transportista_id:
            return []
        ahora = fields.Datetime.now()
        entregas = (
            self.env['dcasa.chofer.entrega']
            .sudo()
            .search(
                [
                    ('chofer_id', '=', self.id),
                    ('estado', '=', 'entregada'),
                    ('cerrada_el', '<=', ahora - timedelta(minutes=minutos)),
                    ('cerrada_el', '>=', ahora - timedelta(days=DIAS_HACIA_ATRAS)),
                    ('order_id.dcasa_contra_entrega', '=', True),
                ],
                order='cerrada_el',
            )
        )
        lineas = []
        for entrega in entregas:
            orden = entrega.order_id
            if orden.state != 'sale' or orden._dcasa_cobro_en_curso() or orden._dcasa_cobro_con_dinero():
                continue
            falta = self.env['dcasa.transportista']._falta_cobrar(entrega.picking_id)
            if falta > 0:
                lineas.append(
                    self.env._(
                        '%(pedido)s: faltan %(monto)s por cobrar.', pedido=orden.name, monto=moneda_txt(self.env, falta)
                    )
                )
        return lineas

    def _alerta_sin_rendir(self, horas):
        self.ensure_one()
        if horas <= 0:
            return []
        limite = fields.Datetime.now() - timedelta(hours=horas)
        lineas = []
        for item in self._cuenta_pendiente()['efectivo']:
            primero = (
                self.env['dcasa.efectivo.movimiento']
                .sudo()
                .search(
                    [('picking_id', '=', item['salida'].id), ('tipo', '=', 'cobrado'), ('monto', '>', 0)],
                    order='fecha',
                    limit=1,
                )
            )
            if primero and primero.fecha <= limite:
                lineas.append(
                    self.env._(
                        '%(pedido)s: %(monto)s sin entregar desde %(desde)s.',
                        pedido=item['orden'].name,
                        monto=moneda_txt(self.env, item['monto']),
                        desde=fields.Datetime.context_timestamp(self, primero.fecha).strftime('%d/%m %H:%M'),
                    )
                )
        return lineas

    def _alerta_atrasadas(self, horas):
        self.ensure_one()
        ahora = fields.Datetime.now()
        hoy = fields.Date.context_today(self)
        Bodega = self.env['dcasa.bodega'].sudo()
        lineas = []
        for entrega in (
            self.env['dcasa.chofer.entrega']
            .sudo()
            .search([('chofer_id', '=', self.id), ('estado', '=', 'tomada')], order='tomada_el')
        ):
            tarde_por_horas = bool(
                horas > 0 and entrega.tomada_el and entrega.tomada_el <= ahora - timedelta(hours=horas)
            )
            fecha, tipo = Bodega._fecha(entrega.picking_id, entrega.order_id)
            vencida = bool(tipo == 'prometida' and fecha and fecha < hoy)
            if vencida:
                lineas.append(
                    self.env._(
                        '%(pedido)s: se le prometió al cliente para el %(fecha)s.',
                        pedido=entrega.order_id.name,
                        fecha=fecha.strftime('%d/%m/%Y'),
                    )
                )
            elif tarde_por_horas:
                lineas.append(
                    self.env._(
                        '%(pedido)s: lo lleva desde %(desde)s y no lo ha cerrado.',
                        pedido=entrega.order_id.name,
                        desde=fields.Datetime.context_timestamp(self, entrega.tomada_el).strftime('%d/%m %H:%M'),
                    )
                )
        return lineas

    # ------------------------------------------------------------------------
    # Dejar o quitar la alerta
    # ------------------------------------------------------------------------

    @api.model
    def _poner_o_quitar_alerta(self, registro, tipo, resumen, lineas, destinatarios=None):
        """Con ``lineas``: crea la actividad de ese tipo para cada persona de Gerencia (o la actualiza si ya está).
        Sin ``lineas``: la quita. ``tipo``: uno de ``TIPOS`` o el id de otro tipo de actividad.
        Devuelve cuántas actividades quedaron."""
        Actividad = self.env['mail.activity'].sudo()
        xmlid = TIPOS.get(tipo, tipo)
        tipo_actividad = self.env.ref(xmlid)
        existentes = Actividad.search(
            [
                ('res_model', '=', registro._name),
                ('res_id', '=', registro.id),
                ('activity_type_id', '=', tipo_actividad.id),
            ]
        )
        if not lineas:
            existentes.unlink()
            return 0
        nota = Markup('<ul>%s</ul>') % Markup('').join(Markup('<li>%s</li>') % escape(t) for t in lineas[:MAX_LINEAS])
        if len(lineas) > MAX_LINEAS:
            nota += Markup('<p>%s</p>') % escape(self.env._('Y %s más.', len(lineas) - MAX_LINEAS))
        if destinatarios is None:
            destinatarios = self.env['dcasa.cobro.entrega']._destinatarios()
        existentes.filtered(lambda a: a.user_id not in destinatarios).unlink()
        for usuario in destinatarios:
            actividad = existentes.filtered(lambda a, u=usuario: a.user_id == u)[:1]
            if actividad:
                actividad.write({'summary': resumen, 'note': nota})
            else:
                registro.sudo().activity_schedule(xmlid, summary=resumen, note=nota, user_id=usuario.id)
        return len(destinatarios)

    @api.model
    def _cron_alertas(self):
        """Recorre a los choferes y deja o quita sus alertas; luego revisa los ajustes. Un chofer que falla no frena a
        los demás. Devuelve ``{tipo: cuántas alertas quedaron}`` (para las pruebas)."""
        ajustes = self.env['dcasa.chofer.ajustes']._vigentes_auto()
        quedaron = dict.fromkeys(TIPOS, 0)
        for chofer in self.sudo().with_context(active_test=False).search([]):
            activo = chofer.estado == 'activo' and chofer.active
            try:
                with self.env.cr.savepoint():
                    fuentes = {
                        'sin_cobrar': (chofer._alerta_sin_cobrar(ajustes['minutos_sin_cobrar']) if activo else []),
                        'sin_rendir': chofer._alerta_sin_rendir(ajustes['horas_sin_rendir']),
                        'atrasadas': (chofer._alerta_atrasadas(ajustes['horas_atrasada']) if activo else []),
                    }
                    for tipo, lineas in fuentes.items():
                        resumen = _resumen(self.env, tipo, chofer.name, len(lineas)) if lineas else ''
                        if self._poner_o_quitar_alerta(chofer, tipo, resumen, lineas):
                            quedaron[tipo] += 1
            except Exception:  # noqa: BLE001 - un chofer con problemas no frena a los demás
                _logger.exception('Choferes: no se pudieron revisar las alertas de %s.', chofer.id)
        try:
            with self.env.cr.savepoint():
                quedaron['config'] += self._alerta_de_ajustes()
        except Exception:  # noqa: BLE001
            _logger.exception('Choferes: no se pudo revisar la cuenta de envíos por pagar.')
        try:
            with self.env.cr.savepoint():
                quedaron['dia_pago'] += self._alerta_dia_de_pago(ajustes['dia_pago'])
        except Exception:  # noqa: BLE001
            _logger.exception('Choferes: no se pudo armar la lista del día de pago.')
        return quedaron

    @api.model
    def _lista_de_pago(self):
        """Una línea por chofer con algo por liquidar: lo que se le debe, el efectivo que tiene que entregar y el
        saldo."""
        moneda = self.env.company.currency_id
        lineas = []
        for chofer in self.sudo().with_context(active_test=False).search([], order='name, id'):
            pendiente = chofer._cuenta_pendiente()
            if not (pendiente['envios'] or pendiente['efectivo']):
                continue
            debe = moneda.round(sum(i['monto'] for i in pendiente['envios']))
            efectivo = moneda.round(sum(i['monto'] for i in pendiente['efectivo']))
            lineas.append(
                self.env._(
                    '%(chofer)s: se le deben %(debe)s por %(n)s envíos; tiene %(efectivo)s de efectivo por entregar. '
                    '%(saldo)s.',
                    chofer=chofer.name,
                    debe=moneda_txt(self.env, debe),
                    n=len(pendiente['envios']),
                    efectivo=moneda_txt(self.env, efectivo),
                    saldo=frase_saldo(self.env, debe - efectivo),
                )
            )
        return lineas

    @api.model
    def _alerta_dia_de_pago(self, dia_pago):
        """El día de pago deja (o pone al día) la lista en la campana; otro día solo la pone al día si ya estaba y la
        quita cuando ya no queda nada por liquidar. Sin día escogido, no hay aviso."""
        ficha = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        if not ficha:
            return 0
        tipo = self.env.ref(TIPOS['dia_pago'])
        ya_esta = self.env['mail.activity'].sudo().search_count(
            [('res_model', '=', ficha._name), ('res_id', '=', ficha.id), ('activity_type_id', '=', tipo.id)], limit=1
        )
        hoy = fields.Date.context_today(self)
        es_hoy = bool(dia_pago) and str(hoy.weekday()) == dia_pago
        lineas = self._lista_de_pago() if (es_hoy or ya_esta) and dia_pago else []
        return self._poner_o_quitar_alerta(
            ficha, 'dia_pago', self.env._('Día de pago de los choferes'), lineas, self._quienes_liquidan()
        )

    @api.model
    def _quienes_liquidan(self):
        """Gerencia y las personas de Caja que pueden liquidar (las mismas que deja ``exigir_para_liquidar``)."""
        internos = self.env['res.users'].sudo().search([('share', '=', False), ('active', '=', True)])
        pueden = internos.filtered(lambda u: puede_pagar(u) and es_de_caja(u))
        return self.env['dcasa.cobro.entrega']._destinatarios() | pueden

    @api.model
    def _alerta_de_ajustes(self):
        """La cuenta de «envíos por pagar» y el diario del chofer: sin ellos, el envío se suma a la venta o no se le
        puede
        pagar al chofer. Solo avisa si hay choferes activos (si no se usan, no molesta)."""
        ficha = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
        if not ficha:
            return 0
        faltas = []
        if self.sudo().search_count([('estado', '=', 'activo'), ('active', '=', True)], limit=1):
            empresa = self.env.company.sudo()
            if not empresa.dcasa_envio_cuenta_pasivo_id:
                faltas.append(
                    self.env._(
                        'Falta la cuenta de «envíos por pagar»: mientras esté vacía, lo que el cliente '
                        'paga por el envío se cuenta como venta y la infla.'
                    )
                )
            if not empresa.dcasa_envio_diario_id:
                faltas.append(self.env._('Falta el diario con que se le paga al chofer: sin él no se puede liquidar.'))
        return self._poner_o_quitar_alerta(
            ficha, 'config', self.env._('Faltan ajustes para pagarle a los choferes'), faltas
        )
