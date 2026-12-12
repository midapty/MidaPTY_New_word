# Cobrar contra entrega con Yappy o tarjeta (`dcasa_cobro_entrega`)

El chofer cobra al entregar un pedido «contra entrega» sin usar efectivo. **Apagado de fábrica**: Ajustes › Ventas ›
«Cobrar contra entrega con Yappy o tarjeta». Diseño completo: `informes/cobro_chofer.md`.

## Cómo se usa
1. El chofer abre su enlace `/repartidor/<secreto>` (con el interruptor encendido, el celular recibe una cookie firmada de
   12 horas, `HttpOnly`, `SameSite=Lax`, solo para `/entrega/`).
2. Escanea el QR de la factura. La página sigue igual (ubicación, Waze, Google Maps, llamar, chatear) y, **solo con esa
   cookie, solo en un pedido contra entrega sin pagar que ese repartidor lleva**, suma «Cobrar con Yappy» y «Cobrar con
   tarjeta». Quien tenga el QR impreso (sin cookie) no ve botones ni puede abrir nada: las rutas dan 404.
3. **Yappy**: el chofer escribe el celular de Yappy del cliente, confirma que es el de su app y pulsa el botón de Yappy;
   la solicitud sale con la misma función de la tienda (`_dcasa_yappy_iniciar`). El cliente aprueba en su app.
4. **Tarjeta**: la pantalla muestra un QR y un enlace de la página de pago de Tilopay para que el cliente pague en SU celular
   (el chofer nunca ve la tarjeta). «Abrir aquí» (que el cliente la teclee en el celular del chofer) existe pero está
   apagado de fábrica.
5. La pantalla pregunta cada 4 s. Solo dice **PAGADO** cuando la pasarela lo confirmó. Si el proveedor está en modo de
   prueba dice **PRUEBA** (no entró dinero real).

## Reglas que no se rompen
- El monto lo calcula el servidor (total − ya cobrado); nunca viaja desde el navegador.
- Un solo cobro abierto por pedido (índice único). Topes por pedido, por repartidor y por conexión (límites técnicos).
- Los POST son JSON, del mismo origen (`Sec-Fetch-Site`/`Origin`) y con token CSRF atado a la cookie y al pedido.
- Página con su propia CSP; sin caché; `noindex`. Todo 404 es igual (no distingue «no existe» de «no es tuyo»).
- Pagar lo decide solo la pasarela (aviso firmado de Yappy, consulta a Tilopay o el botón de Caja). `/estado` solo lee.
- Dinero doble: con efectivo anotado, un pago ya hecho o una factura pagada no se abre cobro; y Caja no puede anotar
  efectivo con un cobro abierto o pagado. Si aun así entran dos pagos (carrera), el cobro pasa a **revisión** y se alerta a
  Gerencia: nadie lo oculta. La revisión sigue bloqueando el pedido hasta que Caja pulse «Ya lo revisé».
- «No se entregó», anular el pedido, editar sus líneas y el vencimiento nocturno miran el cobro en curso.
- El libro del efectivo no se toca: los cobros por Yappy/tarjeta no entran en «pendiente de rendir».
- Cada intento queda en `dcasa.cobro.entrega` (quién, cuándo, método, monto, estado); el libro no se edita ni se borra.

## Dónde está cada cosa
| Pieza | Archivo |
|---|---|
| Interruptor y límites | `models/ajustes.py` |
| Cookie y CSRF | `models/cookie.py`, ganchos en `dcasa_ubicacion` |
| Libro y máquina de estados | `models/cobro.py` (`_sincronizar` es la única puerta) |
| Candados y guardas de pedido | `models/sale_order.py`, `models/efectivo.py`, `models/payment_transaction.py` |
| Rutas | `controllers/cobro.py` |
| Pantallas | `views/*.xml`, `static/src/cobro.js` |
| Pruebas | `tests/` (la carrera con dos conexiones reales: `DCASA_PRUEBA_CONCURRENCIA=1`) |

## Puntos tocados fuera del módulo
`dcasa_ubicacion` (dos ganchos y el paso de datos a la plantilla), `dcasa_pago_tilopay` (no abre la página de pago si la
factura ya tiene pagos), `dcasa_choferes` (una salida con transportista asignado no se ofrece a todos los choferes).

## Sin verificar (hace falta una compra de ensayo real)
Lista exacta de anfitriones de la CSP de Yappy en el celular del chofer; el botón de Yappy dentro de esta pantalla; la
conciliación de la factura con el pago de un pedido ya en estado «venta».
