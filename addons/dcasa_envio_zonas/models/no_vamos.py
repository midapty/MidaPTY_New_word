"""«A dónde no vamos»: las provincias, los lugares y las islas a donde la tienda no entrega con nadie (ni el reparto
propio, ni la mensajería, ni el retiro en agencia). Pedido del dueño, 2026-12-31: «un lugar al cual no vamos son a las
islas. Y por poner un ejemplo, a Darién». La idea viene de la tienda hermana; allá se escoge de la tabla de barriadas y
aquí manda la tarifa por provincia, así que la regla se escribe con la provincia y el nombre del lugar.

* La llena Gerencia en Envíos › A dónde no vamos. Manda sobre cualquier tarifa: volver a pegar una lista no la quita.
* Se aplica en un solo sitio, ``dcasa.envio.zona.tarifa._buscar``: de ahí lo toman el paso de entrega, el pago, el
  enlace de pago, el viaje a la ciudad y Brian. Juan lo lee con ``_por_texto``.
* Para volver a ir, se archiva la regla: las tarifas siguen como estaban.
"""
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .tarifa import normal

ALCANCES = [('provincia', 'Toda la provincia'), ('lugar', 'Un lugar'), ('islas', 'Todas las islas')]
ISLA = re.compile(r'^(?:islas?|archipielago)(?: de)?(?: las?| los| el)? ')
# Lo que la gente pone antes de su lugar («vivo en Metetí»).
ANTES = re.compile(r'^(?:(?:soy|vivo|vivimos|estoy|estamos|es|seria|para|hasta|hacia|a|en|de|por favor) )+')
# Lo que pidió el dueño para esta tienda (2026-12-31). Las islas que no se escriben con «Isla» van por su nombre.
DE_LA_TIENDA = {
    'provincias': ('Darién', 'Guna Yala', 'Emberá-Wounaan'),
    'lugares': {
        'Bocas del Toro': ('Bocas del Toro', 'Bastimentos', 'Carenero', 'Solarte'),
        'Colón': ('San Blas',),
        'Panamá': ('Taboga', 'Taboguilla', 'Otoque', 'Otoque Occidente', 'Otoque Oriente', 'Contadora', 'Saboga',
                   'San Miguel', 'Pedro González', 'La Ensenada', 'La Esmeralda', 'La Guinea', 'Las Perlas', 'Chepillo',
                   'San Blas'),
        'Veraguas': ('Cébaco', 'Gobernadora', 'Coiba'),
    },
}


def llave(lugar):
    """El nombre sin «Isla»: «Isla Contadora» y «Contadora» son el mismo lugar."""
    plano = normal(lugar)
    return ISLA.sub('', plano) or plano


