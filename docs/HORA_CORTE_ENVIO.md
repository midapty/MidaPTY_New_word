# El aviso de la hora de corte del envío (`website_dcasa` + `dcasa_zona_ataque`)

**Pedido de la dueña (30 dic 2026):** «nosotros ponemos la hora a la cual ese aviso le dice al cliente que no se envía el
mismo día si está tratando de pagar a determinada hora».

## Cómo se configura

*Sitio web › Configuración › Ajustes*, bloque **«Aviso de la hora de corte»** (en la sección de datos del sitio, junto a
«Plazo de entrega a domicilio»):

- **Hora**: la hora de Panamá desde la que sale el aviso (con minutos, por ejemplo 1:00 p. m. = `13:00`).
  **De fábrica no hay hora**: en blanco (`00:00`) el aviso no sale en ninguna parte.
- **Texto**: lo que lee el cliente. Donde escribas `{hora}` se pone sola la hora en formato de 12 horas («1:00 p. m.»).
  De fábrica: «Si pagas después de las {hora}, lo más probable es que tu pedido salga al día siguiente.» Si lo dejas
  vacío, vuelve esa frase.

Campos: `website.dcasa_hora_corte` y `website.dcasa_hora_corte_texto` (uno por sitio). Las ventas de la Zona o de las
vendedoras que no son de la tienda web usan el sitio de su empresa.

## Cuándo sale

- Solo si el pedido **se envía**: a domicilio, por mensajería o a la sucursal de una agencia de transporte (en los tres
  casos el paquete tiene que salir de la tienda ese día). **Nunca con «Retiro en tienda».**
- Solo si la hora de Panamá es **igual o posterior** a la hora de corte, hasta la medianoche. Pasada la medianoche es otro
  día y no sale hasta volver a llegar a la hora.
- Un pedido cancelado no lo lleva.

## Dónde sale

| Lugar | Cómo |
|---|---|
| Paso de pago de la tienda (`/shop/payment`) | Un recuadro «Horario de envío» justo antes de escoger cómo pagar. |
| Página del enlace de pago (`/my/orders/<id>?…&allow_payment=yes`) | El mismo recuadro dentro de la ventana «Pagar tu pedido», debajo del total. |
| Página `/mi-compra` (el cliente completa sus datos y paga) | Una línea junto al botón «Pagar», cuando ya puede pagar. |
| Mensaje con el enlace de pago (Zona, vendedoras desde Conversaciones y Brian; formas «web», «tarjeta» y «Yappy») | El aviso va al final del mensaje, tal cual. El mensaje de «abonos» no lo lleva. Las respuestas de «Enlace de pago» y de «mandar cómo pagar» lo devuelven en `aviso_hora_corte` (vacío = no toca). |

Juan (el asistente de los clientes) hoy no manda enlaces de pago: los manda una persona (o Brian) y el aviso va dentro
del mensaje.

## Seguridad

`sale.order._dcasa_aviso_hora_corte_texto()` es la única fuente y **nunca lanza un error**: un fallo se anota en el
registro y devuelve vacío. Ni la página de pago, ni el enlace, ni un pago se caen por el aviso.

Pruebas: `website_dcasa/tests/test_hora_corte.py` y `dcasa_zona_ataque/tests/test_hora_corte_enlace.py` (con una hora de
Panamá fija).
