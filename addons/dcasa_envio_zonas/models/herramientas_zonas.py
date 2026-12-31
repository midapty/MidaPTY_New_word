"""Brian y el MCP con el envío por provincia (docs/ENVIO_POR_PROVINCIA.md). Las cifras las dice quien llama: ninguna
vive en el código.

* ``ver_envio_por_provincia`` (lectura): qué hay cargado, qué falta y, de un lugar, quién llega y con qué tarifa.
* ``cargar_tarifas_de_envio`` (construcción): la misma lista de «Pegar una lista de tarifas». Se niega con el
  envío encendido, porque ahí ya le cambia el precio al cliente: eso lo hace una persona en la pantalla.
* ``ajustar_envio_por_provincia`` (sensible): la hora de corte, el pago del motorizado que no pudo entregar y las
  condiciones del abono. No enciende nada.
* ``encender_envio_por_provincia`` (sensible): el interruptor, con lo que hace falta para encenderlo, o apagarlo.

Solo Gerencia, y nunca un agente de IA.
"""
from odoo import api, models
from odoo.addons.dcasa_abono_precio.models.ajustes import PARAMETRO_EXIGIDO, cargar_fabrica
from odoo.addons.dcasa_abonos.models.condiciones import lista_de_condiciones
from odoo.addons.dcasa_brian.models.herramientas_comun import moneda
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta

from .tarifa import ESTADOS, SERVICIOS, normal

GERENCIA = (('dcasa_base.group_gerencia', 'base.group_system'),)
BLOQUEADAS_A_AGENTES = frozenset({'cargar_tarifas_de_envio', 'ajustar_envio_por_provincia',
                                   'encender_envio_por_provincia'})
MENSAJE_AGENTES = 'Las tarifas del envío y su interruptor los cambia Gerencia, nunca un agente de IA.'
AL_APAGAR = ('Las tarifas, los tramos del abono y «Pagar al recibir solo con abono» se quedan como están: se '
             'cambian en Ajustes › Sitio web. La tienda sigue sin cobrar una compra que no tenga su envío puesto.')
MOTIVO = 'Encendido junto con el envío por provincia'


