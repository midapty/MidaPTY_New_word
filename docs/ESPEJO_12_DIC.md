# Espejo del 12 de diciembre de 2026

> Rama: `paquete/espejo-12-dic` (sale de `integracion/ola2`). Fuente: la rama de la tienda de referencia
> `claude/merge-rama-to-main-ty3koz` (426 cambios por delante de su `main`, el último del 12-dic 07:59 UTC).
> Nuestro espejo anterior era el del 11 de diciembre (`espejo/dcasa-2026-12-11`).

MidaPTY sigue la regla del dueño: **espejo exacto y al día de la tienda de referencia, con cero nombres de ella a la
vista, y aportando lo que sirva**. Este documento dice, en palabras sencillas, qué trajo la referencia, qué se pasó,
qué no y por qué, y qué cosas hay que decidir.

## 1. Qué trae de nuevo la referencia

| Tema | Qué es |
|---|---|
| Plazo de entrega a domicilio | Una frase de plazo en la entrega, el pago, la confirmación, el correo y Mi cuenta (solo con entrega a domicilio, nunca con retiro en tienda). |
| «Web: pago pendiente» | Las compras de la web confirmadas sin pago salen aparte, avisan a quien vende, vencen (viene apagado) y dejan pista de un posible pago. |
| Compras web, plantillas de la API, firmas de Muse | Arreglos y pantallas de apoyo (plantillas de WhatsApp de Meta con su semilla, firma del asistente que nunca llega al cliente). |
| Choferes | «Mandar al chofer» desde la Zona, modo «solo los que manda la Zona», aviso por WhatsApp, orden de la lista, candado del tope de pedidos a la vez (ya no deja pasar dos toques seguidos), índice del aviso sin duplicar, claves push (VAPID) que llegan al contenedor, íconos. |
| Zona de Ataque | Ventana de 24 horas de WhatsApp a la vista (cola, ficha, herramientas); una venta solo es de la Zona si se le escribió al cliente antes del pago; comisión aditiva y semanas completas; «lo que no es de la Zona vale cero» en toda suma; la cola ya no hace una consulta por fila (rendimiento). |
| Combos «Cama + colchón» | La ficha no ofrece un colchón sin unidades libres; 22 pruebas que no corrían ahora corren. |
| Calidad y CI | Pruebas que existían pero nadie importaba, y una prueba que avisa si un `test_*.py` no lo importa ningún `tests/__init__.py`. |
| Brian | La nota que escribe el chofer pasa por `_neutralizar` antes de llegar al modelo. |
| Juan | `horario_fin` 23.99 (23.9999 se redondeaba a 24:00 y `GET /config` daba error 500); retoma el seguimiento con el QR caído; prueba de integración del horario abierto. |
| Edge y puente de WhatsApp | Pruebas nuevas (claves push en el contenedor, umbral de memoria del aviso de «bucle»). |
| Mi cuenta, cuarto, interfaz, catálogo, base | Plazo en el detalle de la compra, extras opcionales del cuarto, tablero y «Chatbot, web y Zona», lista de arranque y de `make init`. |

Alcance medido: 315 archivos distintos entre su `main` y la rama (sin `fuentes/` ni `docs/historico`).

## 2. Qué se pasó

Se hizo una mezcla de tres vías por archivo (lo nuestro, la versión base de la referencia y su versión nueva):
170 archivos mezclados sin choque, 41 archivos nuevos, 79 que ya eran iguales. Todo lo agregado se volvió a marcar:
el nombre del negocio sale de una sola fuente (`NEGOCIO_NOMBRE`), el teléfono de ejemplo es `6000-0001`, la ciudad es
«Ciudad de Prueba», el dominio es `midapty.example`, y las cookies y cabeceras siguen siendo neutras.
El resultado de la rama contra `integracion/ola2`: unos 190 archivos cambiados.

- **Zona de Ataque, choferes, Brian, Juan, edge y puente:** todo lo de la lista de arriba, con sus pruebas.
- **Plantillas de Meta:** pasan con un texto neutro: «Hola {{1}}, soy {{2}}. Vi que te interesó {{3}}. ¿Sigues
  buscándolo?». Se quitó la promesa de «oferta vigente» y el nombre del negocio de ejemplo.
- **«Web: pago pendiente»:** pasa completo, apagado de fábrica.
- **Íconos del chofer:** los íconos de la app del chofer decían el nombre de la referencia en letras grandes. Mientras
  se hacía este espejo, `integracion/ola2` los cambió por los suyos; al unir (f488cf4) **se quedaron los de ola2** y su
  prueba.
