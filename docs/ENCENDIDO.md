# Lo ya construido sale encendido

Pedido del dueño (2026-12-31): «Prefiero mil veces apagarlo yo a tener que ir a encender una función que creí que ya
funcionaba». La tienda nunca ha tenido una venta ni se ha anunciado: no hay nada que cuidar con un encendido gradual.

## Cómo funciona

- `DCASA_ENCENDER_LO_LISTO=1` en `docker/negocio.env` (solo este negocio; sin la línea no pasa nada).
- En cada versión nueva, el arranque (`docker/entrypoint.sh`, paso «2c5») llama una vez a
  `addons/dcasa_base/encendido.py › encender_lo_listo`.
- **Cada pieza se enciende UNA sola vez** y queda anotada en el parámetro `dcasa_base.encendido_hecho`. Lo que Gerencia
  apague después en su pantalla no se vuelve a encender, ni con una actualización.
- Una pieza que falla no frena el arranque: se salta, se dice en el registro y se reintenta en el próximo.
- El registro del arranque dice qué encendió, qué ya estaba y qué espera a su módulo.
- **Para sumar una pieza:** una línea en `PIEZAS` con una clave nueva. Entra a la lista solo lo que no necesita una clave,
  una cifra ni un texto del dueño, y no espera al abogado ni a la contadora.

## 1. Se enciende solo (15 piezas nuevas y el interruptor general)

| Pieza | Dónde se apaga | Qué cambia |
|---|---|---|
| Pago en una sola página | Sitio web › Configuración › Tienda de impulso | Datos, entrega y pago en una pantalla |
| Envío a la vista desde el carrito | Tienda de impulso | El carrito ya dice la entrega y su precio |
| Opiniones al pagar | Tienda de impulso | Dos opiniones publicadas junto al total; sin opiniones, nada |
| Insignias | Tienda de impulso | «Oferta», «Nuevo» y «Más vendido», cada una con su dato real |
| Combos en la portada | Tienda de impulso | Sale cuando exista un producto de tipo combo |
| Guía de tallas | Tienda de impulso | Sale en los productos que tengan una guía escrita |
| Decirle a Google si hay existencias | Ajustes › Sitio web | Disponible, pocas o agotado; nunca el número |
| Código QR en la factura y la cotización | Ajustes › Empresas › Documentos | De uso interno: abre el documento al escanearlo |
| Nota de entrega fácil de leer | Ajustes › Empresas › Documentos | Foto y cantidad grande para bodega |
| Juan busca por significado | Conversaciones › Ajustes de Juan | Encuentra la nota aunque el cliente use otras palabras |
| Enlace de pago para las vendedoras | Ajustes del Seguimiento de ventas | «Enlace de pago» en sus chats |
| El cliente puede completar sus datos | Ajustes del Seguimiento de ventas | El enlace de pago sale aunque falten datos |
| «Mandar a Caja» y «Mandar al chofer» en Conversaciones | Ajustes del Seguimiento de ventas | Los dos botones fuera de la Zona |
| El chofer cobra con Yappy o tarjeta en la puerta | Ajustes › Ventas | Solo con la pasarela encendida |
| Tienda de impulso (interruptor general) | Tienda de impulso | Ya estaba encendida en producción |
| Aviso de la hora de corte también antes de la hora | Sitio web › Configuración › Ajustes › Aviso de la hora de corte | Antes de la hora el cliente lee «si pagas después de la 1:00 p. m.…»; sin hora de corte no sale nada |

La lista trae además las 20 piezas que la migración `19.0.1.1.0` de `dcasa_ficha_venta` ya encendió el 2026-12-23
(portada, carrito al lado, barra del celular…): en producción solo se anotan; una base nueva nace igual.

**Ojo con dos:** «Nuevo» saldrá en casi todo el catálogo hasta que los productos cumplan 30 días de cargados (se cambia
en «Días que un producto cuenta como nuevo»). Y el pago en una sola página se probó en una copia local hasta el final
con el Yappy manual, en celular y en computadora; falta una compra de verdad con Yappy directo.

