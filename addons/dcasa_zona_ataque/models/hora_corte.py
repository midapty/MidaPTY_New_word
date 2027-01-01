"""El aviso de la hora de corte en el enlace de pago (pedido de la dueña, 2026-12-30; la regla vive en
``website_dcasa/models/hora_corte.py``).

Aquí solo se conecta lo de la Zona y las vendedoras, sin cambiar ninguna regla del enlace:

* cómo sale el pedido: la entrega que ya sabe el enlace (``dcasa.enlace.pago._entrega``): ``domicilio`` y
  ``mensajeria`` llevan el aviso de envío; ``transporte`` (la sucursal de una agencia: el paquete igual tiene que salir
  de la tienda ese día) el de la agencia («sale hacia la agencia…», sin prometer días de entrega); ``retiro`` nunca;
  sin decirlo, lo que diga el método de entrega;
* el mensaje con el enlace de pago (``_za_texto_de_pago``, formas ``web``, ``tarjeta`` y ``yappy``; el mismo texto que
  mandan la Zona, las vendedoras desde Conversaciones y Brian) lleva el aviso al final, tal cual;
* las respuestas de «Enlace de pago» y de «mandar cómo pagar» lo devuelven en ``aviso_hora_corte`` (vacío = no toca),
  para que quien lo manda lo vea;
* la página ``/mi-compra`` lo recibe en su estado (``aviso_hora_corte``) y lo pinta junto al botón de pagar.

Un fallo del aviso devuelve ``''`` (``_dcasa_aviso_hora_corte_texto`` nunca lanza): nunca frena un enlace ni un pago.
"""
from odoo import api, models
from odoo.addons.website_dcasa.models.hora_corte import AGENCIA, ENVIO

# Las formas de pago que llevan al cliente a pagar en línea ya (el abono es otra cosa: un texto sin enlace).
FORMAS_CON_ENLACE = ('web', 'tarjeta', 'yappy')


class SaleOrderHoraCorte(models.Model):
    _inherit = 'sale.order'

    def _dcasa_corte_como(self):
        self.ensure_one()
        entrega = self.env['dcasa.enlace.pago']._entrega(self)
        if entrega == 'retiro':
            return ''
        if entrega == 'transporte':
            return AGENCIA
        if entrega:
            return ENVIO
        return super()._dcasa_corte_como()


class EnlaceDePagoHoraCorte(models.AbstractModel):
    _inherit = 'dcasa.enlace.pago'

    @api.private
    @api.model
    def _respuesta(self, orden):
        return {**super()._respuesta(orden), 'aviso_hora_corte': orden._dcasa_aviso_hora_corte_texto()}


class ZaCasoHoraCorte(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    @api.model
    def _za_texto_de_pago(self, orden, como):
        texto, esencial = super()._za_texto_de_pago(orden, como)
        aviso = orden._dcasa_aviso_hora_corte_texto() if como in FORMAS_CON_ENLACE else ''
        return (f'{texto}\n\n{aviso}' if aviso else texto), esencial

    @api.private
    @api.model
    def _za_enviar_pago(self, caso_id, orden_id, como, usuario, brian_accion=None):
        resultado = super()._za_enviar_pago(caso_id, orden_id, como, usuario, brian_accion=brian_accion)
        orden_id_dicho = (resultado.get('orden') or {}).get('id')
        orden = self.env['sale.order'].sudo().browse(orden_id_dicho)
        aviso = orden._dcasa_aviso_hora_corte_texto() if como in FORMAS_CON_ENLACE and orden_id_dicho else ''
        return {**resultado, 'aviso_hora_corte': aviso}


class CompraEnlaceHoraCorte(models.Model):
    _inherit = 'dcasa.compra.enlace'

    def _como_lo_ve(self):
        estado = super()._como_lo_ve()
        if estado.get('puede_pagar'):
            estado['aviso_hora_corte'] = self.sudo().orden_id._dcasa_aviso_hora_corte_texto()
        return estado