class BrianHerramientasZonas(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _b_zonas_sitio(self):
        sitio = self.env['website'].sudo().search([('company_id', '=', self.env.company.id)], limit=1)
        if not sitio:
            raise BrianError('Esta empresa no tiene una tienda web.')
        return sitio

    @api.model
    def _b_zonas_faltan(self, sitio):
        """Lo que impide encender, en palabras."""
        Tarifa = self.env['dcasa.envio.zona.tarifa']
        faltan = []
        for servicio, nombre in (('propio', 'del reparto propio'), ('mensajeria', 'de la mensajería a domicilio')):
            if not Tarifa.search_count([('servicio', '=', servicio), ('estado', '=', 'si'),
                                        ('origen', 'in', ('todos', sitio.dcasa_zonas_origen))], limit=1):
                faltan.append(f'las tarifas {nombre}')
        if sitio._dcasa_envio_gratis_activo():
            faltan.append('apagar «Envío gratis en todo Panamá»: con él, las tarifas no rigen')
        if sitio.dcasa_flete_activo:
            faltan.append('apagar «Las dos entregas de la tienda web»: con ellas, las tarifas no rigen')
        if not self._b_zonas_cobro_antes(sitio):
            faltan.append('una forma de pagar por adelantado encendida (tarjeta, Yappy o transferencia): lo que va por '
                          'la mensajería se paga antes')
        return faltan

    @api.model
    def _b_zonas_cobro_antes(self, sitio):
        return self.env['payment.provider'].sudo().search([
            ('state', '=', 'enabled'), ('is_published', '=', True), ('company_id', '=', sitio.company_id.id),
            ('website_id', 'in', (False, sitio.id))]).filtered(lambda p: p._cierre_paga_antes())

    @herramienta(
        nombre='ver_envio_por_provincia',
        descripcion='El envío por provincia de la tienda: si está encendido, qué tarifas hay y qué falta. Con '
                    'provincia y lugar dice quién llega ahí y con qué tarifa.',
        parametros={
            'provincia': {'type': 'string', 'description': 'Opcional. Por ejemplo: Colón, Panamá, Chiriquí.'},
            'lugar': {'type': 'string', 'description': 'Opcional. Distrito, corregimiento o pueblo: David.'},
        },
        categoria='ventas', grupos=GERENCIA,
        ejemplos=['¿quién lleva a David? → ver_envio_por_provincia(provincia=Chiriquí, lugar=David)'],
    )
    def _h_ver_envio_por_provincia(self, provincia=None, lugar=None):
        sitio = self._b_zonas_sitio()
        Tarifa = self.env['dcasa.envio.zona.tarifa']
        abono = self.env['dcasa.abono.reglas']._vigentes()
        sin_anotar = self.env['dcasa.envio.modo']._sin_parte()
        salida = {
            'encendido': bool(sitio._dcasa_zonas_rige()), 'interruptor': sitio.dcasa_zonas_activo,
            'empresa': sitio.dcasa_zonas_empresa or '', 'falta_para_encender': self._b_zonas_faltan(sitio),
            'tarifas': {nombre: Tarifa.search_count([('servicio', '=', servicio)]) for servicio, nombre in SERVICIOS},
            'productos_sin_envio_anotado': len(sin_anotar), 'ejemplos_sin_anotar': sin_anotar[:10].mapped('name'),
            'se_paga_antes_con': self._b_zonas_cobro_antes(sitio).mapped('name'),
            'hora_de_corte': sitio.dcasa_zonas_corte,
            'pago_si_no_entrego': moneda(sitio.dcasa_zonas_pago_intento),
            'abono': {'tramos_encendidos': bool(abono['activo']),
                      'condiciones_escritas': bool(self.env.company.sudo()._dcasa_abono_condiciones_lista()),
                      'pagar_al_recibir_solo_con_abono': bool(
                          self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_EXIGIDO))},
        }
        if provincia or lugar:
            hallada = self.env['res.country.state'].sudo().search([('country_id.code', '=', 'PA')]).filtered(
                lambda p: normal(p.name) == normal(provincia))
            if not hallada:
                raise BrianError(f'No conozco la provincia «{provincia or ""}». Escríbela completa: Chiriquí, Colón…')
            estados = dict(ESTADOS)
            salida['quien_llega'] = []
            no_vamos = self.env['dcasa.envio.no.vamos']._veta(hallada, lugar or '')
            if no_vamos:
                salida['no_vamos'] = f'{no_vamos} está en Envíos › A dónde no vamos: no llega nadie.'
            for servicio, nombre in SERVICIOS:
                tarifa = Tarifa._buscar(servicio, sitio.dcasa_zonas_origen, hallada, lugar or '', todas=True)
                if tarifa:
                    salida['quien_llega'].append({
                        'quien': nombre, 'segun': tarifa.distrito or f'toda la provincia de {hallada.name}',
                        'estado': estados[tarifa.estado], 'tarifa': moneda(tarifa.precio), 'dias': tarifa.dias,
                        'sale_por_viaje': tarifa.viaje, 'pago_al_motorizado': moneda(tarifa.pago)})
        return salida

    @herramienta(
        nombre='cargar_tarifas_de_envio',
        descripcion='Guarda una lista de tarifas de envío, un renglón por lugar: «Provincia; Lugar; Precio; 3 días». '
                    'Un lugar que ya está queda tal como viene en la lista; los demás no se tocan. '
                    'Una lista larga se manda en partes.',
        parametros={
            'servicio': {'type': 'string', 'enum': [s for s, _nombre in SERVICIOS],
                         'description': 'propio (motorizados), mensajeria (a domicilio) o agencia (retiro).'},
            'lista': {'type': 'string', 'description': 'Sin lugar vale para toda la provincia. Al final puede decir '
                                                       '«sin cobertura», «por confirmar», «por viaje» o «pago 4.50».'},
            'origen': {'type': 'string', 'enum': ['colon', 'panama'],
                       'description': 'De dónde sale. Por omisión, colon.'},
        },
        requeridos=['servicio', 'lista'], nivel='construccion', categoria='ventas', grupos=GERENCIA,
    )
    def _h_cargar_tarifas_de_envio(self, servicio, lista, origen='colon'):
        if servicio not in dict(SERVICIOS) or origen not in ('colon', 'panama'):
            raise BrianError('El servicio es propio, mensajeria o agencia; el origen, colon o panama.')
        if self.env['website'].sudo().search_count([('dcasa_zonas_activo', '=', True)], limit=1):
            raise BrianError('El envío por provincia está encendido: una lista nueva le cambia el precio al cliente en '
                             'el acto. Que la cargue una persona en Envíos › Tarifas por provincia.')
        nuevas, cambiadas = self.env['dcasa.envio.zona.cargar']._guardar(servicio, origen, lista)
        return {'mensaje': f'Tarifas nuevas: {nuevas}. Actualizadas: {cambiadas}.', 'nuevas': nuevas,
                'actualizadas': cambiadas}

    @herramienta(
        nombre='ajustar_envio_por_provincia',
        descripcion='Guarda la hora de corte, el pago del motorizado que no pudo entregar y las condiciones del abono. '
                    'No enciende el envío por provincia. Lo que no se manda no se toca.',
        parametros={
            'hora_de_corte': {'type': 'integer', 'description': '15 = 3 p. m.: pagando antes, el motorizado puede '
                                                                'llegar el mismo día.'},
            'pago_si_no_entrego': {'type': 'number', 'description': 'Lo del motorizado si fue y no pudo entregar.'},
            'condiciones_del_abono': {'type': 'string', 'description': 'Las que lee el cliente, una por renglón. '
                                                                       'Cambian las que haya.'},
        },
        nivel='sensible', categoria='ventas', grupos=GERENCIA,
    )
    def _h_ajustar_envio_por_provincia(self, hora_de_corte=None, pago_si_no_entrego=None, condiciones_del_abono=None):
        sitio = self._b_zonas_sitio()
        self._b_zonas_montos(pago_si_no_entrego)
        condiciones = (condiciones_del_abono or '').strip()
        valores = {}
        if hora_de_corte is not None:
            valores['dcasa_zonas_corte'] = hora_de_corte
        if pago_si_no_entrego is not None:
            valores['dcasa_zonas_pago_intento'] = pago_si_no_entrego
        if not valores and not condiciones:
            raise BrianError('Dime qué guardo: la hora de corte, el pago si no entregó o las condiciones del abono.')
        sitio.write(valores)
        if condiciones:
            self.env.company.sudo().dcasa_abono_condiciones = condiciones
        return {'mensaje': 'Ajustes del envío por provincia guardados.'}

    @herramienta(
        nombre='encender_envio_por_provincia',
        descripcion='Enciende (o apaga) el envío por provincia en la tienda, en un solo paso. No cambia el precio de '
                    'ningún producto.',
        parametros={
            'encendido': {'type': 'boolean', 'description': 'false lo apaga y no toca lo demás. De fábrica, true.'},
            'empresa': {'type': 'string', 'description': 'La empresa de mensajería, como la lee el cliente.'},
            'envio_en_el_precio': {'type': 'number', 'description': 'Cuánto del precio de cada producto ya es envío. '
                                                                    'Solo se anota en los que no lo dicen.'},
            'con_abono': {'type': 'boolean', 'description': 'Pone los tramos del abono aprobados y «Pagar al recibir '
                                                            'solo con abono».'},
        },
        nivel='sensible', categoria='ventas', grupos=GERENCIA,
    )
    def _h_encender_envio_por_provincia(self, encendido=True, empresa=None, envio_en_el_precio=None,
                                        con_abono=False):
        sitio = self._b_zonas_sitio()
        if not encendido:
            sitio.dcasa_zonas_activo = False
            return {'mensaje': f'Envío por provincia apagado. {AL_APAGAR}'}
        self._b_zonas_exigir(sitio, empresa, envio_en_el_precio)
        salida = {}
        if envio_en_el_precio:
            asistente = self.env['dcasa.envio.modo'].create({'parte': envio_en_el_precio})
            asistente.action_anotar()
            salida['productos'] = asistente.resultado
        if con_abono:
            propuesta = cargar_fabrica()['propuestaPorTotal']
            Reglas = self.env['dcasa.abono.reglas']
            Reglas._guardar_desde_pantalla(
                True, Reglas._vigentes()['rangos'], motivo=MOTIVO, modo='total', piso=propuesta['siempreMasDe'],
                tramos=[(t['comprasDeHasta'] or 0, t['porcentaje']) for t in propuesta['tramos']])
            self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_EXIGIDO, 'True')
            if not self.env.company.sudo()._dcasa_abono_condiciones_lista():
                salida['aviso'] = ('Faltan las condiciones del abono: hasta que se escriban, la tienda solo cobra '
                                   'completo.')
        valores = {'dcasa_zonas_activo': True}
        if (empresa or '').strip():
            valores['dcasa_zonas_empresa'] = empresa.strip()
        sitio.write(valores)
        metodos = self.env['delivery.carrier'].sudo().search([('is_published', '=', True)])
        if {'propio', 'mensajeria'} - {metodo._dcasa_zona_servicio() for metodo in metodos}:
            raise BrianError('No lo encendí: «Entrega a domicilio» o la empresa de mensajería está archivada o sin '
                             'publicar en los métodos de envío.')
        return {'mensaje': 'Envío por provincia encendido.', **salida}

    @api.model
    def _b_zonas_montos(self, valor):
        if valor is not None and (isinstance(valor, bool) or not isinstance(valor, (int, float)) or valor < 0):
            raise BrianError('Los montos son números y no pueden ser negativos.')

    @api.model
    def _b_zonas_exigir(self, sitio, empresa, parte):
        self._b_zonas_montos(parte)
        faltan = self._b_zonas_faltan(sitio)
        if not (empresa or '').strip() and not sitio.dcasa_zonas_empresa:
            faltan.append('el nombre de la empresa de mensajería')
        if not parte and self.env['dcasa.envio.modo']._sin_parte():
            faltan.append('cuánto del precio de cada producto es envío: sin eso el cliente lo paga dos veces')
        if faltan:
            raise BrianError('No lo enciendo todavía. Falta: ' + '; '.join(faltan) + '.')


