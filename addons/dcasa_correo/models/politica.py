"""Qué correos pueden salir por Resend (funciones puras, sin base de datos).

Cada correo que Odoo manda lleva una **clase** (cabecera ``X-Tienda-Clase``, la pone ``mail.mail`` solo si hay clave):

========== ==========================================================================================
Clase      Cuándo
========== ==========================================================================================
factura,   Los arma Tommalo (cabecera ``X-Tienda-Correo``): la factura o el abono al pagar, la bienvenida,
abono, …   la cotización, la factura del botón «Enviar», el correo de prueba y el comprobante de pago de la
           planilla a cada colaborador (``nomina``, módulo dcasa_nomina), el enlace para verificar el
           correo de un socio (``verificacion``, módulo dcasa_socios: misión «completar tus datos») y el aviso
           «tu pedido va en camino» (``camino``, módulo dcasa_choferes) y «Recibimos tu pedido» (``pedido``).
acceso     ``res.users``: cambiar la contraseña o la invitación a la tienda (lo necesita «Mi cuenta»). Y, con la
           cabecera ``X-Tienda-Correo: acceso``, el enlace con que un socio elige un PIN nuevo (dcasa_socios:
           «Olvidé mi PIN» y «Atender a un socio»).
documento  Un mensaje que una persona del equipo escribe en una factura o en una venta.
odoo       Todo lo demás: confirmaciones automáticas de Odoo, pago recibido, carrito abandonado…
========== ==========================================================================================

Y ``puede_salir`` decide:

* ``prueba`` sale solo si TODOS los destinatarios son correos del equipo, aunque el interruptor esté apagado;
* ``contacto`` (el aviso de un mensaje del formulario del sitio), igual: solo al equipo o al buzón de la empresa;
* con el interruptor apagado, o fuera de producción (staging, o un servidor sin ``DCASA_ENTORNO=produccion``), no
  sale nada más;
* encendido salen las clases de ``CLASES_A_CLIENTES``; ``odoo`` nunca (lo decide la dueña).
"""

CABECERA_CORREO = 'X-Tienda-Correo'   # la pone la tienda al armar el correo
CABECERA_CLASE = 'X-Tienda-Clase'     # la pone mail.mail justo antes de enviar; la lee el transporte
CLASE_ODOO = 'odoo'
CLASE_PRUEBA = 'prueba'
# «contacto»: el aviso de un mensaje del formulario de contacto del sitio. Va SOLO al correo de la tienda (como la
# prueba: todos los destinatarios tienen que ser del equipo o el buzón de la empresa), aunque el interruptor de los
# correos a clientes esté apagado. Nunca le llega a un cliente.
CLASE_CONTACTO = 'contacto'
# Valores de X-Tienda-Correo que se respetan (otro valor cuenta como «odoo»).
CLASES_DCASA = ('factura', 'abono', 'bienvenida', 'cotizacion', 'documento', 'nomina', 'verificacion', 'acceso',
                'camino', 'pedido', CLASE_PRUEBA, CLASE_CONTACTO)
# «nomina»: el comprobante de pago que Nómina manda a cada colaborador; sale con el mismo interruptor (apagado de
# fábrica, nunca en staging) que los correos a clientes.
# «verificacion»: el enlace con que un socio confirma su correo en Mi cuenta (lo pide él mismo); mismo interruptor.
# «camino»: el aviso «tu pedido va en camino» que dcasa_choferes le manda al cliente cuando un chofer lleva su
# pedido; mismo interruptor (apagado de fábrica, nunca en staging) que el resto de los correos a clientes.
# «pedido»: «Recibimos tu pedido», a quien compró en la tienda en línea y todavía debe algo; mismo interruptor.
# «acceso» (como cabecera): el enlace para elegir un PIN nuevo de Socios. Sale con el MISMO interruptor que
# «verificacion»: dcasa_socios pregunta por una y manda la otra (``res.partner._dcasa_puede_mandar_acceso``), así que
# las dos tienen que seguir juntas en CLASES_A_CLIENTES (lo cuida tests/test_politica.py).
CLASES_A_CLIENTES = ('factura', 'abono', 'bienvenida', 'cotizacion', 'documento', 'acceso', 'nomina', 'verificacion',
                     'camino', 'pedido')
MODELOS_DOCUMENTO = ('account.move', 'sale.order')

MOTIVO_APAGADO = 'Correos a clientes apagados.'
MOTIVO_STAGING = 'Staging: nunca se envía a clientes.'
MOTIVO_NO_PRODUCCION = 'Sin DCASA_ENTORNO=produccion: nunca se envía a clientes.'
ENTORNO_PRODUCCION = 'produccion'
MOTIVO_ODOO = 'Correo automático de Odoo sin permiso.'
MOTIVO_PRUEBA = 'La prueba solo va a correos del equipo.'
MOTIVO_CONTACTO = 'El aviso de contacto solo va al correo de la tienda.'
MOTIVO_SIN_DESTINO = 'Sin destinatarios.'


def clase_de_correo(model, message_type, autor_interno, cabecera=None):
    """La clase de un correo (ver la tabla del módulo)."""
    valor = str(cabecera or '').strip().lower()
    if valor:
        return valor if valor in CLASES_DCASA else CLASE_ODOO
    if model == 'res.users':
        return 'acceso'
    if model in MODELOS_DOCUMENTO and message_type == 'comment' and autor_interno:
        return 'documento'
    return CLASE_ODOO


def puede_salir(clase, a_clientes, entorno, destinatarios, correos_internos):
    """``(True, '')`` si sale; si no, ``(False, motivo)``. ``a_clientes`` ya trae resueltos la clave y el entorno."""
    destinos = {(d or '').strip().lower() for d in destinatarios or [] if (d or '').strip()}
    if not destinos:
        return False, MOTIVO_SIN_DESTINO
    internos = {(c or '').strip().lower() for c in correos_internos or [] if c}
    if clase == CLASE_PRUEBA:
        return (True, '') if destinos <= internos else (False, MOTIVO_PRUEBA)
    if clase == CLASE_CONTACTO:
        return (True, '') if destinos <= internos else (False, MOTIVO_CONTACTO)
    if entorno != ENTORNO_PRODUCCION:   # solo producción le escribe a clientes (sin el dato, tampoco)
        return False, MOTIVO_STAGING if entorno == 'staging' else MOTIVO_NO_PRODUCCION
    if not a_clientes:
        return False, MOTIVO_APAGADO
    if clase in CLASES_A_CLIENTES:
        return True, ''
    return False, MOTIVO_ODOO
