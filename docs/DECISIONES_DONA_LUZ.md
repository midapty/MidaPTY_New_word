# Decisiones para Doña Luz

Guía para el asesor del negocio. Cada decisión está escrita para plantearla a Doña Luz con palabras sencillas, una por una. La propuesta está en forma de «qué te parece si…» con su razón y su alternativa. Al final hay un orden sugerido para la reunión (30 a 40 minutos) y una tabla resumen.

Fecha de preparación: 2026-12-13. Base: rama `integracion/ola2` de MidaPTY.

## Cómo usar este documento

- Son **85 decisiones**, agrupadas por tema. Dentro de cada tema van primero las que **bloquean abrir la tienda**.
- Cada decisión tiene: la pregunta, por qué importa, la propuesta (con razón y alternativa), quién más debe opinar y qué pasa en el sistema.
- «Propuesta, cámbialo si quieres» marca un valor de arranque razonable: no es una cifra de la dueña ni una regla del sistema. Nada se enciende solo.
- **Nada de lo legal, fiscal o contable se decide aquí.** Esas preguntas llevan la propuesta de qué pedirle a la abogada o a la contadora que revise. Este documento no afirma qué exige la ley.
- El sistema no trae cifras de MidaPTY: todo lo que depende de ella nace vacío o apagado, y no se inventa.
- Las rutas de «En el sistema» son del panel (menús) o, cuando se dice «el equipo técnico», un cambio chico que se pide aparte.

### Cómo leer cada campo

- **Quién más opina**: abogada, contadora u otra persona. Si dice «Nadie más», Doña Luz decide sola.
- **Bloquea abrir**: Sí = sin esto no se debe abrir al público. «Solo el abono» = la tienda abre con pago completo, pero no se ofrece abono hasta decidirlo.

---

## Dinero y abono

### 1. El envío va en el saldo, y se fija antes del abono

**La pregunta.** ¿El costo del envío se paga con el abono o con el saldo? Y si el envío se cotiza después de que el cliente abonó, ¿qué hacemos?

**Por qué importa.** Si el envío cambia después del abono, el saldo cambia y el cliente vio otra cifra. Si el total baja de lo abonado, hay que devolver la diferencia.

**Propuesta.** Qué te parece si el envío va en el saldo (se cobra al recibir) y el costo del envío se fija ANTES de pedir el abono, para que el saldo sea final. Si aun así cambia, avisamos al cliente antes de que salga. Razón: el cliente nunca se sorprende en la puerta.

**Alternativa.** Dejar el envío «por cotizar» y avisar después. Es lo que pasa hoy («te cotizamos por WhatsApp») y frena la compra por impulso.

**Quién más opina.** Contadora (ITBMS del envío, ver decisión propia).

**Qué pasa en el sistema.** Depende de tener tarifas de envío cargadas (ver «Tarifas de envío»). Sin tarifa, el envío queda «por cotizar».

**Bloquea abrir.** Sí (para abrir con abono)

### 2. Cuánto espera un pedido sin confirmar, y tope para pagar al recibir

**La pregunta.** ¿En cuántos días se anula solo un pedido que nadie confirmó? ¿Y hasta cuántos dólares dejamos que alguien pague al recibir?

**Por qué importa.** Un pedido sin confirmar aparta mercancía que otra persona podría comprar. Hoy los dos están vacíos (sin tope y sin vencimiento).

**Propuesta.** Qué te parece si arrancamos con 2 días para confirmar y un tope de $100 para pagar al recibir (propuesta, cámbialo si quieres). Razón: dos días da tiempo de llamar al cliente sin dejar mercancía parada; $100 cubre los artículos de $25 a $70 de los ejemplos con algo de margen para un pedido de dos cosas y limita la pérdida si el cliente no recibe.

**Alternativa.** Un día y tope $50 (más estricto), o sin tope los primeros días para no frenar ventas.

**Quién más opina.** Contadora (si le preocupa el efectivo que andan cargando los choferes).

**Qué pasa en el sistema.** Ajustes › Tienda en línea › «Pago contra entrega»: campos «Monto máximo» y «Días para confirmar». Hay otro ajuste, «Apartados de la tienda» (días que se guarda un pedido sin cobrar).

**Bloquea abrir.** Sí (se recomienda fijarlos antes de abrir abonos o contra entrega)

### 3. Cuentas reales de Yappy y Tilopay (y qué pagos manuales se apagan)

**La pregunta.** ¿Ya tienes las cuentas de Yappy Comercial y de Tilopay? ¿Qué otras formas de pago quieres ofrecer?

**Por qué importa.** Sin cuentas, no se puede cobrar con tarjeta ni Yappy. Hoy el pago en el sitio ofrece Yappy, «Pago en la tienda» y «Pago contra entrega», pero no tarjeta. Además, el abono sin pasarela lista deja al cliente sin camino (sale «No hay métodos de pago disponibles»).

**Propuesta.** Qué te parece si abrimos solo con lo que ya tiene cuenta real y probada (Tilopay para tarjeta y Yappy Comercial), dejando apagados la transferencia y el Yappy manual hasta que haya cuenta. Razón: nada de «paga y avísanos» sin forma de comprobar. Antes de abrir hacemos una compra de ensayo tuya con dinero real. Nunca nos mandes las claves por chat: se cargan por un formulario seguro.

**Alternativa.** Abrir también con transferencia y Yappy manual; requiere que alguien confirme cada pago a mano.

**Quién más opina.** Contadora (en qué cuenta entra cada medio y cómo se concilia: el pago de Yappy queda «en proceso» hasta conciliar el extracto).

**Qué pasa en el sistema.** Sitio web › Pagos › Proveedores de pago (encender/apagar). El interruptor de pagos manuales está en la configuración de despliegue (DCASA_PAGOS_MANUALES): lo cambia el equipo técnico. Las claves van aparte (docs/PASO_A_PASO_CLAVES.md).

**Bloquea abrir.** Sí

### 4. Los tramos del abono mínimo

**La pregunta.** ¿Cuánto tiene que abonar como mínimo un cliente, según el precio del artículo? Por ejemplo: «si cuesta entre tanto y tanto, el abono mínimo es tanto».

**Por qué importa.** Es la mitad del modelo de MidaPTY (pagar completo o reservar con abono). Mientras la tabla esté vacía, el sistema no ofrece abono: solo pago completo. El sistema no trae ninguna cifra a propósito: las pones tú.

**Propuesta.** Qué te parece si arrancamos con los dos ejemplos que dio el dueño del proyecto, ordenados para que no se pisen: artículos de $25 hasta menos de $50 abonan como mínimo $10, y artículos de $50 hasta $70 abonan como mínimo $15. Razón: son los únicos números que tenemos y dan un abono de entre 20 % y 30 % del precio, fácil de explicar. OJO: los ejemplos originales se solapan («$25–$50 → ~$10» y «$25–$70 → ~$15» empiezan los dos en $25) y son solo ejemplos. Tú confirmas los tramos reales y la cifra de cada uno. Regla de borde propuesta: el precio exacto de $50.00 cae en el tramo de arriba («desde» incluido, «hasta» excluido).

**Alternativa.** Que pongas tus propios tramos (más o menos tramos, otros montos). También puedes dejar la tabla vacía y abrir solo con pago completo; el abono se enciende después.

**Quién más opina.** Ninguna persona externa. Conviene que tengas a mano tu margen por producto (ver decisión «Costo de cada producto») para que el abono no te deje sin ganancia.

**Qué pasa en el sistema.** Sitio web › Configuración › «Abono mínimo por precio» (solo Gerencia). Tabla con «Agregar rango». Se ve el historial en «Historial del abono mínimo» y hay botón «Volver a sin abono». Un precio que no cae en ningún tramo se paga completo (no hay abono).

**Bloquea abrir.** Parcial: sin tramos la tienda abre, pero solo con pago completo.

### 5. Cómo se calcula el abono de un carrito con varias cosas

**La pregunta.** Si el cliente lleva varios artículos y uno es barato (menos de $25, que no tiene tramo), ¿cómo se junta el abono?

**Por qué importa.** El cliente tiene que entender en una frase cuánto paga hoy. Y no queremos que se «escape» un artículo barato sin pagar.

**Propuesta.** Qué te parece si el abono del pedido es la suma de los abonos de cada artículo según su tramo, y lo que no tiene tramo (lo barato) se paga completo dentro del abono. Se lo decimos así: «lo barato va completo». Razón: es simple y nunca queda un artículo sin pagar.

**Alternativa.** «Si algo del carrito no tiene tramo, no hay abono para todo el carrito». Es más simple, pero pierdes ventas de carritos mixtos.

**Quién más opina.** Nadie más. (La contadora lo verá cuando revise el abono: ver «ITBMS del abono».)

**Qué pasa en el sistema.** No hay ajuste: se escribe en el diseño del cálculo. Si prefieres la alternativa, es un cambio chico que pide el equipo técnico.

**Bloquea abrir.** Parcial: define cómo se ve el abono en el carrito.

### 6. Cupones, puntos y combos: ¿cambian el abono?

**La pregunta.** Si el cliente usa un cupón o paga con puntos, ¿el abono baja o se queda igual? ¿Y los combos cuentan como un solo artículo o como varios?

**Por qué importa.** Si no lo definimos, un cliente podría combinar promociones para caer en un tramo más barato.

**Propuesta.** Qué te parece si el abono se calcula con lo que el cliente realmente paga por cada artículo (ya con la oferta) y los cupones y puntos NO cambian el abono: bajan el saldo que se cobra al recibir. Los combos se miran por el precio del combo si el sistema lo trae como una sola línea. Razón: protege tu abono. Los combos reales hay que probarlos con uno de verdad (no está probado).

**Alternativa.** Que los cupones y puntos sí bajen el abono (el cliente paga menos hoy).

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Es una regla del cálculo, no un ajuste. Si cambias de idea, lo pide el equipo técnico.

**Bloquea abrir.** No

### 7. Cómo paga el cliente el saldo

**La pregunta.** Después del abono, ¿el cliente paga el resto cuando llega el motorizado, o por internet antes de que salga el pedido?

**Por qué importa.** Define el trabajo del motorizado y el riesgo de pedidos que nadie recibe.

**Propuesta.** Qué te parece si al inicio el saldo se paga SOLO al recibir (efectivo, y Yappy o tarjeta cuando esté listo). Razón: es lo que describe el modelo de negocio y evita dos cobros por internet. Hoy el motorizado cobra el saldo en efectivo con «Anoté el efectivo»; cobrar el saldo con Yappy o tarjeta desde el QR todavía no está construido y exige probar con cuentas reales. El pago del saldo por internet antes de despachar queda para una segunda etapa.

**Alternativa.** Que el cliente pueda elegir. Trae más reglas (vencimientos, recordatorios, qué hacer si no completa).

**Quién más opina.** Contadora (cómo queda registrado el pago) y quien lleve Yappy/Tilopay.

**Qué pasa en el sistema.** Ya queda así de fábrica. Para cobrar el saldo con Yappy/tarjeta hay que pedir ese trabajo al equipo técnico (cambia los dos módulos de pago).

**Bloquea abrir.** No (arranca con efectivo)

### 8. Dónde sí vale el abono: domicilio y ofertas

**La pregunta.** ¿El abono es solo para entrega a domicilio o también para retiro? ¿Se puede abonar un artículo que está en oferta?

**Por qué importa.** MidaPTY vive de ofertas. Si el abono no vale en ofertas, casi no se usa.

**Propuesta.** Qué te parece si el abono vale solo en entrega a domicilio y SÍ en artículos en oferta. Razón: el saldo se cobra con el motorizado y la tienda es de ofertas. Alternativa a revisar contigo: si tienes tienda física (ver «Tienda física»), el retiro podría tener su propia regla.

**Alternativa.** Abono también en retiro; o abono solo en precio normal.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Regla del cálculo (hoy la tabla ya mira el precio pagado, con la oferta incluida). Cambiarla lo pide el equipo técnico.

**Bloquea abrir.** No

### 9. Cuántos abonos abiertos puede tener un cliente

**La pregunta.** ¿Ponemos un límite de abonos abiertos por cliente o por día?

**Por qué importa.** Protege de tarjetas robadas y de apartar mucha mercancía con poco dinero.

**Propuesta.** Qué te parece si arrancamos con máximo 2 abonos abiertos por cliente a la vez (propuesta, cámbialo si quieres). Razón: un cliente de verdad rara vez necesita más, y limita pérdidas si algo sale mal.

**Alternativa.** Sin límite al inicio y mirar cómo se comporta la gente la primera semana.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Hoy NO existe este ajuste en el sistema (solo existe el tope del pago contra entrega). Si lo quieres, hay que pedirlo al equipo técnico.

**Bloquea abrir.** No

