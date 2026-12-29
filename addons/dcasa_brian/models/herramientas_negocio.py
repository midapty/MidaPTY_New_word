"""Brian al día con el negocio (2026-12-13): lo que el panel ya sabe hacer y Brian todavía no sabía consultar.

Casi todo es de LECTURA y corre como la persona que pregunta (sus permisos y sus reglas de registro, sin ``sudo``
salvo para leer lo que la tienda muestra al público). Las cifras las calcula el sistema, nunca el modelo:

* ``pedidos_por_estado``: los pedidos por su estado simple (Por pagar, Abono recibido, Por enviar, En camino…) con
  cuántos hay de cada uno (módulo ``dcasa_pedidos``).
* ``cuadre_contable``: las revisiones del cuadre (ventas sin envío, caja, clientes, envíos por pagar, efectivo de los
  choferes, ITBMS, inventario) con la diferencia de cada una (módulo ``dcasa_cuadre``; contabilidad y Gerencia).
* ``cuenta_de_chofer`` y ``liquidar_chofer``: lo que el chofer debe entregar, lo que se le debe y el saldo, y el botón
  «Liquidar» (que mueve dinero: solo con confirmación humana y con el permiso de Gerencia o Caja)
  (módulo ``dcasa_choferes_auto``).
* ``inventario_y_conteos``: los conteos de «Hacer inventario» y las dos decisiones de la dueña sobre el inventario (el
  costo de lo que se recibe y vender sin existencias) (módulo ``dcasa_existencias``).
* ``ofertas_activas``: lo que la tienda de impulso está ofreciendo hoy (oferta del día, «lleva N, paga M», anuncios)
  (módulo ``dcasa_impulso``).
* ``abono_por_precio``: la tabla del abono mínimo según el precio y el plazo de entrega que la dueña escribió
  (módulos ``dcasa_abono_precio`` y ``website_dcasa``).
* ``como_hago``: la Guía contada paso a paso, uno a la vez, para llevar de la mano a quien está trabajando.

Si el módulo que hace falta no está instalado, la respuesta lo dice. Nada de esto inventa una cifra, una política ni
un plazo: lo que la dueña no escribió se dice «no está definido».
"""
from odoo import api, models
from odoo.exceptions import AccessError, UserError

from . import herramientas_comun as c
from .registro import BrianError, herramienta

VENDEDOR = ('sales_team.group_sale_salesman',)
CONTADOR = ('account.group_account_user',)
# Quien ve el dinero de los choferes (los mismos de ``dcasa_choferes_auto``): Gerencia, administradores,
# contabilidad y Caja.
DINERO_DE_CHOFERES = (('dcasa_base.group_gerencia', 'base.group_system', 'account.group_account_user',
                       'dcasa_base.group_caja'),)
GERENCIA_O_CAJA = (('dcasa_base.group_gerencia', 'base.group_system', 'dcasa_base.group_caja'),)
INVENTARIO_O_GERENCIA = (('stock.group_stock_manager', 'dcasa_base.group_gerencia', 'base.group_system'),)

MAX_PASOS_A_LA_VEZ = 1


