# Envío por provincia y empresa de mensajería (`dcasa_envio_zonas`)

Pedido del dueño (2026-12-23): cobrar el envío con las tarifas de su red de motorizados y choferes, compararlas con las de
Servientrega y recomendarle al cliente la más económica al pagar. **Apagado de fábrica y sin ninguna cifra**: subir el
código no cambia la tienda.

## Cómo funciona

- **Envíos › Tarifas por provincia** (Gerencia): una tarifa por provincia o por lugar para cada servicio
  (**Reparto propio**, **Mensajería a domicilio** y **Mensajería, retiro en agencia**). Con un lugar escrito, esa manda
  sobre la de la provincia. **«Pegar una lista»** carga muchas: un lugar por renglón, `Provincia; Lugar; Precio`. Un
  renglón malo y no se carga nada.
- **Estado de cada lugar**: «Se ofrece», «Por confirmar» o «Sin cobertura» (en la lista, al final del renglón: `; por
  confirmar` o `; sin cobertura`). Solo el primero le sale al cliente; los otros tampoco toman la tarifa de su provincia.
- **Qué lugar es**: primero el corregimiento del punto del mapa, luego la ciudad que escribió el cliente y por último el
  distrito del mapa. El campo Ciudad sugiere los lugares donde llega la mensajería. Si ninguno está en la lista y la
  provincia no tiene tarifa general, la mensajería no sale: no se adivina un precio.
- **Envíos › A dónde no vamos** (Gerencia, dueño 2026-12-31): una provincia, un lugar o todas las islas a donde no se entrega
  **con nadie**. Manda sobre cualquier tarifa, también si se vuelve a pegar la lista; se aplica en `_buscar`
  (`models/no_vamos.py`). Al actualizar, la lista nace con Darién, las comarcas a donde se llega por mar o río y las islas.
  «Isla …» queda fuera por el nombre; las que se escriben sin «Isla» (Contadora, Taboga) van una por una. Juan contesta
  `no_vamos` con su frase. Archivar una regla devuelve la entrega.
- **Días**: en la lista, después del precio (`; 3 días`). El cliente los ve junto a cada opción; vacío, no se le dice nada.
- **Ajustes › Tienda en línea › «Envío por provincia»**: el interruptor, el nombre de la empresa de mensajería y los topes de abajo.
- **Lo que paga el cliente** = tarifa − (lo que ya trae cada unidad × unidades del carrito), nunca menos de cero. Un
  regalo en $0 y un servicio no traen envío, un combo cuenta una vez y ninguna línea descuenta más de lo que se paga por ella.
- **En el paso de entrega** sale el precio de cada opción, la cuenta («Envío a …: $X. Tus productos ya traen $Y para el
  envío», o «El envío a … ya va en el precio de tus productos» si sale en cero) y la marca **«Recomendado: el más económico»** solo si una cuesta menos que la otra para el cliente.
- **La provincia** pasa a ser obligatoria en la dirección (Odoo no trae las de Panamá: se crean al cargar la primera lista
  o al encender). Apagado, el formulario no la enseña.
- **Sin tarifa** para la provincia: el reparto propio sigue «Por cotizar» y la mensajería no sale.
- **La mensajería se paga antes**, de fábrica. *Ajustes › Tienda en línea › «La mensajería cobra al entregar»* (apagado) permite
  contra entrega a domicilio. **No encenderlo hasta saber cuánto cobra la empresa por recaudar**: ese costo no se suma solo.
- **Cargo por gestión de la mensajería**: un ajuste, en $0 de fábrica. Se suma a la tarifa de la mensajería y el cliente lo
  ve dentro del precio del envío antes de pagar. El monto lo decide el dueño: **PENDIENTE.**
- **Si el pedido se ganó el envío gratis** (`sale.order._dcasa_envio_gratis_activo`), lo cumple el reparto propio; la
  mensajería sigue con su precio.
- **No rige** con «Envío gratis en todo Panamá» ni con «Las dos entregas de la tienda web» encendidas, ni en pedidos
  hechos a mano. Donde rige, la tabla de lugares de la calculadora no se usa en la web.
- **Seguridad:** si alguien cambia la dirección y abre el pago sin pasar por el paso de entrega, el servidor no deja
  pagar con el envío viejo (`_check_cart_is_ready_to_be_paid`).

## Quién lleva qué, y cuándo se paga (propuesta aprobada el 2026-12-23)

Todo son ajustes y **todo sube apagado**. Lo aprobado y dónde se pone:

