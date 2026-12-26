# Lo que falta que decida Tommalo

Escrito en palabras sencillas. Cada punto dice **qué se necesita**, **por qué importa** y **qué recomendamos**. Mientras no
haya respuesta, la base queda con un valor seguro (o vacío) y nada se inventa. Las preguntas más importantes van primero.

## 1. ¿Tommalo es el proveedor, o compra a otro proveedor? — CONTESTADA (2026-11-29)
- **Respuesta de la persona dueña:** Tommalo **es proveedor en Panamá**: compra en China, trae la mercadería a Panamá y la
  vende como proveedor. Además quiere llevar al cliente final igual que D'CASA (ver [PLAN_TRES_ETAPAS.md](PLAN_TRES_ETAPAS.md)).
- **Qué cambia (decisión del 2026-11-29): cada variante lleva tres precios.** **Costo** (lo que cuesta cada unidad traída de
  China, puesto en Panamá; lo escribe la persona; al cargar queda **vacío**), **precio para revendedores** (informativo, el de
  Dropi; al cargar sale del «costo proveedor» del archivo) y **precio de venta** (el público; sale del «precio sugerido»).
  El «costo proveedor» de Dropi **no es el costo de Tommalo**: es su precio a revendedores. Solo Gerencia ve el costo y el
  precio para revendedores; en la web, el chat, Juan, los documentos y los vendedores solo aparece el precio de venta.
- **Falta:** que la persona escriba el costo de cada producto (una lista «Precios y costos» en Inventario permite
  editarlos en bloque) cuando quiera ver ganancias.

## 2. ¿El precio al público es el «precio sugerido» de Dropi?
- **Por qué importa:** el catálogo trae precio sugerido de 8 a 94 USD. Si no es el que se va a cobrar, hay que decir cuál.
- **Recomendamos:** usar el sugerido solo como punto de partida y que el cliente revise los productos más vendidos.

## 3. ¿Tommalo cobra ITBMS (el impuesto del 7 %)?
- **Por qué importa:** cambia todos los precios que ve el cliente y las facturas.
- **Hoy (2026-12-26):** apagado (`DCASA_COBRA_ITBMS=0` en `docker/negocio.env`): el cliente paga el precio que ve. El
  dueño pidió dejar el 7 % por defecto y quitarlo a mano cuando haga falta. **Falta que diga** si va sumado al pagar (`1`)
  o ya metido en el precio (`incluido`). Las dos formas están listas; también se cambia sin desplegar en *Ajustes › Sitio
  web › «ITBMS (7 %)»*, y a una sola venta se le quita con «Quitar ITBMS» en la cotización.
- **Recomendamos:** confirmarlo con quien lleve la contabilidad antes de abrir al público.

## 4. ¿Tommalo tiene tienda física?
- **Por qué importa:** si tiene, el cliente puede «retirar en tienda» y «pagar en la tienda» (y hace falta la dirección y el
  horario). Si no, esas opciones se esconden.
- **Hoy:** sin tienda física (`DCASA_TIENDA_FISICA=0`).
- **Recomendamos:** dejarlo en «sin tienda» si todo se vende por internet y se envía desde bodega.

## 5. ¿Desde dónde despacha Tommalo y en qué vehículo?
- **Por qué importa:** el sistema calcula el costo del envío desde un «punto de salida». Hace falta el lugar de salida y si
  los envíos van en moto, carro, o con o sin corredores (mensajeros por zona).
- **Hoy:** el punto de salida y las tarifas están **vacíos** (no se copian los de otros negocios).
- **Recomendamos:** que el cliente diga dónde está su bodega y quién reparte; con eso se arman las zonas y la tarifa, que
  la aprueba Gerencia.

## 6. Logo y colores
- **Qué se necesita:** el logo (imagen con fondo transparente) y los colores de la marca. No hay archivo de logo (las fotos
  antiguas llevan la marca «TOMMALO.CO», que no sirve de logo).
- **Hoy:** una «T» gris como marcador y colores neutros ([MARCA_MIDAPTY.md](MARCA_MIDAPTY.md)).
- **Recomendamos:** enviar el logo en PNG y dos colores (uno oscuro para letras y uno de acento).

## 7. ¿El repositorio se queda público o pasa a privado?
- **Por qué importa:** hoy cualquiera puede ver el código en GitHub. **El catálogo con costos, contactos y claves no se
  sube hasta decidir esto.** En privado, los «Environments» de GitHub (donde viven las claves) cuestan un plan de pago.