- **Nombres neutros de ola2:** `ola2` ya renombró «Zona de Ataque» como **«Seguimiento de ventas»** (y quitó los
  combos con camas y colchones del texto visible). Todo lo que trae este espejo se escribió con esos nombres; en este
  documento «la Zona» es ese Seguimiento de ventas. El escáner da 0.
- **Guía:** 8 tareas nuevas y las cambiadas, mezcladas tarea por tarea; se conserva la de «estado de la entrega» de Mi
  cuenta, que es nuestra.
- **Pruebas que no corrían (nuestras):** `dcasa_interfaz` no importaba tres archivos de pruebas
  (`test_insignias`, `test_linea_tiempo`, `test_pestanas_pedidos`); ahora se importan. `dcasa_impulso` no estaba en
  la lista de módulos del arranque (`docker/entrypoint.sh`) y `dcasa_pedidos` ni `dcasa_impulso` estaban en el
  `Makefile`: ya están. **Esto es importante:** sin eso, `dcasa_impulso` no se instalaba al arrancar el contenedor.

## 3. Plazo de entrega y días de despacho: una sola fuente

La referencia trae una frase de fábrica («máximo 1 o 2 días…»). Nosotros ya teníamos «días de despacho» en el abono
por precio (vacío = oculto). Para que no se repitan ni se inventen días:

1. **De fábrica no hay ningún plazo**: el ajuste del sitio «Plazo de entrega a domicilio» nace vacío.
2. Si el ajuste está escrito, esa frase sale (entrega, pago, confirmación, correo y Mi cuenta).
3. Si está vacío y hay «días de despacho» en Abono por precio, sale **esa** frase («Tu pedido se despacha en N días
   hábiles»). Es un solo gancho (`_dcasa_plazo_texto_de_respaldo`).
4. Si ambos están vacíos, no sale nada.
5. En el pago y la confirmación, las líneas de despacho del abono se esconden cuando ya se ve la caja del plazo: nunca
   se ve dos veces. El resumen del carrito conserva su línea.
6. Con retiro en tienda no sale nunca.

La migración `19.0.1.25.0` no escribe ningún texto. No se usó la migración `19.0.1.19.0` de la referencia que ponía la
frase de fábrica. Detalle en [PLAZO_ENTREGA_WEB.md](PLAZO_ENTREGA_WEB.md).

## 4. Donde chocan la referencia y lo nuestro (gana MidaPTY)

- **Pago pendiente y contra entrega:** una compra «contra entrega» se paga al recibir; no es «pago pendiente». Ya no
  entra en esa lista, no avisa ni vence. Se agregó prueba. Ver [WEB_PAGO_PENDIENTE.md](WEB_PAGO_PENDIENTE.md).
- **Registro de la Zona (`_za_el_equipo`)** se conservó y se le sumó la firma nueva sin asistentes de IA.
- **Estilos del plazo:** usan los colores y la letra Poppins de MidaPTY, no los de la referencia.
- **Menús y migración de Mi cuenta, ícono de choferes_cuentas:** se mantuvieron los nuestros.
- **Permisos, tareas programadas y ajustes:** se conservan las de ambos lados (por ejemplo, las dos tareas programadas
  de `website_dcasa`; la de pago pendiente se llama «cancelar compras web sin pago (apagado de fábrica)»).
- **No se tocaron:** abono por precio, cobro del chofer, `dcasa_pedidos`, `dcasa_venta_guiada`, `dcasa_cuadre`, ventas
  sin envío, impulso ni el panel, salvo lo listado (plazo, entrada de pago pendiente y los pasos del arranque).

## 5. Qué NO se pasó y por qué

- `fuentes/` y `docs/historico` (324 archivos de datos y papeles de la referencia): son suyos, no se copian.
- Su historial de despliegues, bitácoras y estado de ramas (`docs/PRIORIDADES.md`, `LEEME_PRIMERO.md`, `README`,
  `ARQUITECTURA.md`, `DESPLIEGUE.md`): hablan de su despliegue. Se dejó la versión nuestra; de `CONTEXTO_AGENTICO.md`
  sí se sumaron las lecciones 13 a 16.
- Cuatro documentos de diagnóstico y relevo de ellos se quitaron de nuestra copia (`DIAGNOSTICO_REYES_2026-12-09`,
  `RELEVO_2026-12-10`, `RELEVO_PREVISUALIZAR_CUARTO`, `RELEVO_ZONA_DE_ATAQUE`): eran de su historia.
