# El aviso de la hora de corte del envío (`website_dcasa` + `dcasa_zona_ataque`)

**Pedido de la dueña (30 dic 2026):** «nosotros ponemos la hora a la cual ese aviso le dice al cliente que no se envía el
mismo día si está tratando de pagar a determinada hora». **1 ene 2027:** igual o mejor que en la tienda hermana: hora
propia del sábado, domingo y «Días sin envíos», aviso también antes de la hora, agencia con su texto y retiro sin aviso.

## Cómo se configura

*Sitio web › Configuración › Ajustes*, bloque **«Aviso de la hora de corte»** (junto a «Plazo de entrega a domicilio»):

| Ajuste | Campo (`website.`) | De fábrica |
|---|---|---|
| Lunes a viernes | `dcasa_hora_corte` | **Sin hora** (0:00): el aviso no sale ningún día, en ninguna parte. |
| Sábados | `dcasa_hora_corte_sabado` | En blanco = **la misma hora de lunes a viernes** (lo único seguro sin inventar una hora). |
| Días sin envíos | `dcasa_dias_sin_envios` | **Vacío** (no se inventan feriados). Una fecha por renglón, con el año: `04/01/2027`. También sirven comas. Una fecha que no existe no se guarda. |
| Avisar también antes de la hora | `dcasa_hora_corte_avisar_antes` | Encendido (está en `PIEZAS` de `dcasa_base/encendido.py`). |
| Aviso antes de la hora | `dcasa_hora_corte_texto_antes` | «Si pagas después de {la_hora}, lo más probable es que tu pedido salga {dia}.» |
| Aviso después de la hora | `dcasa_hora_corte_texto` | «Como pagas después de {la_hora}, lo más probable es que tu pedido salga {dia}.» |
| Aviso de un día sin envíos | `dcasa_hora_corte_texto_sin_envios` | «Hoy no hay envíos: lo más probable es que tu pedido salga {dia}.» |

Los **domingos nunca hay envíos**. En los textos se ponen solas:

- `{la_hora}` → «la 1:00 p. m.» / «las 2:30 p. m.»; `{hora}` → «1:00 p. m.» (la de ese día: la del sábado, si es sábado);
- `{dia}` → el día en que sale de verdad: «mañana» si mañana hay envíos; si no, la fecha en hora de Panamá, «el lunes 4
  de enero» (salta domingos y «Días sin envíos»).

Un texto vacío vuelve a la frase de fábrica. Ninguna frase de fábrica promete horas ni días de entrega.

Las ventas de la Zona o de las vendedoras que no son de la tienda web usan el sitio de su empresa.

## Qué lee el cliente

| Cuándo | Aviso (con 1:00 p. m. de lunes a viernes y 11:00 a. m. los sábados) |
|---|---|
| Viernes antes de la 1:00 p. m. | Si pagas después de la 1:00 p. m., lo más probable es que tu pedido salga mañana. |
| Viernes desde la 1:00 p. m. hasta la medianoche | Como pagas después de la 1:00 p. m., lo más probable es que tu pedido salga mañana. |
| Sábado desde las 11:00 a. m. (víspera del domingo) | Como pagas después de las 11:00 a. m., lo más probable es que tu pedido salga el lunes 11 de enero. |
| Domingo (todo el día) | Hoy no hay envíos: lo más probable es que tu pedido salga mañana. |
| Víspera de un día sin envíos, después de la hora | …salga el miércoles 13 de enero. |
| Agencia de transporte | …salga hacia la agencia mañana. Desde ahí, el tiempo de llegada depende de la agencia. |
| «Retiro en tienda» | Nada. |

Con «Avisar también antes de la hora» apagado, antes de la hora no sale nada (un día sin envíos sí, todo el día).

## Cuándo sale

- Solo si el pedido **se envía**: a domicilio o por mensajería (aviso de envío) o a la sucursal de una agencia de
  transporte (aviso de agencia). **Nunca con «Retiro en tienda»** ni sin método de entrega. Lo decide
  `sale.order._dcasa_corte_como()` (`'envio'`, `'agencia'` o `''`): en `website_dcasa`, por el método de entrega
  (`dcasa_transporte` = agencia); en `dcasa_zona_ataque`, por la entrega del enlace de pago (`dcasa.enlace.pago._entrega`).
- Un pedido cancelado no lo lleva.

## Dónde sale

| Lugar | Cómo |
|---|---|
| Paso de pago de la tienda (`/shop/payment`) | Un recuadro «Horario de envío» justo antes de escoger cómo pagar. |
| Página del enlace de pago (`/my/orders/<id>?…&allow_payment=yes`) | El mismo recuadro dentro de la ventana «Pagar tu pedido», debajo del total. |
| Página `/mi-compra` (el cliente completa sus datos y paga) | Una línea junto al botón «Pagar», cuando ya puede pagar. |
| Mensaje con el enlace de pago (Zona, vendedoras desde Conversaciones y Brian; formas «web», «tarjeta» y «Yappy») | El aviso va al final del mensaje, tal cual. El mensaje de «abonos» no lo lleva. Las respuestas de «Enlace de pago» y de «mandar cómo pagar» lo devuelven en `aviso_hora_corte` (vacío = no toca). |
| Enlace de pago que manda Juan (`herramientas_juan_pago.py`) | El aviso va al final de la frase para el cliente. |

## Seguridad y migración

`sale.order._dcasa_aviso_hora_corte_texto()` es la única fuente y **nunca lanza un error**: un fallo se anota en el
registro y devuelve vacío. Ni la página de pago, ni el enlace, ni un pago se caen por el aviso.

La migración `website_dcasa` `19.0.1.29.0` cambia la frase vieja de fábrica («…salga al día siguiente», que un sábado por
la tarde no es verdad) por la nueva **solo donde nadie la editó**. La hora que puso la dueña no se toca.

Pruebas: `website_dcasa/tests/test_hora_corte.py` y `dcasa_zona_ataque/tests/test_hora_corte_enlace.py` (con una hora de
Panamá fija y, una, con el reloj congelado en UTC).
