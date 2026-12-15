"""La línea de tiempo y el resumen del pedido: «qué pasó con este pedido», en un solo lugar.

``_dcasa_linea_tiempo()`` junta, en orden, lo que dicen los cuatro documentos del pedido y sus notas:

* el pedido (cuándo se creó, se confirmó, notas y cambios de estado del chatter);
* las facturas y notas de crédito (cuándo se crearon y sus cambios de estado);
* los cobros y devoluciones de dinero (``account.payment``) que se aplicaron a esas facturas;
* las transacciones de la pasarela (Tilopay, Yappy);
* las salidas de bodega y devoluciones, y el libro de la entrega con chofer.

Devuelve una LISTA DE DICCIONARIOS DE TEXTO (ver ``motor/linea_tiempo.py``), nunca registros: lo que sale de aquí va tal
cual a la pantalla (campos ``dcasa_linea_tiempo`` y ``dcasa_resumen``, JSON de solo lectura).

Permisos (el mismo patrón del panel de Bodega, ``dcasa_barras/models/bodega.py``): se lee con ``sudo`` solo lo que hace
falta para encontrar los documentos del pedido y sus fechas, pero cada documento se muestra con los permisos de la
persona:

* si no puede leer la factura, el cobro, la transacción o la entrega (sus reglas «solo lo suyo» o su rol), el evento
  sale sin número, sin monto y sin abrir: «Se creó una factura»;
* los montos del pedido (cobrado, por cobrar) solo salen a quien tiene Facturación o lectura de Contabilidad;
* el nombre del chofer y las notas del libro de la entrega, solo a quien puede leerlos;
* los mensajes del chatter son los que la persona ya ve en el pedido.
"""
import re

from odoo import api, fields, models
from odoo.tools import html2plaintext
from odoo.tools.misc import formatLang

from ..motor import linea_tiempo as motor