| Regla | Dónde |
|---|---|
| El cliente nunca paga diferencia sobre el precio con envío incluido | *Ajustes › Tienda en línea*, «El cliente no paga ninguna diferencia» (encendido de fábrica dentro del envío por provincia) |
| A dónde llega el motorizado | La lista del **Reparto propio**: un lugar «Sin cobertura» o «Por confirmar» no lo ofrece |
| La ciudad se junta: 8 paquetes o 1 día | «Se juntan paquetes para ir» en la tarifa (`; por viaje` en la lista); el mínimo y las horas, en Ajustes |
| Donde llegan los dos, el motorizado viene marcado | Solo, cuando los dos le cuestan lo mismo al cliente |
| Pago al motorizado por paquete | «Pago al motorizado» en la tarifa (`; pago 0.00` en la lista) y «Si fue y no pudo entregar», en Ajustes |
| Abono por el total de la compra | **Sitio web › Configuración › Abono mínimo por precio**: «Por el total de la compra» y «Poner los tramos aprobados» |
| Pagar al recibir, solo con abono | La misma pantalla, apagado de fábrica |

- **El resto del abono**: con el motorizado, al recibir. Con la mensajería, **antes de que salga**: Gerencia no puede aprobar
  la guía ni bodega validar la salida mientras falte cobrar. El cliente lo paga con el botón «Pagar lo que falta» de su pedido.
- **Envíos › Viaje a la ciudad**: lo que espera viaje, cuántos paquetes hay y desde cuándo. Al juntarse, o al pasar el plazo,
  le avisa una vez a Gerencia. **Nada cambia de empresa solo**: Gerencia pulsa «Pasar a la mensajería», y no la deja si
  falta cobrar o si ya lo tiene un chofer. El precio del cliente no cambia.
- **Envíos › Pago a los motorizados**: un renglón por paquete entregado (no por unidad) y por cada visita sin entregar. Los
  renglones no se editan ni se borran; si se deshace una entrega sale uno en contra. «Marcar pagado» anota quién y cuándo:
  **no mueve dinero ni hace asientos**.
- Un lugar **a donde no llega ninguno** no se ofrece solo: el cliente ve que le escriba a la tienda.

**Sin decidir:** qué pasa con el abono si el cliente no recibe. La pantalla del abono tiene dónde anotarlo y sale en la nota al
anular; **nada se devuelve ni se retiene solo**.

**Los montos no van aquí** (repositorio público): la lista del reparto propio y las de la mensajería están en la biblioteca del
proyecto, en `envios/`.

## Nadie paga sin su envío (2026-12-29)

* **La regla** (`models/cobro.py`): una compra web que se entrega no se paga, con ninguna forma de pago, sin un envío con
  precio (o gratis). Se cierra en la página de pago, al tocar «Pagar» y al crear cualquier pago (Yappy, Tilopay,
  transferencia, contra entrega, abono, enlace de pago, Mi cuenta). Tampoco se puede firmar.
* **Un lugar sin tarifa** ya no queda «Por cotizar» en $0: no se ofrece, y se le dice que revise la dirección o escriba.
* **«No cobrar sin envío»** (Ajustes › Tienda en línea) se enciende solo con el envío por provincia y se queda encendido si este
  se apaga: con el envío por provincia apagado, nadie puede pagar una entrega a domicilio sin precio.
* **No toca**: lo ya confirmado (el saldo de un abono), el envío que puso una persona (`dcasa_envio_a_mano`, también en $0), el que calculó el chat y los pedidos
  que solo llevan servicios. Un producto de tipo «Servicio» no pide envío.
* **Lo que no ve**: el precio sale de la provincia y el lugar que el cliente escribe, no del punto del mapa. Donde hay una
  tarifa para toda la provincia, un lugar que no está en la lista paga esa.

## Juan y su enlace de pago (2026-12-31)

`models/chat.py`. Con el envío por provincia encendido, Juan contesta cuánto sale el envío con **esta** tabla (si ya va en el
precio, lo dice) y no pasa a una persona. Si no está claro en qué provincia queda, lo pregunta. En su enlace de pago, al marcar la
casa se pone solo quien lo lleva (el más barato para el cliente; al mismo precio, el reparto propio) y puede pagar. Si después
cambia la tarifa o la casa, no paga con el envío viejo. El retiro en agencia no se ofrece ahí. Donde no hay tarifa, lo atiende
una persona. Las ventas hechas a mano no cambian. **Apagado, quien marca su casa en ese enlace no puede pagar** hasta que una
persona le ponga el envío.

## Para encenderlo