- **Recomendamos:** privado antes de subir el catálogo real, y pagar el plan de GitHub que haga falta.

## 8. Dominio propio
- **Qué se necesita:** el nombre del dominio (por ejemplo `tommalo.…`) y que esté en la cuenta de Cloudflare del cliente.
- **Hoy:** sin dominio; el sitio respondería en una dirección `workers.dev` ([DOMINIO.md](DOMINIO.md)).

## 9. Qué inteligencia artificial usar para los asistentes
- **Por qué importa:** unos modelos guardan las conversaciones para entrenarse; la política de privacidad lo tiene que
  decir. También cuesta dinero por uso.
- **Hoy:** sin proveedor elegido y sin claves.
- **Recomendamos:** elegir uno que **no** entrene con las conversaciones y poner un tope de gasto mensual.

## 10. Datos de la empresa
- **Qué se necesita:** RUC y dígito verificador, razón social, dirección, teléfono, correo y WhatsApp de atención, redes y horario.
- **Hoy:** todo vacío o `PENDIENTE` (se escribe en *Ajustes › Empresas*, no en el repositorio).

## 11. Textos legales y del sitio
- **Qué se necesita:** política de privacidad, términos, garantía y cambios, revisados por su asesoría legal; y el mensaje
  de la portada (titular, beneficios, preguntas frecuentes).
- **Hoy:** textos legales provisionales, sin plazos ni promesas. El titular de la portada ya está puesto (2026-12-16:
  «Date ese gusto hoy», a pedido del dueño; se cambia en `views/homepage_templates.xml`).

## 12. Catálogo
- **Qué se necesita:** la decisión de la pregunta 7 y luego dar el «sí» para subirlo.
- **Estado:** 183 productos, 598 variantes, 13 428 unidades y 992 imágenes ya preparados en la computadora del cliente
  (módulo `dcasa_catalogo_tommalo`). 40 productos están incompletos y 70 descripciones traen correos. No se sube todavía.
- **Estado (2026-11-29):** el catálogo real ya está en la rama `catalogo/tommalo-datos` (repositorio privado); falta integrarlo con tu «sí»
  y arreglar el cargador para ese archivo ([CATALOGO.md](CATALOGO.md)).
- **Cargador (probado solo con datos de ejemplo):** `addons/dcasa_catalogo/origen.py` lee el JSON de origen, quita los correos de las
  descripciones, ordena en Belleza/Hogar/Salud/Otro y deja todo **sin publicar, sin existencias y con el costo vacío**, y llena el precio para revendedores y el de venta. Probado solo
  con datos de ejemplo inventados. Falta el archivo real y que la persona confirme que el **precio público es el
  sugerido** (pregunta 2). Los productos sin categoría quedan en «Otro» y los que no traen precio no se crean.

## 13. Programas de puntos y de vendedores
- **Qué se necesita:** si Tommalo quiere programa de puntos («Socios») o de vendedores, y sus cifras.
- **Decisión nueva (2026-11-29):** los vendedores deberían poder **cobrar en efectivo** (hoy solo cambian puntos por mercancía).
  Eso exige el dictamen escrito del abogado laboral y de la contadora; **no se construye ni se enciende todavía**.
- **Hoy:** apagados, todas las cifras en `PENDIENTE`.

## 14. Financieras y formas de pago
- **Qué se necesita:** qué formas de pago ofrece (Yappy, tarjeta, transferencia, efectivo).
- **Hoy:** el sistema trae de la plantilla las formas «Efectivo», «Yappy» y «Tarjeta» y dos financieras (Tafi y Crediviva)
  de otro negocio. **Recomendamos quitar las financieras** si Tommalo no las usa (se archivan en Odoo).

## 15. Tamaño de la caja del servidor
- **Hoy:** `standard-1` (la de la plantilla, unos 28-31 USD al mes si está encendida siempre). Se cambia con una línea.
- **Recomendamos:** empezar así y revisar la factura el primer mes.

## 16. Pago contra entrega (pago al recibir) — CONSTRUIDO (2026-11-29; probado por clases, corrida completa en curso), falta confirmar las reglas
- **Decisión de la persona dueña (2026-11-29):** «Si pueden pasar contra entrega estupendo… entre más formas posible mejor».
  Está construido, en el repositorio, y se puede apagar en Odoo (Proveedores de pago). Diseño: [pago-contra-entrega-diseno](superpowers/specs/2026-11-29-pago-contra-entrega-diseno.md).
