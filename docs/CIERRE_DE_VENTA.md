# Cierre de venta (`dcasa_cierre_venta`)

Cuatro piezas para que el cliente termine su compra. **Todas nacen apagadas y sin cifras.** Se encienden en *Sitio web ›
Configuración › Tienda de impulso* (Gerencia y administradores); el interruptor general de esa pantalla también tiene que
estar encendido.

| Pieza | Qué ve el cliente | Qué hay que escribir |
|---|---|---|
| Envío gratis desde un monto | Al pasar el monto, «Entrega a domicilio» sale en $0 y dice «Gratis» | El monto |
| Carrito al lado | Al agregar un producto o tocar el carrito, se abre un panel sobre la página | Nada |
| Producto extra al pagar | En la pantalla de pago, un producto que se suma o se quita con un toque | Opcional: la lista |
| Premio por pagar por adelantado | «Pagar ahora» (con descuento) o «Pagar al recibir» (precio completo) | El porcentaje |

## Reglas

**Envío gratis desde un monto**
- Cuenta lo que se paga por los productos, sin impuesto ni envío: la misma cuenta de la barra «Te faltan $X». Hay que
  **pasar** el monto, no solo igualarlo.
- Si el cliente quita productos y baja del monto, el envío deja de ser gratis. Cambiar el monto en los ajustes no afecta a
  quien ya está pagando.
- La regla cuelga del pedido: `sale.order._dcasa_envio_gratis_activo()`. Quien ponga el precio de un envío (por
  provincia, por transportista) debe preguntarle a ese método y no solo al del sitio.
- No rige con «Envío gratis» de todo el sitio (ya es gratis siempre) ni con las dos entregas con flete
  (`dcasa_flete_activo`). En esos casos tampoco se anuncia.

**Producto extra al pagar**
- Sale el primero de la lista que esté publicado, con existencias y sin talla ni color por escoger. Sin lista, un
  accesorio de lo que ya lleva. Nunca uno que ya va en el carrito. Al precio normal de la tienda.

**Premio por pagar por adelantado**
- Sale solo si ese pedido se podría pagar contra entrega y hay otra forma de pago encendida.
- El descuento es sobre los productos (con sus promociones ya restadas), nunca sobre el envío, y lleva sus impuestos.
- Es una línea negativa que pone y quita el servidor. Con ella puesta no se puede pagar al recibir, ni mandando la
  petición a mano. «Pago en la tienda» tampoco cuenta como pagar antes.
- No se junta con el abono por precio.
- Mientras el cliente paga, cambiar o apagar el porcentaje no le cambia el total. Si cambian los productos, el descuento
  sigue la cuenta.
- Si el equipo confirma el pedido sin ningún pago, el descuento se quita y queda una nota en el pedido. Para respetarlo,
  primero se registra el pago.
- Nadie lo pone a mano ni se copia al duplicar un pedido.
- El porcentaje va de 0 a 50.

**Carrito al lado**
- La página se guarda igual para todos; el contenido llega aparte (`/impulso/carrito`, nunca guardado).
- No sale en el carrito ni en las pantallas de pago. Si algo falla, el cliente va al carrito de siempre.

## Pruebas

`addons/dcasa_cierre_venta/tests/test_cierre.py`.
