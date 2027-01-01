# El enlace único de compra (`/mi-compra`)

Un solo enlace para que el cliente revise su pedido, complete lo que falte, confirme a dónde va y pague, sin crear
cuenta. Vive en `addons/dcasa_zona_ataque` (`models/compra_cliente.py`, `models/compra_puerta.py`,
`controllers/compra.py`, `views/compra_pagina.xml`, `static/src/compra/compra.js`).

## Quién lo genera

- **Seguimiento de ventas** (la Zona): «🔗 Enlace de pago» y «Enviar pago» con tarjeta, Yappy o la página web.
- **Conversaciones** (vendedoras): «🔗 Enlace de pago».
- **La cotización** (Ventas › Cotizaciones, 2027-01-01): el botón «Enlace de pago» junto a «Enviar por WhatsApp». Abre WhatsApp
  con el mensaje y el mismo enlace; mismas reglas y permisos que en el chat (`models/enlace_pago_pedido.py`). Una zona
  sin tarifa se confirma desde el chat.
- **Juan**: la herramienta `enlace_de_pago`.

Siempre es el mismo enlace, **le falten datos al cliente o no**, para toda cotización que se paga en línea. Lo manda
una persona o Juan; los demás agentes de IA y las ventas ya confirmadas siguen con el enlace de pago de antes.

El interruptor es el de siempre: *CRM › Configuración › Seguimiento de ventas › Ajustes › «El cliente completa sus datos
y paga»* (`cliente_completa_datos`). Nace encendido (`PIEZAS` en `addons/dcasa_base/encendido.py`). Apagado, vuelve el
enlace de antes. A un lugar marcado «Sin cobertura» en la tabla no se manda enlace (la regla de siempre).

## Qué ve el cliente

1. **Sus datos**, si falta alguno (nombre, cédula/pasaporte/RUC, correo), con el aviso **«Esto se llena una sola
   vez»**: queda guardado para sus próximas compras. Lo ya guardado lo ve tapado y, si está mal, toca «Está mal».
2. **Cómo se entrega**, si falta: retiro en la tienda o marcar su casa en el mapa.
3. **«¿Este pedido va para esta dirección?»**, antes de pagar y solo si se le lleva a su casa:
   - «Sí, a esta dirección»: pasa a «Ir a pagar» (si faltaba el envío de su punto, se suma ahí mismo).
   - «No, a otra»: abre el mapa; el lugar nuevo se guarda como **otra dirección** y la suya no se toca.
   - Lo que se confirma es una huella de la ficha, el punto del mapa y las indicaciones. Si algo de eso cambia, se
     pregunta otra vez. Si la acaba de marcar en el mapa, ya cuenta como confirmada.
   - A retiro no se pregunta. A una agencia tampoco: se le dice a dónde va.
4. **Si no hacemos envíos a ese lugar**, se le dice en la misma página («Por ahora no hacemos envíos a …»), con «Poner
   otra dirección» (y el retiro, si se puede). No se le cobra nada.
5. **Ir a pagar**: el total con su envío, y el pago.

## La puerta del pago (en el servidor)

`sale.order._dcasa_compra_por_que_no_paga()` dice, en palabras sencillas, por qué todavía no se puede pagar: faltan
datos, la dirección no está confirmada, ese lugar no tiene envío o el envío no tiene precio. La consultan:

- la página `/mi-compra`,
- la página del pedido en el portal (también con `payment_amount`),
- `/my/orders/<id>/transaction`,
- y el pago que nace (`payment.transaction.create`).

Vale solo para cotizaciones que recibieron el enlace único. **Nunca frena ni cambia un pago que ya empezó.** No repite
las otras puertas (envío sin confirmar, enlace vencido, algo agotado): esas siguen igual.

## Lo que ve el equipo

- Al chat llega solo «El cliente completó sus datos…» (ni nombre, ni documento, ni correo). El detalle va en la nota
  interna del pedido.
- Si el cliente marca su casa por primera vez y el envío lo había puesto una persona a mano, el precio **se queda** y
  sale la tarea «Revisar el precio del envío». No frena el pago.
- Si marca un lugar sin envío, sale la tarea «Ofrecerle otra dirección o el retiro».
