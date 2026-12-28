"""El candado entre corregir una cotización y cobrarla.

Odoo trabaja en ``REPEATABLE READ``: cada petición mira una foto de la base tomada en su primera consulta. Si alguien
corregía la cotización justo cuando entraba su comprobante (o se abría su pago en línea), cada uno miraba su foto, no
veía al otro y los dos terminaban sin error: el cliente pagaba un total y la venta quedaba con otro.

Un ``SELECT … FOR UPDATE`` no alcanza: quien llega después espera, pero sigue con su foto vieja. Por eso el candado es
un ``UPDATE`` que no cambia nada (el mismo de Yappy y del cobro en la entrega): quien llega después recibe «no pude
serializar» y Odoo repite la petición ENTERA con una foto nueva, donde ya ve lo que hizo el primero. Vale solo si lo
toman LOS DOS lados y si nadie en el camino se traga ese error (``brian.herramientas._correr``).
"""
from odoo import models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_apartar_para_cobro(self):
        """Toma la fila de estas ventas hasta el final de la petición. Se llama ANTES de mirar si se pueden corregir o
        cobrar."""
        ids = tuple(self.ids)
        if ids:
            self.env.cr.execute('UPDATE sale_order SET write_date = write_date WHERE id IN %s', [ids])

    def _dcasa_freno_de_correccion(self):
        """Por qué ya no se le cambian los productos a esta cotización (un texto para la persona), o ``''``. Lo llena
        quien conoce los cobros (``dcasa_zona_ataque``)."""
        self.ensure_one()
        return ''

    def _dcasa_comprobante_en_revision(self):
        """¿Caja tiene un comprobante de alguna de estas ventas por validar? Lo llena ``dcasa_zona_ataque``."""
        return False

    def _dcasa_freno_a_mano(self):
        """Por qué una PERSONA no puede cambiar ahora lo que suma esta cotización, o ``''``. Más suave que el de los
        agentes: un pago abierto sin terminar, o ya hecho, no la frena. Lo llena ``dcasa_zona_ataque``."""
        self.ensure_one()
        return ''

    def _dcasa_exigir_corregible(self):
        """El candado y, ya con él, el freno: ``UserError`` si se está cobrando. Quien llama ya revisó el permiso."""
        self.ensure_one()
        self._dcasa_apartar_para_cobro()
        freno = self._dcasa_freno_de_correccion()
        if freno:
            raise UserError(freno)
