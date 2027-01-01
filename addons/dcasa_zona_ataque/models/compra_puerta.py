"""LA puerta del enlace único (docs/ENLACE_UNICO.md): qué le falta a una cotización para pagarse, si el cliente ya dijo
que el pedido va para esa dirección y por qué no se abre un pago. La preguntan la página de la compra
(``compra_cliente.py``), la del pedido (``/my/orders/<id>``, también con ``payment_amount``), ``/my/orders/<id>/transaction``
(``_dcasa_enlace_puede_abrir_pago``) y el pago que nace (``payment.transaction.create``).

* Solo para cotizaciones a las que se les sacó el enlace único y con el interruptor encendido: lo demás, como siempre.
* **Nunca frena ni cambia un pago que ya empezó** (uno en camino, autorizado, hecho o recién abierto).
* No repite las puertas que ya existen: la de la tabla de envío (``_dcasa_flete_bloqueo``, «Sin cobertura»), la del envío
  que se cotiza aparte (``_dcasa_aparte_por_confirmar``), la del enlace vencido y la de lo agotado siguen en su lugar;
  aquí solo se leen para decirle al cliente, en palabras sencillas, qué pasa.
* La entrega la sigue decidiendo el camino de siempre (``dcasa.envio.reglas``): aquí solo se mira.
"""
import hashlib
import json

from odoo import api, fields, models
from odoo.addons.website_dcasa.models.campana import PAGO_EN_BORRADOR_RECIENTE
from odoo.exceptions import ValidationError

from .envio_reglas import ESTADOS_ABIERTOS

DOMICILIO, AGENCIA, RETIRO = 'domicilio', 'agencia', 'retiro'
# Lo que se llena una sola vez: queda en su ficha (o en una dirección aparte).
UNA_SOLA_VEZ = frozenset({'nombre', 'cedula', 'correo', 'entrega', 'direccion'})
# Un pago que ya empezó: no se frena ni se cambia.
EN_CAMINO = ('pending', 'authorized', 'done')