1. *Ajustes › Tienda en línea*: el nombre de la empresa de mensajería y «Si fue y no pudo entregar».
2. **Envíos › Tarifas por provincia › Pegar una lista**: reparto propio, mensajería a domicilio y retiro en agencia.
3. **Envíos › Envío incluido o aparte**: anotar cuánto del precio de cada producto es envío. **Sin esto el cliente paga la
   tarifa completa encima del precio.**
4. **Sitio web › Configuración › Abono mínimo por precio**: poner los tramos aprobados y encender. Pide las **condiciones del abono** escritas por el dueño
   (sin ellas no sale el botón) y los días para despachar.
5. Encender «Pagar al recibir solo con abono», y al final el envío por provincia. Hacer una compra de prueba en cada zona.

**Por Brian o el MCP** (Gerencia, nunca un agente de IA), sin pasar las cifras por el repositorio:
`ver_envio_por_provincia` (cómo está y quién llega a un lugar), `cargar_tarifas_de_envio` (los pasos de «Pegar una lista», en
partes de hasta 10,000 letras; se niega si ya está encendido), `ajustar_envio_por_provincia` (la hora de corte, el pago si no se pudo entregar y las
condiciones del abono; no enciende nada) y `encender_envio_por_provincia` (el resto de los pasos 1, 3, 4 y 5, en uno). Las dos
últimas quedan por confirmar por una persona. Con `encendido=false` lo apaga.

**Hora de corte** (`dcasa_zonas_corte`, dueño, 2026-12-26: 3 p. m.): donde el motorizado sale sin esperar viaje, el cliente lee que
pagando antes puede llegarle el mismo día y después, al siguiente, y que los feriados pueden atrasarlo. En 0 no dice nada.

**Sin una forma de pagar por adelantado encendida no se enciende**: lo que va por la mensajería no se cobra al recibir.

## El chat de la tienda web

- Lee estas mismas tarifas, por escrito («San Miguelito») y con «Usar mi ubicación» (`controllers/juan.py`: del punto salen la
  provincia, el distrito y el corregimiento; las coordenadas no siguen ni se guardan).
- La página manda lo que lleva el carrito (o el producto que se mira) y el envío sale de la misma cuenta del carrito.
- Sin producto dice «ya va incluido en el precio». Si hasta 3 productos a la venta no lo traen anotado, los nombra («menos
  en: …»); si son más, pregunta cuál quiere.
- Donde no hay tarifa sigue como antes (la calculadora o una vendedora).

## Lo que NO cambia todavía

- La tarifa no sube con el peso ni con el valor del pedido. El cotizador de Servientrega sí sube con los dos (el valor
  declarado parece sumar 1% más ITBMS): un pedido grande o caro le cuesta a la tienda un poco más que lo que dice la lista.

## Los precios y el envío (revisado el 2026-12-23)

- En el Excel del dueño, los 159 productos con precio traen la misma suma de envío por dentro. La tienda vende con
  el precio con flete: cobrar el envío completo aparte lo cobraría dos veces.
- La diferencia la pone siempre la tienda (dueño, 2026-12-23).

## Envío incluido o aparte (interruptor)

Pedido del dueño (2026-12-23). **Envíos › Envío incluido o aparte** (Gerencia):

1. **Anotar** cuánto del precio de cada producto es envío (`dcasa_envio_parte`). No cambia precios. Sin anotar, el producto no
   descuenta nada del envío.
2. **Pasar a envío aparte**: le resta esa parte al precio que el producto tenga ese día y la guarda (`dcasa_envio_quitado`). El
   cliente paga la tarifa de quien escoja. **Volver a envío incluido** suma exactamente lo que se quitó.

- Repetirlo no resta ni suma dos veces, y un precio cambiado en el medio se respeta.
- Los pedidos hechos y las cotizaciones a mano no cambian (cada línea guarda el envío que traía: `sale.order.line.dcasa_envio_parte`).
  Los carritos abiertos de la tienda se ponen al día.
- **No se mueven** los productos con otro precio puesto a mano (campaña, par, combo, lista fija): la pantalla los nombra. El
  cliente paga lo correcto igual, porque el descuento va por producto.
- **Cuidado:** mientras rige «aparte», quien escriba o importe un precio lo escribe **sin** el envío.
- El precio cambia en todo el sistema (web, Juan, catálogo de Meta), no solo en la tienda.

**Diferencia que pone la tienda**, si se apaga «El cliente no paga ninguna diferencia» (solo con el envío incluido): si la tarifa pasa lo que trae el precio por el tope o menos, y a la
compra le queda el margen mínimo, el cliente no la paga. Hay un tope para la mensajería y otro para el reparto propio (2 y 2), y
el margen es 30%: cifras del dueño, que se cambian en Ajustes. Margen = (vendido − costo de los productos − envío completo) ÷ vendido, sin
ITBMS. **No cuenta** publicidad, empaque ni devoluciones. Un producto sin costo anotado no cuenta: el cliente paga la diferencia.

