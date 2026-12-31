# Cada cuánto se le paga a los motorizados (`dcasa_pago_motorizados`)

Decisión del dueño (2026-12-26): que se les pueda pagar el mismo día, por semana, por quincena o por mes, y que lo escoja la
contadora dentro del sistema.

## La pantalla única: «Pago a los choferes» (2026-12-31)

Pedido del dueño: saber cuánto se le debe a cada chofer sin abrir cinco menús. **Envíos › Pago a los choferes** (la misma
pantalla está en *Facturación › Reportes contables* y como acceso en el Inicio, que dice «Se les debe $X»):

- Arriba: lo que se les debe hoy, el costo de los envíos del periodo (semana, quincena, mes o mes pasado), lo ya pagado y el
  efectivo que tienen por traer.
- Abajo, un renglón por chofer: entregó, no pudo entregar, devueltos, se le debe, ganó en el periodo y sus botones
  («Marcar pagado», «Ver su cuenta», «Paquetes»). También «Chofer nuevo», «Pagos hechos» y «Cada cuánto se les paga».
- Solo lee (`dcasa.chofer.panel`, `models/panel.py`); pagar sigue pasando por la ventana de siempre. La ven Gerencia,
  contabilidad y Caja; marcar pagado, contabilidad y Gerencia.
- Avisa si el envío por provincia está apagado: así no se anota nada al entregar.
- La tarjeta de cada chofer (Envíos › Choferes) ahora suma también sus paquetes en «Se le debe».

## Cómo se usa

1. **Envíos › Pago a los motorizados**: una fila por motorizado con lo que se le debe **hasta el corte** y lo que lleva
   **después del corte**.
2. **«Cada cuánto se les paga»** cambia la frecuencia de todos. **«Cambiar»**, en la fila, la de uno solo.
3. **«Marcar pagado»** abre la ventana con los paquetes y el monto. Ahí se escoge pagar hasta el corte o todo lo que lleva, y
   se puede escribir una nota (por ejemplo, el número de la transferencia).
4. **Envíos › Pagos hechos a los motorizados** guarda el comprobante de cada pago con sus paquetes.

| Frecuencia | Cuándo cierra |
|---|---|
| El mismo día | Todos los días |
| Por semana (de fábrica) | El día que se escoja; de fábrica, el domingo |
| Por quincena | El 15 y el último día del mes |
| Por mes | El último día del mes |

El día del corte ya se puede pagar. Lo que se entregue más tarde ese mismo día queda para el pago siguiente. Los días son los
de Panamá.

## Reglas

- **El monto sale del libro** `dcasa.envio.motorizado` (lo escribe `dcasa_envio_zonas` al entregar, con la tarifa de ese
  momento). Aquí no hay ninguna cifra ni se recalcula nada.
- **Nada se guarda por período**: cambiar la frecuencia solo mueve la fecha del corte. Lo pagado sigue pagado y lo que quedó
  sin pagar de cortes viejos entra en el corte de hoy.
- **Un paquete no se paga dos veces**: todo pasa por `action_marcar_pagado()` del libro, que bloquea los renglones. La
  ventana marca solo lo que la persona vio; si algo de eso se pagó o se deshizo mientras tanto, no marca nada y lo dice.
- **Deshacer un «Entregado»** se descuenta enseguida, aunque ya se haya pagado. Si queda debiendo, no se le puede marcar un
  pago hasta que sus entregas nuevas lo cubran.  Desde «Paquetes» tampoco se puede marcar algo dejando fuera el descuento.
- **Lo que va por «Envíos por pagar»** (cuando la contadora puso esa cuenta) se paga por allá y aquí no se cuenta.
- **No se le paga lo que el cliente debe** (2026-12-29): un paquete contra entrega sin cobrar queda «En espera» y no suma. Entra
  solo al registrarse el pago. Gerencia puede marcarlo igual desde «Paquetes». La visita sin entregar sí se paga.
- **Con este plan, la cuenta de «Envíos por pagar» se deja vacía**: si se llena, el envío que el cliente pague aparte va por allá.
- **Quién**: una persona de contabilidad o de Gerencia. Un agente de IA, nunca. No hay herramienta de Brian para esto.
- **No mueve dinero ni hace asientos.** Un pago marcado no se deshace desde la pantalla.
- El efectivo que cobró y no ha entregado se muestra, pero no se cruza con este pago: lo entrega completo. Su celular le dice
  las dos cosas por separado.

## Lo que ve el motorizado y el aviso

- En su celular, en «Mi cuenta»: lo que se le debe, cuándo cierra la cuenta y los pagos que recibió.
- En la campana de contabilidad y Gerencia: a quién se le paga y cuánto, desde que cierra el corte hasta que se marca pagado.

El usuario de la contadora no está creado: lo crea el dueño. Con el permiso de contabilidad le basta.

Pruebas: `--test-tags /dcasa_pago_motorizados`.