class SaleOrderCompraPuerta(models.Model):
    _inherit = 'sale.order'

    dcasa_compra_donde = fields.Char(
        'Dirección confirmada para este pedido', readonly=True, copy=False, groups='base.group_system',
        help='La huella de la dirección que el cliente confirmó con el enlace único. Si la dirección cambia (otra '
             'ficha, otro punto u otras indicaciones), se le pregunta otra vez.')

    # ------------------------------------------------------------------
    # La entrega y la dirección
    # ------------------------------------------------------------------

    @api.private
    def _dcasa_compra_como(self):
        """``domicilio`` (también por mensajería a su casa), ``agencia`` (la sucursal de la empresa de transporte o una
        agencia), ``retiro`` o ``''`` (falta decirlo). Lo lee del camino de siempre (``dcasa.enlace.pago._entrega``)."""
        self.ensure_one()
        orden = self.sudo()
        como = self.env['dcasa.enlace.pago']._entrega(orden)
        carrier = orden.carrier_id
        if como == RETIRO:
            return RETIRO
        if como == 'transporte' or ('dcasa_zona_agencia' in carrier._fields and carrier.dcasa_zona_agencia):
            return AGENCIA
        return DOMICILIO if como in (DOMICILIO, 'mensajeria') else ''

    @api.private
    def _dcasa_compra_destino(self):
        self.ensure_one()
        return (self.sudo().partner_shipping_id or self.sudo().partner_id).sudo()

    @api.private
    def _dcasa_compra_huella_de_la_casa(self):
        """Cambia si cambia a dónde va: otra ficha, otro punto u otras indicaciones (o la calle escrita)."""
        destino = self._dcasa_compra_destino()
        referencia = destino.dcasa_referencia if 'dcasa_referencia' in destino._fields else ''
        crudo = json.dumps([destino.id, str(destino._dcasa_ubic_punto()), destino.street or '', destino.street2 or '',
                            referencia or ''])
        return hashlib.sha256(crudo.encode()).hexdigest()[:20]

    @api.private
    def _dcasa_compra_confirmada(self):
        """¿El cliente ya dijo que este pedido va a la dirección que tiene AHORA?"""
        self.ensure_one()
        return self.sudo().dcasa_compra_donde == self._dcasa_compra_huella_de_la_casa()

    @api.private
    def _dcasa_compra_confirmar_casa(self):
        self.ensure_one()
        huella = self._dcasa_compra_huella_de_la_casa()
        if self.sudo().dcasa_compra_donde != huella:
            self.sudo().dcasa_compra_donde = huella

    @api.private
    def _dcasa_compra_no_vamos(self):
        """El lugar al que no hacemos envíos (la tabla de envío por provincia lo tiene «Sin cobertura», o «A dónde no
        vamos»), o ``''``. La puerta es la de siempre (``_dcasa_flete_bloqueo``): aquí solo se le pone nombre."""
        self.ensure_one()
        orden = self.sudo()
        if orden._dcasa_flete_bloqueo() != 'sin_cobertura':
            return ''
        donde = orden._dcasa_zona_sin_cobertura() if hasattr(orden, '_dcasa_zona_sin_cobertura') else ''
        return donde or self.env._('tu zona')

    # ------------------------------------------------------------------
    # Qué falta
    # ------------------------------------------------------------------

    @api.private
    def _dcasa_compra_faltan(self):
        """Los códigos de lo que falta para pagar, en el orden de la página: los de ``dcasa.enlace.pago._faltantes``
        (``nombre``, ``cedula``, ``correo``, ``entrega``, ``direccion``…) y, con la dirección completa, ``no_vamos``
        (no hacemos envíos ahí), ``envio`` (dijo que se lo lleven y todavía no hay precio) y ``confirmar`` (que diga que
        va para esa dirección). A retiro o a una agencia no se pregunta la dirección."""
        self.ensure_one()
        orden = self.sudo()
        Reglas = self.env['dcasa.envio.reglas'].sudo()
        codigos = list(dict.fromkeys(c for c, _f in self.env['dcasa.enlace.pago'].sudo()._faltantes(orden)))
        como = orden._dcasa_compra_como()
        if 'direccion' in codigos or como not in (DOMICILIO, AGENCIA):
            return codigos
        if orden._dcasa_compra_no_vamos():
            return codigos + ['no_vamos']
        if como != DOMICILIO:
            return codigos
        tocada = self.env['dcasa.compra.enlace'].sudo().search_count(
            [('orden_id', '=', orden.id), ('entrega_tocada', '=', True)], limit=1)
        if tocada and Reglas._opcion(orden) == DOMICILIO and not Reglas._lineas_de_envio(orden) \
                and not orden.dcasa_envio_aparte:
            codigos.append('envio')
        if not orden._dcasa_compra_confirmada():
            codigos.append('confirmar')
        return codigos

    # ------------------------------------------------------------------
    # La puerta
    # ------------------------------------------------------------------

    @api.private
    def _dcasa_compra_unica(self):
        """¿Es una cotización que se paga con el enlace único? (con el interruptor encendido)"""
        self.ensure_one()
        orden = self.sudo()
        return bool(orden.dcasa_compra_enlace and orden.state in ESTADOS_ABIERTOS
                    and self.env['dcasa.compra.enlace']._encendido())

    @api.private
    def _dcasa_compra_pago_empezado(self, menos=None):
        """¿Ya empezó un pago (en camino, autorizado, hecho o abierto hace poco)? ``menos``: el que está naciendo."""
        self.ensure_one()
        reciente = fields.Datetime.now() - PAGO_EN_BORRADOR_RECIENTE
        return bool(self.sudo().transaction_ids.filtered(
            lambda tx: tx != menos and (tx.state in EN_CAMINO or (
                tx.state == 'draft' and tx.create_date and tx.create_date > reciente))))

    @api.private
    def _dcasa_compra_por_que_no_paga(self, menos=None):
        """``None`` si se puede abrir un pago, o lo que lee el cliente. Solo para las cotizaciones con enlace único, y
        nunca si ya empezó un pago."""
        self.ensure_one()
        orden = self.sudo()
        if not orden._dcasa_compra_unica() or orden._dcasa_compra_pago_empezado(menos):
            return None
        faltan = orden._dcasa_compra_faltan()
        aparte = orden._dcasa_aparte_por_confirmar()
        if not faltan and not aparte:
            return None
        if 'no_vamos' in faltan:
            return self.env._('Por ahora no hacemos envíos a %s. Abre el enlace que te mandamos y pon otra dirección. '
                              'No se te cobró nada.', orden._dcasa_compra_no_vamos())
        if aparte or faltan == ['envio']:
            return self.env._('Todavía nos falta confirmarte el costo de tu envío. Te escribimos por el chat. No se te '
                              'cobró nada.')
        return self.env._('Antes de pagar, abre el enlace que te mandamos, completa tus datos y confirma a dónde va tu '
                          'pedido. No se te cobró nada.')

    def _has_to_be_paid(self):
        """Override de ``sale``: la página del pedido no ofrece pagar mientras falte algo (el enlace único lo pide)."""
        return super()._has_to_be_paid() and not self._dcasa_compra_por_que_no_paga()

    def _has_to_be_signed(self):
        """Override de ``sale``: firmar confirmaría la venta sin pasar por el pago."""
        return super()._has_to_be_signed() and not self._dcasa_compra_por_que_no_paga()

    @api.private
    def _dcasa_enlace_puede_abrir_pago(self):
        """``/my/orders/<id>/transaction``: primero las puertas de siempre (vencido, agotados), después esta."""
        return super()._dcasa_enlace_puede_abrir_pago() or self._dcasa_compra_por_que_no_paga()


class PaymentTransactionCompraPuerta(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        """La última puerta: ningún camino abre un pago en línea de una cotización con enlace único mientras le falte
        algo. Solo mira pagos que NACEN; los que ya existen no se tocan."""
        transacciones = super().create(vals_list)
        for tx in transacciones.filtered(lambda t: t.state == 'draft' and (t.operation or '').startswith('online_')):
            for orden in tx.sudo().sale_order_ids:
                porque = orden._dcasa_compra_por_que_no_paga(menos=tx)
                if porque:
                    raise ValidationError(porque)
        return transacciones
