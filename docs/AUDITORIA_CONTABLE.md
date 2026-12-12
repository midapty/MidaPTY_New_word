# Auditoría contable (2026-12-12)

Para la dueña y la contadora, en palabras sencillas. Cifras de las pruebas: todas inventadas. Nada de aquí decide tasas,
impuestos ni políticas: lo que depende de la contadora está marcado **PENDIENTE**.

## Lo más importante

1. **El envío ya no cuenta como venta en ninguna cifra.** Antes, el Inicio, el Análisis, Brian, Camila, las comisiones
   de las vendedoras, los puntos de Socios, la meta de nómina y la Zona de ataque sumaban el envío. Ahora todos leen una
   sola función (`_dcasa_neto_sin_envio_signed`, en `dcasa_invoice`). La factura NO cambia: sigue llevando productos y
   envío y el cliente paga todo. Hay un interruptor (Ajustes › Ventas › «Las ventas no cuentan el envío», encendido de
   fábrica): apagado, todo vuelve a como era.
2. **Hay una pantalla nueva que revisa que todo cuadre**: Facturación › Reportes contables › **Cuadre contable**, y un paso
   «Ventas, caja, clientes y choferes cuadran entre sí» en el cierre de mes (avisa, no bloquea). Solo mira, nunca corrige.
3. **Hay una prueba de punta a punta con 140 escenarios** que comprueba los invariantes de abajo.

## Qué cuadra (con prueba)

| Qué | Cómo se comprueba | Resultado |
|---|---|---|
| El debe es igual al haber | suma de todos los apuntes publicados y asiento por asiento | Cuadra |
| Ventas del Inicio = facturas sin envío = Contabilidad | tres caminos distintos (Inicio, línea por línea de la factura, cuentas de ingresos) | Cuadra |
| Envío cobrado queda aparte | el Inicio lo muestra en «envíos» y el cliente paga el total | Cuadra |
| Caja y banco = pagos registrados | apuntes de los diarios contra la suma de pagos | Cuadra |
| Lo que debe el cliente = sus facturas pendientes (con abonos, devoluciones y pagos de más) | cuenta por cobrar de cada cliente contra sus facturas | Cuadra |
| Por rendir de los choferes = libro del efectivo | por chofer, por entrega y el libro | Cuadra |
| ITBMS de las facturas = ITBMS de Contabilidad | | Cuadra |
| Inventario = salidas y devoluciones hechas | existencias contra movimientos | Cuadra |
| Envío por pagar: balance = lo que se le debe a los choferes | cuenta de pasivo contra los registros «por pagar» | Cuadra (menos los casos de abajo) |
| Abono por la web + saldo en efectivo del chofer | 112 = 20 + 92, ITBMS 7 y envío 5 dentro; sin pago duplicado | Cuadra |

Escenarios corridos: envío **retiro / gratis / cobrado** × pago **completo, abono y saldo, a medias, sin pagar,
contra entrega con efectivo rendido, contra entrega parcial, contra entrega sin rendir** × **nada, devolución
parcial, devolución total, cancelación, pago duplicado** × la cuenta de los envíos por pagar **apagada y encendida**.

## Qué no cuadra o es riesgo (y qué se hizo)

* **El envío contaba como venta en todo el panel** (arreglado, ver arriba). Las comisiones y puntos ya acreditados no se
  recalculan: el cambio vale hacia adelante. **DECISIÓN de la dueña**: confirmar que quiere que las comisiones salgan de
  la venta sin envío (hoy así quedó, y el interruptor lo deshace).
* **La ganancia del Inicio con envío gratis**: la línea negativa de la promoción se contaba como una rebaja de la
  mercancía y bajaba la ganancia. Ahora el envío y su promoción no entran a la ganancia (con prueba).
* **El efectivo del chofer solo vive en su libro, no en el balance.** Cuando Caja anota «cobrado» el cliente sigue
  debiendo en Contabilidad hasta que Caja registra el pago de la factura. El cuadre avisa si el chofer entregó efectivo y
  la factura no tiene el pago («Efectivo entregado a la empresa ya está pagado en la factura»). **PENDIENTE**: si la
  contadora quiere una cuenta «Efectivo en manos de choferes» en el balance, hay que crearla y decidir el asiento: no se
  inventó.