ZONA = 'America/Panama'
# «Orden de venta creado», «Factura creada»…: Odoo lo escribe solo al crear el documento.
RELLENO_CREADO = re.compile(r'^[^.:]{3,40} cread[oa]$', re.IGNORECASE)
# Lo que Odoo escribe en la factura cuando nace de un pedido (el origen ya sale en el evento de la factura).
RELLENO_FACTURA = 'Este asiento contable se creó a partir de'
GRUPOS_DINERO = ('account.group_account_invoice', 'account.group_account_readonly')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Qué pasó con el pedido (de lo más nuevo a lo más viejo) y el estado del pago, la factura y la entrega: se calculan
    # al abrir la pantalla con los permisos de quien mira y no se guardan. Sin «help»: el texto saldría como globo.
    dcasa_linea_tiempo = fields.Json('Línea de tiempo', compute='_compute_dcasa_pantalla', readonly=True)
    dcasa_resumen = fields.Json('Pago, factura y entrega', compute='_compute_dcasa_pantalla', readonly=True)

    @api.depends_context('uid', 'lang')
    def _compute_dcasa_pantalla(self):
        for orden in self:
            if not orden.id:
                orden.dcasa_linea_tiempo = False
                orden.dcasa_resumen = False
                continue
            orden.dcasa_linea_tiempo = orden._dcasa_linea_tiempo()
            orden.dcasa_resumen = orden._dcasa_resumen()

    # ------------------------------------------------------------------
    # Ayudas: quién ve qué, fechas y montos
    # ------------------------------------------------------------------

    def _dcasa_ve_dinero(self):
        """¿Esta persona puede ver cuánto se cobró? (Facturación o lectura de Contabilidad.)"""
        usuario = self.env.user
        return any(usuario.has_group(grupo) for grupo in GRUPOS_DINERO)

    def _dcasa_legibles(self, modelo, ids):
        """Los registros de ``modelo`` (por id) que ESTA persona puede leer: es lo que decide si ve su número y su
        monto. ``self.env`` es el de la persona (no el de ``sudo``)."""
        return self.env[modelo].browse(ids)._filtered_access('read')

    def _dcasa_monto_texto(self, monto, moneda=None):
        moneda = moneda or self.currency_id
        return formatLang(self.env, monto, currency_obj=moneda)

    def _dcasa_hora_local(self, momento):
        return fields.Datetime.context_timestamp(self.with_context(tz=ZONA), momento)

    def _dcasa_evento(self, momento, doc, titulo, **datos):
        """Un evento con su hora de la tienda (si ``momento`` no existe, no hay evento)."""
        if not momento:
            return None
        hoy = fields.Datetime.context_timestamp(self.with_context(tz=ZONA), fields.Datetime.now()).date()
        return motor.evento(fields.Datetime.to_string(momento), doc, titulo, local=self._dcasa_hora_local(momento),
                            hoy=hoy, **datos)

    # ------------------------------------------------------------------
    # La línea de tiempo
    # ------------------------------------------------------------------

    def _dcasa_linea_tiempo(self, limite=150):
        """Lista de diccionarios de texto, de lo más nuevo a lo más viejo (ver el encabezado del archivo)."""
        self.ensure_one()
        self.check_access('read')
        eventos = []
        eventos += self._dcasa_lt_pedido()
        eventos += self._dcasa_lt_facturas()
        eventos += self._dcasa_lt_cobros()
        eventos += self._dcasa_lt_pasarela()
        eventos += self._dcasa_lt_entregas()
        return motor.ordenar([e for e in eventos if e], limite)

    def _dcasa_valor_seguimiento(self, seguimiento, cual):
        """El valor de antes o de ahora de un cambio del chatter, en texto."""
        tipo = seguimiento.field_id.ttype
        if tipo in ('float', 'monetary'):
            valor = getattr(seguimiento, f'{cual}_value_float')
            return formatLang(self.env, valor, currency_obj=seguimiento.currency_id or self.currency_id) \
                if tipo == 'monetary' else formatLang(self.env, valor)
        if tipo in ('integer',):
            return str(getattr(seguimiento, f'{cual}_value_integer'))
        if tipo in ('datetime', 'date'):
            valor = getattr(seguimiento, f'{cual}_value_datetime')
            return fields.Datetime.to_string(valor) if valor else ''
        return getattr(seguimiento, f'{cual}_value_char') or getattr(seguimiento, f'{cual}_value_text') or ''

    def _dcasa_frase_de_cambio(self, seguimiento):
        """«Campo: antes → ahora»; si antes no había nada, «Campo: ahora X»; si se quitó, «Campo: se quitó X»; si no
        había nada ni antes ni ahora, vacío (no hay nada que contar)."""
        campo = seguimiento.field_id.field_description
        antes = self._dcasa_valor_seguimiento(seguimiento, 'old')
        ahora = self._dcasa_valor_seguimiento(seguimiento, 'new')
        if antes and ahora:
            return f'{campo}: {antes} → {ahora}'
        if ahora:
            return f'{campo}: ahora {ahora}'
        if antes:
            return f'{campo}: se quitó {antes}'
        return ''

    def _dcasa_lt_mensajes(self, documento, doc, ref='', abrir=False, orden=0, omitir=()):
        """Las notas y los cambios de estado del chatter de ``documento`` (los que la persona ya ve ahí)."""
        eventos = []
        mensajes = documento.message_ids.filtered(lambda m: m.message_type != 'user_notification')
        creado = self.env._('%s created', documento._description)
        for mensaje in mensajes.sorted('id'):
            sudo = mensaje.sudo()
            cambios = sudo.tracking_value_ids._filter_has_field_access(self.env)
            texto = html2plaintext(mensaje.body or '').strip()
            if not texto and not cambios:
                continue
            if not cambios and self._dcasa_mensaje_de_relleno(sudo, texto, creado):
                continue    # Odoo lo escribe solo y la línea de tiempo ya lo dice con su propio evento
            if texto and any(clave and clave in texto for clave in omitir):
                continue    # lo dice mejor el evento propio (la transacción de la pasarela)
            frases = [self._dcasa_frase_de_cambio(c) for c in cambios]
            detalle = '; '.join(frase for frase in frases if frase)
            if texto:
                detalle = f"{texto} · {detalle}" if detalle else texto
            if not detalle:
                continue    # un cambio de vacío a vacío no dice nada: no se muestra «Cambió: — → —»
            nota = bool(texto) and not frases
            eventos.append(self._dcasa_evento(
                mensaje.date, doc, 'Nota' if nota else 'Cambió', tono='nota' if nota else 'info', detalle=detalle,
                quien=sudo.author_id.name or '', ref=ref, abrir=abrir, orden=orden,
                icono='fa-sticky-note-o' if nota else 'fa-exchange'))
        return eventos

    @api.model
    def _dcasa_mensaje_de_relleno(self, mensaje, texto, creado):
        """Los avisos que Odoo escribe solo y que repetirían un evento de la línea de tiempo: «… creado» y la factura
        creada desde el pedido."""
        if texto == creado or RELLENO_CREADO.match(texto):
            return True
        if mensaje.subtype_id == self.env.ref('account.mt_invoice_created', raise_if_not_found=False):
            return True
        return texto.startswith(RELLENO_FACTURA)

    def _dcasa_lt_pedido(self):
        orden = self
        quien = ''
        if orden.website_id:
            titulo = 'Pedido recibido en la tienda en línea'
        else:
            titulo = 'Pedido creado'
            quien = orden.sudo().create_uid.name or ''
        eventos = [self._dcasa_evento(
            orden.create_date, 'pedido', titulo, tono='info', quien=quien, ref=orden.name,
            detalle=f"Total {self._dcasa_monto_texto(orden.amount_total)}", orden=0)]
        if orden.state == 'sale' and orden.date_order:
            eventos.append(self._dcasa_evento(
                orden.date_order, 'pedido', 'Pedido confirmado', tono='exito', ref=orden.name, orden=1,
                icono='fa-check-circle'))
        # Los avisos del chatter del pedido que nombran una transacción o una factura que esta persona no puede leer
        # (o que ya salen como su propio evento) no se repiten aquí: ni el número ni el monto se cuelan en un texto.
        omitir = list(orden.sudo().transaction_ids.mapped('reference'))
        ids = self._dcasa_facturas_ids()
        legibles = self._dcasa_legibles('account.move', ids)
        # ids ya filtrados a out_invoice/out_refund en _dcasa_facturas_ids
        omitir += [f.name for f in self.env['account.move'].sudo().browse(ids)
                   if f not in legibles and f.name and f.name != '/']
        eventos += self._dcasa_lt_mensajes(orden, 'pedido', ref=orden.name, orden=2, omitir=omitir)
        return eventos

    def _dcasa_facturas_ids(self):
        """Ids de las facturas y notas de crédito del pedido, buscadas con ``sudo`` (solo para encontrarlas).

        NO se lee ``invoice_ids``: es un campo calculado SIN guardar y su valor se comparte (la memoria del ORM) con
        quien lo pidió antes con los permisos de la persona; el botón «Facturas» del pedido lo pide primero, y una
        persona que no ve facturas dejaría la lista vacía para todos los que vienen detrás en la misma petición."""
        self.ensure_one()
        # ids ya filtrados a out_invoice/out_refund en _dcasa_facturas_ids
        Mov = self.env['account.move'].sudo()
        facturas = Mov.search([('move_type', '=', 'out_invoice'), ('line_ids.sale_line_ids.order_id', '=', self.id)])
        notas = Mov.search([('move_type', '=', 'out_refund'), '|', ('reversed_entry_id', 'in', facturas.ids),
                            ('line_ids.sale_line_ids.order_id', '=', self.id)])
        return sorted((facturas | notas).ids)

    def _dcasa_salidas_ids(self):
        """Ids de las entregas del pedido (salidas y devoluciones), buscadas con ``sudo`` (ver arriba por qué no
        ``picking_ids``)."""
        self.ensure_one()
        return self.env['stock.picking'].sudo().search([('sale_id', '=', self.id)]).ids

    def _dcasa_lt_facturas(self):
        eventos = []
        ids = self._dcasa_facturas_ids()
        legibles = self._dcasa_legibles('account.move', ids)
        # ids ya filtrados a out_invoice/out_refund en _dcasa_facturas_ids
        for factura in self.env['account.move'].sudo().browse(ids):
            es_nota = factura.move_type == 'out_refund'
            cosa = 'Nota de crédito' if es_nota else 'Factura'
            if factura not in legibles:
                eventos.append(self._dcasa_evento(
                    factura.create_date, 'factura', f"Se creó una {cosa.lower()}", tono='info', orden=3,
                    detalle='No tienes permiso para ver los datos de este documento.'))
                continue
            abrir = {'modelo': 'account.move', 'id': factura.id}
            numero = factura.name if factura.name and factura.name != '/' else 'borrador'
            monto = self._dcasa_monto_texto(factura.amount_total, factura.currency_id)
            eventos.append(self._dcasa_evento(
                factura.create_date, 'factura', f"{cosa} creada", tono='info', ref=numero, monto=monto,
                abrir=abrir, orden=3, quien=factura.create_uid.name or ''))
            eventos += self._dcasa_lt_mensajes(factura, 'factura', ref=numero, abrir=abrir, orden=4)
        return eventos

    def _dcasa_lt_cobros(self):
        eventos = []
        ids = self._dcasa_facturas_ids()
        # ids ya filtrados a out_invoice/out_refund en _dcasa_facturas_ids
        facturas = self.env['account.move'].sudo().browse(ids)
        # ids ya filtrados a out_invoice/out_refund en _dcasa_facturas_ids
        pagos = self.env['account.payment'].sudo()
        for factura in facturas:
            pagos |= factura._get_reconciled_payments()
        legibles = self._dcasa_legibles('account.payment', pagos.ids)
        for pago in pagos.sorted('id'):
            salida = pago.payment_type == 'outbound'
            titulo = 'Dinero devuelto al cliente' if salida else 'Cobro registrado'
            if pago not in legibles:
                eventos.append(self._dcasa_evento(
                    pago.create_date, 'cobro', 'Se registró un pago' if not salida else 'Se devolvió dinero',
                    tono='exito', orden=5, detalle='No tienes permiso para ver los datos de este pago.'))
                continue
            partes = [pago.journal_id.name]
            if pago.payment_method_line_id.name != pago.journal_id.name:
                partes.append(pago.payment_method_line_id.name)
            eventos.append(self._dcasa_evento(
                pago.create_date, 'cobro', titulo, tono='critico' if salida else 'exito',
                detalle=' · '.join(p for p in partes if p), ref=pago.name or '',
                monto=self._dcasa_monto_texto(pago.amount, pago.currency_id), quien=pago.create_uid.name or '',
                abrir={'modelo': 'account.payment', 'id': pago.id}, orden=5))
        return eventos

    def _dcasa_lt_pasarela(self):
        eventos = []
        orden = self.sudo()
        transacciones = orden.transaction_ids | orden.transaction_ids.child_transaction_ids
        legibles = self._dcasa_legibles('payment.transaction', transacciones.ids)
        for tx in transacciones.sorted('id'):
            proveedor = tx.provider_id.name or ''
            momento = tx.last_state_change or tx.create_date
            if tx.operation == 'refund':
                titulo, tono = 'Devolución por la pasarela', 'critico'
                if tx.state != 'done':
                    estado_txt = motor.ESTADO_DE_PASARELA.get(tx.state, ('', ''))[0]
                    titulo += f" ({estado_txt.replace('Pago en línea ', '').lower()})"
            else:
                titulo, tono = motor.ESTADO_DE_PASARELA.get(tx.state, ('Pago en línea', 'nota'))
            if proveedor:
                titulo = f"{titulo}: {proveedor}"
            if tx not in legibles:
                eventos.append(self._dcasa_evento(
                    momento, 'pasarela', titulo, tono=tono, orden=6,
                    detalle='No tienes permiso para ver los datos de este pago.'))
                continue
            eventos.append(self._dcasa_evento(
                momento, 'pasarela', titulo, tono=tono, ref=tx.provider_reference or tx.reference or '',
                detalle=(tx.state_message or '') if tx.state in ('error', 'cancel') else '',
                monto=self._dcasa_monto_texto(abs(tx.amount), tx.currency_id), orden=6,
                abrir={'modelo': 'payment.transaction', 'id': tx.id}))
        return eventos

    def _dcasa_lt_entregas(self):
        eventos = []
        salidas = self.env['stock.picking'].sudo().browse(self._dcasa_salidas_ids()).filtered(
            lambda p: p.picking_type_id.code in ('outgoing', 'incoming'))
        legibles = self._dcasa_legibles('stock.picking', salidas.ids)
        for salida in salidas.sorted('id'):
            devolucion = salida.picking_type_id.code == 'incoming'
            cosa = 'Devolución a bodega' if devolucion else 'Entrega'
            if salida not in legibles:
                eventos.append(self._dcasa_evento(
                    salida.create_date, 'entrega', f"Se preparó una {cosa.lower()}", tono='info', orden=7))
                if salida.state == 'done':
                    eventos.append(self._dcasa_evento(
                        salida.date_done, 'entrega', 'Salió de bodega' if not devolucion else 'Volvió a bodega',
                        tono='exito', orden=8))
                continue
            abrir = {'modelo': 'stock.picking', 'id': salida.id}
            eventos.append(self._dcasa_evento(
                salida.create_date, 'entrega', f"{cosa} preparada", tono='info', ref=salida.name, abrir=abrir,
                orden=7))
            if salida.state == 'done':
                eventos.append(self._dcasa_evento(
                    salida.date_done, 'entrega', 'Volvió a bodega' if devolucion else 'Salió de bodega', tono='exito',
                    ref=salida.name, abrir=abrir, orden=8, icono='fa-check-circle'))
            elif salida.state == 'cancel':
                eventos.append(self._dcasa_evento(
                    salida.write_date, 'entrega', f"{cosa} cancelada", tono='neutro', ref=salida.name, abrir=abrir,
                    orden=8))
        eventos += self._dcasa_lt_chofer()
        return eventos

    def _dcasa_lt_chofer(self):
        """El libro de la entrega con chofer (solo a quien puede leerlo; el nombre del chofer, a quien lo puede
        leer)."""
        if 'dcasa.chofer.evento' not in self.env:
            return []
        if not self.env['dcasa.chofer.evento'].has_access('read'):
            return []
        puede_nombre = self.env['dcasa.chofer'].has_access('read')
        tipos = dict(self.env['dcasa.chofer.evento']._fields['tipo'].selection)
        tonos = {'entrega': 'exito', 'no_estuvo': 'critico', 'devuelve': 'critico', 'cancela': 'neutro', 'toma': 'info',
                 'asigna': 'info', 'sin_tomar': 'aviso'}
        eventos = []
        entregas = self.env['dcasa.chofer.entrega'].sudo().search([('order_id', '=', self.id)])
        for entrega in entregas:
            for libro in entrega.evento_ids.sorted('id'):
                if libro.tipo in ('espera',):
                    continue
                partes = []
                if puede_nombre and libro.chofer_id:
                    partes.append(libro.chofer_id.sudo().name)
                if libro.nota:
                    partes.append(libro.nota)
                eventos.append(self._dcasa_evento(
                    libro.ocurrido_en, 'chofer', tipos.get(libro.tipo, libro.tipo),
                    tono=tonos.get(libro.tipo, 'info'), detalle=' · '.join(partes), ref=entrega.name, orden=9,
                    quien=dict(libro._fields['origen'].selection).get(libro.origen, '')))
        return eventos

    # ------------------------------------------------------------------
    # El resumen: pago, factura y entrega
    # ------------------------------------------------------------------

    def _dcasa_resumen(self):
        """``{'estado', 'pago', 'factura', 'entrega'}`` en texto. Cada bloque: ``insignia`` (texto), ``tono``,
        ``lineas`` (lista de ``{'etiqueta', 'valor'}``) y ``abrir`` (lista de documentos que la persona puede abrir)."""
        self.ensure_one()
        orden = self
        estado = orden.dcasa_estado_simple
        return {
            'estado': {'clave': estado or '', 'texto': dict(orden._fields['dcasa_estado_simple'].selection).get(
                estado, ''), 'tono': motor.TONO_ESTADO.get(estado, 'neutro')},
            'pago': self._dcasa_resumen_pago(),
            'factura': self._dcasa_resumen_factura(),
            'entrega': self._dcasa_resumen_entrega(),
        }

    def _dcasa_resumen_pago(self):  # noqa: PLR0912  # una sola lectura de principio a fin, no se parte
        orden = self
        ve = self._dcasa_ve_dinero()
        moneda = orden.currency_id
        cobrado, por_cobrar = orden.dcasa_cobrado, orden.dcasa_por_cobrar
        lineas = []
        abrir = []
        if orden.state == 'cancel':
            insignia, tono = 'Cancelado', 'critico'
        elif orden.dcasa_reembolso_pendiente:
            insignia, tono = 'Reembolso por ejecutar', 'aviso'
        elif orden.dcasa_estado_simple == 'reembolsado':
            insignia, tono = 'Reembolsado', 'critico'
        elif moneda.compare_amounts(cobrado, orden.amount_total) >= 0 and orden.amount_total:
            insignia, tono = 'Pagado', 'exito'
        elif cobrado > 0:
            insignia, tono = 'Abono recibido', 'aviso'
        elif orden.dcasa_contra_entrega and not orden.dcasa_contra_entrega_por_confirmar:
            insignia, tono = 'Contra entrega', 'aviso'
        else:
            insignia, tono = 'Sin pagar', 'aviso'
        lineas.append({'etiqueta': 'Total del pedido', 'valor': self._dcasa_monto_texto(orden.amount_total)})
        if ve:
            if orden.state != 'cancel':
                lineas.append({'etiqueta': 'Cobrado', 'valor': self._dcasa_monto_texto(cobrado)})
                lineas.append({'etiqueta': 'Por cobrar', 'valor': self._dcasa_monto_texto(por_cobrar)})
        elif orden.state != 'cancel':
            lineas.append({'etiqueta': 'Los montos cobrados los ve Caja o Gerencia', 'valor': ''})
        transacciones = orden.sudo().transaction_ids.filtered(lambda t: t.state in ('authorized', 'done'))
        if transacciones:
            legibles = self._dcasa_legibles('payment.transaction', transacciones.ids)
            proveedores = sorted({t.provider_id.name for t in transacciones if t.provider_id and t in legibles})
            if proveedores:
                lineas.append({'etiqueta': 'Pagó por', 'valor': ', '.join(proveedores)})
            abrir += [{'modelo': 'payment.transaction', 'id': t.id,
                       'texto': 'el pago de ' + (t.provider_id.name or 'la pasarela')}
                      for t in transacciones if t in legibles][:3]
        if orden.dcasa_contra_entrega and orden.state == 'sale' and orden.dcasa_cobrar_al_entregar and ve:
            lineas.append({'etiqueta': 'Cobrar al entregar', 'valor': self._dcasa_monto_texto(
                orden.dcasa_cobrar_al_entregar)})
        return {'insignia': insignia, 'tono': tono, 'lineas': lineas, 'abrir': abrir}

    def _dcasa_resumen_factura(self):
        orden = self
        ids = self._dcasa_facturas_ids()
        # ids ya filtrados a out_invoice/out_refund en _dcasa_facturas_ids
        facturas = self.env['account.move'].sudo().browse(ids)
        if not facturas:
            if orden.state == 'sale' and orden.invoice_status == 'to invoice':
                return {'insignia': 'Falta facturar', 'tono': 'aviso', 'lineas': [], 'abrir': []}
            return {'insignia': 'Sin factura', 'tono': 'neutro', 'lineas': [], 'abrir': []}
        legibles = self._dcasa_legibles('account.move', ids)
        lineas, abrir = [], []
        publicadas = facturas.filtered(lambda f: f.state == 'posted' and f.move_type == 'out_invoice')
        for factura in facturas.sorted('id')[:4]:
            if factura not in legibles:
                lineas.append({'etiqueta': 'Factura', 'valor': 'No tienes permiso para verla'})
                continue
            nota = factura.move_type == 'out_refund'
            numero = factura.name if factura.name and factura.name != '/' else 'borrador'
            estado = motor.ESTADO_DE_FACTURA.get(factura.state, factura.state)
            if factura.state == 'posted':
                estado = motor.PAGO_DE_FACTURA.get(factura.payment_state, estado) if not nota else 'Publicada'
            lineas.append({'etiqueta': ('Nota de crédito ' if nota else 'Factura ') + numero, 'valor': estado})
            if 'l10n_pa_fe_estado' in factura._fields and factura.l10n_pa_fe_estado:
                nombre_fe = dict(factura._fields['l10n_pa_fe_estado'].selection).get(factura.l10n_pa_fe_estado)
                lineas.append({'etiqueta': 'Documento electrónico', 'valor': nombre_fe})
            if self._dcasa_ve_dinero():
                total_txt = self._dcasa_monto_texto(factura.amount_total, factura.currency_id)
                por_cobrar_txt = self._dcasa_monto_texto(factura.amount_residual, factura.currency_id)
                lineas.append({'etiqueta': 'Total / por cobrar', 'valor': f'{total_txt} / {por_cobrar_txt}'})
            abrir.append({'modelo': 'account.move', 'id': factura.id, 'texto': numero})
        if not publicadas:
            insignia, tono = ('Cancelada', 'neutro') if all(f.state == 'cancel' for f in facturas) else (
                'En borrador', 'aviso')
        elif all(f.payment_state == 'paid' for f in publicadas):
            insignia, tono = 'Pagada', 'exito'
        elif any(f.payment_state in ('partial', 'in_payment') for f in publicadas):
            insignia, tono = 'Con abono', 'aviso'
        else:
            insignia, tono = 'Publicada', 'info'
        return {'insignia': insignia, 'tono': tono, 'lineas': lineas, 'abrir': abrir}

    def _dcasa_resumen_entrega(self):  # noqa: PLR0912  # una sola lectura de principio a fin, no se parte
        salidas = self.env['stock.picking'].sudo().browse(self._dcasa_salidas_ids()).filtered(
            lambda p: p.picking_type_id.code == 'outgoing' and p.state != 'cancel')
        legibles = self._dcasa_legibles('stock.picking', salidas.ids)
        lineas, abrir = [], []
        for salida in salidas.sorted('id')[:4]:
            if salida not in legibles:
                lineas.append({'etiqueta': 'Entrega', 'valor': motor.ESTADO_DE_SALIDA.get(salida.state, '')})
                continue
            lineas.append({'etiqueta': salida.name, 'valor': motor.ESTADO_DE_SALIDA.get(salida.state, '')})
            abrir.append({'modelo': 'stock.picking', 'id': salida.id, 'texto': salida.name})
        hechas = salidas.filtered(lambda p: p.state == 'done')
        if self.state == 'cancel' and not hechas:
            insignia, tono = 'Cancelada', 'critico'
        elif not salidas:
            insignia, tono = 'Sin entrega', 'neutro'
        elif self.dcasa_estado_simple == 'entregado':
            insignia, tono = 'Entregada', 'exito'
        elif self.dcasa_estado_simple == 'devuelto':
            insignia, tono = 'Devuelta', 'critico'
        elif self.dcasa_estado_simple == 'en_camino':
            insignia, tono = 'En camino', 'info'
        elif hechas and len(hechas) < len(salidas):
            insignia, tono = 'Entrega parcial', 'info'
        elif self.dcasa_estado_simple == 'por_enviar':
            insignia, tono = 'Por enviar', 'aviso'
        else:
            insignia, tono = 'Por preparar', 'aviso'
        # El chofer: su estado, y su nombre solo a quien puede leerlo.
        if 'dcasa.chofer.entrega' in self.env and self.env['dcasa.chofer.entrega'].has_access('read'):
            nombres = dict(self.env['dcasa.chofer.entrega']._fields['estado'].selection)
            puede_nombre = self.env['dcasa.chofer'].has_access('read')
            for entrega in self.env['dcasa.chofer.entrega'].sudo().search([('order_id', '=', self.id)]):
                if entrega.estado in ('cancelada',):
                    continue
                valor = nombres.get(entrega.estado, '')
                if puede_nombre and entrega.chofer_id:
                    valor = f"{valor} · {entrega.chofer_id.name}"
                lineas.append({'etiqueta': 'Chofer', 'valor': valor})
        return {'insignia': insignia, 'tono': tono, 'lineas': lineas, 'abrir': abrir}
