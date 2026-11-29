# Envíos: lo que se hace al final (antes de abrir al público)

Decisión de la persona dueña (2026-11-29): *«Lo de la dirección te lo puedo dejar o te lo puedo dar después… vamos tirando
el punto de partida y cómo se calcularán entonces los envíos».* **El punto de salida y el cálculo de los envíos quedan para
el final**, ya a las puertas de producción. Mientras tanto, todo funciona **sin él**.

## Cómo funciona hoy, sin punto de salida

- La entrega a domicilio se llama **«Entrega a domicilio: te cotizamos por WhatsApp»** y sale **«Por cotizar»** (no «gratis»,
  no un precio inventado). El equipo cotiza y le escribe al cliente (`addons/website_dcasa/models/tienda.py`, `ENTREGAS`).
- **Sin punto de salida** no hay calculadora con precios: la lista de lugares y la tarifa llegan vacías y la pantalla
  **Envíos › Calculadora** lo dice. Nada falla ni se inventa un precio. Google Maps sale de donde esté quien abre la ruta
  ([ENVIOS.md](ENVIOS.md), «El punto de salida»).
- **No hay vehículo decidido** (carro, moto o con repartidores externos): se decide con el punto de salida. Textos neutros:
  «repartidor».
- Los datos (lugares, km y precios) **no están en el repositorio**; se cargan desde un archivo cuando existan.

## Qué se le pedirá a la persona dueña (en sencillo)

1. **El punto de salida (pin):** el lugar de donde sale la mercadería. Lo mejor es que lo abra en Google Maps, toque el sitio
   y copie las dos cifras que salen arriba («lat, lon»). Si cambia después, hay que volver a medir.
2. **El vehículo y los corredores:** ¿reparten en carro, en moto o con repartidores externos? La moto en general **no puede
   usar los corredores** (peaje); la regla exacta la confirma el negocio. De eso depende si el cálculo evita peajes.
3. **El archivo de lugares:** el archivo con los lugares de Panamá (barrios, edificios, referencias y corregimientos). Ni el
   archivo ni el pin van al repositorio (es público): se entregan a quien lo carga.
4. **Una clave temporal de Google «Routes API»** para medir las distancias desde el pin. **No se manda por el chat:** se
   pone como secreto de red de la sesión (host `routes.googleapis.com`) y se **borra al terminar**. (Nombre de la clave
   en [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md), sección MAPAS.)
5. **La tarifa:** el **mínimo**, los **dos precios de referencia** («a tantos km cuesta $X» y «a tantos km cuesta $Y»), el
   redondeo y desde qué distancia se «cotiza aparte». **No se inventan cifras.**
6. **La aprobación:** alguien de Gerencia aprueba la tarifa en Odoo (queda quién y cuándo). Hasta entonces dice «Tarifa en
   revisión» y no se usa con clientes.

## Pasos exactos para medir y cargar (los hace Claude, con la persona presente solo para dar el pin y aprobar)

Es el mismo método con el que se hizo para otro negocio (detalle en [ENVIOS.md](ENVIOS.md), «Medir el archivo para otro
punto de salida»):

1. Recibir el **pin** y el **vehículo** (decide si se evitan peajes).
2. Poner la **clave temporal de Routes API** como secreto de red de la sesión (la persona la crea en Google; nunca por chat).
3. **Corregimientos:** medir con Google (`computeRouteMatrix`, en tandas de 100) desde el pin.
4. **Peaje:** pedir cada ruta otra vez evitando peajes; si cambia la distancia más de 0,2 km o el tiempo más de 60 s, la ruta
   lleva peaje. Para moto, los km salen de la ruta **sin peaje**.
5. **Barrios, edificios y referencias:** OSRM más la mediana de la diferencia de sus 3 corregimientos más cercanos.
6. **Notas que dependen de la ruta** («más de 300 km», «otra ruta sin peaje…»): rehacerlas o quitarlas.
7. **Armar el archivo** (lugares, `ajustes` con `origen` = el pin, y la tarifa con el mínimo y los dos precios de la persona) y
   **comprobarlo** (`archivo.leer_archivo` + `normalizar_ajustes`) antes de entregarlo.
8. **Cargarlo** en Odoo: Envíos › Tarifa › «Cargar lugares y tarifa desde el archivo». Volver a cargar es seguro (no duplica ni
   pisa lo que Gerencia cambió).
9. **Borrar la clave temporal** de Google.
10. La persona **aprueba la tarifa** en Envíos › Tarifa. Recién entonces Juan y Brian pueden cotizar con precios.
11. Decidir con la persona si la web **muestra el precio del envío** o sigue «por cotizar» (hoy no está encendido en el sitio,
    [ENVIOS.md](ENVIOS.md), «Cómo se encendería en el sitio»).

## Lo que ya se comprueba sin punto de salida

Las pruebas de `dcasa_envios`, `dcasa_ubicacion` y `website_dcasa` corren con la base **vacía de lugares y sin pin**: la tienda
ofrece la entrega «por cotizar», el pedido se hace y el pago contra entrega también (el total a cobrar lo confirma el equipo
al cotizar). Resultado de la corrida completa: ver [superpowers/ESTADO.md](superpowers/ESTADO.md).
