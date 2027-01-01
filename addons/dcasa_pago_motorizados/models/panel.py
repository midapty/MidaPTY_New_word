"""«Pago a los choferes»: una sola pantalla con lo que se le debe a cada chofer y lo que cuestan los envíos.

Pedido del dueño (2026-12-31): que quien administra no tenga que abrir cinco menús para saber cuánto se le debe a un
chofer. Aquí solo se LEE; pagar sigue pasando por la ventana «Marcar pagado» y por «Liquidar», con sus candados.

* **Se le debe** (hoy, sin importar el periodo): sus paquetes sin pagar más sus envíos por pagar ya entregados.
* **Costo de los envíos** (del periodo): lo que ganaron los choferes por lo que hicieron en esos días.
* Lo que el cliente todavía no paga queda «en espera» y no suma.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_choferes.models.chofer import exigir_gerencia
from odoo.addons.dcasa_choferes_auto.models.chofer import exigir_el_dinero, moneda_txt, puede_ver_el_dinero
from odoo.addons.dcasa_envios.models.por_pagar import puede_pagar
from odoo.exceptions import AccessError, UserError

from ..motor import cortes, periodos
from .frecuencia import ZONA, exigir_quien_paga
from .libro import inicio_del_dia

ACCION = 'dcasa_pago_motorizados.accion_panel_choferes'


class DcasaChoferPanel(models.AbstractModel):
    _name = 'dcasa.chofer.panel'
    _description = 'Pago a los choferes: lo que se les debe y lo que cuestan los envíos'

    @api.model
    def _hoy(self):
        return fields.Date.context_today(self.with_context(tz=ZONA))

    def _es_gerencia(self):
        try:
            exigir_gerencia(self.env)
        except AccessError:
            return False
        return True

    def _puede_pagar(self):
        usuario = self.env.user
        return puede_pagar(usuario) and not usuario._brian_es_agente()

    @api.model
    def datos(self, periodo=periodos.SEMANA):
        exigir_el_dinero(self.env)
        if periodo not in dict(periodos.PERIODOS):
            periodo = periodos.SEMANA
        hoy = self._hoy()
        desde, hasta = periodos.rango(periodo, hoy)
        inicio, fin = inicio_del_dia(desde), inicio_del_dia(hasta + timedelta(days=1))
        moneda = self.env.company.currency_id
        choferes = self.env['dcasa.chofer'].sudo().with_context(active_test=False).search([], order='name')
        filas = {chofer.id: self._fila_vacia(chofer, hoy) for chofer in choferes}
        self._sumar_viajes(filas, inicio, fin)
        self._sumar_costo(filas, inicio, fin)
        self._sumar_pagado(filas, inicio, fin)
        self._sumar_deuda(filas, choferes)
        visibles = [f for f in filas.values() if f['activo'] or any(
            f[clave] for clave in ('entregados', 'no_pudo', 'devueltos', 'costo', 'se_debe', 'efectivo', 'pagado',
                                   'en_espera'))]
        for fila in visibles:
            for clave in ('costo', 'se_debe', 'efectivo', 'pagado'):
                fila[clave] = moneda.round(fila[clave])
        total = {clave: moneda.round(sum(f[clave] for f in visibles)) for clave in (
            'costo', 'se_debe', 'efectivo', 'pagado')}
        total.update({clave: sum(f[clave] for f in visibles) for clave in (
            'entregados', 'no_pudo', 'devueltos', 'en_espera')})
        return {
            'moneda': {'simbolo': moneda.symbol, 'antes': moneda.position == 'before'},
            'periodo': periodo,
            'periodos': [{'clave': clave, 'nombre': nombre} for clave, nombre in periodos.PERIODOS],
            'desde': desde.strftime('%d/%m/%Y'), 'hasta': hasta.strftime('%d/%m/%Y'),
            'total': total,
            'choferes': sorted(visibles, key=lambda f: (-f['se_debe'], -f['costo'], f['nombre'])),
            'hay_choferes': bool(choferes),
            'avisos': self._avisos(),
            'puede': {'pagar': self._puede_pagar(), 'crear': self._es_gerencia()},
        }

    def _fila_vacia(self, chofer, hoy):
        cada, cierra = chofer._motorizado_frecuencia()
        return {
            'id': chofer.id, 'nombre': chofer.name or '', 'activo': chofer.active and chofer.estado == 'activo',
            'entregados': 0, 'no_pudo': 0, 'devueltos': 0, 'costo': 0.0, 'se_debe': 0.0, 'por_paquetes': 0.0,
            'efectivo': 0.0, 'pagado': 0.0, 'en_espera': 0,
            'cada': dict(cortes.FRECUENCIAS)[cada],
            'proximo_corte': cortes.proximo_corte(hoy, cada, cierra).strftime('%d/%m/%Y'),
        }

    def _sumar_viajes(self, filas, inicio, fin):
        llaves = {'entregada': 'entregados', 'no_estuvo': 'no_pudo', 'devuelta': 'devueltos'}
        for chofer, estado, cuantos in self.env['dcasa.chofer.entrega'].sudo()._read_group(
                [('chofer_id', 'in', list(filas)), ('company_id', 'in', self.env.companies.ids),
                 ('cerrada_el', '>=', inicio), ('cerrada_el', '<', fin), ('estado', 'in', list(llaves))],
                ['chofer_id', 'estado'], ['__count']):
            filas[chofer.id][llaves[estado]] = cuantos

    def _sumar_costo(self, filas, inicio, fin):
        """Lo que ganaron en el periodo: sus paquetes (con lo que se deshizo restando) y sus envíos por pagar."""
        empresas = self.env.companies.ids
        libro = self.env['dcasa.envio.motorizado'].sudo().search([
            ('chofer_id', 'in', list(filas)), ('company_id', 'in', empresas),
            ('create_date', '>=', inicio), ('create_date', '<', fin)])
        for renglon in libro - libro._por_otro_lado():
            filas[renglon.chofer_id.id]['costo'] += renglon.monto
        for viaje in self.env['dcasa.chofer.cuenta'].sudo().search([
                ('chofer_id', 'in', list(filas)), ('company_id', 'in', empresas),
                ('estado_entrega', '=', 'entregada'), ('fecha', '>=', inicio), ('fecha', '<', fin)]):
            filas[viaje.chofer_id.id]['costo'] += viaje.monto

    def _sumar_pagado(self, filas, inicio, fin):
        empresas = self.env.companies.ids
        for pago in self.env['dcasa.motorizado.pago'].sudo().search([
                ('chofer_id', 'in', list(filas)), ('company_id', 'in', empresas),
                ('pagado_el', '>=', inicio), ('pagado_el', '<', fin)]):
            filas[pago.chofer_id.id]['pagado'] += pago.monto
        for viaje in self.env['dcasa.chofer.cuenta'].sudo().search([
                ('chofer_id', 'in', list(filas)), ('company_id', 'in', empresas),
                ('situacion', '=', 'pagado'), ('pagado_el', '>=', inicio), ('pagado_el', '<', fin)]):
            filas[viaje.chofer_id.id]['pagado'] += viaje.monto_pagado

    def _sumar_deuda(self, filas, choferes):
        """Lo que se le debe HOY y el efectivo que tiene en la mano. No depende del periodo."""
        Libro = self.env['dcasa.envio.motorizado'].sudo()
        por_envios = choferes._debido_por_envios()
        efectivo = choferes._efectivo_por_chofer()
        for chofer in choferes:
            fila = filas[chofer.id]
            for empresa in self.env.companies:
                todos = Libro._sin_pagar(chofer, empresa)
                espera = todos._en_espera()
                fila['por_paquetes'] += sum((todos - espera).mapped('monto'))
                fila['en_espera'] += espera._contar('entregado')
            fila['se_debe'] = fila['por_paquetes'] + por_envios.get(chofer.id, 0.0)
            fila['efectivo'] = efectivo.get(chofer.id, 0.0)

    def _avisos(self):
        """Lo que impide que la cuenta se lleve sola, en palabras. Sin cifras inventadas."""
        avisos = []
        sitio = self.env['website'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
        if not sitio or not sitio._dcasa_zonas_rige():
            avisos.append(self.env._(
                'El envío por provincia está apagado: mientras siga así, al entregar un pedido no se anota lo que se '
                'le debe al chofer. Se enciende en Ajustes › Tienda en línea › «Envío por provincia».'))
        elif not sitio.dcasa_zonas_pago_intento:
            avisos.append(self.env._(
                'Hoy no se le paga nada al chofer cuando fue y no pudo entregar. Se cambia en Ajustes › Tienda › '
                '«Si fue y no pudo entregar».'))
        return avisos

    # ------------------------------------------------------------------
    # Los botones de cada chofer
    # ------------------------------------------------------------------

    def _chofer(self, chofer_id):
        chofer = self.env['dcasa.chofer'].sudo().with_context(active_test=False).browse(int(chofer_id)).exists()
        if not chofer:
            raise UserError(self.env._('Ese chofer ya no existe. Actualiza la pantalla.'))
        return chofer

    @api.model
    def abrir_pago(self, chofer_id):
        """«Marcar pagado»: la misma ventana de siempre, con sus candados."""
        exigir_quien_paga(self.env)
        chofer = self._chofer(chofer_id)
        fila = self.env['dcasa.motorizado.corte'].sudo().search(
            [('chofer_id', '=', chofer.id), ('company_id', '=', self.env.company.id)], limit=1)
        if not fila:
            raise UserError(self.env._('No hay paquetes por pagarle a %s.', chofer.name))
        return fila.sudo(False).action_pagar()

    @api.model
    def abrir_cuenta(self, chofer_id):
        """Su estado de cuenta: el efectivo que tiene que entregar y el botón «Liquidar»."""
        exigir_el_dinero(self.env)
        return self._chofer(chofer_id).sudo(False).action_estado_cuenta()

    @api.model
    def abrir_paquetes(self, chofer_id):
        exigir_el_dinero(self.env)
        chofer = self._chofer(chofer_id)
        return {'type': 'ir.actions.act_window', 'name': self.env._('Paquetes sin pagar de %s', chofer.name),
                'res_model': 'dcasa.envio.motorizado', 'view_mode': 'list', 'views': [[False, 'list']],
                'domain': [('chofer_id', '=', chofer.id), ('pagado_el', '=', False)]}


class DcasaChofer(models.Model):
    _inherit = 'dcasa.chofer'

    @api.model
    def _alerta_de_ajustes(self):
        """Con el envío por provincia encendido el chofer cobra por paquete (su libro): la cuenta y el diario de
        «Envíos por pagar» no hacen falta, así que su aviso en la campana no sale (y se quita si estaba)."""
        if any(sitio._dcasa_zonas_rige() for sitio in self.env['website'].sudo().search([])):
            ficha = self.env['dcasa.chofer.ajustes'].sudo().search([], order='id', limit=1)
            if not ficha:
                return 0
            return self._poner_o_quitar_alerta(ficha, 'config', '', [])
        return super()._alerta_de_ajustes()

    def _debido_por_envios(self):
        """Solo lo de «Envíos por pagar» (sin los paquetes)."""
        return super()._debido_por_chofer()

    def _debido_por_chofer(self):
        """La tarjeta del chofer dice TODO lo que se le debe: sus envíos por pagar y sus paquetes."""
        debido = self._debido_por_envios()
        Libro = self.env['dcasa.envio.motorizado'].sudo()
        for chofer in self:
            paquetes = sum(sum(Libro._por_pagar(chofer, empresa).mapped('monto')) for empresa in self.env.companies)
            if paquetes:
                debido[chofer.id] = debido.get(chofer.id, 0.0) + paquetes
        return debido


class DcasaTablero(models.AbstractModel):
    _inherit = 'dcasa.tablero'

    def _atajos(self, permisos):
        """El Inicio dice cuánto se les debe a los choferes y abre la pantalla. Solo quien ve ese dinero."""
        atajos = super()._atajos(permisos)
        if not permisos.get('completo') or not puede_ver_el_dinero(self.env) \
                or not self.env.ref(ACCION, raise_if_not_found=False):
            return atajos
        choferes = self.env['dcasa.chofer'].sudo().search([])
        debe = self.env.company.currency_id.round(sum(choferes._debido_por_chofer().values()))
        if not choferes:
            detalle = self.env._('Todavía no hay choferes')
        elif debe > 0:
            detalle = self.env._('Se les debe %s', moneda_txt(self.env, debe))
        else:
            detalle = self.env._('Al día: no se les debe nada')
        # Antes del Resumen contable, que cierra la lista.
        lugar = next((i for i, a in enumerate(atajos) if a.get('clave') == 'resumen_contable'), len(atajos))
        atajos.insert(lugar, {'clave': 'pago_choferes', 'titulo': self.env._('Pago a los choferes'),
                              'detalle': detalle, 'icono': 'fa-motorcycle', 'accion': ACCION, 'vista': None})
        return atajos
