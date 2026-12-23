# Ficha que vende (`dcasa_ficha_venta`)

Seis piezas para la página del producto. **Todas nacen apagadas y sin cifras.** Se encienden en *Sitio web ›
Configuración › Tienda de impulso* (Gerencia y administradores), con el interruptor general de esa pantalla encendido.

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
  paquete no vuelve a descontar en «Lleva 3, paga 2».
- Se suma al precio de oferta, si el producto lo tiene. No sale en combos ni en productos con «Precio por par», ni cuando
  el descuento sería igual o mayor que lo que valen las unidades.
- Ningún paquete viene marcado: el cliente lo elige.

**Fecha estimada**
- Cuenta días hábiles (lunes a viernes; el sábado, si se marca). Un pedido después de la hora de corte, o en un día sin
  entrega, cuenta como recibido el siguiente día hábil. El sistema no conoce los feriados: se anotan.
- Es una sola fecha para todo el país. «Dónde rige» permite aclarar la zona.
- La página se guarda en el borde, así que la fecha de hoy llega aparte, con los datos de la talla.
- No sale en productos agotados ni en servicios.

**«Paga al recibir»** sale solo si el pago contra entrega está encendido, hay una entrega a domicilio que lo acepte, el
precio no pasa el monto máximo y no pide abono.

**«Quedan 3»** reemplaza a «Quedan pocas» solo con el inventario marcado al día y hasta la cantidad escrita. Con varias
tallas, no sale hasta elegir una.

**Opiniones con foto**
- La foto se guarda de nuevo en JPEG, de 1280 px como mucho y sin los datos de la cámara (como la ubicación).
- `/opinion/foto/<id>` solo responde con la opinión publicada. Gerencia puede publicar la opinión sin la foto.

**Lo que no se hizo a propósito:** un contador de «pedido reservado». No aparta nada, y la urgencia de esta tienda tiene
que ser verdadera.

## Pruebas

`addons/dcasa_ficha_venta/tests/test_ficha_venta.py`.