### 10. Quién confirma los pedidos con abono o contra entrega, y cuándo

**La pregunta.** ¿Quién llama o escribe al cliente para confirmar el pedido, y en cuánto tiempo?

**Por qué importa.** Un pedido «por confirmar» no sale hasta que una persona lo confirma. Si nadie lo hace, se vence.

**Propuesta.** Qué te parece si lo confirman Caja o Gerencia, el mismo día. Razón: son quienes ya manejan el dinero y se quita carga a las vendedoras.

**Alternativa.** Que también lo hagan las vendedoras (más manos, menos control).

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo hace el botón «Confirmar contra entrega» del pedido; el permiso por rol se cambia con el equipo técnico (ver docs/PERMISOS.md).

**Bloquea abrir.** No

### 11. Cuántos días tarda en salir un pedido (lo que le decimos al cliente)

**La pregunta.** ¿En cuántos días hábiles sale el pedido después de pagar? ¿Se cuenta desde el abono o desde que está todo pagado?

**Por qué importa.** El cliente ve esa frase en el carrito, el pago, la confirmación y Mi cuenta. Si es falsa, genera reclamos. Por eso el sistema NO trae ninguna cifra: si no la dices, no promete nada.

**Propuesta.** Qué te parece si empiezas con una promesa que sí puedas cumplir siempre (por ejemplo «2 días hábiles», propuesta, cámbialo si quieres) y que cuente desde que el cliente paga el abono. Razón: con saldo contra entrega, el pedido sale cuando entra el abono. Mejor prometer poco y cumplir.

**Alternativa.** Escribir tu propio texto libre («Tu pedido sale en 1 a 2 días…»); el texto libre tiene prioridad sobre el número.

**Quién más opina.** Quien maneje la bodega (que de verdad lo pueda cumplir).

**Qué pasa en el sistema.** Dos lugares, una sola frase en todas partes: Sitio web › Configuración › Ajustes › «Plazo de entrega a domicilio» (texto libre) o el número «Días hábiles para despachar» (de 1 a 60). Vacío = no se dice nada.

**Bloquea abrir.** No bloquea, pero conviene antes de abrir

### 12. Cómo se llaman los botones del cliente

**La pregunta.** ¿Cómo quieres que se llamen los botones: «Reservar con abono» y «Pagar todo hoy»?

**Por qué importa.** Es lo primero que lee el cliente al pagar. Palabras como «crédito» o «cuotas» pueden confundir: un abono no es un crédito.

**Propuesta.** Qué te parece si usamos «Reservar con abono» y «Pagar todo hoy». Razón: dice claramente qué pasa con el dinero.

**Alternativa.** «Pago anticipado» o «Apartar».

**Quién más opina.** Abogada (que el nombre no prometa más de lo que dice la política del abono).

**Qué pasa en el sistema.** Es un texto de la tienda; lo cambia el equipo técnico.

**Bloquea abrir.** No

---

## Envío y choferes

### 13. Zonas, tarifas de envío y desde dónde sale el pedido

**La pregunta.** ¿A qué zonas entregas, cuánto cobras por cada una y desde qué lugar salen los pedidos?

**Por qué importa.** Hoy la tienda dice «Entrega a domicilio: te cotizamos por WhatsApp». El cliente no sabe cuánto paga y frena la compra por impulso. El sistema trae el punto de salida y las tarifas VACÍOS (a propósito).

**Propuesta.** Qué te parece si armamos una tabla corta de zonas con precio fijo (por ejemplo 3 o 4 zonas) en lugar de cotizar uno por uno. Razón: el cliente ve el costo al pagar. Tú nos das las zonas, el precio de cada una y la dirección de tu bodega; Gerencia aprueba la tarifa.

**Alternativa.** Seguir cotizando por WhatsApp pedido por pedido (más lento y se pierden ventas).

**Quién más opina.** Contadora (ITBMS del envío) y los choferes (que la tarifa tenga sentido para ellos).

**Qué pasa en el sistema.** Envíos › Tarifa (zonas y calculadora) y «Punto de salida». Las zonas también salen en la portada y en Contacto: Sitio web › Configuración › Ajustes › «Zonas de entrega» (texto tuyo; vacío = no se dice nada).

**Bloquea abrir.** Sí

### 14. La dirección: ¿«Escribir» o «Mapa» primero?

**La pregunta.** Cuando el cliente pone su dirección, ¿qué opción aparece marcada de entrada: escribirla o marcarla en el mapa?

**Por qué importa.** Hoy sale «Mapa» marcado. Si el cliente no toca «Mi ubicación» y prefiere escribir, el botón dice «Toca Mi ubicación o busca tu barriada» y se queda trabado. Además, el mosaico «Mapa» se ve en blanco por un error de color (se arregla aparte).

**Propuesta.** Qué te parece si la opción marcada de entrada es «Escribir». Razón: no frena a nadie, y quien quiera usa «Mi ubicación». El mapa es muy útil para el motorizado, así que seguimos invitando a marcar la casa en la confirmación.

**Alternativa.** Dejar «Mapa» primero y arreglar el color.

**Quién más opina.** Nadie más (lo prueba el equipo técnico en celular).

**Qué pasa en el sistema.** No es un ajuste: es un cambio de código chico en el pago (módulo de ubicación). Lo pides y se hace.

**Bloquea abrir.** Sí (es un estorbo real al pagar)

### 15. «Entrega a domicilio» ya marcada

**La pregunta.** ¿Dejamos «Entrega a domicilio» como opción marcada de entrada en vez de «Retiro en tienda»?

**Por qué importa.** Hoy sale marcado «Retiro en tienda», aunque el pie de la tienda dice «Venta 100 % en línea con entrega a domicilio». Quien compra rápido puede elegir mal.

**Propuesta.** Qué te parece si «Entrega a domicilio» sale marcada de entrada. Razón: es tu modelo de negocio. Si no tienes tienda física (ver «Tienda física»), el retiro ni siquiera debería aparecer.

**Alternativa.** Dejar «Retiro» primero si tienes un local donde la gente retira.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Cambio de código chico; si dices «sin tienda física» el retiro se esconde con DCASA_TIENDA_FISICA=0 (configuración de despliegue).

**Bloquea abrir.** Sí (es un estorbo real al pagar)

### 16. Cuándo el motorizado entrega: solo con PAGADO o también con «Caja confirmó»

**La pregunta.** ¿El motorizado entrega solo cuando su pantalla dice PAGADO, o también si Caja le confirma por teléfono que ya pagaron?

**Por qué importa.** Si basta con una llamada, alguien puede entregar sin que el dinero haya entrado de verdad.

**Propuesta.** Qué te parece si el motorizado entrega solo cuando su pantalla dice PAGADO (lo confirma el sistema con la pasarela, no la palabra de nadie). Razón: es lo que más protege tu dinero. Para el efectivo, el motorizado anota «Anoté el efectivo» y Caja lo registra en el libro.

**Alternativa.** Aceptar también «Caja confirmó por teléfono». Es más cómodo pero deja un hueco de confianza.

**Quién más opina.** Contadora (quien concilia).

**Qué pasa en el sistema.** Es la regla del cobro del motorizado (módulo de cobro en la puerta). Cambiarla la pide el equipo técnico.

**Bloquea abrir.** Sí

### 17. Cuánto se le paga al motorizado, y qué pasa con el envío gratis

**La pregunta.** ¿Cuánto le pagas al motorizado por cada entrega? ¿Y cuando el envío es gratis para el cliente, igual le pagas el viaje? ¿Lo que cobró el cliente por el envío manda sobre la tarifa del motorizado, o no?

**Por qué importa.** Si el envío es gratis para el cliente, el motorizado no cobra nada al cliente por ese viaje. Si igual le pagas, es un gasto tuyo. Hoy la tarifa por entrega del chofer es solo referencia y el sistema avisa si no coincide con lo que pagó el cliente.

**Propuesta.** Qué te parece si fijamos una tarifa por entrega para el motorizado (la dices tú) que se le paga SIEMPRE, también con envío gratis, y se registra como gasto. Razón: el motorizado trabaja igual. La tarifa del motorizado sería la que manda, y lo que cobraste de envío al cliente es otra cosa (un ingreso que se anota aparte).

**Alternativa.** Pagarle exactamente lo que el cliente pagó de envío (con envío gratis, $0).

**Quién más opina.** Contadora (el gasto y su cuenta) y, si son empleados, quien lleve lo laboral.

**Qué pasa en el sistema.** Hoy se registra a mano como factura de proveedor con una cuenta de gasto; no se construyó nada automático hasta que tú decidas la cifra. Envíos › «Envíos por pagar» y «Cuenta por chofer». Hay que pedir el ajuste al equipo técnico.

**Bloquea abrir.** Sí (sin esto el envío gratis no cuadra)

### 18. Envío gratis: desde cuánto

**La pregunta.** ¿Desde qué monto de compra el envío es gratis? ¿O no quieres envío gratis?

**Por qué importa.** Es el gancho típico de las tiendas de impulso: una barra que dice «te faltan $X para envío gratis». El sistema solo la muestra si hay una cifra guardada; no inventa ninguna.

**Propuesta.** Qué te parece si empezamos con envío gratis desde $50 (propuesta, cámbialo si quieres). Razón: los ejemplos de artículos andan entre $25 y $70, así que $50 invita a sumar un artículo más sin regalar el envío en compras chicas. Ojo: si el envío es gratis, el motorizado igual tiene que cobrar: ver «Pago al motorizado».

**Alternativa.** $40 (más alcanzable) o $60 (más protegido). O sin envío gratis y usar descuentos.

**Quién más opina.** Contadora (el envío gratis es un gasto tuyo; ver «Cuenta del envío por pagar»).

**Qué pasa en el sistema.** Promoción de envío del mes (menú Envíos › «Promoción de envío») y, para la barra de progreso, el campo «Envío gratis desde» de la Tienda de impulso (Sitio web › Configuración › Tienda de impulso).

**Bloquea abrir.** No

### 19. Saber qué persona cobró en la puerta

**La pregunta.** Si una empresa de reparto tiene varios motorizados, ¿quieres saber exactamente quién cobró cada pedido?

**Por qué importa.** Para cuadrar el efectivo y saber a quién preguntarle si falta dinero.

**Propuesta.** Qué te parece si cada motorizado tiene su propio enlace y su propio PIN (ya está así: al dar de alta un chofer se le crea todo). Razón: queda anotado quién cobró y cuándo, y si un celular se pierde cortas solo ese enlace.

**Alternativa.** Un solo enlace por empresa de reparto (más simple, pero no se sabe quién fue).

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Envíos › Choferes › «Nuevo chofer»: genera PIN temporal, enlace, código QR y botón de WhatsApp.

**Bloquea abrir.** No

### 20. Al liquidar al motorizado, ¿se cobra sola la factura del cliente?

**La pregunta.** Cuando le haces la cuenta al motorizado (efectivo que entrega y lo que se le debe), ¿el sistema debe marcar también como cobrada la factura del cliente?

**Por qué importa.** Cobrar la factura dispara los puntos y las comisiones. Es cómodo, pero hay que estar segura de que el efectivo de verdad llegó.

**Propuesta.** Qué te parece si SÍ se cobra sola al liquidar (la opción ya viene encendida), porque la liquidación solo la hacen Contabilidad o Gerencia y deja un comprobante que no se edita ni se borra. Razón: menos trabajo manual y cuadra con el libro del efectivo.

**Alternativa.** Apagarlo y que Caja cobre cada factura a mano.

**Quién más opina.** Contadora.

**Qué pasa en el sistema.** Envíos › «Ajustes de los choferes», casilla «Cobrar la factura al liquidar».

**Bloquea abrir.** No

### 21. Avisos de choferes y límites de intentos

**La pregunta.** ¿Cuánto tiempo esperamos antes de avisarle a Gerencia que algo se atrasó? ¿Cuántos intentos de cobro permitimos por pedido?

**Por qué importa.** Las alertas salen en la campana de Gerencia. Muy cortas molestan; muy largas llegan tarde.

**Propuesta.** Qué te parece si dejamos los valores de arranque del sistema (propuesta, cámbialos si quieres): entrega sin cobrar a los 30 minutos, efectivo sin entregar a las 24 horas y entrega atrasada a las 6 horas. Y máximo 5 intentos de cobro por pedido antes de decir «llama a Caja». Razón: son tiempos prudentes para empezar y se afinan con la experiencia.

**Alternativa.** Más cortos (15 min / 12 h / 4 h) si quieres más control; en 0 se apaga cada aviso.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Envíos › «Ajustes de los choferes»: minutos sin cobrar, horas sin rendir, horas atrasada. Los intentos por pedido son un parámetro del módulo de cobro en la puerta (lo cambia el equipo técnico).

**Bloquea abrir.** No

