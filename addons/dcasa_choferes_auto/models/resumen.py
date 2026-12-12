"""El resumen del día o de la semana: por chofer, lo que hizo y el dinero que movió. Solo lee (no escribe nada en la
contabilidad). Las fechas son de la hora de quien lo mira (la semana empieza el lunes)."""

from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models

from .chofer import exigir_el_dinero, moneda_txt

PERIODOS = [('hoy', 'Hoy'), ('ayer', 'Ayer'), ('semana', 'Esta semana'), ('semana_pasada', 'La semana pasada')]


def rango(periodo, hoy):
    """``(desde, hasta)`` de ese periodo, como fechas locales (``hasta`` incluido), dado el día de hoy."""
    lunes = hoy - timedelta(days=hoy.weekday())
    if periodo == 'ayer':
        return hoy - timedelta(days=1), hoy - timedelta(days=1)
    if periodo == 'semana':
        return lunes, lunes + timedelta(days=6)
    if periodo == 'semana_pasada':
        return lunes - timedelta(days=7), lunes - timedelta(days=1)
    return hoy, hoy


class DcasaChoferResumen(models.TransientModel):
    _name = 'dcasa.chofer.resumen'
    _description = 'Resumen de los choferes por día o por semana'

    periodo = fields.Selection(PERIODOS, 'Periodo', required=True, default='hoy')
    desde = fields.Date('Desde', readonly=True)
    hasta = fields.Date('Hasta', readonly=True)
    cuerpo = fields.Html('Resumen', readonly=True, sanitize=False)

    @api.model_create_multi
    def create(self, vals_list):
        exigir_el_dinero(self.env)
        resumenes = super().create(vals_list)
        resumenes._calcular()
        return resumenes

    def write(self, vals):
        exigir_el_dinero(self.env)
        resultado = super().write(vals)
        if 'periodo' in vals:
            self._calcular()
        return resultado

    def _utc(self, dia, inicio=True):
        zona = pytz.timezone(self.env.user.tz or 'America/Panama')
        momento = zona.localize(datetime.combine(dia, time.min if inicio else time.max))
        return momento.astimezone(pytz.utc).replace(tzinfo=None)

    def _datos(self, desde, hasta):
        """``{chofer: {...}}`` con lo que hizo cada chofer entre esas dos fechas (locales)."""
        d, h = self._utc(desde), self._utc(hasta, inicio=False)
        Entrega = self.env['dcasa.chofer.entrega'].sudo()
        choferes = self.env['dcasa.chofer'].sudo().with_context(active_test=False).search([])
        datos = {
            c.id: {
                'chofer': c,
                'entregadas': 0,
                'no_estuvo': 0,
                'devueltas': 0,
                'cobrado': 0.0,
                'entregado': 0.0,
                'pagado': 0.0,
            }
            for c in choferes
        }
        for chofer, estado, n in Entrega._read_group(
            [
                ('chofer_id', '!=', False),
                ('cerrada_el', '>=', d),
                ('cerrada_el', '<=', h),
                ('estado', 'in', ('entregada', 'no_estuvo', 'devuelta')),
            ],
            ['chofer_id', 'estado'],
            ['__count'],
        ):
            llave = {'entregada': 'entregadas', 'no_estuvo': 'no_estuvo', 'devuelta': 'devueltas'}[estado]
            datos[chofer.id][llave] = n
        por_transportista = {c.transportista_id.id: c.id for c in choferes if c.transportista_id}
        for transportista, tipo, monto in (
            self.env['dcasa.efectivo.movimiento']
            .sudo()
            ._read_group(
                [('transportista_id', 'in', list(por_transportista)), ('fecha', '>=', d), ('fecha', '<=', h)],
                ['transportista_id', 'tipo'],
                ['monto:sum'],
            )
        ):
            datos[por_transportista[transportista.id]]['cobrado' if tipo == 'cobrado' else 'entregado'] = monto
        for chofer, monto in (
            self.env['dcasa.chofer.cuenta']
            .sudo()
            ._read_group(
                [
                    ('chofer_id', '!=', False),
                    ('situacion', '=', 'pagado'),
                    ('pagado_el', '>=', d),
                    ('pagado_el', '<=', h),
                ],
                ['chofer_id'],
                ['monto_pagado:sum'],
            )
        ):
            datos[chofer.id]['pagado'] = monto
        return datos

    def _calcular(self):
        for resumen in self:
            hoy = fields.Date.context_today(resumen)
            desde, hasta = rango(resumen.periodo, hoy)
            datos = resumen._datos(desde, hasta)
            filas, total = (
                [],
                {'entregadas': 0, 'no_estuvo': 0, 'devueltas': 0, 'cobrado': 0.0, 'entregado': 0.0, 'pagado': 0.0},
            )
            for fila in datos.values():
                if not any(fila[k] for k in total) and (fila['chofer'].estado != 'activo' or not fila['chofer'].active):
                    continue
                for clave in total:
                    total[clave] += fila[clave]
                filas.append(
                    {
                        'nombre': fila['chofer'].name,
                        'entregadas': fila['entregadas'],
                        'no_estuvo': fila['no_estuvo'],
                        'devueltas': fila['devueltas'],
                        'cobrado': moneda_txt(self.env, fila['cobrado']),
                        'entregado': moneda_txt(self.env, fila['entregado']),
                        'pagado': moneda_txt(self.env, fila['pagado']),
                    }
                )
            resumen.write(
                {
                    'desde': desde,
                    'hasta': hasta,
                    'cuerpo': self.env['ir.qweb']._render(
                        'dcasa_choferes_auto.resumen_cuerpo',
                        {
                            'filas': sorted(filas, key=lambda f: f['nombre']),
                            'total': {
                                **total,
                                'cobrado': moneda_txt(self.env, total['cobrado']),
                                'entregado': moneda_txt(self.env, total['entregado']),
                                'pagado': moneda_txt(self.env, total['pagado']),
                            },
                        },
                    ),
                }
            )
