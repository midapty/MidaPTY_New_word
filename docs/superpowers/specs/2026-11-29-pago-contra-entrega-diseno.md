# Pago contra entrega (pago al recibir) — diseño corto

Fecha: 2026-11-29. Decisión de la persona dueña: «Si pueden pasar contra entrega estupendo… entre más formas posible
mejor». Las reglas de abajo son **propuestas del orquestador y reversibles**: se anotan en
[PENDIENTES_DEL_CLIENTE.md](../../PENDIENTES_DEL_CLIENTE.md) para confirmarlas con el cliente.

## Qué ya trae Odoo 19 (se reutiliza, no se reinventa)

- El módulo `delivery` (en `vendor/odoo/addons/delivery`) trae el modo de pago `cash_on_delivery` del proveedor
  `custom` (`payment.provider.custom_mode`), el método `delivery.payment_method_cash_on_delivery` y la regla
  «solo si el método de entrega lo permite» (`delivery.carrier.allow_cash_on_delivery`, filtrada en
  `payment.provider._get_compatible_providers`).
- Al elegirlo, la transacción queda **pendiente** y `payment.transaction._post_process` **confirma el pedido solo**
  (`sale.order` pasa a «venta» y se crea la entrega, que reserva las existencias). **Nunca marca nada como pagado**: la
  transacción sigue pendiente hasta que una persona la cierra.
- `website_dcasa/models/tienda.py` ya usa ese proveedor como «Pago en la tienda» (apartado, para quien pasa a la
  tienda); sin tienda física queda apagado. **La plantilla quitó «contra entrega»** (migración
  `website_dcasa/migrations/19.0.1.13.0`, «No hay pago contra entrega») porque el negocio de origen no cobraba al
  entregar y la entrega a domicilio se cotiza por WhatsApp. Tommalo sí lo quiere.

## Reglas (reversibles)

1. **Proveedor propio «Pago contra entrega»**: una copia del proveedor de contado de Odoo (mismo `custom_mode`
   `cash_on_delivery`, método de pago propio para que no se junte con «Pago en la tienda»), marcado con un campo
   `dcasa_contra_entrega`. Gerencia lo apaga o enciende como cualquier proveedor.
2. **Solo en entrega a domicilio** (nunca con «Retiro en tienda») **y con la ubicación del cliente exigida como hoy**
   (la misma regla que ya aplica la tienda a la entrega a domicilio, `dcasa_ubicacion`). Si no aplica, la opción ni se
   ofrece.
3. **Tope de monto configurable y vacío** (`Ajustes › Sitio web`): vacío = sin tope. No se inventa ninguna cifra.
4. **El pedido aparta existencias y queda «por confirmar»**: nace confirmado por Odoo (reserva el inventario) pero con una
   marca `dcasa_contra_entrega_por_confirmar`. **No se puede despachar** (validar la entrega) hasta que una persona del
   equipo lo confirme con un botón («Confirmar contra entrega»), que además deja quién y cuándo. Es el momento de cotizar
   el envío y llamar al cliente.
5. **Nunca se marca pagado solo.** No se paga nada hasta que una persona registra el cobro (factura pagada). Un cliente no
   puede marcarse pagado por ningún camino (portal, `/payment/status`, Juan).
6. **El comprobante y la página del chofer dicen cuánto cobrar**: «Cobrar al entregar: $X» (el total del pedido con envío e
   ITBMS menos lo ya cobrado). Se calcula del pedido, no se escribe a mano.
7. **Si no se entrega, se anula y vuelven las existencias**: botón «No se entregó» que cancela la entrega, cancela el pedido y
   la transacción, deja nota en el pedido. Si la mercancía ya salió (entrega validada), no se anula: se hace una devolución.
8. **Comisiones y puntos solo con el cobro registrado**: ya dependen de la factura pagada; se prueba que un pedido contra
   entrega sin cobro no da puntos ni comisión.
9. **No vence como apartado**: el barrido nocturno de apartados (`dcasa_apartado_vence`) no toca estos pedidos (tienen su
   propio flujo).
10. **Coherencia**: Juan (conocimiento y prompts), la Guía, la privacidad y los términos, los textos de la tienda y la
    portada dejan de decir «no hay pago contra entrega» y dicen lo que pasa de verdad, sin promesas de plazos ni zonas
    (PENDIENTE: dónde, quién entrega, quién cobra).

## Lo que no se decide aquí (va a PENDIENTES_DEL_CLIENTE)

Quién entrega y cobra (mensajero propio o empresa de entrega), cómo rinde el efectivo, qué pasa con un rechazo, el tope de
monto, las zonas, si pide adelanto.

## Pruebas obligatorias

Un cliente no puede marcarse pagado ni elegir la opción donde no aplica (retiro, sin ubicación, sobre el tope, proveedor
apagado); el total a cobrar coincide con productos + envío + ITBMS; sin confirmar no se despacha; «No se entregó» libera
las existencias; sin cobro registrado no hay puntos ni comisión; el barrido de apartados no lo anula. Y una revisión
adversarial aparte.