class EnvioNoVamos(models.Model):
    _name = 'dcasa.envio.no.vamos'
    _description = 'A dónde no vamos'
    _order = 'alcance desc, state_id, lugar, id'

    alcance = fields.Selection(ALCANCES, 'Qué dejamos fuera', required=True, default='lugar')
    state_id = fields.Many2one('res.country.state', 'Provincia', ondelete='restrict',
                               domain="[('country_id.code', '=', 'PA')]")
    lugar = fields.Char('Lugar', help='Distrito, corregimiento, isla o pueblo, como lo escribe el cliente.')
    llave = fields.Char(compute='_compute_llave', store=True)
    name = fields.Char('No vamos a', compute='_compute_name')
    nota = fields.Char('Por qué', help='Solo para el equipo: el cliente no lo ve.')
    active = fields.Boolean('Activo', default=True)

    @api.depends('lugar', 'alcance')
    def _compute_llave(self):
        for regla in self:
            regla.llave = llave(regla.lugar) if regla.alcance == 'lugar' else ''

    @api.depends('alcance', 'state_id', 'lugar')
    def _compute_name(self):
        for regla in self:
            regla.name = {
                'islas': self.env._('Todas las islas'),
                'provincia': self.env._('Toda la provincia de %s', regla.state_id.name or '…'),
            }.get(regla.alcance) or ', '.join(p for p in (regla.lugar, regla.state_id.name) if p)

    @api.constrains('alcance', 'state_id', 'lugar', 'active')
    def _check_regla(self):
        for regla in self.filtered('active'):
            if regla.alcance != 'islas' and not regla.state_id:
                raise ValidationError(self.env._('Escoge la provincia.'))
            if regla.alcance == 'lugar' and not regla.llave:
                raise ValidationError(self.env._('Escribe el nombre del lugar.'))
            iguales = [('id', '!=', regla.id), ('alcance', '=', regla.alcance)]
            if regla.alcance != 'islas':
                iguales += [('state_id', '=', regla.state_id.id), ('llave', '=', regla.llave)]
            if self.search_count(iguales, limit=1):
                raise ValidationError(self.env._('«%s» ya está en la lista.', regla.name))

    @api.model
    def _reglas(self):
        """La lista, lista para comparar: ``{provincias: {llave: nombre}, islas: bool, lugares: {(provincia, llave)},
        exactos: {(provincia, nombre)}}``."""
        reglas = self.sudo().search([])
        puntuales = reglas.filtered(lambda r: r.alcance == 'lugar')
        return {
            'provincias': {normal(r.state_id.name): r.state_id.name for r in reglas if r.alcance == 'provincia'},
            'islas': any(r.alcance == 'islas' for r in reglas),
            'lugares': {(r.state_id.id, r.llave) for r in puntuales},
            'exactos': {(r.state_id.id, normal(r.lugar)) for r in puntuales},
        } if reglas else {}

    @api.model
    def _veta(self, provincia, *lugares, reglas=None):
        """El nombre de la zona vetada a la que va esta dirección, o ``''``. ``lugares``: del más preciso al más
        amplio; si al más preciso sí se llega (tiene su propia tarifa), el más amplio ya no lo deja fuera."""
        reglas = self._reglas() if reglas is None else reglas
        if not reglas or not provincia:
            return ''
        if normal(provincia.name) in reglas['provincias']:
            return provincia.name
        for lugar in filter(None, lugares):
            plano = normal(lugar)
            if plano in reglas['provincias']:       # «Darién» escrito en la ciudad, con otra provincia escogida
                return reglas['provincias'][plano]
            if (provincia.id, plano) in reglas['exactos'] or (reglas['islas'] and ISLA.match(plano + ' ')):
                return lugar
            if self.env['dcasa.envio.zona.tarifa'].sudo().search_count([
                    ('state_id', '=', provincia.id), ('estado', '=', 'si'), ('distrito_llave', '=', plano)], limit=1):
                return ''
            if (provincia.id, llave(lugar)) in reglas['lugares']:
                return lugar
        return ''

    @api.model
    def _por_texto(self, texto):
        """Lo mismo, con lo que el cliente escribió en el chat («Metetí, Darién»; «isla Contadora»). Solo contesta si es
        claro: un nombre que también es de un lugar a donde sí se va no es un no."""
        reglas = self.sudo().search([])
        partes = [ANTES.sub('', normal(p)) for p in re.split(r'[,;/()\n]', texto or '')]
        partes = [re.sub(r'^(?:la )?(?:provincia|comarca|distrito|corregimiento) (?:de )?', '', p) for p in partes if p]
        if not reglas or not partes:
            return ''
        estados = self.env.ref('base.pa').sudo().state_ids
        dichas = estados.filtered(lambda e: normal(e.name) in partes[1:])
        for regla in reglas.filtered(lambda r: r.alcance == 'provincia'):
            nombre = normal(regla.state_id.name)
            if nombre in partes or partes[-1].endswith(' ' + nombre):
                return regla.state_id.name
        lugar = partes[0]
        if ISLA.match(lugar + ' ') and any(r.alcance == 'islas' for r in reglas):
            return lugar.title()
        puntual = reglas.filtered(lambda r: r.alcance == 'lugar' and r.llave == llave(lugar)
                                  and (not dichas or r.state_id in dichas))
        # Una provincia con el mismo nombre («Bocas del Toro») no dice de cuál habla: que Juan pregunte.
        if not dichas and lugar in {normal(e.name) for e in estados}:
            return ''
        filas = self.env['dcasa.envio.zona.tarifa'].sudo().search([('distrito_llave', '=', lugar)])
        if dichas:
            filas = filas.filtered(lambda t: t.state_id in dichas)
        fuera = filas.filtered(lambda t: self._veta(t.state_id, t.distrito))
        if (filas - fuera).filtered(lambda t: t.estado != 'no'):
            return ''
        return (puntual[:1].lugar or fuera[:1].distrito) or ''

    @api.model
    def _frase(self, donde):
        """El no, con educación y con salida. Lo leen el cliente de la tienda y el de Juan."""
        return self.env._('Lo sentimos mucho, por ahora no llegamos hasta %s. Si puedes recibirlo en otro lugar, con '
                          'gusto te lo llevamos ahí.', donde)

    @api.model
    def _poner_los_de_la_tienda(self):
        """Lo que pidió el dueño, una sola vez: si ya hay algo en la lista (aunque esté archivado), no se toca."""
        if self.with_context(active_test=False).search_count([], limit=1):
            return self.browse()
        provincias = {p.name: p.id for p in self.env['website']._dcasa_zonas_provincias()}
        return self.create([
            {'alcance': 'islas'},
            *({'alcance': 'provincia', 'state_id': provincias[p]} for p in DE_LA_TIENDA['provincias']
              if p in provincias),
            *({'alcance': 'lugar', 'state_id': provincias[p], 'lugar': lugar}
              for p, lugares in DE_LA_TIENDA['lugares'].items() if p in provincias for lugar in lugares)])