class BrianHerramientasNegocio(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _b_negocio_modelo(self, modelo, modulo, que):
        """El modelo de otro módulo, o un error en español si ese módulo no está instalado."""
        if modelo not in self.env:
            raise BrianError(f'{que} no está instalado en este sistema ({modulo}).')
        return self.env[modelo]

    # ------------------------------------------------------------------
    # Pedidos por estado
    # ------------------------------------------------------------------

    @api.model
    @herramienta(
        nombre='pedidos_por_estado',
        descripcion='Los pedidos por estado (por pagar, abono, pagado, por enviar, en camino, entregado, devuelto, '
                    'cancelado…): cuántos hay de cada uno y la lista de uno, con lo cobrado y lo que falta. Úsala para '
                    '«¿qué pedidos están por enviar?».',
        parametros={
            'estado': {'type': 'string',
                       'enum': ['por_pagar', 'abono', 'pagado', 'por_enviar', 'en_camino', 'parcial', 'entregado',
                                'devuelto', 'reembolsado', 'cancelado'],
                       'description': 'Opcional: solo los de ese estado. Sin él, solo el conteo de cada estado.'},
            'texto': {'type': 'string', 'description': 'Opcional: número de pedido o nombre del cliente.'},
            'periodo': c.PARAM_PERIODO,
            'limite': c.PARAM_LIMITE,
        },
        nivel='lectura', categoria='ventas', grupos=VENDEDOR,
        ejemplos=['¿qué pedidos están por enviar? → estado=por_enviar', '¿cuántos pedidos tienen abono?',
                  'pedidos en camino', '¿qué pedidos faltan por cobrar? → estado=por_pagar'],
    )
    def _h_pedidos_por_estado(self, estado=None, texto=None, periodo=None, limite=10):
        Orden = self.env['sale.order']
        if 'dcasa_estado_simple' not in Orden._fields:
            raise BrianError('El estado simple de los pedidos no está instalado en este sistema (dcasa_pedidos).')
        etiquetas = dict(Orden._fields['dcasa_estado_simple']._description_selection(self.env))
        if estado and estado not in etiquetas:
            raise BrianError(f'Estado desconocido. Usa uno de: {", ".join(etiquetas)}.')
        # Los mismos pedidos de la pantalla «Pedidos»: confirmados y cancelados (las cotizaciones están aparte).
        base = [('state', 'in', ('sale', 'cancel'))]
        if periodo:
            inicio, fin, _etiqueta = self._b_rango(periodo)
            d_inicio, d_fin = self._b_limites(inicio, fin)
            base += [('date_order', '>=', d_inicio), ('date_order', '<', d_fin)]
        if texto:
            base += ['|', ('name', 'ilike', texto), ('partner_id', 'ilike', texto)]
        grupos = Orden._read_group(base, ['dcasa_estado_simple'], ['__count'])
        conteos = {clave: cuantos for clave, cuantos in grupos if clave}
        respuesta = {
            'total': sum(conteos.values()),
            'por_estado': [{'estado': etiquetas[clave], 'clave': clave, 'cuantos': conteos[clave]}
                           for clave in etiquetas if conteos.get(clave)],
            'nota': 'Las cotizaciones no están aquí (busca con buscar_ventas). Cada pedido tiene UN solo estado y '
                    'sale de la factura, los pagos y la entrega: nadie lo escribe a mano.',
        }
        if estado:
            ordenes = Orden.search(base + [('dcasa_estado_simple', '=', estado)], limit=c.limite(limite),
                                   order='date_order desc, id desc')
            ve_dinero = ordenes._dcasa_ve_dinero() if ordenes and hasattr(ordenes, '_dcasa_ve_dinero') else False
            filas = []
            for orden in ordenes:
                fila = {'pedido': orden.name, 'cliente': orden.partner_id.display_name,
                        'fecha': c.fecha(orden.date_order), 'estado': etiquetas.get(orden.dcasa_estado_simple),
                        'total': c.moneda(orden.amount_total)}
                if ve_dinero:
                    fila['cobrado'] = c.moneda(orden.dcasa_cobrado)
                    fila['falta_cobrar'] = c.moneda(orden.dcasa_por_cobrar)
                if orden.dcasa_tiene_abono:
                    fila['con_abono'] = True
                if orden.dcasa_origen_web:
                    fila['de_la_tienda_en_linea'] = True
                if 'dcasa_contra_entrega' in orden._fields and orden.dcasa_contra_entrega:
                    fila['contra_entrega'] = True
                filas.append(fila)
            respuesta['estado_pedido'] = etiquetas[estado]
            respuesta['pedidos'] = filas
            respuesta['mostradas'] = len(filas)
            respuesta['encontradas'] = conteos.get(estado, 0)
        return respuesta

    # ------------------------------------------------------------------
    # Cuadre contable
    # ------------------------------------------------------------------

    @api.model
    @herramienta(
        nombre='cuadre_contable',
        descripcion='Revisa que los números cuadren por dos caminos: ventas contra facturas, caja y banco contra '
                    'pagos, lo que deben los clientes, envíos y efectivo de los choferes, ITBMS e inventario. '
                    'Dice qué cuadra y qué no, con la diferencia. Solo mira.',
        parametros={'periodo': c.PARAM_PERIODO, 'desde': c.PARAM_DESDE, 'hasta': c.PARAM_HASTA},
        nivel='lectura', categoria='contabilidad', grupos=CONTADOR,
        ejemplos=['¿todo cuadra este mes?', 'revisa el cuadre contable', '¿por qué no cuadran los choferes?'],
    )
    def _h_cuadre_contable(self, periodo=None, desde=None, hasta=None):
        Cuadre = self._b_negocio_modelo('dcasa.cuadre', 'dcasa_cuadre', 'El cuadre contable')
        inicio, fin, etiqueta = self._b_rango(periodo, desde, hasta)
        lineas = Cuadre._cuadre(inicio, fin, self.env.company)
        revisiones = []
        for linea in lineas:
            formato = (lambda valor: f'{valor:g} unidades') if linea['codigo'] == 'inventario' else c.moneda
            fila = {'revision': linea['nombre'], 'cuadra': linea['ok'],
                    linea['a_txt']: formato(linea['a']), linea['b_txt']: formato(linea['b'])}
            if not linea['ok']:
                fila['diferencia'] = formato(linea['dif'])
            if linea['detalle']:
                fila['nota'] = linea['detalle']
            revisiones.append(fila)
        mal = [ln for ln in lineas if not ln['ok']]
        return {
            'periodo': etiqueta,
            'resumen': 'Todo cuadra.' if not mal else (
                f'{c.plural(len(mal), "revisión no cuadra", "revisiones no cuadran")}.'),
            'revisiones': revisiones,
            'nota': 'Las ventas no incluyen el envío (se le debe al chofer). Lo que depende de la contadora sale como '
                    'pendiente: no lo decidas por ella. Para arreglar una diferencia, abre Contabilidad › Cuadre '
                    'contable.',
        }

    # ------------------------------------------------------------------
    # Choferes: su cuenta y la liquidación
    # ------------------------------------------------------------------

    @api.model
    def _b_chofer_de_cuenta(self, texto):
        chofer = self._b_ch_chofer(texto)
        return chofer.with_user(self.env.user)

    @api.model
    @herramienta(
        nombre='cuenta_de_chofer',
        descripcion='La cuenta de un chofer: el efectivo contra entrega que debe entregar, lo que la tienda le debe '
                    'por los envíos entregados y el saldo neto, con sus pedidos y últimas liquidaciones. Solo '
                    'Gerencia, contabilidad y Caja.',
        parametros={'chofer': {'type': 'string', 'description': 'El nombre del chofer, p. ej. «Luis».'}},
        requeridos=['chofer'],
        nivel='lectura', categoria='contabilidad', grupos=DINERO_DE_CHOFERES,
        ejemplos=['¿cuánto le debemos a Luis?', '¿cuánto efectivo tiene Luis por entregar?',
                  'estado de cuenta del chofer Pedro'],
    )
    def _h_cuenta_de_chofer(self, chofer):
        self._b_negocio_modelo('dcasa.chofer.estado', 'dcasa_choferes_auto', 'La cuenta de los choferes')
        ficha = self._b_chofer_de_cuenta(chofer)
        try:
            pendiente = ficha._cuenta_pendiente()
        except AccessError as error:
            raise BrianError(str(error)) from error
        moneda = self.env.company.currency_id
        efectivo = moneda.round(sum(i['monto'] for i in pendiente['efectivo']))
        debe = moneda.round(sum(i['monto'] for i in pendiente['envios']))
        neto = moneda.round(debe - efectivo)
        if not neto:
            frase = 'Están a mano: no se deben nada.'
        elif neto > 0:
            frase = f'La tienda le debe {c.moneda(neto)} al chofer.'
        else:
            frase = f'El chofer le debe {c.moneda(-neto)} a la tienda.'
        respuesta = {
            'chofer': ficha.name,
            'efectivo_que_tiene_que_entregar': c.moneda(efectivo),
            'se_le_debe_por_sus_envios': c.moneda(debe),
            'saldo_neto': frase,
            'pedidos_con_efectivo': [{'pedido': i['orden'].name, 'efectivo': c.moneda(i['monto'])}
                                     for i in pendiente['efectivo'][:c.MAX_FILAS]],
            'envios_por_pagar': [{'pedido': i['orden'].name, 'envio': c.moneda(i['monto'])}
                                 for i in pendiente['envios'][:c.MAX_FILAS]],
            'no_se_pueden_pagar_solos': [{'pedido': b['orden'].name, 'motivo': b['motivo']}
                                         for b in pendiente['bloqueados'][:c.MAX_FILAS]],
            'esperando_a_bodega': [e.order_id.name for e in pendiente['esperando'][:c.MAX_FILAS]],
            'avisos': pendiente['avisos'][:5],
            'nota': 'El envío no es una venta: es plata que se le debe al chofer. Para liquidarlo está '
                    'liquidar_chofer (lo confirma una persona).',
        }
        Liquidacion = self.env['dcasa.chofer.liquidacion']
        ultimas = Liquidacion.search([('chofer_id', '=', ficha.id)], limit=3)
        respuesta['ultimas_liquidaciones'] = [
            {'numero': x.name, 'fecha': c.fecha(x.fecha), 'efectivo_que_entrego': c.moneda(x.efectivo_total),
             'se_le_pago': c.moneda(x.envios_total)} for x in ultimas]
        return respuesta

    @api.model
    @herramienta(
        nombre='liquidar_chofer',
        descripcion='Liquida a un chofer (botón «Liquidar»): da por recibido TODO el efectivo que tiene que '
                    'entregar (si trae menos, se hace desde la pantalla, que lo pregunta), le paga lo que se le debe '
                    'por sus envíos y deja un comprobante que no se edita ni se borra. Mueve dinero: la persona lo '
                    'confirma con un botón. Mira primero la cuenta con cuenta_de_chofer.',
        parametros={'chofer': {'type': 'string', 'description': 'El nombre del chofer.'}},
        requeridos=['chofer'],
        nivel='sensible', categoria='contabilidad', grupos=GERENCIA_O_CAJA,
        ejemplos=['liquida a Luis', 'págale a Pedro lo que se le debe'],
    )
    def _h_liquidar_chofer(self, chofer):
        self._b_negocio_modelo('dcasa.chofer.liquidacion', 'dcasa_choferes_auto', 'La liquidación de choferes')
        ficha = self._b_chofer_de_cuenta(chofer)
        try:
            liquidacion = ficha._liquidar()
        except (AccessError, UserError) as error:
            raise BrianError(str(error)) from error
        return {
            'mensaje': f'Liquidé a {ficha.name}: {liquidacion.name}. {liquidacion.neto_frase}.',
            'efectivo_que_entrego': c.moneda(liquidacion.efectivo_total),
            'se_le_pago_por_sus_envios': c.moneda(liquidacion.envios_total),
            **({'ojo': liquidacion.nota} if liquidacion.nota else {}),
            'abrir': {'modelo': 'dcasa.chofer.liquidacion', 'res_id': liquidacion.id, 'titulo': liquidacion.name},
        }

    # ------------------------------------------------------------------
    # Inventario: conteos y decisiones de la dueña
    # ------------------------------------------------------------------

    @api.model
    @herramienta(
        nombre='inventario_y_conteos',
        descripcion='Cómo va «Hacer inventario»: los últimos conteos (variantes, contadas, cuántas cambian, quién los '
                    'aplicó) y las decisiones sobre el inventario: costo estándar o promedio y qué pasa al vender sin '
                    'existencias. Solo Gerencia o Inventario.',
        parametros={'limite': c.PARAM_LIMITE},
        nivel='lectura', categoria='catalogo', grupos=INVENTARIO_O_GERENCIA,
        ejemplos=['¿ya contamos el inventario?', '¿cómo se calcula el costo de lo que recibimos?',
                  '¿se puede vender sin existencias?'],
    )
    def _h_inventario_y_conteos(self, limite=5):
        Conteo = self._b_negocio_modelo('dcasa.conteo', 'dcasa_existencias', 'Hacer inventario')
        etapas = dict(Conteo._fields['state']._description_selection(self.env))
        conteos = Conteo.search([('company_id', '=', self.env.company.id)], limit=c.limite(limite, 5))
        respuesta = {
            'conteos': [{
                'nombre': x.name, 'etapa': etapas.get(x.state), 'variantes_en_la_lista': x.total,
                'ya_contadas': x.contadas, 'sin_contar': x.sin_contar, 'cambian_al_aplicar': x.cambian,
                **({'aplicado': f'{c.fecha(x.aplicado_el)} por {x.aplicado_por_id.name}'} if x.aplicado_el else {}),
                'abrir': {'modelo': 'dcasa.conteo', 'res_id': x.id, 'titulo': x.name}} for x in conteos],
            'nota': 'Lo que se aplica pasa por el Inventario físico de Odoo y queda en la bitácora de bodega. Lo '
                    'que no se contó no se toca. Aplicar un conteo cambia las existencias: se hace en su pantalla.',
        }
        if not conteos:
            respuesta['conteos'] = []
            respuesta['sin_conteos'] = 'Todavía no se ha hecho ningún conteo (Inventario › Hacer inventario).'
        Config = self.env.get('dcasa.existencias.config')
        if Config is not None:
            config = Config._de()
            respuesta['decisiones_de_la_duena'] = {
                'costo_de_lo_que_recibes': dict(config._fields['politica_costo']._description_selection(self.env)).get(
                    config.politica_costo),
                'vender_sin_existencias': dict(config._fields['vender_sin_stock']._description_selection(self.env)).get(
                    config.vender_sin_stock),
                'la_tienda_en_linea': 'siempre bloquea lo agotado',
            }
        return respuesta

    # ------------------------------------------------------------------
    # Ofertas y urgencia de la tienda
    # ------------------------------------------------------------------

    @api.model
    @herramienta(
        nombre='ofertas_activas',
        descripcion='Lo que la tienda ofrece HOY: la oferta del día si la tienda de impulso está encendida '
                    '(productos, descuento, hasta cuándo), las promociones «lleva N, paga M» y los anuncios de la '
                    'barra. Los precios los dice el producto, nunca los inventes.',
        nivel='lectura', categoria='ventas', grupos=VENDEDOR,
        ejemplos=['¿qué ofertas hay hoy?', '¿cuál es la oferta del día?', '¿hay alguna promo de lleva 3 paga 2?'],
    )
    def _h_ofertas_activas(self):
        Impulso = self._b_negocio_modelo('dcasa.impulso', 'dcasa_impulso', 'La tienda de impulso')
        sitio = self.env['website'].get_current_website()
        ajuste = Impulso.sudo().search([('website_id', '=', sitio.id)], limit=1)
        if not ajuste or not ajuste.activo:
            return {'tienda_de_impulso': 'apagada',
                    'nota': 'La tienda de impulso viene apagada: la dueña la enciende en Sitio web › Configuración › '
                            'Tienda de impulso. Sin ella no hay ofertas, relojes ni anuncios de impulso.'}
        respuesta = {'tienda_de_impulso': 'encendida'}
        if ajuste.usar_oferta_diaria:
            hoy = ajuste._oferta_diaria_de_hoy()
            respuesta['oferta_del_dia'] = {
                'descuento': f'{ajuste.oferta_diaria_pct:g} %',
                'termina': 'hoy a las 11:59 p. m. (hora de Panamá)',
                'productos': [{'producto': p.name, 'precio_normal': c.moneda(p.list_price)} for p in hoy[:c.MAX_FILAS]],
            } if hoy else 'encendida, pero hoy no hay un producto con oferta (revisa la lista de productos).'
        else:
            respuesta['oferta_del_dia'] = 'apagada'
        Promo = self.env['dcasa.impulso.promo']
        promos = Promo.sudo()._vigentes_del_sitio(sitio) if ajuste.usar_promos else Promo
        respuesta['promociones'] = [{
            'promo': p.nombre, 'aplica_a': dict(p._fields['alcance']._description_selection(self.env)).get(p.alcance),
            'hasta': c.fecha(p.hasta) if p.hasta else 'sin fecha de fin'} for p in promos] or (
            'ninguna vigente' if ajuste.usar_promos else 'apagadas')
        anuncios = ajuste.anuncio_ids.filtered('activo') if ajuste.usar_anuncios else ajuste.anuncio_ids.browse()
        respuesta['anuncios_de_la_barra'] = [
            {'tipo': dict(a._fields['tipo']._description_selection(self.env)).get(a.tipo),
             **({'texto': a.texto} if a.tipo == 'texto' and a.texto else {})} for a in anuncios] or (
            'ninguno' if ajuste.usar_anuncios else 'apagados')
        respuesta['nota'] = ('Los relojes salen solo con una fecha de fin real y los ahorros, con precios reales: '
                             'no prometas un descuento que esta lista no diga.')
        return respuesta

    # ------------------------------------------------------------------
    # Abono por precio y plazo de entrega
    # ------------------------------------------------------------------

    @api.model
    @herramienta(
        nombre='abono_por_precio',
        descripcion='Abono mínimo según el precio (lo escribe la dueña) y plazo de entrega al cliente. Sin tabla, '
                    'solo se paga completo; sin plazo escrito, no se promete día. Nunca inventes cifras.',
        parametros={'precio': {'type': 'number',
                               'description': 'Opcional: precio de una unidad sin ITBMS, para ver su abono mínimo.'}},
        nivel='lectura', categoria='ventas', grupos=VENDEDOR,
        ejemplos=['¿cuánto es el abono mínimo de algo de 40? → precio=40', '¿se puede reservar con abono?',
                  '¿en cuánto tiempo se entrega?'],
    )
    def _h_abono_por_precio(self, precio=None):
        Reglas = self._b_negocio_modelo('dcasa.abono.reglas', 'dcasa_abono_precio', 'El abono por precio')
        tabla = Reglas._vigentes()
        respuesta = {}
        if not tabla['activo']:
            respuesta['abono'] = ('Sin abono: hoy solo se paga completo. La dueña lo enciende y escribe los rangos en '
                                  'Sitio web › Configuración › Abono mínimo por precio.')
        elif tabla['modo'] == 'total':
            respuesta['abono'] = ('Encendido. El cliente puede elegir «Reservar con abono»: un porcentaje del total de '
                                  'su compra (con envío), redondeado al dólar de arriba.')
            respuesta['tabla_vigente'] = [
                {'compras_de_hasta': c.moneda(h) if h else 'en adelante', 'porcentaje': p}
                for h, p in sorted(tabla['tramos'], key=lambda t: (not t[0], t[0]))]
            respuesta['version'] = tabla['version']
            if precio is not None:
                from odoo.addons.dcasa_abono_precio.models import calculo
                abono = calculo.calcular_por_total(tabla['tramos'], tabla['piso'], precio)
                respuesta['abono_de_una_compra_de_ese_total'] = (
                    c.moneda(abono['abono'] / 100) if abono else 'Esa compra se paga completa.')
        else:
            respuesta['abono'] = 'Encendido. El cliente puede elegir «Reservar con abono» y paga hoy solo el abono.'
            respuesta['tabla_vigente'] = [{'precio_desde': c.moneda(d), 'precio_hasta': c.moneda(h),
                                           'abono_minimo_por_unidad': c.moneda(a)} for d, h, a in tabla['rangos']]
            respuesta['version'] = tabla['version']
            if precio is not None:
                from odoo.addons.dcasa_abono_precio.models import calculo
                centavos = calculo.abono_del_precio(calculo.normalizar(tabla['rangos']), calculo.a_centavos(precio))
                respuesta['abono_de_ese_precio'] = (
                    c.moneda(calculo.dinero(centavos)) if centavos is not None
                    else 'Ese precio no cae en ningún rango: se paga completo.')
        sitio = self.env['website'].get_current_website()
        plazo = sitio.sudo()._dcasa_plazo_texto() if hasattr(sitio, '_dcasa_plazo_texto') else ''
        respuesta['plazo_de_entrega'] = plazo or (
            'La dueña todavía no escribió el plazo de entrega: no prometas ningún día (se escribe en Ajustes › '
            'Sitio web).')
        respuesta['nota'] = ('El abono se cobra por la pasarela (Yappy o tarjeta) y el resto se paga al recibir, o '
                             'antes de que salga si lo lleva la empresa de mensajería. Lo '
                             'ya cobrado y lo congelado en un pedido no cambia si la tabla cambia.')
        return respuesta

    # ------------------------------------------------------------------
    # «Cómo hago…»: la Guía paso a paso
    # ------------------------------------------------------------------

    @api.model
    @herramienta(
        nombre='como_hago',
        descripcion='Lleva de la mano a quien está trabajando: busca en la Guía lo que quiere hacer (una venta, una '
                    'cotización, un cobro, una devolución, un cambio, un envío, contar el inventario, liquidar a un '
                    'chofer…) y da el paso a paso. Cuéntaselo de UN paso a la vez: da el paso 1, espera a que diga '
                    '«listo» y pide el siguiente con paso=2, 3… Cada paso trae el botón para abrir su pantalla.',
        parametros={
            'tarea': {'type': 'string', 'description': 'Lo que quiere hacer, con sus palabras, p. ej. «devolver un '
                                                       'producto» o «cobrar un pedido».'},
            'paso': {'type': 'integer', 'description': 'Opcional: el número de paso que sigue (1 la primera vez).'},
        },
        requeridos=['tarea'],
        nivel='lectura', categoria='general', agentes=True,
        ejemplos=['¿cómo hago una devolución?', 'guíame para hacer una cotización', '¿cómo cambio un producto?',
                  '¿cómo cobro un pedido?', '¿cómo se manda un envío?'],
    )
    def _h_como_hago(self, tarea, paso=None):
        guia = self.env.get('dcasa.guia')
        if guia is None:
            raise BrianError('La Guía del negocio no está instalada en este sistema.')
        encontradas = guia.buscar(tarea, limite=3)
        if not encontradas:
            return {'resultado': 'No encontré eso en la Guía.',
                    'que_hacer': 'Pídele que lo cuente con otras palabras, o que abra el menú «Guía» y escoja un tema.'}
        elegida = encontradas[0]
        pasos = elegida['pasos']
        destino = elegida['destino']
        if not pasos:
            # La Guía no trae pasos para esta tarea: se dice con honestidad y se lleva a su pantalla.
            pasos = [{'texto': 'Abre la pantalla y sigue lo que dice arriba.' if destino
                      else 'Esta tarea es una explicación: no hay una pantalla.', 'destino': destino}]
        total = len(pasos)
        numero = 1 if paso in (None, 0) else int(paso)
        if numero < 1 or numero > total:
            raise BrianError(f'Esa tarea tiene {total} paso(s): pide uno entre 1 y {total}.')
        actual = pasos[numero - 1]
        respuesta = {
            'tarea': elegida['titulo'], 'que_lograras': elegida['logras'], 'paso': numero, 'de': total,
            'que_hacer_ahora': actual['texto'],
            'instruccion': 'Dile solo este paso, con tus palabras, y pregunta si ya lo hizo. No sueltes los demás.',
        }
        if actual.get('destino'):
            respuesta['donde'] = actual['destino']['ruta']
            abrir = self._abrir_de_guia(actual['destino'], elegida['titulo'])
            if abrir:
                respuesta['abrir'] = abrir
        if numero == total:
            respuesta['es_el_ultimo'] = True
            if elegida['nota']:
                respuesta['ojo'] = elegida['nota']
        else:
            respuesta['sigue'] = f'Cuando diga que ya, pide como_hago con paso={numero + 1}.'
        if numero == 1:
            otras = [t['titulo'] for t in encontradas[1:]]
            if otras:
                respuesta['si_no_era_esa'] = otras
        return respuesta
