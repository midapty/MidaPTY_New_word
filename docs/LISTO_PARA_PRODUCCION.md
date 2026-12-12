# Lista para producción: lo que falta, en orden

Una sola lista. Está separada en **lo que hace la persona dueña o el cliente** y **lo que hace Claude**. Cada paso apunta al
documento con el detalle. **Nada de esto se ha hecho todavía: no hay despliegue, ni cuentas, ni claves.** Se actualiza con
[superpowers/ESTADO.md](superpowers/ESTADO.md).

## A. Lo que hace la persona dueña / el cliente (en este orden)

1. **Decidir si el repositorio pasa a privado** (los entornos de GitHub necesitan un plan de pago en repos privados) —
   [PENDIENTES_DEL_CLIENTE.md](PENDIENTES_DEL_CLIENTE.md) §7.
2. **Pagar la cuenta de Cloudflare** y dar su «sí» para desplegar — [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) pasos 1–4.
3. **Crear las dos cajas de respaldos (R2), las llaves y la llave del robot** y pegarlas en GitHub (solo la persona; nunca por
   el chat) — [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) pasos 2–7.
4. **Elegir el dominio** (o empezar con la dirección de Cloudflare) — [DOMINIO.md](DOMINIO.md).
5. **Datos de la empresa:** RUC, dirección, teléfono, correo, WhatsApp y redes (se escriben en Ajustes › Empresas) —
   [PENDIENTES_DEL_CLIENTE.md](PENDIENTES_DEL_CLIENTE.md) §10.
6. **La marca:** logo, colores y tipografía — [MARCA_MIDAPTY.md](MARCA_MIDAPTY.md).
7. **Textos legales** (privacidad, términos, garantía y cambios), con su asesoría legal, y la **política de ITBMS** con la
   contadora — §3 y §11.
8. **Entregar el catálogo real** (183 productos) y **escribir el costo de cada producto** puesto en Panamá; confirmar que el
   **precio de venta es el sugerido** — §2, §12 y [CATALOGO.md](CATALOGO.md).
9. **Elegir la inteligencia artificial** de los asistentes y pegar su clave en Cloudflare — §9.
10. **Cuentas de pago** que quiera encender: cuenta bancaria, Yappy, Yappy Comercial, Tilopay —
    [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) («Formas de pago») y §18.
11. **Pago contra entrega y transportistas:** confirmar las reglas, quién entrega y cobra, cómo rinde el efectivo, el tope y
    las zonas; y qué empresas de mensajería quiere conectar — §16 y §17.
12. **Envíos (al final):** el pin, el vehículo, el archivo de lugares, la tarifa y su aprobación — [ENVIOS_PARA_EL_FINAL.md](ENVIOS_PARA_EL_FINAL.md).
13. **Claves de mapas de Google** (navegador y servidor) — [PASO_A_PASO_CLAVES.md](PASO_A_PASO_CLAVES.md) (sección MAPAS).
14. **WhatsApp y Telegram** del asistente Juan (número, QR del puente y bot) — [JUAN.md](JUAN.md), [JUAN_PUENTE.md](JUAN_PUENTE.md).
15. **Programa de vendedores y de puntos (si lo quiere):** las cifras, y el **dictamen escrito del abogado laboral y la
    contadora** antes de dejar que los externos canjeen o cobren en efectivo — §13 y [VENDEDORES.md](VENDEDORES.md).
16. **Tamaño del servidor** (caja) — §15. **Financieras de otro negocio:** decir si se archivan — §14.
17. **Probar en staging** (con su teléfono: comprar, pagar, recibir) y dar el **«sí» final** para producción.

## B. Lo que hace Claude (en este orden, con el «sí» de la persona)

1. **Con el «sí» de la persona**, abrir el PR (corre el CI completo: pruebas de Odoo, de los tres Workers, lint e imagen Docker)
   y arreglar lo que salga. *Hoy no se ha abierto ningún PR.*
2. **Revisión de seguridad** de todo lo agregado (pagos, dinero, permisos, costos ocultos, enlaces con secreto, el enlace del
   repartidor) y de los valores de marca centralizados.
3. **Cargar el catálogo real** (primero, con el «sí» directo de la persona, integrar la rama `catalogo/tommalo-datos`; y arreglar el cargador
   para el archivo real, que hoy no lo entiende: [CATALOGO.md](CATALOGO.md)) con el cargador de origen (`addons/dcasa_catalogo/origen.py`): sin publicar, sin existencias y con
   el costo vacío; luego fotos, revisión de categorías, y **publicar** lo que la persona apruebe.
4. **Cargar los costos** (lista «Precios y costos» o importación) y las **existencias** contadas.
5. **Medir y cargar los envíos** cuando la persona dé el pin y el vehículo (clave temporal de Routes API, que se borra) —
   [ENVIOS_PARA_EL_FINAL.md](ENVIOS_PARA_EL_FINAL.md).
6. **Cambiar el subdominio y los marcadores** (`subdominio-pendiente`, `tommalo.example`) por los reales en `wrangler.jsonc`, y
   llenar `CANONICAL_HOST`, `YAPPY_URL_BASE` y `TIENDA_AVISO_URL` de staging.
7. **Desplegar a staging** (flujo del repositorio), probar de punta a punta: tienda, pago, contra entrega, entrega, factura,
   respaldo y **simulacro de restauración** ([OPERACION.md](OPERACION.md), `scripts/simulacro_restauracion.sh`).
8. **Apagar la transferencia y el Yappy manual hasta que existan sus cuentas** (hoy salen encendidas de fábrica; si se prefiere, dejarlas apagadas de
   fábrica cambiando `docker/negocio.env`, el arranque y la prueba de identidad del CI). **Encender las formas de pago** que tengan
   cuenta, una por una, en modo de prueba primero (Tilopay y Yappy en «prueba»).
9. **Desplegar a producción** con el «sí» de la persona, vigilar la salud (`/salud`) y dejar el plan para volver atrás
   ([VERSIONES_ESTABLES.md](VERSIONES_ESTABLES.md)).
10. **Después de abrir:** poner al día `ESTADO.md`, la Guía y los textos; revisar la primera semana de ventas y de cobros en efectivo.

## Cómo saber cuánto falta

- Lo que dice «PENDIENTE» en el código y los documentos es lo que no se ha decidido (`scripts/revisar_datos_ajenos.sh` no lo
  cuenta; búscalo con `rg PENDIENTE`).
- Las decisiones del cliente están, una por una, en [PENDIENTES_DEL_CLIENTE.md](PENDIENTES_DEL_CLIENTE.md).