class EnvioZonaTarifa(models.Model):
    _inherit = 'dcasa.envio.zona.tarifa'

    @api.model
    def _buscar(self, servicio, origen, provincia, *lugares, todas=False):
        if self.env['dcasa.envio.no.vamos']._veta(provincia, *lugares):
            return self.browse()
        return super()._buscar(servicio, origen, provincia, *lugares, todas=todas)

    @api.model
    def _lugares_de_mensajeria(self, origen):
        lugares = super()._lugares_de_mensajeria(origen)
        reglas = self.env['dcasa.envio.no.vamos']._reglas()
        if not reglas:
            return lugares
        ids = {p.name: p.id for p in self.env.ref('base.pa').sudo().state_ids}
        return [(lugar, provincia) for lugar, provincia in lugares
                if normal(provincia) not in reglas['provincias'] and normal(lugar) not in reglas['provincias']
                and (ids.get(provincia), normal(lugar)) not in reglas['exactos']
                and not (reglas['islas'] and ISLA.match(normal(lugar) + ' '))]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _dcasa_zona_no_vamos(self):
        """El nombre de la zona de «A dónde no vamos» a la que va esta venta, o ``''``."""
        self.ensure_one()
        provincia, lugares = self._dcasa_zona_destino()
        return self.env['dcasa.envio.no.vamos']._veta(provincia, *lugares)

    def _dcasa_zona_tarifa(self, carrier, todas=False):
        # El retiro en agencia busca con la agencia, que puede estar en otro lugar: aquí manda la dirección.
        if self._dcasa_zona_no_vamos():
            return self.env['dcasa.envio.zona.tarifa']
        return super()._dcasa_zona_tarifa(carrier, todas=todas)

    def _dcasa_zona_sin_cobertura(self):
        orden = self.sudo()
        if (orden._dcasa_zona_servicio_de_la_venta() or orden.carrier_id.dcasa_zona_agencia) \
                and orden._dcasa_zona_sitio_que_rige()._dcasa_zonas_rige():
            donde = orden._dcasa_zona_no_vamos()
            if donde:
                return donde
        return super()._dcasa_zona_sin_cobertura()

    def _dcasa_flete_mensaje(self, motivo, fuera_del_checkout=False):
        donde = motivo in ('sin_cobertura', 'sin_envio') and self.sudo()._dcasa_zona_no_vamos()
        if donde:
            return self.env['dcasa.envio.no.vamos']._frase(donde)
        return super()._dcasa_flete_mensaje(motivo, fuera_del_checkout)


class BrianHerramientasNoVamos(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _j_cotizar_envio(self, lugar=None, lugar_id=None, confirmada=False, destino=None):
        """A un lugar a donde no vamos, Juan lo dice él mismo y con educación, haya o no precios en la calculadora."""
        donde = ''
        if isinstance(lugar, str) and lugar.strip():
            donde = self.env['dcasa.envio.no.vamos']._por_texto(lugar)
        elif lugar_id is None:
            donde = self._j_no_vamos_por_su_punto(confirmada)
        if not donde:
            return super()._j_cotizar_envio(lugar=lugar, lugar_id=lugar_id, confirmada=confirmada, destino=destino)
        return {
            'estado': 'no_vamos', 'motivo': 'no_vamos', 'lugar': {'nombre': donde, 'zona': ''},
            'frase_para_el_cliente': self.env['dcasa.envio.no.vamos']._frase(donde),
            'instruccion': 'La tienda no entrega en ese lugar. Dile la frase con amabilidad: no des ningún precio de '
                           'envío, no digas que una vendedora lo confirma ni que se puede hacer una excepción. Si dice '
                           'que lo recibe en otra dirección, pregúntale la barriada y vuelve a llamar.',
        }

    @api.model
    def _j_no_vamos_por_su_punto(self, confirmada):
        """Con la ubicación que compartió en este chat (o la de antes, si ya la confirmó)."""
        conv = self._j_conversacion_opcional()
        ficha = conv._dcasa_ubic_destino() if conv else None
        if not ficha or not ficha._dcasa_ubic_punto() \
                or not (confirmada is True or conv._dcasa_ubic_punto_de_este_chat(ficha)):
            return ''
        provincia = self.env.ref('base.pa').sudo().state_ids.filtered(
            lambda e: normal(e.name) == normal(ficha.dcasa_provincia))[:1]
        return self.env['dcasa.envio.no.vamos']._veta(provincia, ficha.dcasa_corregimiento, ficha.dcasa_distrito)