### 22. PIN de los choferes: bloqueos y cuándo cambiarlo

**La pregunta.** Si alguien se equivoca de PIN muchas veces, ¿cuánto tiempo lo bloqueamos? ¿Cada cuánto se cambia el PIN?

**Por qué importa.** Hoy 5 fallos bloquean 15 minutos y 10 fallos bloquean 24 horas. Alguien que conozca el celular de un chofer puede bloquearlo todo un día en plena ruta.

**Propuesta.** Qué te parece si mantenemos el bloqueo corto de 15 minutos y que Gerencia pueda desbloquear al instante con un botón (ya existe). El PIN se cambia en cuanto un chofer pierde el celular o deja de trabajar, y como rutina cada 6 meses (propuesta, cámbialo si quieres). Razón: no dejar a un chofer sin trabajar un día entero, y cortar accesos viejos.

**Alternativa.** Dejar el bloqueo de 24 horas tal cual (más seguro, más molesto).

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Envíos › Choferes › ficha del chofer: «Dar un PIN nuevo», «Desbloquear», «Suspender». El tiempo de bloqueo es una regla del sistema (la cambia el equipo técnico).

**Bloquea abrir.** No

### 23. Quién asigna los pedidos a los choferes y cuántos puede llevar cada uno

**La pregunta.** ¿Quién manda un pedido a un chofer? ¿Cuántos pedidos puede llevar un chofer a la vez?

**Por qué importa.** Hoy solo hay tres choferes. Los pedidos los manda la persona de la Zona o Gerencia. Una vendedora no asigna. El tope de pedidos viene en 0 (sin tope).

**Propuesta.** Qué te parece si mientras tengas tres choferes asigna Gerencia (o la persona de la Zona) y el chofer puede tomar pedidos de la lista; sin tope al inicio, y ponemos uno cuando veas que alguien se satura. Razón: pocos choferes, no hace falta más control todavía.

**Alternativa.** Dejar que las vendedoras también asignen los pedidos que no son de la web.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Envíos › «Ajustes de los choferes»: «Qué pedidos ven los choferes» y el tope de pedidos a la vez.

**Bloquea abrir.** No

### 24. Avisarle al cliente por WhatsApp «va en camino»

**La pregunta.** ¿Quieres que el cliente reciba un aviso de WhatsApp cuando su pedido sale?

**Por qué importa.** Reduce llamadas y «¿dónde está mi pedido?». Hoy el cliente lo ve en «Mi cuenta» (preparando, en camino, entregado), pero no le llega aviso.

**Propuesta.** Qué te parece si lo dejamos para después de abrir. Razón: primero que todo funcione; el aviso automático por WhatsApp pide una conexión oficial que cuesta y hay que probar.

**Alternativa.** Pedirlo desde el día uno.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** No está construido. Lo pides al equipo técnico cuando quieras.

**Bloquea abrir.** No

### 25. Empresas de mensajería (Servientrega, DHL u otras)

**La pregunta.** ¿Vas a usar empresas de mensajería además de tus motorizados?

**Por qué importa.** Hoy no hay conexión con ninguna. No sabemos si ofrecen contra entrega en Panamá ni cómo liquidan el efectivo.

**Propuesta.** Qué te parece si abrimos solo con tus motorizados. Razón: es más simple y ya está probado. Si quieres mensajería más adelante, se les pide contrato, documentación, si ofrecen contra entrega y cómo liquidan.

**Alternativa.** Empezar a hablar con una empresa ya.

**Quién más opina.** Quien negocie con la empresa y la contadora (cómo liquidan el efectivo).

**Qué pasa en el sistema.** No está construido; solo hay un punto de conexión documentado en docs/ENVIOS.md.

**Bloquea abrir.** No

---

## Contabilidad e impuestos

### 26. ¿La tienda cobra ITBMS en sus precios?

**La pregunta.** ¿Los precios que ve el cliente llevan ITBMS sumado, o no se cobra?

**Por qué importa.** Cambia todos los precios que ve el cliente y todas las facturas. Hoy el sistema está configurado para sumar el ITBMS, pero un comentario del propio sistema dice lo contrario: no está claro cuál es el correcto.

**Propuesta.** Qué te parece si NO decidimos esto en la reunión: se lo planteamos a la contadora con la pregunta «¿cómo debe tratar MidaPTY el ITBMS en sus ventas?» y pedimos que nos diga la respuesta por escrito. Hasta tener su respuesta, el sistema queda como está (cobra) y no se abre al público.

**Alternativa.** Ninguna: no es decisión de precio, es de impuestos.

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Configuración de despliegue DCASA_COBRA_ITBMS (1 = cobra, 0 = no) y los impuestos en Facturación › Configuración. Lo cambia el equipo técnico con la respuesta de la contadora.

**Bloquea abrir.** Sí

### 27. ITBMS del envío

**La pregunta.** ¿El envío que cobras al cliente lleva ITBMS?

**Por qué importa.** Hoy el envío no lleva ITBMS. Si lo lleva, el sistema no lo separa en algunas cifras (puntos y ventas).

**Propuesta.** Qué te parece si le pedimos a la contadora que revise y nos diga cómo debe tratarse el ITBMS del envío (y del envío gratis). Hasta entonces, queda como está.

**Alternativa.** Ninguna.

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Impuesto del producto «Envío» en Facturación › Configuración. Lo ajusta el equipo técnico con la respuesta de ella.

**Bloquea abrir.** Sí

### 28. Factura electrónica

**La pregunta.** ¿Las facturas de MidaPTY deben ser electrónicas? ¿Con qué proveedor?

**Por qué importa.** Una factura electrónica publicada no se puede pasar a borrador ni cancelar. Y el monto de la factura debe coincidir con lo cobrado.

**Propuesta.** Qué te parece si le pedimos a la contadora que nos diga si MidaPTY debe emitir factura electrónica, con qué proveedor autorizado y desde cuándo, incluida la factura del abono. Hasta que lo diga, no se enciende nada.

**Alternativa.** Ninguna.

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Módulo de factura electrónica (docs/FACTURA_ELECTRONICA.md). Se enciende con el equipo técnico y las credenciales del proveedor.

**Bloquea abrir.** Sí

### 29. Cuenta contable para el envío por pagar

**La pregunta.** ¿A qué cuenta contable va el envío que cobras (porque luego se le debe al chofer)?

**Por qué importa.** Mientras esa cuenta esté vacía, Contabilidad cuenta el envío como ingreso (aunque el Inicio ya no lo cuente como venta). Con la cuenta puesta, el envío queda como deuda con el chofer y las ventas no se inflan.

**Propuesta.** Qué te parece si le pedimos a la contadora que escoja la cuenta (de pasivo) y el diario. El sistema no acepta como cuenta la de proveedores, la del ITBMS ni la de anticipos. OJO: no encender la cuenta durante una promoción de envío gratis hasta que decidas cuánto se le paga al motorizado (ver «Pago al motorizado»).

**Alternativa.** Dejar vacía y que la contadora agrupe el envío al cerrar el mes (más trabajo para ella).

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Facturación › Ajustes: tres campos «Cuenta de los envíos por pagar» (vacíos de fábrica; el número lo escoge ella). La pantalla «Cuadre contable» (Facturación › Reportes contables) te dice si cuadra.

**Bloquea abrir.** Sí (para que las ventas cuadren)

### 30. Factura y ITBMS cuando el cliente solo abona

**La pregunta.** Cuando el cliente paga el abono, ¿se factura todo en ese momento (con ITBMS) o se factura al entregar? ¿Y el ITBMS de ese abono, cuándo se declara?

**Por qué importa.** El abono entra como «anticipo de cliente» (se debe hasta facturar). Cómo se causa el ITBMS de un anticipo y en qué cuenta queda es una decisión contable. Una mala decisión desordena el ITBMS y las facturas.

**Propuesta.** Qué te parece si pedimos a la contadora que revise estas tres preguntas: (1) cómo se trata el ITBMS de un anticipo; (2) si la factura del primer abono debe ser electrónica; (3) en qué cuenta de pasivo queda el anticipo. Como punto de partida para su revisión: publicar la factura completa en cuanto entra el primer abono (es el camino ya construido), pero la decisión es de ella.

**Alternativa.** Facturar solo al entregar.

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Facturación › Cuentas y diarios (cuenta de anticipos). La factura la publica Caja; la automática no está encendida (ver «Factura automática»).

**Bloquea abrir.** Parcial: bloquea abrir el abono

### 31. Facturar sola al pagar por internet

**La pregunta.** Cuando un cliente paga por internet, ¿la factura se crea sola o la crea Caja a mano?

**Por qué importa.** Facturar es un acto fiscal. Hoy está apagado a propósito: el pago queda en el diario de Yappy o Tilopay y Caja publica la factura.

**Propuesta.** Qué te parece si dejamos la factura a mano de Caja al principio y se lo planteamos a la contadora para que diga si conviene automatizarla más adelante. Razón: así se aprende el flujo sin riesgos fiscales.

**Alternativa.** Encender la factura automática si la contadora lo aprueba.

**Quién más opina.** Contadora.

**Qué pasa en el sistema.** Ventas › Ajustes: factura automática (sale.automatic_invoice), apagada. Lo cambia el equipo técnico.

**Bloquea abrir.** No

### 32. Cuenta «efectivo en manos de choferes»

**La pregunta.** ¿Quieres ver en el balance cuánto efectivo traen los motorizados antes de entregarlo?

**Por qué importa.** Hoy ese efectivo vive solo en un libro y no en el balance. Hasta que Caja registre el pago, el cliente sigue «debiendo» en Contabilidad. El cuadre avisa, pero no hay una cuenta para eso.

**Propuesta.** Qué te parece si le pedimos a la contadora que diga si necesita esa cuenta y cómo debe ser el asiento. No se inventó nada.

**Alternativa.** Dejarlo como está: el libro del efectivo + el aviso del cuadre.

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Plan contable de Facturación. Hay que pedirlo al equipo técnico después de que ella lo decida.

**Bloquea abrir.** No

### 33. Retenciones y comisión de Yappy y Tilopay

**La pregunta.** ¿Hay retenciones que aplicar en los cobros por Yappy o tarjeta? ¿Quién asume la comisión de la pasarela y cómo se anota?

**Por qué importa.** El sistema no registra las comisiones ni retenciones de las pasarelas. Y cuando devuelves un abono por Yappy o Tilopay, la comisión puede no devolverse.

**Propuesta.** Qué te parece si le pedimos a la contadora que revise: (1) si aplican retenciones en esos cobros; (2) cómo se anota la comisión de cada pasarela; (3) quién la asume cuando se devuelve un pago. Hoy el sistema no hace nada de esto solo.

**Alternativa.** Ninguna.

**Quién más opina.** Contadora (imprescindible).

**Qué pasa en el sistema.** Facturación › Bancos › Reglas de conciliación (pueden anotar comisiones al conciliar el extracto). Lo ajusta ella con apoyo del equipo técnico.

**Bloquea abrir.** No

### 34. Comisiones y puntos: ¿salen de la venta sin el envío?

**La pregunta.** ¿Las comisiones de vendedoras y los puntos de los socios se calculan sobre la venta SIN el envío?

**Por qué importa.** Antes el envío se sumaba como venta en el Inicio, el Análisis, comisiones, puntos y metas. Ahora ya no. Las comisiones y puntos ya dados no se recalculan: vale hacia adelante.

**Propuesta.** Qué te parece si las comisiones y los puntos salgan de la venta sin envío (así quedó). Razón: el envío es plata que se le debe al motorizado, no una venta tuya.

**Alternativa.** Volver a contarlo con envío (hay un interruptor).

**Quién más opina.** Contadora.

**Qué pasa en el sistema.** Ajustes › Ventas › «Las ventas no cuentan el envío» (encendido de fábrica). Si lo apagas, todo vuelve a como era.

**Bloquea abrir.** No

---

## Devoluciones y garantía

### 35. Política del abono: qué pasa con el dinero si el cliente no recibe o no completa

**La pregunta.** Si el cliente se arrepiente, no abre la puerta, rechaza el pedido o no completa el pago, ¿qué pasa con el abono? ¿Se devuelve, se retiene una parte, se pasa a crédito en la tienda? ¿En cuántos días? ¿Y si MidaPTY no tiene el producto?

**Por qué importa.** Es lo más delicado del abono. El sistema ya NO te deja cobrar un abono sin una política escrita y aceptada por el cliente (con casilla). Y hoy no hay política: el botón de abono no aparece hasta que la escribas.

**Propuesta.** Qué te parece si NO la inventamos en la reunión: tú nos dices qué quieres (por ejemplo: «si cancelo antes de despachar, devuelvo todo» o «si el cliente rechaza, retengo tanto»), y le pedimos a la abogada que redacte el texto y que revise: (1) lo que se puede y no se puede retener; (2) plazos para devolver; (3) qué hacer si MidaPTY no puede cumplir; (4) si se puede ofrecer crédito en tienda en vez de devolver dinero. No copiamos textos de otros negocios.

