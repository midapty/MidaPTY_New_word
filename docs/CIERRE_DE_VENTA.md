# Cierre de venta (`dcasa_cierre_venta`)

Piezas para que el cliente termine su compra. **Todas nacen apagadas y sin cifras.** Se encienden en *Sitio web ›
Configuración › Tienda de impulso* (Gerencia y administradores); el interruptor general de esa pantalla también tiene que
estar encendido.

| Pieza | Qué ve el cliente | Qué hay que escribir |
|---|---|---|
| Envío gratis desde un monto | Al pasar el monto, «Entrega a domicilio» sale en $0 y dice «Gratis» | El monto |
| Carrito al lado | Al agregar un producto o tocar el carrito, se abre un panel sobre la página | Nada |
| Producto extra al pagar | En la pantalla de pago, un producto que se suma o se quita con un toque | Opcional: la lista |
| Premio por pagar por adelantado | «Pagar ahora» (con descuento) o «Pagar al recibir» (precio completo) | El porcentaje |
| Pago en una sola página | Sus datos, la entrega y el pago juntos, con el total siempre a la vista | Nada |
| Envío a la vista desde el carrito | El carrito y el panel ya dicen la entrega y su precio | Nada |
| Opiniones al pagar | Junto al total, dos opiniones publicadas de lo que lleva | Nada (salen las que ya hay) |
| Garantía en una frase | Junto al total, tu frase | La frase: solo lo que de verdad se cumple |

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
- No se junta con el abono: reservar con abono quita el descuento, y volver a «Pagar todo hoy» lo devuelve.
- Con «Pagar al recibir solo con abono» encendido hay un solo selector, el del abono: «Pagar todo hoy» (con el ahorro a la
  vista) o «Reservar con abono» (a precio completo). Sale solo si ese pedido se puede reservar con abono; si no, el
  cliente paga completo y no hay nada que premiar.
- Mientras el cliente paga, cambiar o apagar el porcentaje no le cambia el total. Si cambian los productos, el descuento
  sigue la cuenta.
- Si el equipo confirma el pedido sin ningún pago, el descuento se quita y queda una nota en el pedido. Para respetarlo,
  primero se registra el pago.
- Nadie lo pone a mano ni se copia al duplicar un pedido.
- El porcentaje va de 0 a 50.

**Carrito al lado**
- La página se guarda igual para todos; el contenido llega aparte (`/impulso/carrito`, nunca guardado).
- No sale en el carrito ni en las pantallas de pago. Si algo falla, el cliente va al carrito de siempre.

**Pago en una sola página** (`controllers/pagina.py`, `static/src/js/pago_pagina.js`)
- La página es `/shop/payment`. `/shop/checkout` y la primera dirección llevan ahí. Por dentro son las mismas plantillas de
  Odoo sin su marco (`cierre_sin_marco`): el mapa, las entregas y lo que otros módulos les agregan sale igual.
- Mientras falta la dirección, la página va SIN permiso de cobro y el servidor rechaza un cobro de un carrito sin dirección,
  aunque se mande la petición a mano.
- «Pagar» guarda la dirección y cobra solo si el total, la entrega y las formas de pago son los que el cliente estaba
  viendo. Si algo cambió, se lo dice y espera otro toque. Si todavía no vio el envío, el botón dice «Guardar y seguir».
- Si se va la señal a mitad de camino no se pierde lo escrito, y el segundo toque corrige la misma dirección.
- Con el formulario abierto, `/shop/payment` sigue midiendo la visita (Meta y Google) como hoy: es donde se cuenta «empezó a
  pagar». `/shop/address` no mide. Meta y Google no reciben lo que se escribe; si algún día se enciende la recolección
  automática de datos de Google, hay que excluir esta página.
- El total siempre lo calcula el servidor: el JavaScript pide la página otra vez y cambia los pedazos.
- Agregar una segunda dirección, y la de facturación aparte, siguen en su propia pantalla.
- Funciona con el envío por provincia y con el abono, encendidos o apagados.

**Envío a la vista desde el carrito**
- Pone en el carrito la misma entrega que el pago pondría sola. La que el cliente ya escogió no se toca.
- Si el precio depende de la dirección, dice «Lo ves al poner tu dirección»; si se cotiza, «Por cotizar». Nunca un número
  inventado. Quien ponga precios por lugar contesta en `sale.order._cierre_envio_espera_direccion()`.

**Opiniones y garantía al pagar**
- Salen las publicadas más recientes, también las de pocas estrellas: no se escogen. Sin opiniones o sin frase, nada.

## Lo que se encendió el 2026-12-26

El dueño dejó escoger los productos. Lo pone una sola vez `migrations/19.0.1.2.0/end-migrate.py` y no toca lo que alguien
ya haya encendido o llenado: paquetes ($3 menos por 2, $6 menos por 3) en diez productos, oferta del día de 10 % que rota
entre siete, 5 % por pagar por adelantado, dos productos extra al pagar y la frase de garantía. Ningún producto está en dos
listas, para que no se sumen rebajas. «Quedan 3» sigue apagado: las existencias son una copia del proveedor que nadie
ha contado y que no se actualiza sola.

## Pruebas

`addons/dcasa_cierre_venta/tests/test_cierre.py`, `test_pagina.py` y `test_encender_promos.py`; con el envío por provincia, `TestZonasPagoEnUnaPagina`
en `addons/dcasa_envio_zonas/tests/test_envio_zonas.py`.