class BrianPoliticaZonas(models.AbstractModel):
    _inherit = 'brian.politica'

    def _verificar_encender_envio_por_provincia(self, argumentos):
        if argumentos.get('encendido', True):
            Herramientas = self.env['brian.herramientas']
            Herramientas._b_zonas_exigir(Herramientas._b_zonas_sitio(), argumentos.get('empresa'),
                                         argumentos.get('envio_en_el_precio'))

    def _verificar_ajustar_envio_por_provincia(self, argumentos):
        self.env['brian.herramientas']._b_zonas_montos(argumentos.get('pago_si_no_entrego'))
        hora = argumentos.get('hora_de_corte')
        if hora is not None and not 0 <= hora <= 23:
            raise BrianError('La hora de corte va de 0 a 23: 15 es 3 p. m.')

    def _resumir_ajustar_envio_por_provincia(self, argumentos):
        lineas = ['Guardar los ajustes del envío por provincia. No lo enciende.']
        if argumentos.get('hora_de_corte') is not None:
            lineas.append(f'• Hora de corte del motorizado: {argumentos["hora_de_corte"]}:00.')
        if argumentos.get('pago_si_no_entrego') is not None:
            lineas.append(f'• Al motorizado que fue y no pudo entregar: {moneda(argumentos["pago_si_no_entrego"])}.')
        condiciones = lista_de_condiciones(argumentos.get('condiciones_del_abono'))
        if condiciones:
            lineas += ['• Condiciones del abono que leerá el cliente:', *(f'   {c}' for c in condiciones)]
        return '\n'.join(lineas)

    def _resumir_encender_envio_por_provincia(self, argumentos):
        if not argumentos.get('encendido', True):
            return f'Apagar el envío por provincia. {AL_APAGAR}'
        sitio = self.env['brian.herramientas']._b_zonas_sitio()
        lineas = ['Encender el envío por provincia en la tienda.',
                  f'• Mensajería: {argumentos.get("empresa") or sitio.dcasa_zonas_empresa}.']
        parte = argumentos.get('envio_en_el_precio')
        if parte:
            faltan = self.env['dcasa.envio.modo']._sin_parte()
            baratos = faltan.filtered(lambda p: p.list_price <= parte)
            lineas.append(f'• Anotar que {moneda(parte)} del precio ya es envío, en {len(faltan - baratos)} productos. '
                          'Ningún precio cambia.')
            if baratos:
                lineas.append(f'• {len(baratos)} cuestan eso o menos y quedan sin anotar: comprados solos, el cliente '
                              f'paga el envío aparte. {", ".join(baratos[:10].mapped("name"))}.')
        if argumentos.get('con_abono'):
            lineas.append('• Tramos del abono aprobados, y pagar al recibir solo con abono.')
            if not self.env.company.sudo()._dcasa_abono_condiciones_lista():
                lineas.append('• Faltan las condiciones del abono: hasta escribirlas, solo se paga completo.')
        return '\n'.join(lineas)


class BrianAgentesZonas(models.AbstractModel):
    _inherit = 'brian.agentes'

    @api.private
    @api.model
    def motivo_bloqueo(self, spec, argumentos=None):
        motivo = super().motivo_bloqueo(spec, argumentos)
        if not motivo and spec.get('nombre') in BLOQUEADAS_A_AGENTES:
            return MENSAJE_AGENTES
        return motivo