## Las tarifas de Servientrega (Excel del dueño, 2026-12-23)

Las cifras **no van en este repositorio**, que es público: están en la biblioteca del proyecto, en `envios/`, como listas
listas para «Pegar una lista» (una por origen y por servicio). Lo que hay que saber antes de cargarlas:

- **Hoy todo sale de Colón** (dueño, 2026-12-23), que es el origen de fábrica. Se cargan las listas de los dos orígenes y
  *Ajustes › Tienda en línea › «De dónde salen los paquetes»* escoge cuál rige; la otra se queda guardada.
- Los lugares que solo dan precio desde Colón, y los retiros donde el panel no enseña una agencia propia, van «Por
  confirmar». Se pasan a «Se ofrece» al confirmarlos con Servientrega.
- El cotizador no cotiza el recaudo, aunque el panel sí lo tiene («Valor a Recaudar» en la guía): falta saber cuánto cuesta.
- La lista de Servientrega va por corregimiento o lugar, no por distrito.

## Un solo responsable por pedido, y nada sin aprobar

Pedido del dueño (2026-12-23): que no se traspapele un envío sin autorizar y que cada uno lo haga uno solo.

- **«Quién lo lleva»** sale en el pedido y en la entrega; lo dice el método de entrega.
- Lo de la mensajería **no se le ofrece ni se le asigna a un chofer** (`dcasa_choferes.por_mensajeria`), y lo que ya tiene
  un chofer no se aprueba para la mensajería.
- **Envíos › Envíos por mensajería**: Gerencia pulsa **Aprobar**; queda quién y cuándo. Sin eso no entra al archivo de
  guías, no se le escribe una guía y la salida no se valida.
- Aprobado, el método de entrega no cambia hasta que Gerencia **quite la aprobación** (no se puede si ya tiene guía).

## Las guías, sin servicio web

1. **Archivo de guías**: arma el CSV de «Guias por base de datos» (28 columnas, separado por punto y coma) con lo
   aprobado. Una entrega sale en un solo archivo. Una persona revisa peso y medidas y lo sube al panel.
2. No van en el archivo: los retiros en agencia (la plantilla no tiene columna para la agencia) y los pedidos que salen en
   varias entregas. Esas guías se hacen a mano.
3. **Revisar las guías**: se pega `Guía; Pedido` del panel. Anota las que cuadran y dice cuáles **no son de ningún pedido** y
   qué aprobados **siguen sin guía**. El filtro «Aprobados sin guía» enseña lo mismo a diario.
4. Nadie entra al panel con el usuario del dueño: no hay robot.

**Visto en el panel (2026-12-31):** las 28 columnas coinciden en nombre y orden; el último título lleva un punto de ejemplo y va tal
cual. PROVINCIA y CORREGIMIENTO tienen que ser iguales a los de `matriz_destinos.xlsx`, no a los de la plantilla: falta comparar
nuestros lugares con ese archivo. Cobra como mínimo 3 kg.

**Por probar con una guía real:** que el panel acepte el archivo, si exige DISTRITO y qué espera en RECAUDAR cuando es cero.
Para leer solo el «Informe General» falta un ejemplo de ese archivo: sus columnas no se inventan.

## Las agencias

**Envíos › Agencias de la mensajería** (Gerencia), cargadas desde un Excel que está en la biblioteca del proyecto, no aquí.
Solo «Se muestra» le sale al cliente, y pide dirección y teléfono. Un agente autorizado no acepta recaudo. El retiro se ofrece
donde hay alguna agencia que se muestre; con varias, el cliente escoge cuál. Siempre marca la casilla «Entiendo que … NO lo
lleva a mi casa: lo retiro yo en su agencia»: sin la agencia y la casilla no se paga.

## Ventas y envíos por separado (números internos)

**Envíos › Ventas y envíos por separado** (contabilidad y Gerencia), por pedido y sin ITBMS: venta de producto, envío incluido en
el precio, envío cobrado aparte, costo real (lo escribe contabilidad) y lo que queda del envío. La parte incluida se guarda
al confirmar el pedido. **No toca la factura ni los libros.** Lo contable sigue en `dcasa_envios` («Ajustes de envíos por pagar»), con la
cuenta vacía: solo separa la línea de envío que se cobra aparte, no la parte que va dentro del precio. La cuenta y el ITBMS los
define la contadora.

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
