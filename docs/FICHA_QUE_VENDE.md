# Ficha que vende (`dcasa_ficha_venta`)

Seis piezas para la página del producto. **Todas nacen apagadas y sin cifras.** Se encienden en *Sitio web ›
Configuración › Tienda de impulso* (Gerencia y administradores), con el interruptor general de esa pantalla encendido.

Al pasar a la versión 19.0.1.1.0, una tienda que ya tenía el módulo enciende lo que no necesita una cifra (de esta tabla, «Paga
al recibir» y opiniones con foto). Ver `migrations/19.0.1.1.0`.

| Pieza | Qué ve el cliente | Qué hay que escribir |
|---|---|---|
| Paquetes de 2 y 3 | Botones «2» y «3» con el total, cuánto sale cada uno y cuánto ahorra | El descuento por llevar 2, por llevar 3 o por ambos |
| Fecha estimada de entrega | «Entrega estimada: entre el lunes 4 y el miércoles 6 de enero» | Días hábiles desde y hasta; opcional, hora de corte y días sin entrega |
| «Paga al recibir» | Un sello junto al botón | Nada |
| Guía de tallas | Una tabla que se abre junto a la talla | La tabla, en *Guías de tallas* |
| «Quedan 3» | El número real de la talla elegida | Marcar «Mi inventario está al día» |
| Opiniones con foto | La foto del cliente en su opinión | Nada; Gerencia aprueba cada una |

## Reglas

**Paquetes**
- El descuento es el total del paquete, sin impuesto. Cuentan juntas las tallas y colores del mismo producto; dos productos
  distintos no. Con 4 o más se aplica la combinación que más le conviene al cliente.
- Es una promo más del motor de `dcasa_impulso`: la línea la pone, cambia y quita el servidor. Una unidad que entró a un
  paquete no vuelve a descontar, y un producto con paquete no entra en «Lleva N, paga M»: se promete un solo descuento.
- Llevar más nunca cuesta menos que llevar menos: una unidad entra a un paquete solo si vale al menos lo que ese paquete
  rebaja de más por ella. En un producto muy barato el botón no sale y el carrito tampoco descuenta.
- Se suma al precio de oferta, si el producto lo tiene. No sale en combos ni en productos con «Precio por par».
- Con un pago ya hecho no se recalcula al confirmar, aunque el paquete haya terminado. Con el pedido confirmado, solo
  Gerencia o un administrador puede corregir la línea del descuento o bajar la cantidad.
- Si dos paquetes alcanzan el mismo producto, vale el primero de la lista.
- Ningún paquete viene marcado: el cliente lo elige.

**Fecha estimada**
- Cuenta días hábiles (lunes a viernes; el sábado, si se marca). Un pedido después de la hora de corte, o en un día sin
  entrega, cuenta como recibido el siguiente día hábil. El sistema no conoce los feriados: se anotan.
- Es una sola fecha para todo el país. «Dónde rige» permite aclarar la zona.
- La página se guarda en el borde, así que la fecha de hoy llega aparte, con los datos de la talla.
- No sale en productos o tallas agotados ni en servicios.

**«Paga al recibir»** sale solo si el pago contra entrega está encendido, hay una entrega a domicilio que lo acepte, el
precio de esa talla, con impuesto, no pasa el monto máximo y no pide abono.

**«Quedan 3»** reemplaza a «Quedan pocas» solo con el inventario marcado al día y hasta la cantidad escrita. «Quedan pocas»
sale con el límite de cada producto (5 de fábrica): escribir aquí un número mayor no lo cambia. Con varias
tallas, no sale hasta elegir una.

**Opiniones con foto**
- La foto se guarda de nuevo en JPEG, de 1280 px como mucho y sin los datos de la cámara (como la ubicación).
  PNG, WEBP y JPEG progresivo, hasta 24 megapíxeles; el JPEG normal, hasta 60. Si a la persona no le toca opinar de ese producto, su foto ni se abre.
- `/opinion/foto/<id>` solo responde con la opinión publicada. Gerencia puede publicar la opinión sin la foto.

**Lo que no se hizo a propósito:** un contador de «pedido reservado». No aparta nada, y la urgencia de esta tienda tiene
que ser verdadera.

## Pruebas

`addons/dcasa_ficha_venta/tests/test_ficha_venta.py`.