- **Reglas propuestas (confirmar con el cliente; se cambian sin programar):**
  1. Solo en **entrega a domicilio** y con la **ubicación** del cliente pedida, como hoy.
  2. El pedido **aparta las existencias** y queda **«por confirmar»** hasta que el equipo lo confirma, antes de despachar.
  3. **Nunca se marca pagado solo**: lo registra una persona cuando cobra.
  4. El comprobante y la página del chofer dicen **cuánto cobrar**.
  5. Si **no se entrega**, se anula y las existencias vuelven.
  6. Las **comisiones y los puntos** se dan solo cuando el cobro está registrado.
  7. **Tope de monto** configurable: hoy **vacío** (sin tope; no inventamos cifras).
- **Quién entrega y cobra (respondido 2026-11-29):** **repartidores propios y externos**, y la posibilidad de **integrar las APIs
  de empresas de mensajería** (Servientrega, DHL y otras). Cada entrega lleva un **transportista** que asigna el equipo
  (repartidor propio, repartidor externo o empresa de mensajería), con **control del efectivo** (cuánto debía cobrar, cobrado,
  entregado a la empresa, pendiente y diferencia). **No se decide todavía el vehículo ni el punto de salida.**
- **Preguntas para el cliente:**
  - ¿**Cómo rinde el efectivo** quien cobra (cada día, por transferencia, en la bodega)?
  - ¿**Qué pasa con un rechazo** (el cliente no abre, no tiene el dinero o no lo quiere)? ¿Se cobra el envío?
  - ¿**Hasta cuánto dinero** se acepta pagar al recibir (tope) y en **qué zonas**?
  - ¿Se pide un **adelanto** (por ejemplo, el envío por Yappy) para evitar pedidos que no se reciben?

## 17. Empresas de mensajería con API (Servientrega, DHL y otras) — solo un punto de extensión, sin conectores
- **Qué hay hoy:** Odoo 19 Community **no trae** conectores de mensajería para estas empresas (en `vendor/odoo/addons` solo
  están `delivery`, `delivery_mondialrelay`, `delivery_stock_picking_batch` y `stock_delivery`; DHL, UPS y FedEx no están).
  El sistema deja un **punto de extensión** documentado para conectarlas más adelante; **no se construye ningún conector
  todavía**. Mientras tanto la guía o el número de rastreo de una empresa externa se escribe a mano.
- **Nada confirmado:** no sabemos si la API de **Servientrega Panamá** existe ni cómo funciona. La API de **DHL Express** exige
  una cuenta de cliente activa y **no confirmamos** que ofrezca contra entrega.
- **Qué pedir a cada empresa (una por una):**
  1. **Contrato o cuenta** de cliente (¿se puede abrir para una tienda en línea de Panamá? ¿costo o mínimo mensual?).
  2. **Documentación de la API** (en español o inglés) y qué permite: cotizar, crear la guía, rastrear, imprimir la etiqueta.
  3. **Credenciales de prueba** (ambiente de pruebas; solo los **nombres** de las claves van al sistema, nunca por chat).
  4. **¿Ofrece contra entrega?** (cobrar al recibir en nombre de Tommalo), en qué zonas y con qué tope.
  5. **Cómo liquida el efectivo**: cada cuánto, por transferencia a qué cuenta, qué descuenta (comisión) y cómo se reporta.
  6. Qué pasa con un **rechazo** o devolución (¿se cobra el envío?) y los **plazos** de entrega por zona.
- **Propuesta:** empezar con repartidores propios y externos (sin API) y conectar una empresa solo cuando tenga contrato y
  documentación.

## 18. Formas de pago: qué cuenta falta para encender cada una
- **Hoy:** el sistema trae **todas listas**; se encienden cuando existan las cuentas. Qué necesita cada una (solo nombres de
  claves) está en [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md#formas-de-pago-qué-cuenta-y-qué-claves-necesita-cada-una-solo-nombres).
- **Qué se necesita decidir/entregar:** una **cuenta bancaria** (transferencia), el **Yappy** de la tienda, una cuenta de
  **Yappy Comercial** (botón) y una de **Tilopay** (tarjeta). Mientras tanto, la persona elige cuáles encender.
- **Propuesta (no construida, solo si el cliente quiere):** **PagueloFacil** como alternativa panameña para tarjeta y Yappy.
  No se agrega ningún proveedor sin su «sí».
