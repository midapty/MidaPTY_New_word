"""La página del QR (``/entrega/<secreto>``) gana los botones de cobrar, solo para quien trae la cookie del repartidor."""
from odoo import models

from . import ajustes, cookie


class UbicacionEntrega(models.Model):
    _inherit = 'dcasa.ubicacion.entrega'

    def _para_cobrar_aqui(self, galletas):
        """Lo que la página del QR muestra para cobrar. El QR del comprobante lo puede tener el cliente: SIN cookie
        firmada de un repartidor solo sale (si el pedido es contra entrega y está sin pagar) una línea que dice cómo
        cobrar; los botones salen solo con la cookie, y solo si ESE repartidor lleva ESTE pedido y todo está en orden.
        No escribe nada."""
        resultado = super()._para_cobrar_aqui(galletas)
        if not ajustes.activo(self.env):
            return resultado
        orden = self.sudo().order_id
        if not orden.dcasa_contra_entrega or orden.state != 'sale' or not orden._dcasa_por_cobrar():
            return resultado       # no es contra entrega, o ya no hay nada por cobrar (pagado): la página no cambia
        transportista = cookie.transportista_de(self.env, galletas.get(cookie.NOMBRE))
        if not transportista:
            return {'sin_cookie': True}
        if not orden._dcasa_cobro_salida_de(transportista):
            # Con la cookie de otro repartidor no se dice nada: ni que se podría cobrar ni de quién es el pedido.
            return {'sin_cookie': True}
        ruta = f'/entrega/{self.sudo().token}/cobro/'
        abiertos = orden._dcasa_cobro_abiertos().filtered(lambda c: c.transportista_id == transportista)
        if abiertos:
            return {'abierto_url': ruta + abiertos[0].codigo}
        motivo = orden._dcasa_cobro_motivo(transportista)
        if motivo:
            return {'mensaje': motivo}
        metodos = orden._dcasa_cobro_metodos()
        if not (metodos['yappy'] or metodos['tarjeta']):
            return {'mensaje': self.env._('Yappy y la tarjeta no están disponibles ahora: cobra de otra forma.')}
        return {'puede': True, 'yappy': metodos['yappy'], 'tarjeta': metodos['tarjeta'],
                'ruta_yappy': ruta + 'yappy', 'ruta_tarjeta': ruta + 'tarjeta'}
