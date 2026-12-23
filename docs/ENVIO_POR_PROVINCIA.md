# Envío por provincia y empresa de mensajería (`dcasa_envio_zonas`)

Pedido del dueño (2026-12-23): cobrar el envío con las tarifas de su red de motorizados y choferes, compararlas con las de
Servientrega y recomendarle al cliente la más económica al pagar. **Apagado de fábrica y sin ninguna cifra**: subir el
código no cambia la tienda.

## Cómo funciona

- **Envíos › Tarifas por provincia** (Gerencia): una tarifa por provincia para cada servicio (**Reparto propio** y
  **Empresa de mensajería**). Con un distrito escrito, esa manda sobre la de la provincia. **«Pegar una lista»** carga
  muchas: un lugar por renglón, `Provincia; Distrito; Precio`. Un renglón malo y no se carga nada.
- **Ajustes › Sitio web › «Envío por provincia»**: el interruptor, el nombre de la empresa de mensajería y **el envío que
  ya trae el precio de cada unidad**.
- **Lo que paga el cliente** = tarifa − (lo que ya trae cada unidad × unidades del carrito), nunca menos de cero. Un
  regalo en $0 y un servicio no traen envío, un combo cuenta una vez y ninguna línea descuenta más de lo que se paga por ella.
- **En el paso de entrega** sale el precio de cada opción, la cuenta («Envío a …: $X. Tus productos ya traen $Y para el
  envío», o «El envío a … ya va en el precio de tus productos» si sale en cero) y la marca **«Recomendado: el más económico»** solo si una cuesta menos que la otra para el cliente.
- **La provincia** pasa a ser obligatoria en la dirección (Odoo no trae las de Panamá: se crean al cargar la primera lista
  o al encender). Apagado, el formulario no la enseña.
- **Sin tarifa** para la provincia: el reparto propio sigue «Por cotizar» y la mensajería no sale.
- **La mensajería se paga antes**: no admite pago contra entrega (esa empresa cobra aparte por recaudar).
- **No rige** con «Envío gratis en todo Panamá» ni con «Las dos entregas de la tienda web» encendidas, ni en pedidos
  hechos a mano. Donde rige, la tabla de lugares de la calculadora no se usa en la web.
- **Seguridad:** si alguien cambia la dirección y abre el pago sin pasar por el paso de entrega, el servidor no deja
  pagar con el envío viejo (`_check_cart_is_ready_to_be_paid`).

## Lo que NO cambia todavía

- Juan y el chat de la tienda no leen estas tarifas: siguen con la calculadora.
- Los textos «Costo y fecha por WhatsApp» de la portada y la ficha siguen iguales.
- La tarifa no sube con el peso: es la del paquete de una unidad.

## Los precios y el envío (revisado el 2026-12-23)

- En el Excel del dueño, los 159 productos con precio traen la misma suma de envío por dentro. La tienda vende con
  el precio con flete: cobrar el envío completo aparte lo cobraría dos veces.
- Quién paga la diferencia (descontarlo, gratis en todo el país o quitarlo del precio) lo decide el dueño.
  **PENDIENTE.** También si Panamá Oeste va con la tarifa de la capital o con la del interior.

## Conectar Servientrega Panamá

Todavía sin conectar. Lo de abajo sale de leer el conector público para WooCommerce
([código](https://github.com/saulmoralespa/shipping-servientrega-pa-woo), GPL-3: se usa como referencia, no se copia);
**no se ha probado** contra el servicio.

| Para qué | Cómo | Lo que pide |
|---|---|---|
| Cotizar | `POST https://ws-servientrega.appsiscore.com/cotizador/ws_cotizador.php` (JSON) | `tipo: obtener_tarifa_nacional`, ciudad y provincia de origen y destino (mayúsculas, sin tildes), valor declarado, peso, alto, ancho, largo, `recoleccion`, `nombre_producto` (p. ej. `PREMIER-RESIDENCIAL`). Responde `gtotal` |
| Crear la guía | SOAP `generar_guia_carta.php?wsdl` (hay otra dirección `/test/`) | Remitente, destinatario, servicio, piezas, valor declarado, valor a recaudar. Responde el número y el PDF |
| Rastrear | SOAP `server_wst.php?wsdl` | El número de guía |

Hace falta: usuario y clave del **servicio web** (los da el ejecutivo de Servientrega; van como secreto en Cloudflare,
nunca en el chat ni en el repositorio) y permitir ese dominio en la red del entorno. El punto de extensión para la guía y
el rastreo ya existe: `dcasa.transportista.proveedor_api` ([ENVIOS.md](ENVIOS.md) › Transportistas).

Dropi también cotiza y despacha con Servientrega y HL Express desde la bodega del proveedor, sin esa clave.
