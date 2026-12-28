# El día que se conecte el cobro (Tilopay o Yappy directo)

Todo lo demás ya está puesto: envíos por provincia, pago completo, abono y saldo. Con **una** de las dos pasarelas basta para
encender. Detalle de cada una: [TILOPAY](TILOPAY.md) §6 y §7, [YAPPY](YAPPY.md) §6 y §7. **Las claves nunca van en el chat.**

## Antes (no depende de nosotros)

- **Tilopay, modelo Agregador** (el Facilitador fue rechazado): el banco adquirente entrega sus credenciales (PowerTranz o
  Cardinal). Van **en el panel de Tilopay**, *Métodos de Pago › + Agregar Método de Pago*, y ahí se activa el método. **Nuestro
  sistema no las usa ni las pide**: habla siempre con Tilopay, con las mismas tres claves de siempre. No hay que programar nada.
  Fuentes: <https://tilopay.com/guias/pasarelas> y <https://tilopay.com/guias/pasarelas/guia-powertranz> (leídas el 2026-12-26).
- **Yappy directo**: el Botón de Pago aprobado en Yappy Comercial, creado con el dominio donde cobra la tienda.

## Los pasos

1. **Dueño, en Cloudflare**: Worker `midapty` › Settings › Variables and Secrets.
   - Tilopay: `TILOPAY_API_KEY`, `TILOPAY_API_USER`, `TILOPAY_API_PASSWORD` (secretos) y `TILOPAY_ENTORNO` = `prueba` (texto).
   - Yappy: `YAPPY_ID_COMERCIO`, `YAPPY_CLAVE_SECRETA` (secretos), `YAPPY_DOMINIO` y `YAPPY_ENTORNO` (texto).
2. **Claude: una subida a producción con una imagen nueva.** Guardar las claves no basta: Odoo solo las lee al arrancar con una
   imagen nueva. La tienda cae unos minutos.
3. **Odoo**, *Proveedores de pago*: «Claves cargadas: Sí» y **Probar conexión**.
4. **Compras de prueba**, con el proveedor en «Modo de prueba» y **sin publicar** (solo lo ve el equipo): un pago completo, uno
   rechazado y uno donde se cierra la página después de pagar. Anular esos pedidos al terminar.
5. **Pasar a real**: `TILOPAY_ENTORNO` (o `YAPPY_ENTORNO`) = `produccion`, otra subida con imagen nueva, «Modo Prueba» apagado en el
   panel de Tilopay, y en Odoo el proveedor **Habilitado** y publicado.
6. **Encender los envíos**: si no se hizo antes, `ajustar_envio_por_provincia` (hora de corte, pago si no se pudo entregar y las
   condiciones del abono que aprobó el dueño). Después `encender_envio_por_provincia`. Claude pide cada una y el dueño toca
   «Permitir». Se niega solo si falta algo.
7. **Una compra real y pequeña** en Colón y otra al interior: una con abono y su saldo, otra completa. Se revisa el dinero y se
   anulan.

## Lo que solo se puede probar ese día

- Que Tilopay cobre de verdad **con el banco adquirente** (3DS incluido), y que `consult` conteste igual que con su pasarela propia:
  monto, moneda, orden y si fue de prueba o real. Si algo no cuadra, el pedido **no** se marca pagado y avisa a Gerencia.
- La «Llave API» de Tilopay: «Probar conexión» no la comprueba.
- Que el aviso firmado de Yappy llegue a la tienda, y con el dominio tal como se escribió al crear el botón.
- Cuándo deposita cada uno y con qué comisión: lo mira la contadora.

Probado sin claves, con las dos pasarelas simuladas y con ITBMS: pago completo, abono y saldo, con motorizado y con mensajería
(`dcasa_envio_zonas`, `test_el_dia_de_la_conexion_…`).
