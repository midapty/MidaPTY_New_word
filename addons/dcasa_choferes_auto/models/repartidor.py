"""La lista del enlace del chofer (``/repartidor/<secreto>``): sus entregas, lo que falta cobrar y los botones de
«Ya entregué» y «Anoté el efectivo».

Antes la lista solo mostraba salidas que todavía no se habían validado: al despacharla Bodega, el pedido contra
entrega desaparecía de la lista aunque el chofer siguiera en camino y con el dinero por cobrar. Aquí se queda mientras
el chofer lo lleve o falte cobrarlo.
"""

from odoo import api, fields, models


class TransportistaAuto(models.Model):
    _inherit = 'dcasa.transportista'

    def _chofer_del_enlace(self):
        self.ensure_one()
        return (
            self.env['dcasa.chofer']
            .sudo()
            .with_context(active_test=False)
            .search([('transportista_id', '=', self.id)], limit=1)
        )

    @api.model
    def _hoy_inicio(self):
        return fields.Datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    def _salidas_del_enlace(self, chofer):
        """Las salidas que salen en la lista: las de siempre (sin validar) y las ya despachadas que el chofer todavía
        lleva o tiene por cobrar."""
        self.ensure_one()
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        todas = self.sudo().entrega_ids.filtered(
            lambda p: (
                p.picking_type_code == 'outgoing'
                and p.state != 'cancel'
                and p.sale_id.state == 'sale'
                and not p.sale_id.dcasa_contra_entrega_por_confirmar
            )
        )
        filas = {e.picking_id.id: e for e in Entrega.search([('picking_id', 'in', todas.ids)])}
        salen = self.env['stock.picking']
        for salida in todas:
            fila = filas.get(salida.id)
            if salida.state != 'done':
                if not fila or fila.estado in ('tomada', 'entregada'):
                    salen |= salida
                continue
            lleva = fila and fila.estado == 'tomada'
            if lleva or (salida.sale_id.dcasa_contra_entrega and self._falta_cobrar(salida) > 0):
                salen |= salida
        return salen.sorted('id'), filas

    @api.model
    def _falta_cobrar(self, salida):
        """Lo que todavía falta cobrar en efectivo del pedido (o por Yappy o tarjeta): lo que se debía cobrar menos lo
        que el libro ya tiene anotado. 0 si no es contra entrega."""
        orden = salida.sudo().sale_id
        if not orden.dcasa_contra_entrega:
            return 0.0
        pendiente = orden._dcasa_debia_en_efectivo() - orden._dcasa_efectivo_en_libro()     # de todas sus salidas
        return max(orden.currency_id.round(pendiente), 0.0)

    def _para_el_repartidor(self):
        self.ensure_one()
        chofer = self._chofer_del_enlace()
        if not chofer:
            return super()._para_el_repartidor()
        Ubicacion = self.env['dcasa.ubicacion.entrega'].sudo()
        salidas, filas = self._salidas_del_enlace(chofer)
        lista = []
        for salida in salidas:
            orden = salida.sale_id
            enlace = Ubicacion._de_la_venta(orden, crear=False)
            if enlace and not enlace._abierta():
                enlace = Ubicacion.browse()
            datos = enlace._para_el_chofer() if enlace else {}
            fila = filas.get(salida.id)
            falta = self._falta_cobrar(salida)
            con_cobro = bool(orden._dcasa_cobro_en_curso() or orden._dcasa_cobro_con_dinero())
            entregada = bool(fila and fila.estado == 'entregada')
            simbolo = orden.currency_id.symbol or '$'
            lista.append(
                {
                    'pedido': orden.name,
                    'nombre': datos.get('nombre', ''),
                    'telefono': datos.get('telefono', ''),
                    'telefono_tel': datos.get('telefono_tel', ''),
                    'zona': (datos.get('zona') or '').replace(' · ', ', '),
                    'direccion': datos.get('direccion', ''),
                    'referencia': datos.get('referencia', ''),
                    'cobrar': datos.get('cobrar', ''),
                    'guia': salida.dcasa_guia or '',
                    'pagina': f'/entrega/{enlace.token}' if enlace else '',
                    # Lo nuevo (los botones de la página): la clave de la entrega es una cadena al azar, no el número.
                    'codigo': fila.codigo if fila else '',
                    'entregada': entregada,
                    'puede_entregar': bool(fila and fila.estado == 'tomada'),
                    'falta_cobrar': falta,
                    'falta_txt': f'{simbolo} {falta:,.2f}' if falta > 0 else '',
                    'puede_anotar': bool(fila and falta > 0 and not con_cobro),
                    'con_cobro': con_cobro,
                }
            )
        return lista

    def _resumen_del_repartidor(self, chofer):
        """Lo que el chofer necesita saber de sí mismo en la parte de arriba (nunca lo que se le debe)."""
        self.ensure_one()
        hoy = (
            self.env['dcasa.chofer.entrega']
            .sudo()
            .search_count(
                [('chofer_id', '=', chofer.id), ('estado', '=', 'entregada'), ('cerrada_el', '>=', self._hoy_inicio())]
            )
        )
        en_mano = chofer.sudo().efectivo_por_rendir
        simbolo = self.env.company.currency_id.symbol or '$'
        return {'hoy': hoy, 'en_mano': en_mano, 'en_mano_txt': f'{simbolo} {en_mano:,.2f}'}