**Alternativa.** Abrir solo con pago completo hasta que esté la política.

**Quién más opina.** Abogada (imprescindible). Contadora (cómo se registra una devolución o retención).

**Qué pasa en el sistema.** Ajustes › Empresas › «Documentos» (texto de la política del abono; vacío = no hay abono). El cliente la acepta con una casilla antes de pagar y queda guardada la versión aceptada en el pedido.

**Bloquea abrir.** Sí (para abrir con abono)

### 36. Cambios y devoluciones de la tienda

**La pregunta.** Si un cliente quiere devolver o cambiar un producto, ¿cuántos días tiene, en qué estado debe estar y qué se le da (dinero, cambio, crédito)? ¿Hay productos que no se devuelven (por ejemplo, de belleza o salud)?

**Por qué importa.** Hoy salen impresos en cada factura y cotización textos que dicen «PENDIENTE», y en el catálogo vienen políticas del proveedor que no son tuyas. Hay que reemplazarlos antes de abrir.

**Propuesta.** Qué te parece si le pides a la abogada que revise y te ayude a redactar la política: cuántos días, estado del producto, qué productos no se devuelven (higiene), cómo se devuelve el dinero y quién paga el envío de vuelta. Tú decides lo comercial y ella cuida que el texto sea correcto. Por ahora cargamos el texto en la tienda cuando esté listo.

**Alternativa.** Una política breve que tú redactes y la abogada corrija.

**Quién más opina.** Abogada (imprescindible).

**Qué pasa en el sistema.** Ajustes › Empresas › «Documentos»: textos de cambios y devoluciones (salen en factura y cotización) y Sitio web: página de Términos. Se cargan sin programar.

**Bloquea abrir.** Sí

### 37. Garantía

**La pregunta.** ¿Ofreces garantía? ¿De cuánto tiempo y para qué productos? ¿Quién responde, tú o el proveedor?

**Por qué importa.** Los textos de garantía que hoy vienen del catálogo son del proveedor, no tuyos. Prometer una garantía que no puedes cumplir es un problema.

**Propuesta.** Qué te parece si primero nos dices qué garantía puedes respaldar de verdad y con tu proveedor (¿te cambia a ti un producto dañado?). Luego la abogada revisa el texto. Mientras tanto, no se promete garantía en ningún lado.

**Alternativa.** No ofrecer garantía propia y decir solo lo que dé el proveedor, si la abogada lo aprueba.

**Quién más opina.** Abogada (imprescindible). Tu proveedor.

**Qué pasa en el sistema.** Ajustes › Empresas › «Documentos»: texto de garantía (sale en factura y cotización). Brian y Juan avisan si la nota interna dice «PENDIENTE».

**Bloquea abrir.** Sí

### 38. Reembolsos: quién los hace y cómo

**La pregunta.** ¿Quién puede devolver dinero a un cliente y cómo se hace? ¿Se devuelve por el mismo medio con que pagó?

**Por qué importa.** Los reembolsos de Tilopay y Yappy NO se hacen desde el sistema: se hacen a mano en el panel de cada pasarela y luego se anotan. Y devolver dinero es un acto sensible.

**Propuesta.** Qué te parece si solo Gerencia puede reembolsar, siempre por el mismo medio de pago y con una nota que diga el motivo. No automatizamos el reembolso hasta que veas cómo van los primeros. Razón: es dinero real; mejor manual y con control. A la abogada le pedimos que revise si el cliente puede obligarte a darle nota de crédito en vez de dinero, y a la contadora cómo se anota.

**Alternativa.** Que Caja también pueda reembolsar hasta cierto monto.

**Quién más opina.** Abogada (nota de crédito vs. dinero). Contadora (cómo se anota).

**Qué pasa en el sistema.** El rol que puede reembolsar se define en permisos (hoy, solo Gerencia). Guía: «Devolver un producto a la bodega desde el pedido». La nota de crédito sale de la factura.

**Bloquea abrir.** Sí

### 39. Cliente que no recibe en la puerta

**La pregunta.** Si el cliente no abre, no tiene el dinero o rechaza el pedido, ¿qué pasa? ¿Se cobra el envío? ¿Qué pasa con el abono?

**Por qué importa.** Con abono, el sistema NO deja «anular» un pedido que ya tiene un cobro: hay que decidir y resolverlo con nota de crédito. Hoy no hay botón para que Caja lo resuelva con una nota.

**Propuesta.** Qué te parece si lo resolvemos junto con la política del abono: la abogada y tú deciden qué se retiene y qué se devuelve, y mientras tanto Gerencia decide cada caso con una nota (como pasa con «No estuvo en casa»). Razón: pocos casos al inicio; mejor decidir con casos reales.

**Alternativa.** Cobrar siempre el envío de ida y vuelta al cliente que rechaza.

**Quién más opina.** Abogada. Contadora.

**Qué pasa en el sistema.** Pedido › «No se entregó» (con abono hay que anular con nota de crédito). Envíos › Entregas de los choferes (Gerencia decide caso por caso).

**Bloquea abrir.** Parcial: bloquea abrir el abono

### 40. Producto devuelto en mal estado: a dónde va

**La pregunta.** Si un cliente devuelve algo dañado, ¿vuelve a la bodega o se anota como merma (pérdida)?

**Por qué importa.** Si vuelve a estantería algo dañado, se vende algo malo. Si se anota como merma, sabes cuánto pierdes.

**Propuesta.** Qué te parece si lo dañado va a una ubicación aparte llamada «Mermas» y lo bueno vuelve a su lugar. Razón: así el inventario y las pérdidas quedan claras.

**Alternativa.** Que todo vuelva a la bodega y se revise después.

**Quién más opina.** Contadora (la cuenta de mermas).

**Qué pasa en el sistema.** Inventario › Ajustes de bodega: elegir las cuentas de las mermas y encender las alertas (Guía: «Elegir las cuentas de las mermas…»).

**Bloquea abrir.** No

### 41. Quién puede cancelar un pedido sin factura

**La pregunta.** ¿Cualquier vendedora puede cancelar un pedido que aún no tiene factura, o solo Caja y Gerencia?

**Por qué importa.** Cancelar libera mercancía y puede dejar clientes sin respuesta.

**Propuesta.** Qué te parece si solo Caja y Gerencia cancelan. Razón: menos errores y todo queda con responsable.

**Alternativa.** Que la vendedora cancele sus propios pedidos.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Es un permiso por rol (docs/PERMISOS.md). Lo cambia el equipo técnico.

**Bloquea abrir.** No

### 42. Pedidos de la web sin vendedora

**La pregunta.** Los pedidos que entran por la web no tienen vendedora asignada. ¿Quieres mantener eso?

**Por qué importa.** Con «ver solo lo suyo», una vendedora no ve los pedidos de la web porque no son «de ella».

**Propuesta.** Qué te parece si lo mantenemos así: los pedidos de la web los ve y gestiona Caja o Gerencia. Razón: no hay comisión por venta de la web que repartir, y es lo que ya está.

**Alternativa.** Asignar la web a una vendedora o rotar.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Regla del sistema (docs/PERMISOS.md). Cambiarla la pide el equipo técnico.

**Bloquea abrir.** No

---

## Tienda y urgencia

### 43. Urgencia con fecha real: relojes, cuentas regresivas y palabras

**La pregunta.** ¿Quieres cuentas regresivas y mensajes de «se acaba hoy»? ¿Aceptas que siempre sean con fecha real (al acabar, el precio sube de verdad)?

**Por qué importa.** El modelo de MidaPTY es de impulso y urgencia. Pero un reloj falso que se reinicia genera desconfianza y puede traer problemas. Nada de eso se enciende solo: todo está apagado de fábrica.

**Propuesta.** Qué te parece si usamos urgencia SOLO real: el reloj marca una fecha que guardas tú, nunca se reinicia y al llegar a cero desaparece. «Quedan pocas» solo con inventario confiable (ver decisión propia). Y sin hablar de «cuotas» ni «financiamiento»: el abono no es un crédito. Razón: urgencia honesta convierte y no te mete en líos.

**Alternativa.** Sin cuentas regresivas, solo etiquetas.

**Quién más opina.** Abogada (que las frases de oferta y urgencia estén bien dichas).

**Qué pasa en el sistema.** Sitio web › Configuración › «Tienda de impulso» (interruptor general y uno por pieza, todo apagado) y «Campaña del sitio» (con fecha de fin).

**Bloquea abrir.** No

### 44. Oferta del día: cuánto descuento y cuántos productos

**La pregunta.** ¿Qué porcentaje de descuento tiene la oferta del día y cuántos productos entran cada día?

**Por qué importa.** Si el descuento es mayor que tu margen, vendes con pérdida. Y sin costos cargados el sistema no sabe tu margen.

**Propuesta.** Qué te parece si arrancamos con 10 % de descuento y 3 productos por día (propuesta, cámbialo si quieres). Razón: 10 % se nota sin romper el margen; tres productos dan variedad sin gastar el atractivo. Antes de encenderlo, hay que tener el costo de cada producto cargado (ver «Costo de cada producto»). Nunca se suma con otra rebaja del mismo producto.

**Alternativa.** 5 % para empezar más prudente; o 15 % solo en productos con buen margen.

**Quién más opina.** Contadora (si quiere revisar el margen).

**Qué pasa en el sistema.** Sitio web › Configuración › Tienda de impulso › pestaña «Urgencia»: «Descuento de la oferta del día (%)» (viene en 10) y «Productos en oferta cada día» (viene en 1).

**Bloquea abrir.** No

### 45. Promociones «lleva 3, paga 2» o 2x1

**La pregunta.** ¿Quieres promociones del tipo «lleva 3, paga 2»? ¿En qué productos y por cuánto tiempo?

**Por qué importa.** Un 2x1 regala la mitad del precio. Con productos baratos puede dejarte sin ganancia.

**Propuesta.** Qué te parece si empezamos con UNA sola promoción «lleva 3, paga 2» en una categoría de buena rotación y con fecha de fin real (propuesta, cámbialo si quieres). Razón: probar una antes de llenar la tienda de promos y medir qué pasa con tu margen. No se aplica a combos ni suma con otras rebajas.

**Alternativa.** Un 2x1 solo en el artículo más barato de cada categoría.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Sitio web › Configuración › Tienda de impulso › pestaña «Lleva más, paga menos»: escoges «Lleva», «Paga», alcance (todo, categorías o productos) y fechas.

**Bloquea abrir.** No

### 46. El rojo de las insignias

**La pregunta.** ¿Te gusta el rojo #C62828 para la insignia de descuento y las «pocas unidades»?

**Por qué importa.** No está en la paleta de la marca, pero el rojo hace que el descuento se note. Se lee bien sobre blanco (contraste 5,6 a 1).

**Propuesta.** Qué te parece si aprobamos ese rojo solo para descuentos y avisos de «pocas unidades», y el resto de la tienda sigue azul marino y dorado. Razón: señal clara sin ensuciar la marca.

**Alternativa.** Usar un tono de la paleta (dorado sobre azul marino) y perder algo de llamado.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo cambia el equipo técnico (color de señal de la tienda de impulso).

**Bloquea abrir.** No

### 47. «Últimas unidades» solo con inventario confiable

**La pregunta.** ¿Cada cuánto actualizas el inventario? ¿Estás segura de que lo que dice el sistema es lo que hay en la bodega?

**Por qué importa.** Si dices «quedan pocas» y es mentira, el cliente no vuelve a creerte. El sistema solo lo muestra si tú marcas «mi inventario es confiable».

**Propuesta.** Qué te parece si NO encendemos «Últimas unidades» hasta hacer el primer conteo completo (ver «Quién cuenta el inventario») y confirmar que el sistema coincide con la bodega. Razón: la honestidad es parte de la marca.

**Alternativa.** Encenderlo sin confirmar y revisar semana a semana.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Tienda de impulso › pestaña «Urgencia»: casilla «Mi inventario es confiable» junto a «Avisar de pocas unidades».

**Bloquea abrir.** No

### 48. Velocidad del carrusel de la portada

**La pregunta.** ¿Cada cuánto cambia la foto del carrusel de la portada?

**Por qué importa.** Muy rápido cansa y cuesta leer; muy lento aburre. Hay botón de pausa y se detiene si el cliente pone el puntero encima.

**Propuesta.** Qué te parece si lo dejamos en 1 segundo, como pidió el dueño del proyecto (propuesta, cámbialo si quieres), y lo revisamos mirando cómo se siente en el celular. Si se siente muy rápido, 3 o 4 segundos se lee mejor.

