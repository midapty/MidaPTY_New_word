# El plazo de entrega a domicilio en la compra web (`website_dcasa`)

**Espejo de D'Casa (11 dic 2026), adaptado a MidaPTY.** El cliente que pide entrega a domicilio debe saber cuándo sale su
pedido y que el equipo de ventas lo contactará para coordinar la entrega. En D'Casa la frase trae de fábrica «máximo 1 o 2
días»; **en MidaPTY el sistema no trae ningún plazo**: la dueña escribe el suyo (o pone un número de días). Esto es solo
lo que lee el cliente; el chofer sigue su propio flujo.

## Una sola fuente (sin días inventados y sin repetir)

El plazo de entrega y los «días hábiles para despachar» del abono por precio (`dcasa_abono_precio`) son **la misma frase**:

1. Si la dueña escribió el texto en *Sitio web › Configuración › Ajustes*, bloque «Plazo de entrega a domicilio»
   (campo `website.dcasa_plazo_entrega`), **ese texto gana** y se dice en todos los lugares de abajo.
2. Si ese texto está vacío y ella puso un número en «Días hábiles para despachar» (parámetro
   `dcasa_abono_precio.dias_de_despacho`, de 1 a 60), se dice «Tu pedido se despacha en N días hábiles.» en esos mismos lugares.
3. Si no hay ni texto ni número, **no se dice nada en ninguna parte**. De fábrica los dos están vacíos.

La frase del abono (resumen del carrito) es la misma, y en el pago y la confirmación el abono **no la repite** si el recuadro
del plazo ya la dice. Se cambia en un solo lugar y cambia en todos. (El texto vive en un campo del sitio y no en un
parámetro del sistema porque Odoo borra el parámetro cuando el campo de texto queda vacío.)

## Dónde sale (solo entrega a domicilio de una compra de la tienda web)

| Lugar | Cómo |
|---|---|
| Paso de entrega (`/shop/checkout`) | Una línea con un camión debajo de la opción «Entrega a domicilio». «Retiro en tienda» no la lleva. También sale cuando la tienda vuelve a pedir la lista (`/shop/delivery_methods`). |
| Paso de pago (`/shop/payment`) | Un recuadro «Entrega a domicilio» debajo de la tarjeta de la dirección, antes de elegir cómo pagar. |
| Confirmación (`/shop/confirmation`) | El mismo recuadro, bajo la dirección. |
| Correo de confirmación del pedido | Un bloque en la plantilla «Pedido: confirmación» de Odoo (en negrita, azul marino). **Ese correo es de los automáticos de Odoo y hoy no sale a los clientes** (docs/CORREO.md: «clase odoo», lo decide la dueña): la plantilla queda lista para cuando lo autorice. |
| Mi cuenta (detalle de la compra) | Una línea en la sección «Entrega», mientras la entrega no ha salido (no con «En camino», «Entregada» ni «No pudimos entregarla», ni mientras falte pagar: ahí manda «Cuando termines de pagar…»). |

«A domicilio» = el método de entrega «Entrega a domicilio» de la tienda (`dcasa_por_cotizar`) o cualquier otro método que
no sea un retiro (marcado «Es retiro en la tienda» de Bodega, o con un nombre que empieza por «Retiro»). Sin método de
entrega (carrito sin elegir) y las ventas que no son de la web (mostrador, WhatsApp): no se dice nada.

## Cómo está hecho

- `models/plazo_entrega.py`: el campo, `delivery.carrier._dcasa_es_domicilio()`, `website._dcasa_plazo_texto()` y
  `sale.order._dcasa_plazo_entrega_texto()` (la única fuente de las pantallas, del correo y de Mi cuenta; **nunca lanza un
  error**: el correo lo arma Odoo al confirmar un pago y un fallo aquí no puede tumbarlo).
- `views/plazo_entrega_templates.xml`: dos herencias (`website_sale.delivery_method` y `website_sale.address_on_checkout`,
  la que usan el pago y la confirmación). Solo suman elementos con clases propias (`o_dcasa_plazo*`).
- `static/src/scss/plazo_entrega.scss`: estilos planos del pago (borde de 1 px, fondo dorado claro, texto azul marino con Poppins; sin
  sombras ni degradados).
- `plazo_en_correo(env)`: agrega el bloque a la plantilla de Odoo (que es `noupdate`), en todos los idiomas, solo si sigue
  como la dejó Odoo; se puede repetir. Corre al instalar (`data/plazo_entrega_data.xml`) y en la migración 19.0.1.25.0 (que NO escribe ningún plazo:
  los sitios que ya existían quedan vacíos hasta que la dueña lo ponga).
- Mi cuenta: `dcasa_mi_cuenta/models/mi_cuenta.py::_mc_plazo_entrega` y una línea en la plantilla del detalle.

## Pruebas

`website_dcasa/tests/test_plazo_entrega.py` (que de fábrica no hay plazo, el ajuste y el vacío, domicilio y retiro, las tres páginas por HTTP, la
lista por RPC, el correo renderizado, la migración, la marca y el contraste, y el celular a 360 y 390 px) y
`dcasa_mi_cuenta/tests/test_plazo_entrega.py` y `dcasa_abono_precio/tests/test_plazo_unico.py` (la fuente única con los días del abono).

## Cómo volver atrás

- Apagarlo sin tocar código: dejar vacío el ajuste «Plazo de entrega a domicilio».
- Quitarlo del todo: revertir el commit. El campo queda en la base sin uso (no estorba). El bloque que `plazo_en_correo` puso
  en la plantilla del correo llama a un método que ya no existiría: antes de revertir, quitar ese bloque (la parte entre
  `<t t-set="dcasa_plazo" …>` y `</t>` en *Ajustes › Técnico › Plantillas de correo › Sales: Order Confirmation*).

## Preguntas abiertas para la dueña

1. ¿Qué frase quiere decir al cliente (o cuántos días hábiles)? Hoy no se dice nada. Si usa un plazo, ¿cuenta desde que el
   cliente paga o desde que hace el pedido? La frase debe decirlo ella; el sistema no agrega nada.
2. ¿Quiere que el plazo salga también en el correo de «pago iniciado» de Odoo o en el de la factura? Hoy solo está en el
   correo de confirmación, que además no sale mientras ella no autorice los correos automáticos de Odoo.