* **Mientras la cuenta de los envíos por pagar esté vacía** (así sale de fábrica: el número lo escoge la contadora),
  Contabilidad cuenta el envío como ingreso; el Inicio ya no. El cuadre lo explica (muestra cuánto envío cayó en ingresos)
  y no marca diferencia falsa. La cuenta «299901» que se vio en la copia de pruebas la inventó la auditoría: **no
  existe en los datos de fábrica**. **PENDIENTE contadora**: escoger la cuenta.
* **Devolver un cobro del chofer**: con efectivo anotado, el pedido no se reembolsa ni se cancela hasta corregir el libro
  (asiento contrario de Caja). Es a propósito (evita devolver dos veces). Probado: se corrige el libro, el por rendir
  queda en cero y la nota de crédito sale completa.
* **Nota de crédito después de despachar** (envío por pagar ya nacido): el sistema no paga al chofer y lo marca. Qué se
  hace lo decide la contadora (**PENDIENTE**, ya estaba en `docs/CONTABILIDAD.md`). El cuadre lo lista aparte, no como error.
* **Envío gratis pagado por la tienda**: al chofer le toca $0 por el cliente. Si igual se le paga el viaje, es un gasto
  (factura de proveedor con una cuenta de gasto), hoy se registra a mano; **no se construyó** porque cuánto se le paga al
  chofer es decisión de la dueña. **PENDIENTE**.
* **ITBMS del envío**: hoy el envío no lleva ITBMS. Si lo lleva, el ITBMS queda dentro del total sin envío de puntos y
  el sistema no lo separa. **PENDIENTE contadora**.
* **Yappy y tarjeta cobrados por el chofer** no pasan por sus manos (van directo a la cuenta de la tienda): no entran a
  «por rendir». El pago queda «en proceso» hasta conciliar el extracto de Yappy (es lo normal).
* **Meta Eventos** (valor de la compra para anuncios) todavía manda el subtotal con envío; no es «ventas» del panel y no
  se tocó.

## Dónde está cada cosa

* Función única: `addons/dcasa_invoice/models/ventas_sin_envio.py` (campo `dcasa_envio_signed` guardado en cada factura,
  interruptor en la empresa).
* Cuadre: `addons/dcasa_cuadre/` (modelo `dcasa.cuadre`, pantalla, paso del cierre) y sus pruebas.
* Cambiados: Inicio y Análisis (`dcasa_interfaz`), Brian, Camila, Juan (panel), comisiones y puntos (`dcasa_socios`),
  nómina (meta), Zona de ataque.

## Pruebas (números reales, base de pruebas aparte)

* `dcasa_cuadre`: **11 pruebas, todas pasan** (140 escenarios de punta a punta, abono + saldo del chofer, devolver un
  cobro del chofer, envío fuera de ventas/comisiones/puntos/meta/ganancia, interruptor apagado).
* `dcasa_base` (lista de métodos públicos): 5 de 5.
* `dcasa_invoice`: 225 pruebas, 8 fallan (6 son PDF: el entorno no pinta las fuentes; 1 es la prueba de migración de textos que
  busca una constante que ya no existe; ninguna toca el envío).
* `dcasa_nomina`: 142 de 142.
* `dcasa_interfaz`: 487 pruebas, 12 fallan (navegador/Chromium, nombres de menú, idioma, hoja oscura); ninguna de ventas.
* `dcasa_socios`: 634 pruebas, 75 fallan o dan error: por falta de los datos de premios en esta base (`premio_desc_10`) y
  pantallas web; ninguna menciona el envío. **No se comparó contra la rama de origen**: puede que ya fallaran.
* **No se corrieron**: `dcasa_envios`, `dcasa_pedidos`, `dcasa_camila`, `dcasa_contabilidad`, `dcasa_zona_ataque`,
  `dcasa_conversaciones`, `dcasa_brian`, `dcasa_guia` completos (tardan horas): hay que correrlos antes de unir.

## Qué NO se verificó

* Que «Cuenta por chofer» muestre el chofer cuando el cobro cuelga de un transportista (lo unifica otro paquete).
* Facturación electrónica ni PDF (wkhtmltopdf no pinta las fuentes aquí).
* Una base real con datos viejos: el campo nuevo `dcasa_envio_signed` se calcula al actualizar el módulo; con miles de
  facturas conviene probar el tiempo de la actualización en una copia.
* Las pantallas en navegador (no se tomaron capturas): la pantalla del cuadre es una lista simple.