- La frase de fábrica del plazo y la migración `19.0.1.19.0` de ellos (ver punto 3).
- Los **combos «Cama + colchón»**: la lógica (no ofrecer un colchón sin unidades libres) se pasó y no se ve nada
  nuevo, porque los combos solo salen si hay datos de combos cargados. El vocabulario de cama que ya existía en la
  ficha (`dcasa_catalogo/views/product_templates.xml`) **no se cambió**: queda decidir si se neutraliza (ver punto 7).

## 6. Qué le aporta a MidaPTY (abono y entrega a domicilio)

- **Un plazo claro** sin inventar días: la dueña lo escribe una vez y sale en todo el recorrido, y no se repite con
  los «días de despacho» del abono.
- **Compras sin pago a la vista:** en una tienda con abonos, ver aparte lo confirmado y sin pagar ayuda a no despachar
  por error; y no se mezcla con el contra entrega.
- **Choferes:** «Mandar al chofer», aviso por WhatsApp y el candado del tope de pedidos (evita que dos toques seguidos
  se pasen del tope) ayudan al reparto.
- **WhatsApp:** la ventana de 24 horas se ve en la cola, y las plantillas de Meta permiten escribir fuera de ella.
- **Seguimiento de ventas (antes Zona de Ataque):** comisión y atribución más justas (solo cuenta lo que se provocó) y una cola más rápida.
- **Pruebas que de verdad corren:** se cerraron huecos propios (ver sección 2).

## 7. Riesgos y decisiones que quedan

1. **Nombre «Hillary»** como firma de fábrica de la Zona (`dcasa_zona_ataque/models/ajustes.py`,
   `data/za_plantillas.xml`, migración `19.0.1.0.2`) y «Stacy» y «Avalon» en firmas del chat interno: nombres de
   personas de la referencia dentro de nuestro código. No se cambiaron: es decisión del dueño (el escáner no los marca).
2. **Vocabulario de «Cama + colchón»**: `ola2` ya lo neutralizó en lo visible; solo quedan nombres técnicos y pruebas.
3. **Azul `#1340B1` de la referencia** en el estilo de conversaciones, catálogo y cuarto (y en varias pruebas): venía
   de antes en `ola2` y no se cambió. ¿Se pasa al azul marino de MidaPTY?
4. **Plantillas de Meta:** el texto es nuestro y neutro; Meta debe aprobar cada plantilla antes de usarla.
5. **`dcasa_impulso` en el arranque:** al corregir la lista, el contenedor empezará a instalarlo. Conviene verlo al
   primer despliegue.
6. **Pruebas del sitio:** en una copia de la base real (`final_cap`) varias pruebas visuales y de datos fallan igual
   que en la base de `ola2` (ver sección 8). No se quiso tapar nada.
7. **Estilos (ruff):** hay líneas largas (más de 120 letras) en varios archivos nuevos; la base ya traía muchas.

## 8. Qué se probó

- **Base limpia** (sin datos de ejemplo), módulos choferes, choferes_cuentas, Brian, Seguimiento de ventas (todos sus
  tests) más las pruebas nuevas del plazo, pago pendiente, plantillas de Meta, combos, pestañas, guía: 2240 pruebas;
  6 fallan y 1 da error. Dos eran míos y se arreglaron (colores del Seguimiento de ventas y la ciudad de la prueba de
  choferes; después pasan: 13 de 13). Quedan: lista blanca de RPC (ya fallaba en `ola2`: `dcasa_barras` `devolver` y
  `salidas` sin anotar) y 4 de la Guía que solo fallan porque esa corrida no instaló nómina (tareas que se esconden
  si el módulo no está).
- **Copia de la base real** (`final_cap`): muchas pruebas fallan igual que en `ola2` por datos de ejemplo (teléfonos
  repetidos, camas de prueba) o por el Chrome de la máquina; se comparó contra `ola2` y no se agregó ningún fallo
  nuevo salvo los arreglados.
- Node: edge 356, Juan 2908 (41 omitidas), puente 1010, todo en verde con tipos. `scripts/tests`: 45 pasan y 2 fallan
  (ya fallaban en `ola2`). Escáner `--ejecucion`: 0.
- **No verificado:** despliegue real, correo y WhatsApp reales, PDF (wkhtmltopdf falla por el entorno), la suite
  completa de todos los módulos sobre la mezcla final, ruff (hay líneas largas nuevas).