**Alternativa.** 3 a 4 segundos.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Sitio web › Configuración › «Carrusel de la portada»: «Segundos por foto» (de 0,8 a 15), encendido/apagado, «Elegir por mí».

**Bloquea abrir.** No

### 49. Recordatorios al visitante

**La pregunta.** ¿Quieres que el cliente reciba un recordatorio del carrito si lo deja botado? ¿Y un aviso cuando va a salir del sitio?

**Por qué importa.** Sirve para recuperar ventas, pero molesta si es muy seguido.

**Propuesta.** Qué te parece si el recordatorio sale a los 5 minutos sin tocar el carrito (el sistema ya trae ese valor, propuesta, cámbialo si quieres), el aviso al salir una sola vez por visita y solo con algo real que decir. Razón: avisos útiles sin hartar.

**Alternativa.** Apagarlos al inicio y encenderlos después de la primera semana.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Tienda de impulso: «Recordatorio de carrito», «Minutos sin tocar el carrito antes de recordar» y «Aviso al salir».

**Bloquea abrir.** No

### 50. Cómo se escribe el dinero: «$203.00» o «$ 203,00»

**La pregunta.** ¿Escribimos los montos con punto decimal («$203.00») o con coma y espacio («$ 203,00»)?

**Por qué importa.** Hoy se mezclan en la tienda: un mismo pedido muestra «$ 26.74» en un lado y «$ 26,74» en otro. Se ve poco profesional y confunde.

**Propuesta.** Qué te parece si usamos punto decimal y sin espacio: «$203.00». Razón: es la forma más usual de escribir dólares y se lee rápido. Un solo formato en todo el sitio, el panel y los papeles.

**Alternativa.** Coma decimal con espacio.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Idioma y formato de números del sitio y del panel (Ajustes › Idiomas). Lo ajusta el equipo técnico para que sea igual en toda la tienda.

**Bloquea abrir.** No (pero hay que uniformarlo antes de abrir)

### 51. Programa de Socios (puntos): ¿lo quieres y con qué cifras?

**La pregunta.** ¿Quieres un programa de puntos? ¿Cuántos puntos da cada dólar, cuánto vale un punto al canjear, desde cuántos puntos se canjea, cuánto dura un código de premio y qué regalas por registrarse, cumpleaños o dejar una reseña?

**Por qué importa.** Las cifras son dinero que regalas. Hoy todo está vacío a propósito: sin cifras, no se acredita ni se canjea nada. Un error aquí regala dinero.

**Propuesta.** Qué te parece si empezamos con el programa APAGADO y primero medimos tu margen real. Cuando decidas, la propuesta de arranque la armamos juntas con números simples (por ejemplo que 1 punto valga 1 centavo, para que sea fácil de explicar). Importante: cada cifra nueva la pone el equipo técnico en un archivo único y sube la versión; no hay que tocar nada más.

**Alternativa.** Abrir con un programa mínimo: solo puntos por compra, sin misiones ni regalos.

**Quién más opina.** Abogada (los términos del programa y la privacidad del cliente). Contadora (que los puntos son una deuda tuya con el cliente: se ve en «Puntos que debe la tienda»).

**Qué pasa en el sistema.** Archivo de cifras de Socios (addons/dcasa_socios/data/puntos.json): hoy todo en vacío (puntos por dólar, base de cálculo, mínimo por compra, bienvenida, referido, vigencia del código, saldo mínimo, vencimiento, cumpleaños, tres misiones y días de espera tras la primera compra). El equipo técnico las carga con tu decisión. Gerencia ve el resultado en Socios.

**Bloquea abrir.** No

### 52. Programa de vendedores y comisiones

**La pregunta.** ¿Quieres pagar comisiones a vendedores? ¿Cuánto, sobre qué venta y en qué forma (puntos o dinero)?

**Por qué importa.** Es plata tuya y tiene aspectos laborales. Hoy el programa de vendedores está apagado y todas las cifras vacías. Pagar comisiones en efectivo exige revisión previa de la parte laboral.

**Propuesta.** Qué te parece si lo dejamos apagado al abrir y lo pensamos cuando tengas vendedores trabajando. Cuando llegue el momento, le pedimos a la abogada laboral y a la contadora que revisen cómo debe pagarse una comisión en efectivo antes de construirla. Razón: no empezar con una promesa que no puedas cumplir.

**Alternativa.** Comisión en puntos canjeables solo por mercancía (ya construido).

**Quién más opina.** Abogada laboral. Contadora.

**Qué pasa en el sistema.** Ajustes › Programa de vendedores (interruptor «Programa activo» y cifras en el archivo de puntos). Hoy apagado.

**Bloquea abrir.** No

---

## Seguridad

### 53. Segundo paso con la app para Gerencia y Caja

**La pregunta.** ¿Quieres que Gerencia y Caja entren al panel con su clave Y un código de una app en el celular?

**Por qué importa.** Gerencia y Caja anulan facturas, devuelven dinero y registran cobros. Hoy entran solo con clave; el segundo paso solo se pide a administradores y la «puerta» de Cloudflare está apagada.

**Propuesta.** Qué te parece si SÍ, para Gerencia y Caja (las vendedoras siguen como hoy). Razón: es la protección más barata para quien toca dinero. Antes de encenderlo, cada persona instala la app y tiene a mano el código de rescate, para que nadie quede fuera. Siempre debe haber dos administradores con la app (tú y una persona de confianza).

**Alternativa.** Que todo el personal, incluidas las vendedoras, lo use. Más seguro, más molesto.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Variable de despliegue DCASA_2FA_ALCANCE: «dinero» (administradores, Gerencia y Caja) o «internos» (todo el personal), en edge/wrangler.jsonc. Pasos en docs/SEGURIDAD_ACCESO.md (§2 y §3). Lo enciende el equipo técnico.

**Bloquea abrir.** Sí

### 54. Qué inteligencia artificial usan los asistentes y cuánto gastar

**La pregunta.** ¿Qué proveedor de inteligencia artificial usan los asistentes (Juan, Brian) y cuánto es el tope de gasto mensual?

**Por qué importa.** Algunos proveedores guardan las conversaciones para entrenarse; la política de privacidad debe decirlo. Y cuesta dinero por uso.

**Propuesta.** Qué te parece si elegimos un proveedor que NO entrene con las conversaciones y ponemos un tope de gasto mensual (la cifra la dices tú). Razón: protege la privacidad de tus clientes y tu bolsillo.

**Alternativa.** No usar asistentes al abrir.

**Quién más opina.** Abogada (que la política de privacidad diga qué proveedor).

**Qué pasa en el sistema.** Ajustes de Juan y Brian; el proveedor y sus claves los carga el equipo técnico sin pasar por chat (docs/PASO_A_PASO_CLAVES.md).

**Bloquea abrir.** Sí, si los asistentes están encendidos al abrir

### 55. ¿Un rol «Bodega» aparte de Vendedora?

**La pregunta.** ¿La persona que despacha en la bodega debe tener sus propios permisos, distintos de una vendedora?

**Por qué importa.** Hoy una persona de bodega es en la práctica una Vendedora con permisos de inventario: despacha, ve existencias y puede borrar notas de entrega en borrador.

**Propuesta.** Qué te parece si SÍ creamos el rol «Bodega», con solo lo que necesita: despachar y contar inventario, sin ver precios, clientes ni dinero. Razón: menos riesgo y es más claro para quien lo usa. Si tienes una sola persona en bodega al inicio, puede esperar a la segunda semana.

**Alternativa.** Dejar a la persona de bodega como Vendedora con inventario.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Rol nuevo en permisos (docs/PERMISOS.md). Hoy no existe; se pide al equipo técnico.

**Bloquea abrir.** No

### 56. Quién puede cambiar los datos de un producto

**La pregunta.** ¿Qué puede cambiar una Vendedora en un producto?

**Por qué importa.** Hoy una Vendedora puede cambiar el impuesto, archivar o despublicar un producto y reemplazar el PDF de una factura ya publicada.

**Propuesta.** Qué te parece si la Vendedora solo cambia nombre, descripción y fotos; precio, impuesto y publicar quedan para Gerencia. Razón: son cosas que afectan el dinero.

**Alternativa.** Que la vendedora también cambie el precio.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Permiso por rol (docs/PERMISOS.md). Lo cambia el equipo técnico.

**Bloquea abrir.** No

### 57. Frenos de Cloudflare contra intentos de entrada

**La pregunta.** ¿Activamos los límites de Cloudflare que frenan a quien prueba claves muchas veces?

**Por qué importa.** Protegen el panel y las pantallas de entrada de ataques de adivinar claves. Hoy están comentados (apagados).

**Propuesta.** Qué te parece si los activamos primero en el ambiente de pruebas y, si todo sale bien, en producción. Razón: es solo descomentar y probar.

**Alternativa.** Dejarlos apagados al abrir.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Configuración de Cloudflare (docs/SEGURIDAD_ACCESO.md). La enciende el equipo técnico.

**Bloquea abrir.** No

---

## Catálogo e inventario

### 58. Precio al público: ¿el «precio sugerido» del proveedor?

**La pregunta.** ¿Los precios de venta de la tienda son los «precios sugeridos» del catálogo del proveedor?

**Por qué importa.** Los productos cargados traen un precio sugerido de unos $8 a $94. Si no es el que quieres cobrar, hay que decirlo ya.

**Propuesta.** Qué te parece si usamos el sugerido solo como punto de partida y revisas primero los productos que más esperas vender. Razón: el sugerido no considera tu costo ni tu ganancia.

**Alternativa.** Subir todo con el sugerido y ajustar sobre la marcha.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Inventario › «Precios y costos»: lista editable en bloque con ganancia y margen.

**Bloquea abrir.** Sí

### 59. El costo de cada producto

**La pregunta.** ¿Cuánto te cuesta cada producto puesto en Panamá?

**Por qué importa.** Hoy los 711 artículos están SIN costo. Sin costo, la ganancia del Inicio se ve inflada y no se puede saber si una oferta te da pérdida.

**Propuesta.** Qué te parece si cargas el costo de los productos que más esperas vender antes de abrir, y el resto durante la primera semana. Razón: lo más importante primero. La lista «Precios y costos» se llena en bloque (puedes descargar una hoja y subirla).

**Alternativa.** Cargarlo todo antes de abrir.

**Quién más opina.** Contadora (que la forma de calcular coincida con la suya).

**Qué pasa en el sistema.** Inventario › «Precios y costos». Solo Gerencia y quienes ya ven costos pueden verlos. El costo del proveedor «Dropi» es tu precio de compra a revendedores, no el costo traído a Panamá.

**Bloquea abrir.** Sí (al menos de los productos principales)

### 60. Quién cuenta el inventario

**La pregunta.** ¿Quién cuenta el inventario: solo Gerencia, o también la persona de bodega?

**Por qué importa.** Contar bien es la base de «Últimas unidades» y de no vender lo que no hay. Aplicar el conteo cambia las existencias; por eso conviene que lo apruebe una persona de confianza.

**Propuesta.** Qué te parece si la persona de bodega cuenta (con el celular o con una hoja) y solo Gerencia aplica los cambios. Razón: quien cuenta no es quien aprueba. Es mejor hacer un primer conteo completo antes de abrir.

**Alternativa.** Que solo Gerencia cuente y aplique.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Inventario › «Hacer inventario»: asistente que cuenta por categoría o todo, con hoja para descargar e importar y vista previa; solo Gerencia aplica. Queda en la bitácora de bodega.

**Bloquea abrir.** Sí (el primer conteo)

### 61. ¿Qué vende MidaPTY exactamente?

**La pregunta.** ¿La tienda vende belleza, hogar y salud, o algo más o algo menos?

**Por qué importa.** La descripción del sitio y las frases de la portada dependen de esto. Hoy el texto dice «belleza, hogar y salud» pero no sabemos si es lo que quieres decir.

**Propuesta.** Qué te parece si lo confirmamos en la reunión con una frase tuya. Razón: es la base de todos los textos de portada y buscadores.

**Alternativa.** Cambiarlo después.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Título y descripción del sitio (Sitio web › Ajustes). Lo escribes tú.

**Bloquea abrir.** Sí

### 62. Textos y fotos del proveedor que hay que limpiar

**La pregunta.** ¿Aprobamos limpiar los textos del proveedor (nombres de mayoristas, correos, políticas de cambio) y completar fotos que faltan?

**Por qué importa.** Los textos del proveedor traen correos y políticas que no son tuyas. 9 productos traen enlaces externos y 3 imágenes no existen en el origen.

**Propuesta.** Qué te parece si el sistema quita esas frases automáticamente (y guarda cada cambio en «Textos del proveedor quitados» con botón «Deshacer») y tú revisas las descripciones que queden vacías. Razón: limpio y reversible.

