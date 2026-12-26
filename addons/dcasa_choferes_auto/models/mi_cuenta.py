"""«Mi cuenta»: lo que el chofer ve de su propia cuenta en ``/choferes/mi-cuenta`` (decisión del dueño, 2026-12-21).

Antes el chofer nunca veía su saldo. El dueño lo cambió: «el chofer debería ver su saldo, lo que ha generado y lo que se
le debe; cuando Caja valida los pagos, ya no lo debería ver como por cobrar». Por eso:

* **Lo que se te debe**: los envíos de los viajes que ENTREGÓ y que todavía no se le pagaron (los mismos de
  ``_cuenta_pendiente``, la fuente de «Liquidar»). Al pagarle (Liquidar o «Pagar al chofer») salen de aquí solos y
  pasan a «Pagos recibidos».
* **Efectivo que tienes que entregar**: lo que cobró en pedidos contra entrega y todavía no entregó a la tienda.
* **Tu saldo**: lo que se le debe menos ese efectivo, dicho en palabras desde su lado.
* **En revisión**: entregas cuya factura cambió después del despacho (Gerencia y la contadora deciden el monto) o que
  Bodega todavía no validó: se cuentan, sin monto (no se le promete una cifra que no está decidida).
* **Lo que generaste este mes** y **Pagos recibidos** (los últimos ``MAX_PAGOS``).

Solo sale la lista blanca ``reglas.CLAVES_CUENTA`` por fila: el número de SU viaje (no el de la venta), la fecha y el
monto del envío o del efectivo. Nunca el precio de lo que lleva, la factura, el cliente ni la cuenta de otro chofer.
"""

from datetime import datetime, time

import pytz

from odoo import fields, models
from odoo.addons.dcasa_choferes.motor import reglas

from .chofer import moneda_txt

MAX_PAGOS = 10
ZONA = 'America/Panama'     # el chofer no es usuario de Odoo: su sesión no trae zona horaria


def frase_para_el_chofer(env, neto, paquetes=0.0):
    """El saldo dicho desde el lado del chofer y sin signo menos. ``paquetes``: lo que se le paga por paquete. Va aparte
    porque no se cruza con el efectivo: el efectivo lo entrega completo."""
    neto = env.company.currency_id.round(neto or 0.0)
    if paquetes:
        texto = moneda_txt(env, abs(paquetes))
        aparte = (env._('La tienda te debe %s por tus paquetes', texto) if paquetes > 0
                  else env._('Se te descuentan %s de tu próximo pago', texto))
        return f'{frase_para_el_chofer(env, neto)}. {aparte}' if neto else aparte
    texto = moneda_txt(env, abs(neto))
    if neto > 0:
        return env._('La tienda te debe %s', texto)
    if neto < 0:
        return env._('Tienes que entregar %s a la tienda', texto)
    return env._('Estás al día: no se deben nada')


class DcasaChoferMiCuenta(models.Model):
    _inherit = 'dcasa.chofer'

    def _viaje_de(self, salida):
        """El viaje de este chofer para esa salida de bodega (su número es lo único que ve del pedido)."""
        return (
            self.env['dcasa.chofer.entrega']
            .sudo()
            .search([('chofer_id', '=', self.id), ('picking_id', '=', salida.id)], order='id desc', limit=1)
        )

    def _fila(self, numero, cuando, monto):
        en_panama = self.with_context(tz=ZONA)
        fecha = fields.Datetime.context_timestamp(en_panama, cuando).strftime('%d/%m/%Y') if cuando else ''
        datos = {'numero': numero or '', 'fecha': fecha, 'monto': moneda_txt(self.env, monto)}
        return reglas.recortar(datos, reglas.CLAVES_CUENTA)

    def _debe_por_paquete(self):
        """Lo que se le paga por paquete y no por el envío que pagó el cliente: ``(sin pagar, pagos, monto
        del mes, entregas del mes)``, con ``sin pagar`` y ``pagos`` como ``[(número, cuándo, monto)]``. Aquí, nada: lo
        llena ``dcasa_pago_motorizados``."""
        return [], [], 0.0, 0

    def _cuando_le_pagan(self):
        return self.env._('La tienda te paga una vez por semana.')

    def _mi_cuenta(self):
        """Lo que se le enseña al chofer en «Mi cuenta» (solo de él; ver el docstring del módulo)."""
        self.ensure_one()
        chofer = self.sudo()
        moneda = self.env.company.currency_id
        pendiente = chofer._cuenta_pendiente()
        por_paquete, pagos_por_paquete, mes_monto, mes_cuantas = chofer._debe_por_paquete()
        debe = [
            chofer._fila(item['viaje'].name, item['fecha'], item['monto'])
            for item in pendiente['envios']
        ] + [
            chofer._fila(numero if monto > 0 else self.env._('%s: se descuenta', numero), cuando, abs(monto))
            for numero, cuando, monto in por_paquete
        ]
        efectivo = [
            chofer._fila(chofer._viaje_de(item['salida']).name, False, item['monto'])
            for item in pendiente['efectivo']
        ]
        paquetes_total = moneda.round(sum(monto for _numero, _cuando, monto in por_paquete))
        debe_total = moneda.round(sum(i['monto'] for i in pendiente['envios']))
        efectivo_total = moneda.round(sum(i['monto'] for i in pendiente['efectivo']))
        Cuenta = self.env['dcasa.chofer.cuenta'].sudo()
        base = [('chofer_id', '=', chofer.id), ('company_id', 'in', self.env.companies.ids)]
        hoy = fields.Date.context_today(self.with_context(tz=ZONA))
        primero = pytz.timezone(ZONA).localize(datetime.combine(hoy.replace(day=1), time.min))
        inicio_mes = primero.astimezone(pytz.utc).replace(tzinfo=None)
        del_mes = Cuenta.search(base + [('estado_entrega', '=', 'entregada'), ('fecha', '>=', inicio_mes)])
        pagadas = Cuenta.search(base + [('situacion', '=', 'pagado')], order='pagado_el desc, id desc',
                                limit=MAX_PAGOS)
        pagos = [(fila.entrega_id.name, fila.pagado_el, fila.monto) for fila in pagadas] + pagos_por_paquete
        pagos.sort(key=lambda pago: pago[1], reverse=True)
        return {
            'debe': debe,
            'debe_txt': moneda_txt(self.env, max(debe_total + paquetes_total, 0.0)),
            'efectivo': efectivo,
            'efectivo_txt': moneda_txt(self.env, efectivo_total),
            'saldo_frase': frase_para_el_chofer(self.env, debe_total - efectivo_total, paquetes_total),
            'en_revision': len(pendiente['bloqueados']) + len(pendiente['esperando']),
            'mes_entregas': len(del_mes) + mes_cuantas,
            'mes_txt': moneda_txt(self.env, moneda.round(sum(del_mes.mapped('monto')) + mes_monto)),
            'pagos': [chofer._fila(*pago) for pago in pagos[:MAX_PAGOS]],
            'cuando_pagan': chofer._cuando_le_pagan(),
        }