## 2. Ya venía encendido de fábrica o por una subida anterior (no se toca)

Vitrina nueva, Andrés (el chat de la tienda), «Busca con una foto», asistente de Juan, cotización automática de Juan,
seguimientos de Juan, Sofía cada mañana, envío o retiro obligatorio, «Pagos por validar» en el Inicio, entrar con Google,
ITBMS sumado al pagar, paquetes, oferta del día, 5 % por pagar por adelantado, producto extra al pagar y la garantía.

## 3. Lo llevan otros hilos (no se enciende aquí)

| Pieza | Qué espera |
|---|---|
| Envío por provincia, «No cobrar sin envío», abono por precio | Hilo de envíos: anotar el envío en los productos y las condiciones del abono |
| Correo a clientes (y el aviso «va en camino») | Hilo de correos: la clave de Resend y el remitente |
| Yappy directo y Tilopay | Sus hilos: claves y cuenta |

## 4. Le falta una clave, una cifra o un texto

| Pieza | Qué falta |
|---|---|
| Barra de anuncios, banners | El texto o la imagen |
| Ofertas relámpago y su barra de avance | Una campaña con fecha de fin |
| «Envío gratis desde $X» y su barra | El monto (y choca con «el envío va dentro del precio») |
| «Lleva 3, paga 2» | Las reglas |
| Fecha estimada de entrega | Los días hábiles (el plazo no está escrito) |
| «Quedan pocas», «Quedan 3», «Últimas unidades» | Marcar «Mi inventario está al día»: hoy es una copia del proveedor sin contar |
| Alertas diarias de existencias | Los umbrales y un Telegram vinculado |
| Avisos al celular de los choferes | Las tres claves de avisos (`docs/CHOFERES.md`) |
| Reparto de conversaciones | Que existan vendedoras |
| Envíos por pagar al chofer (contabilidad) | La cuenta, que la escoge la contadora |
| Camila (correo de novedades) | La clave de campañas de Resend y clientes con permiso |
| Ficha para Chatman | La variable `CHATMAN_URL` |
| Píxel y ventas de TikTok | El ID, la clave y el visto bueno del abogado |
| Previsualizar el cuarto | Una clave de IA; pensado para muebles |
| Aviso de la hora de corte: hora de los sábados y «Días sin envíos» | La hora del sábado (vacía = la misma de lunes a viernes) y las fechas de feriados en que no salen pedidos (vacía de fábrica: no se inventan feriados; los domingos ya cuentan). Sitio web › Configuración › Ajustes (`docs/HORA_CORTE_ENVIO.md`) |

## 5. Para después (lo dijo el dueño el 2026-12-31) o espera a un tercero

Instagram, Messenger y comentarios; plantillas del WhatsApp oficial; WhatsApp por QR, el WhatsApp interno y «Validar
pagos por WhatsApp»; Telegram; Google Analytics; catálogo y píxel de Meta (el píxel, con el visto bueno del abogado);
factura electrónica; programas de puntos y de vendedores (cifras en `PENDIENTE`).

## 6. No son funciones apagadas: son decisiones

No se tocan sin que el dueño lo diga, porque cambian una regla y no «muestran» algo que ya existía:

- Doble factor obligatorio y la puerta del equipo (seguridad: obligan a cada persona a hacer un paso más al entrar).
- «Telegram abierto a cualquiera» (cualquiera gastaría IA).
- Tienda física (`DCASA_TIENDA_FISICA=0`), «Envío gratis en todo Panamá».
- Código público en lugar del código del proveedor en la factura; «Solo lo suyo»; que las vendedoras vean envíos.
- Enlazar las cotizaciones de Juan al caso de la Zona (mueve la comisión de la Zona).
- «Juan contesta las respuestas a las plantillas», tema por horario, Black Weekend (campaña de otro negocio).

## Pruebas

`addons/dcasa_base/tests/test_encendido.py`; el trabajo «docker» del CI comprueba que el arranque lo anotó; y
`edge/test/fase1.test.ts` fija los valores de `docker/negocio.env`.