**Alternativa.** Dejarlos tal cual y revisar uno por uno.

**Quién más opina.** Abogada (si algún texto es una garantía o política).

**Qué pasa en el sistema.** Inventario › «Textos del proveedor quitados». Se corre con el catálogo real (scripts/depurar_textos_catalogo.py), lo hace el equipo técnico.

**Bloquea abrir.** Sí

### 63. Productos cuyo precio sugerido no deja ganancia

**La pregunta.** Hay 2 artículos cuyo precio sugerido es igual o menor que su costo. ¿Qué precio les ponemos o los quitamos?

**Por qué importa.** Si se venden así, pierdes dinero. El sistema los cargó archivados (no se pueden vender) a propósito.

**Propuesta.** Qué te parece si los revisas uno por uno y decides: subir el precio, dejarlo como oferta con pérdida a propósito (pocas unidades) o no venderlo. Hasta que decidas, siguen archivados. Razón: no vender a pérdida por descuido.

**Alternativa.** Quitarlos del catálogo.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Inventario › «Precios y costos»: busca el producto 10135 (dos variantes archivadas «Revisar precio»); al confirmar el precio se desarchivan.

**Bloquea abrir.** No

### 64. Costo estándar o costo promedio

**La pregunta.** Cuando recibes mercancía de un proveedor, ¿el costo del producto es el que tú escribes (estándar) o el promedio de lo que has comprado?

**Por qué importa.** Con costo estándar, si compras a otro precio el sistema no lo ajusta solo. Con promedio, el costo sube o baja con cada compra.

**Propuesta.** Qué te parece si arrancamos con costo estándar (lo escribes tú) y que al recibir una compra el sistema te pregunte «¿usar este costo?» solo si el producto no tenía costo. Razón: es lo más simple para empezar. Se cambia después, y lo confirmas con la contadora.

**Alternativa.** Costo promedio desde el inicio (más exacto con compras variables, más difícil de entender).

**Quién más opina.** Contadora (imprescindible: afecta el valor del inventario y la ganancia).

**Qué pasa en el sistema.** Inventario › Ajustes › «Política de costo» (estándar o promedio).

**Bloquea abrir.** No

### 65. Vender sin existencias: avisar o bloquear

**La pregunta.** Si alguien intenta vender en el panel un producto que no hay, ¿el sistema solo avisa o no lo deja?

**Por qué importa.** Hoy en el panel se puede confirmar una venta de algo con stock 0 sin pregunta, y luego no se puede despachar. (En la tienda web nunca se bloquea desde aquí.)

**Propuesta.** Qué te parece si el sistema avisa en palabras («Pides 2 y solo hay 0 libres») pero deja continuar, porque vendes por encargo a veces. Razón: tú decides el caso por caso, sin trabar al equipo.

**Alternativa.** Bloquear siempre; más seguro si no vendes por encargo.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Inventario › Ajustes › «Vender sin existencias»: «avisar» (viene así) o «bloquear».

**Bloquea abrir.** No

### 66. Categorías: ¿las 4 actuales alcanzan?

**La pregunta.** La tienda tiene cuatro categorías: Belleza, Hogar, Salud y Otros. ¿Quieres más? ¿Dónde van 4 productos que quedaron sin categoría (códigos 3364, 4120, 4123 y 4141)?

**Por qué importa.** Las categorías son los botones de la portada y los filtros. «Otros» como cajón de sastre confunde.

**Propuesta.** Qué te parece si los 4 productos sin categoría los reubicas tú ahora y que «Otros» quede solo para casos raros. Razón: es poco trabajo y mejora el orden. Si después ves que Belleza o Hogar tienen muchos productos, creamos subcategorías.

**Alternativa.** Crear ya más categorías (por ejemplo Cuidado de la piel, Cocina).

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Sitio web › Productos › categorías de la tienda.

**Bloquea abrir.** No

### 67. Camas y colchones: ¿se quedan?

**La pregunta.** ¿Vas a vender camas y colchones? Hay botones y menús de «Armar combo cama + colchón».

**Por qué importa.** Vienen de otro negocio. MidaPTY vende belleza, hogar y salud. Si no se usan, confunden y salen con otro estilo.

**Propuesta.** Qué te parece si los quitamos del panel. Razón: menos cosas que no usas. Si más adelante vendes camas, se vuelven a mostrar.

**Alternativa.** Dejarlos escondidos.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Menú «Precios en combo (camas y colchones)» y botón «Armar combo» en Ventas. Lo esconde el equipo técnico.

**Bloquea abrir.** No

---

## Textos legales

### 68. Quién escribe los términos, la privacidad y los textos de garantía

**La pregunta.** ¿Quién redacta los Términos, la Política de privacidad y los textos de garantía y cambios?

**Por qué importa.** Hoy salen textos provisionales marcados «PENDIENTE» en la portada, los términos, la privacidad y en cada factura y cotización. Ningún texto legal se inventa: no los escribimos nosotros.

**Propuesta.** Qué te parece si los escribe o revisa tu abogada, y nosotros solo los cargamos tal cual. Razón: nadie más puede responder por ellos. Le damos una lista de qué tiene que cubrir: cómo se tratan los datos de los clientes (incluido que el chofer ve nombre, dirección y teléfono mientras lleva el pedido), el programa de Socios, el abono, las devoluciones, la garantía, el uso de asistentes de IA y el aviso de cookies.

**Alternativa.** Una versión corta que tú redactes y la abogada corrija.

**Quién más opina.** Abogada (imprescindible).

**Qué pasa en el sistema.** Sitio web: páginas «Términos» y «Privacidad»; Ajustes › Empresas › «Documentos» (garantía, cambios y términos que salen en factura y cotización). Se cargan sin programar.

**Bloquea abrir.** Sí

### 69. Datos legales de la empresa

**La pregunta.** ¿Cuál es el RUC y dígito verificador, la razón social, la dirección y el correo de atención?

**Por qué importa.** Aparecen en las facturas, los términos y la privacidad. Hoy salen «PENDIENTE».

**Propuesta.** Qué te parece si nos los das (o los copias de tu documentación) y los cargamos. Razón: sin ellos no se abre.

**Alternativa.** Ninguna.

**Quién más opina.** Contadora (que el RUC y la razón social coincidan con tus facturas).

**Qué pasa en el sistema.** Ajustes › Empresas (RUC, razón social, dirección, correo). Nunca se escriben en el repositorio.

**Bloquea abrir.** Sí

### 70. «Quiere recibir novedades por correo»: ¿marcado o sin marcar?

**La pregunta.** Cuando alguien crea un cliente, ¿la casilla de recibir novedades aparece ya marcada o sin marcar?

**Por qué importa.** Hoy sale YA marcada. Eso es una decisión de privacidad y consentimiento.

**Propuesta.** Qué te parece si sale SIN marcar hasta que el cliente diga que sí, y le pedimos a la abogada que revise cómo se debe pedir ese permiso. Razón: es más prudente.

**Alternativa.** Dejarla marcada si la abogada lo aprueba.

**Quién más opina.** Abogada (imprescindible).

**Qué pasa en el sistema.** Ventana de «Novedades por correo» del cliente. Lo cambia el equipo técnico con la respuesta de la abogada.

**Bloquea abrir.** Sí

### 71. Canje de puntos por dinero en efectivo

**La pregunta.** ¿Quieres que los socios o los vendedores puedan cambiar sus puntos por dinero en efectivo?

**Por qué importa.** Hoy los puntos solo se cambian por premios que decide Gerencia. Pagar efectivo por puntos tiene consecuencias legales y contables.

**Propuesta.** Qué te parece si NO se ofrece al abrir, y que se lo planteamos a la abogada (y a la contadora) para que digan qué hay que tener listo antes. Razón: no prometer algo que luego no se pueda sostener.

**Alternativa.** Ofrecer solo premios en mercancía (como está).

**Quién más opina.** Abogada. Contadora.

**Qué pasa en el sistema.** Programa de Socios: los canjes salen de un archivo de cifras y de los premios de Gerencia. No está construido el pago en efectivo.

**Bloquea abrir.** No

### 72. Panel: ¿«usted» de Odoo o «tú»?

**La pregunta.** Los textos que son de Odoo en el panel dicen «usted» («Vea sus servicios…»); los nuestros dicen «tú». ¿Lo dejamos así?

**Por qué importa.** Se ve mezclado. Los textos al cliente ya tutean.

**Propuesta.** Qué te parece si lo dejamos así por ahora (es solo en la parte técnica del panel) y lo unificamos después de abrir. Razón: no vale la pena retrasar la apertura.

**Alternativa.** Traducir todo a «tú».

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Traducción del idioma del panel (Ajustes técnicos). Lo hace el equipo técnico.

**Bloquea abrir.** No

---

## Marca

### 73. Frase de portada, buscadores y la imagen para compartir en redes

**La pregunta.** ¿Cuál es el título y la descripción del sitio (lo que sale en Google) y la frase de portada? ¿Y la imagen que se ve al compartir un enlace?

**Por qué importa.** Hoy los textos son heredados de otro nombre y no hay imagen de MidaPTY para compartir. No se inventan frases de venta.

**Propuesta.** Qué te parece si tú nos das una frase de una línea que diga qué vende MidaPTY y por qué comprarle, y con ella armamos título, descripción y la imagen para redes (logo + esa frase) para que la apruebes. Razón: solo tú sabes cómo quieres hablarle a tus clientes.

**Alternativa.** Usar un texto breve y neutral por ahora.

**Quién más opina.** Abogada (si la frase promete algo, como «los mejores precios»).

**Qué pasa en el sistema.** Sitio web › Ajustes (título y descripción) y editor de la portada. La imagen para redes la prepara el equipo técnico.

**Bloquea abrir.** Sí (texto de portada visible)

### 74. Fondo de la tienda: blanco o crema

**La pregunta.** ¿El fondo de las páginas es blanco puro o el crema suave de la lámina del logo?

**Por qué importa.** Cambia la sensación de toda la tienda.

**Propuesta.** Qué te parece si blanco (#FFFFFF). Razón: el crema (#F7F5EF) en la lámina es solo para tableros, y el blanco lee mejor con el dorado y el azul marino.

**Alternativa.** Crema suave en secciones de apoyo.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo cambia el equipo técnico (color de fondo de la marca).

**Bloquea abrir.** No

### 75. Dorado para letra pequeña

**La pregunta.** El dorado de texto aprobado (#A8841C) es muy claro para letra chica sobre blanco (se lee con esfuerzo). ¿Usamos un dorado más oscuro para textos pequeños?

**Por qué importa.** Con el dorado aprobado, la letra pequeña no cumple lo recomendado para leerse bien (contraste 3,5 a 1; lo mínimo es 4,5 a 1). Sirve para el logo y títulos grandes.

**Propuesta.** Qué te parece si para letra pequeña (enlaces, «ahorras $X») usamos un dorado más oscuro, #8A6D12 (contraste 4,9 a 1, parecido al aprobado). Razón: se mantiene la marca y se lee bien. Ojo: no es un color aprobado por ti; es derivado. #7A5F0B sería todavía más oscuro y marrón (6,0 a 1).

**Alternativa.** #7A5F0B (más legible, menos dorado) o dejar el aprobado y aceptar que se lea menos.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo cambia el equipo técnico (colores de la marca del sitio y del panel).

**Bloquea abrir.** No

### 76. Pesos de la letra Poppins

**La pregunta.** La lámina trae Poppins en Regular y Bold. El sitio usa también pesos intermedios. ¿Agregamos esos dos?

**Por qué importa.** Sin los pesos intermedios, algunos textos se verían más gruesos o más finos que ahora.

**Propuesta.** Qué te parece si agregamos Medium y SemiBold (ya están en la lámina). Razón: se mantiene el diseño actual.

**Alternativa.** Usar solo Regular y Bold y cambiar los pesos intermedios a uno de esos dos.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo hace el equipo técnico (fuentes del sitio).

**Bloquea abrir.** No

### 77. Ícono de perfil para redes y pestaña

**La pregunta.** ¿Qué versión del ícono de perfil prefieres: cuadrado azul marino con «M» dorada o círculo dorado claro con «M» azul marino?

**Por qué importa.** Es lo que se ve en pestañas del navegador y, probablemente, en redes.

**Propuesta.** Qué te parece si el cuadrado azul marino con «M» dorada. Razón: se lee mejor chico.

**Alternativa.** El círculo dorado claro con «M» azul marino.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Archivos de marca (favicon). Lo cambia el equipo técnico.

**Bloquea abrir.** No

---

## Operación y lanzamiento

### 78. WhatsApp, redes, dirección, horario y correo del pie de la tienda

**La pregunta.** ¿Cuál es el WhatsApp de la tienda, las redes sociales, la dirección, el horario y el correo?

**Por qué importa.** El pie de la tienda muestra solo lo que esté cargado: sin dato, no sale. Hoy no están cargados, y el chat de Juan también los usa.

**Propuesta.** Qué te parece si nos das estos cinco datos (WhatsApp, Instagram/Facebook/TikTok si hay, dirección, horario, correo) y los cargamos. Razón: son los canales por donde el cliente te contacta.

**Alternativa.** Abrir con solo WhatsApp y agregar el resto después.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** WhatsApp y redes: Sitio web › Ajustes. Correo y dirección: Ajustes › Empresas. El horario sale en el chat de Juan.

**Bloquea abrir.** Sí (al menos WhatsApp)

### 79. Dominio midapty.com y correos de la tienda

**La pregunta.** ¿Qué direcciones de correo quieres (por ejemplo ventas@ y clientes@) y quién las maneja?

**Por qué importa.** El dominio ya está comprado y en Cloudflare, pero los correos de salida hay que verificarlos en el servicio de correo. Sin eso, los correos al cliente pueden caer en spam.

**Propuesta.** Qué te parece si escogemos 2 buzones: uno para ventas y otro para atención al cliente. Razón: separa pedidos de reclamos. La verificación la hace el equipo técnico y tú das el «sí» para publicar el sitio en midapty.com.

**Alternativa.** Un solo buzón al inicio.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Cloudflare (dominio y rutas) y el servicio de correo (docs/DOMINIO.md, docs/CORREO.md). Nada se publica sin tu «sí» y las capturas.

**Bloquea abrir.** Sí

### 80. ¿Hay tienda física?

**La pregunta.** ¿Tienes un local donde los clientes puedan ir a retirar o pagar?

**Por qué importa.** Si no hay, las opciones «Retiro en tienda» y «Pago en la tienda» se esconden y la frase «pasa por la tienda» cambia por «escríbenos por WhatsApp». Si hay, hace falta la dirección y el horario.

**Propuesta.** Qué te parece si lo dejamos en «sin tienda física» si todo se vende por internet y se envía desde la bodega. Razón: menos opciones que confundan.

**Alternativa.** Con tienda: retiro y pago allá.

**Quién más opina.** Contadora (si hay local, hay más cosas que declarar).

**Qué pasa en el sistema.** Configuración de despliegue DCASA_TIENDA_FISICA (0 = sin tienda; 1 = con tienda). Hoy está en 0. Lo cambia el equipo técnico.

**Bloquea abrir.** Sí

### 81. Cuándo abrimos: compra de ensayo y tu «sí»

**La pregunta.** ¿Cuál es el plan para el primer día de venta? ¿Quién hace la compra de ensayo y quién da el «sí»?

**Por qué importa.** Nada se publica sin tu «sí» y sin capturas. Hay cosas que solo se prueban con cuentas reales (Yappy en el celular del motorizado, tarjeta, conciliación).

**Propuesta.** Qué te parece si tú misma haces una compra de ensayo con dinero real (una de pago completo y una con abono) y otra con el motorizado, y si todo cuadra en el Inicio y en Cuadre contable, das el «sí». Razón: es la prueba que más se parece a un cliente real.

**Alternativa.** Abrir primero a un grupo pequeño de conocidos.

**Quién más opina.** Contadora (que revise el Cuadre contable de las compras de prueba).

**Qué pasa en el sistema.** Se despliega con el equipo técnico solo con tu aprobación. Cuadre: Facturación › Reportes contables › «Cuadre contable».

**Bloquea abrir.** Sí

### 82. Cómo se ordena el menú del panel y cómo se llaman las cosas

**La pregunta.** ¿Qué siete cosas ves siempre arriba en el menú y cuáles quedan en «Ver más»? ¿Dices «cotización» o «pedido»? ¿Usas CRM y Compras?

**Por qué importa.** Doña Luz viene de Shopify, y el menú debe parecerse a lo que ya conoce. Hoy «Nuevo pedido» y «Nueva cotización» son lo mismo con dos nombres.

**Propuesta.** Qué te parece si arriba van: Inicio, Pedidos, Envíos, Productos, Clientes, Marketing y Análisis, y el resto en «Ver más». Usamos solo «pedido». Y si no vas a usar CRM ni Compras, los escondemos. Razón: lo que usas cada día a un clic y lo demás fuera del camino.

**Alternativa.** Otro orden o dejar todo a la vista.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo cambia el equipo técnico (menú y nombres). Los grupos y atajos de teclado se definen contigo con capturas del panel de Shopify.

**Bloquea abrir.** No

### 83. El nombre «Zona de Ataque» y sus menús

**La pregunta.** ¿Con qué nombre quieres ver lo que hoy se llama «Zona de Ataque», «Libro de la Zona» y «Esfuerzo de la Zona»?

**Por qué importa.** Son nombres de otro negocio y suenan raros. Es la pantalla donde la persona de ventas cierra pedidos y los manda al chofer.

**Propuesta.** Qué te parece si el nombre es «Cierre de pedidos». Razón: dice lo que es y no necesita explicación. Tú puedes escoger otro.

**Alternativa.** Dejarlo como está.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Lo cambia el equipo técnico en los nombres de menú.

**Bloquea abrir.** No

### 84. Cómo se ve registrar un cobro en el panel

**La pregunta.** Al cobrar una venta, ¿quieres que el cobro principal sean tres botones grandes (Efectivo, Yappy, Tarjeta) con Banco como segunda opción?

**Por qué importa.** Registrar un cobro es el mayor dolor de cabeza del panel hoy.

**Propuesta.** Qué te parece si sí: tres botones grandes y Banco como segunda opción. Razón: es lo que más se usa en una tienda como la tuya.

**Alternativa.** Dejar como está (todo en una lista).

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Pantalla «Cobrar» de la venta guiada (módulo de venta guiada). Lo cambia el equipo técnico.

**Bloquea abrir.** No

### 85. El tamaño de la caja (servidor) y su gasto

**La pregunta.** ¿Está bien el tamaño del servidor que viene por defecto?

**Por qué importa.** Cuesta dinero cada mes. Según nuestros apuntes, el tamaño de arranque anda por los $28 a $31 al mes si está siempre encendido (confirmamos con la primera factura).

**Propuesta.** Qué te parece si empezamos con el tamaño por defecto y revisamos la factura el primer mes. Razón: no pagar de más antes de saber cuánta gente entra.

**Alternativa.** Subirlo antes de abrir si esperas mucho tráfico.

**Quién más opina.** Nadie más.

**Qué pasa en el sistema.** Configuración de despliegue (docs/DESPLIEGUE.md). Se cambia con una línea.

**Bloquea abrir.** No

---

## Orden sugerido de la reunión (30 a 40 minutos)

Empieza por lo que bloquea abrir y lo que solo ella sabe. Muchas se responden con un sí o un no; las de abogada o contadora no se deciden en la reunión: solo se anota qué se les va a pedir.

**Minutos 0 a 5. Arranque: qué vendemos y qué datos faltan**

- #61 ¿Qué vende MidaPTY exactamente?
- #80 ¿Hay tienda física?
- #78 WhatsApp, redes, dirección, horario y correo del pie de la tienda
- #69 Datos legales de la empresa
- #79 Dominio midapty.com y correos de la tienda

**Minutos 5 a 13. Envío y motorizados**

- #13 Zonas, tarifas de envío y desde dónde sale el pedido
- #14 La dirección: ¿«Escribir» o «Mapa» primero?
- #15 «Entrega a domicilio» ya marcada
- #16 Cuándo el motorizado entrega: solo con PAGADO o también con «Caja confirmó»
- #18 Envío gratis: desde cuánto
- #17 Cuánto se le paga al motorizado, y qué pasa con el envío gratis
- #19 Saber qué persona cobró en la puerta

**Minutos 13 a 22. Dinero y abono**

- #4 Los tramos del abono mínimo
- #7 Cómo paga el cliente el saldo
- #1 El envío va en el saldo, y se fija antes del abono
- #2 Cuánto espera un pedido sin confirmar, y tope para pagar al recibir
- #11 Cuántos días tarda en salir un pedido (lo que le decimos al cliente)
- #3 Cuentas reales de Yappy y Tilopay (y qué pagos manuales se apagan)
- #8 Dónde sí vale el abono: domicilio y ofertas
- #5 Cómo se calcula el abono de un carrito con varias cosas
- #6 Cupones, puntos y combos: ¿cambian el abono?
- #9 Cuántos abonos abiertos puede tener un cliente
- #10 Quién confirma los pedidos con abono o contra entrega, y cuándo
- #12 Cómo se llaman los botones del cliente

**Minutos 22 a 26. Seguridad**

- #53 Segundo paso con la app para Gerencia y Caja
- #55 ¿Un rol «Bodega» aparte de Vendedora?
- #56 Quién puede cambiar los datos de un producto
- #57 Frenos de Cloudflare contra intentos de entrada
- #42 Pedidos de la web sin vendedora
- #54 Qué inteligencia artificial usan los asistentes y cuánto gastar

**Minutos 26 a 31. Catálogo e inventario**

- #58 Precio al público: ¿el «precio sugerido» del proveedor?
- #59 El costo de cada producto
- #60 Quién cuenta el inventario
- #65 Vender sin existencias: avisar o bloquear
- #64 Costo estándar o costo promedio
- #67 Camas y colchones: ¿se quedan?
- #66 Categorías: ¿las 4 actuales alcanzan?
- #62 Textos y fotos del proveedor que hay que limpiar
- #63 Productos cuyo precio sugerido no deja ganancia

**Minutos 31 a 36. Tienda y urgencia**

- #43 Urgencia con fecha real: relojes, cuentas regresivas y palabras
- #44 Oferta del día: cuánto descuento y cuántos productos
- #45 Promociones «lleva 3, paga 2» o 2x1
- #46 El rojo de las insignias
- #47 «Últimas unidades» solo con inventario confiable
- #48 Velocidad del carrusel de la portada
- #49 Recordatorios al visitante
- #50 Cómo se escribe el dinero: «$203.00» o «$ 203,00»

**Minutos 36 a 40. Marca rápida, y lo que se manda a la abogada y a la contadora**

- #74 Fondo de la tienda: blanco o crema
- #75 Dorado para letra pequeña
- #76 Pesos de la letra Poppins
- #77 Ícono de perfil para redes y pestaña
- #73 Frase de portada, buscadores y la imagen para compartir en redes
- #20 Al liquidar al motorizado, ¿se cobra sola la factura del cliente?
- #21 Avisos de choferes y límites de intentos
- #22 PIN de los choferes: bloqueos y cuándo cambiarlo
- #23 Quién asigna los pedidos a los choferes y cuántos puede llevar cada uno
- #41 Quién puede cancelar un pedido sin factura
- #38 Reembolsos: quién los hace y cómo
- #40 Producto devuelto en mal estado: a dónde va

**Para la abogada** (se anota qué pedirle, no se decide): #35, #36, #37, #39, #68, #70, #71.

**Para la contadora** (se anota qué pedirle, no se decide): #26, #27, #30, #28, #31, #29, #32, #33, #34.

**Se deja para después de abrir:** #51, #52, #24, #25, #72, #82, #83, #84, #85.

**Se organiza aparte con ella (plan de apertura):** #81.

Si el tiempo se acaba: solo las que dicen «Sí» en la columna «Bloquea abrir» de la tabla, y el resto se manda por escrito.

---

## Tabla resumen

| # | Decisión | Propuesta | Quién más opina | Bloquea abrir |
|---|---|---|---|---|
| 1 | El envío va en el saldo, y se fija antes del abono | Envío en el saldo y fijado antes | Contadora | Sí |
| 2 | Cuánto espera un pedido sin confirmar, y tope para pagar al recibir | 2 días para confirmar; tope $100 (propuesta) | Contadora | Sí |
| 3 | Cuentas reales de Yappy y Tilopay (y qué pagos manuales se apagan) | Solo Tilopay y Yappy Comercial reales; manuales apagados | Contadora | Sí |
| 4 | Los tramos del abono mínimo | $25 a <$50 → $10; $50 a $70 → $15 (ejemplos; ella confirma tramos) | Nadie más | Solo el abono |
| 5 | Cómo se calcula el abono de un carrito con varias cosas | Suma por artículo; lo barato va completo | Nadie más | Solo el abono |
| 6 | Cupones, puntos y combos: ¿cambian el abono? | Abono sobre lo que paga; cupones bajan el saldo | Nadie más | No |
| 7 | Cómo paga el cliente el saldo | Saldo al recibir; Yappy/tarjeta del saldo después | Contadora | No |
| 8 | Dónde sí vale el abono: domicilio y ofertas | Solo domicilio; también en ofertas | Nadie más | No |
| 9 | Cuántos abonos abiertos puede tener un cliente | Máximo 2 abonos abiertos por cliente (propuesta) | Nadie más | No |
| 10 | Quién confirma los pedidos con abono o contra entrega, y cuándo | Caja o Gerencia, el mismo día | Nadie más | No |
| 11 | Cuántos días tarda en salir un pedido (lo que le decimos al cliente) | 2 días hábiles desde el abono (propuesta) | Quien maneje la bodega | No (conviene antes) |
| 12 | Cómo se llaman los botones del cliente | «Reservar con abono» / «Pagar todo hoy» | Abogada | No |
| 13 | Zonas, tarifas de envío y desde dónde sale el pedido | Tabla corta de zonas con precio fijo | Contadora | Sí |
| 14 | La dirección: ¿«Escribir» o «Mapa» primero? | «Escribir» marcado de entrada | Nadie más | Sí |
| 15 | «Entrega a domicilio» ya marcada | «Entrega a domicilio» marcada de entrada | Nadie más | Sí |
| 16 | Cuándo el motorizado entrega: solo con PAGADO o también con «Caja confirmó» | Entrega solo con PAGADO | Contadora | Sí |
| 17 | Cuánto se le paga al motorizado, y qué pasa con el envío gratis | Tarifa fija por entrega que manda, también con envío gratis | Contadora | Sí |
| 18 | Envío gratis: desde cuánto | Envío gratis desde $50 (propuesta) | Contadora | No |
| 19 | Saber qué persona cobró en la puerta | Un enlace y un PIN por motorizado | Nadie más | No |
| 20 | Al liquidar al motorizado, ¿se cobra sola la factura del cliente? | Sí, cobrar sola al liquidar | Contadora | No |
| 21 | Avisos de choferes y límites de intentos | 30 min / 24 h / 6 h; 5 intentos | Nadie más | No |
| 22 | PIN de los choferes: bloqueos y cuándo cambiarlo | Desbloqueo rápido; PIN nuevo si se pierde el celular o cada 6 meses | Nadie más | No |
| 23 | Quién asigna los pedidos a los choferes y cuántos puede llevar cada uno | Asigna Gerencia o la Zona; sin tope al inicio | Nadie más | No |
| 24 | Avisarle al cliente por WhatsApp «va en camino» | Después de abrir | Nadie más | No |
| 25 | Empresas de mensajería (Servientrega, DHL u otras) | Solo motorizados propios al abrir | Quien negocie con la empresa y la contadora | No |
| 26 | ¿La tienda cobra ITBMS en sus precios? | Preguntar a la contadora; sin cambios hasta su respuesta | Contadora | Sí |
| 27 | ITBMS del envío | Preguntar a la contadora | Contadora | Sí |
| 28 | Factura electrónica | Preguntar a la contadora | Contadora | Sí |
| 29 | Cuenta contable para el envío por pagar | La contadora escoge la cuenta de pasivo | Contadora | Sí |
| 30 | Factura y ITBMS cuando el cliente solo abona | Que la contadora revise anticipo, ITBMS y cuenta | Contadora | Solo el abono |
| 31 | Facturar sola al pagar por internet | A mano de Caja al inicio | Contadora | No |
| 32 | Cuenta «efectivo en manos de choferes» | Preguntar a la contadora si hace falta | Contadora | No |
| 33 | Retenciones y comisión de Yappy y Tilopay | Preguntar a la contadora | Contadora | No |
| 34 | Comisiones y puntos: ¿salen de la venta sin el envío? | Sí, sin envío (como quedó) | Contadora | No |
| 35 | Política del abono: qué pasa con el dinero si el cliente no recibe o no completa | No inventar: tú dices qué quieres, la abogada redacta | Abogada y contadora | Sí |
| 36 | Cambios y devoluciones de la tienda | Tú decides lo comercial; la abogada redacta y revisa | Abogada | Sí |
| 37 | Garantía | Decir solo lo que puedas respaldar; la abogada revisa | Abogada | Sí |
| 38 | Reembolsos: quién los hace y cómo | Solo Gerencia, mismo medio, con nota | Abogada y contadora | Sí |
| 39 | Cliente que no recibe en la puerta | Gerencia decide cada caso con nota, mientras la abogada define | Abogada y contadora | Solo el abono |
| 40 | Producto devuelto en mal estado: a dónde va | Dañado a «Mermas»; bueno vuelve a su lugar | Contadora | No |
| 41 | Quién puede cancelar un pedido sin factura | Solo Caja y Gerencia | Nadie más | No |
| 42 | Pedidos de la web sin vendedora | Mantener sin vendedora | Nadie más | No |
| 43 | Urgencia con fecha real: relojes, cuentas regresivas y palabras | Solo urgencia con fecha real; sin «cuotas» | Abogada | No |
| 44 | Oferta del día: cuánto descuento y cuántos productos | 10 % y 3 productos al día (propuesta) | Contadora | No |
| 45 | Promociones «lleva 3, paga 2» o 2x1 | Una sola promo 3x2 con fecha real (propuesta) | Nadie más | No |
| 46 | El rojo de las insignias | Aprobar #C62828 solo para señales | Nadie más | No |
| 47 | «Últimas unidades» solo con inventario confiable | Solo después del primer conteo | Nadie más | No |
| 48 | Velocidad del carrusel de la portada | 1 segundo (propuesta, revisar en celular) | Nadie más | No |
| 49 | Recordatorios al visitante | Recordatorio a los 5 min; aviso al salir una vez | Nadie más | No |
| 50 | Cómo se escribe el dinero: «$203.00» o «$ 203,00» | «$203.00» en todas partes | Nadie más | No |
| 51 | Programa de Socios (puntos): ¿lo quieres y con qué cifras? | Programa apagado hasta tener números | Abogada y contadora | No |
| 52 | Programa de vendedores y comisiones | Apagado al abrir | Abogada y contadora | No |
| 53 | Segundo paso con la app para Gerencia y Caja | Sí para Gerencia y Caja | Nadie más | Sí |
| 54 | Qué inteligencia artificial usan los asistentes y cuánto gastar | Proveedor que no entrene; tope mensual | Abogada | Sí |
| 55 | ¿Un rol «Bodega» aparte de Vendedora? | Sí, rol Bodega con lo mínimo | Nadie más | No |
| 56 | Quién puede cambiar los datos de un producto | Vendedora: nombre, descripción y fotos | Nadie más | No |
| 57 | Frenos de Cloudflare contra intentos de entrada | Activar, primero en pruebas | Nadie más | No |
| 58 | Precio al público: ¿el «precio sugerido» del proveedor? | Sugerido como punto de partida; revisar los más vendidos | Nadie más | Sí |
| 59 | El costo de cada producto | Cargar primero los más vendidos | Contadora | Sí |
| 60 | Quién cuenta el inventario | Bodega cuenta; Gerencia aplica | Nadie más | Sí |
| 61 | ¿Qué vende MidaPTY exactamente? | Confirmar con una frase tuya | Nadie más | Sí |
| 62 | Textos y fotos del proveedor que hay que limpiar | Sí, limpiar con botón «Deshacer» | Abogada | Sí |
| 63 | Productos cuyo precio sugerido no deja ganancia | Revisarlos uno por uno; siguen archivados | Nadie más | No |
| 64 | Costo estándar o costo promedio | Estándar al inicio; la contadora confirma | Contadora | No |
| 65 | Vender sin existencias: avisar o bloquear | Avisar y dejar continuar | Nadie más | No |
| 66 | Categorías: ¿las 4 actuales alcanzan? | Reubicar los 4; subcategorías después | Nadie más | No |
| 67 | Camas y colchones: ¿se quedan? | Quitar del panel | Nadie más | No |
| 68 | Quién escribe los términos, la privacidad y los textos de garantía | La abogada redacta; nosotros cargamos | Abogada | Sí |
| 69 | Datos legales de la empresa | Dártelos para cargar | Contadora | Sí |
| 70 | «Quiere recibir novedades por correo»: ¿marcado o sin marcar? | Sin marcar; la abogada revisa | Abogada | Sí |
| 71 | Canje de puntos por dinero en efectivo | No ofrecer; plantear a la abogada | Abogada y contadora | No |
| 72 | Panel: ¿«usted» de Odoo o «tú»? | Dejarlo; unificar después | Nadie más | No |
| 73 | Frase de portada, buscadores y la imagen para compartir en redes | Tú das una frase; nosotros armamos el resto | Abogada | Sí |
| 74 | Fondo de la tienda: blanco o crema | Blanco | Nadie más | No |
| 75 | Dorado para letra pequeña | #8A6D12 solo para letra chica | Nadie más | No |
| 76 | Pesos de la letra Poppins | Agregar Medium y SemiBold | Nadie más | No |
| 77 | Ícono de perfil para redes y pestaña | Cuadrado azul marino con «M» dorada | Nadie más | No |
| 78 | WhatsApp, redes, dirección, horario y correo del pie de la tienda | Dártelos para cargar | Nadie más | Sí |
| 79 | Dominio midapty.com y correos de la tienda | Dos buzones: ventas y atención | Nadie más | Sí |
| 80 | ¿Hay tienda física? | Sin tienda física | Contadora | Sí |
| 81 | Cuándo abrimos: compra de ensayo y tu «sí» | Compra de ensayo tuya y luego el «sí» | Contadora | Sí |
| 82 | Cómo se ordena el menú del panel y cómo se llaman las cosas | 7 arriba; «pedido»; esconder CRM y Compras | Nadie más | No |
| 83 | El nombre «Zona de Ataque» y sus menús | «Cierre de pedidos» (cámbialo si quieres) | Nadie más | No |
| 84 | Cómo se ve registrar un cobro en el panel | Tres botones grandes: Efectivo, Yappy, Tarjeta | Nadie más | No |
| 85 | El tamaño de la caja (servidor) y su gasto | Tamaño por defecto; revisar el primer mes | Nadie más | No |

---

## Qué quedó sin proponer, y por qué

- **Cifras de impuestos y facturación** (ITBMS, factura electrónica, retenciones): no se propone ningún valor ni regla. Se plantea la pregunta a la contadora (decisiones #26, #27, #30, #28, #33).
- **Textos legales** (términos, privacidad, garantía, cambios y devoluciones, política del abono): no se propone texto. Solo qué debe cubrir y que los redacte o revise la abogada (decisiones #35, #36, #37, #68).
- **Plazos y condiciones de devolución o retención del abono**: no se proponen cifras. Los pone Doña Luz con la abogada (decisión #35).
- **Cifras del programa de Socios y de vendedores** (puntos por dólar, valor del punto, comisiones): no se proponen; hoy todo está vacío y apagado a propósito (decisiones #51, #52).
- **Cuenta contable del envío por pagar y cuenta de efectivo en manos de choferes**: las escoge la contadora (decisiones #29, #32).
- **Tarifas de envío y tarifa por entrega del motorizado**: se propone la forma (tabla corta de zonas, tarifa fija por entrega) pero ningún monto: lo dice Doña Luz (decisiones #13, #17).
- **Costo de cada producto, RUC, razón social, dirección, WhatsApp, redes, horario y frase de portada**: son datos que solo ella tiene (decisiones #59, #69, #78, #73).
- **Tope de pedidos por chofer y tope de gasto de la inteligencia artificial**: se propone el criterio pero no la cifra (decisiones #23, #54).
- **Tope de abonos por cliente** (#9): se propone un valor de arranque, pero ese ajuste todavía no existe en el sistema.
- **Valores marcados «propuesta, cámbialo si quieres»**: umbral de envío gratis, tope y días para confirmar, plazo de despacho, alertas, oferta del día, promo 3x2, carrusel, recordatorio y PIN. Son puntos de partida razonables, no cifras del negocio ni reglas legales.

Los dos ejemplos de abono ($25 a $50 → $10 y $25 a $70 → $15) vienen del dueño del proyecto, se solapan y son solo ejemplos; Doña Luz debe confirmar los tramos reales (decisión #4).

## De dónde sale cada tema

Informes de abono por precio (D2 a D17), cobro del chofer, panel, órdenes, marca e impulso, y las auditorías (cobro del motorizado, inventario y catálogo, seguridad y roles, tienda móvil, panel móvil, textos). En el repositorio: `docs/AUDITORIA_CONTABLE.md`, `docs/PENDIENTES_DEL_CLIENTE.md`, `docs/superpowers/ESTADO.md`, `docs/IMPULSO.md`, `docs/SEGURIDAD_ACCESO.md`, `docs/PERMISOS.md`, `docs/CHOFERES.md`, `docs/PLAZO_ENTREGA_WEB.md` y los hand-backs de los paquetes ya integrados en `integracion/ola2`.

**No verificado:** no se corrió el sistema para esta redacción; las rutas de menú y los valores de arranque salen del código y los documentos de `integracion/ola2`. Lo que dice «Hoy…» refleja esas fuentes y puede haber cambiado.
