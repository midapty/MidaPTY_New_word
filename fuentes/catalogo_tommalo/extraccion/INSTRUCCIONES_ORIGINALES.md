# AUDITORÍA, EXTRACCIÓN Y EXPORTACIÓN COMPLETA DEL INVENTARIO DE DROPI PANAMÁ

> Copia guardada el 2026-11-25 a partir del texto que el usuario pegó en el chat.

## 1. Objetivo principal

Necesito que realices una auditoría técnica y una extracción exhaustiva de **todo el catálogo de productos de este proveedor dentro de Dropi, tomando Panamá como mercado y país de operación**.

No quiero una revisión superficial ni una lista de los productos que aparecen inicialmente en pantalla. Necesito obtener absolutamente toda la información disponible del inventario, incluyendo productos, precios, existencias, referencias, variantes, tallas, colores, atributos e imágenes.

Debes investigar cómo funciona la plataforma, identificar las fuentes de información disponibles y extraer los datos mediante los mecanismos técnicos permitidos y accesibles: interfaz, código de la aplicación, peticiones de red, endpoints, API o estructuras de datos internas.

Utiliza únicamente los datos a los que tengamos acceso autorizado. No inventes información, no simules resultados y no omitas registros por simplificar el trabajo.

## 2. Investigación técnica y extracción

Antes de comenzar:

1. Identifica el proveedor seleccionado y confirma que estás consultando su catálogo correspondiente a Panamá.
2. Inspecciona cómo carga los productos la plataforma.
3. Investiga si existen API, endpoints, consultas paginadas, respuestas JSON o estructuras de datos que permitan obtener el catálogo completo.
4. Identifica los mecanismos de carga dinámica, paginación, filtros, variantes y carga diferida de imágenes.
5. Determina cómo se obtiene el inventario real y si las existencias corresponden al país, almacén o proveedor seleccionado.
6. Diseña el procedimiento de extracción para no dejar productos fuera.

No te limites a los productos visibles en la primera página. Recorre todas las páginas y registros disponibles, incluidos los que se cargan dinámicamente.

Si una información no está disponible, registra el campo como vacío o «No disponible». Nunca completes datos mediante suposiciones.

## 3. Extracción de información de cada producto

Extrae todos los campos disponibles. Como mínimo, intenta obtener:

### A. Identificación
- ID interno del producto.
- SKU o código de referencia.
- Nombre completo.
- Nombre comercial.
- Descripción completa.
- Descripción corta.
- Categoría y subcategoría.
- Marca, fabricante o proveedor, si está disponible.
- Estado del producto.
- Fecha de creación o actualización, si está disponible.

### B. Información comercial y financiera
- Precio de costo o precio de compra del proveedor.
- Precio de venta registrado en Dropi.
- Precio de venta sugerido.
- Precio mínimo o máximo permitido, si existe.
- Moneda.
- Diferencia entre costo y precio sugerido.
- Ganancia bruta estimada por unidad.
- Porcentaje de margen bruto.
- Porcentaje de recargo sobre costo.

Calcula correctamente los indicadores:

**Ganancia bruta por unidad:** Precio sugerido de venta − Precio de costo.

**Margen bruto porcentual:** ((Precio sugerido − Precio de costo) / Precio sugerido) × 100.

**Recargo sobre costo (Markup):** ((Precio sugerido − Precio de costo) / Precio de costo) × 100.

No confundas margen con recargo. Son indicadores distintos.

Cuando no exista un precio de costo válido o el precio de venta sea cero, no fuerces el cálculo. Identifica el registro como pendiente de validación.

Los cálculos deben excluir impuestos, transporte, comisiones y otros gastos, salvo que estos estén expresamente incluidos en los datos originales. Documenta cualquier supuesto.

### C. Inventario y disponibilidad
- Stock disponible.
- Cantidad de unidades existentes.
- Estado de disponibilidad.
- Estado de agotado.
- Stock por variante, cuando corresponda.
- Ubicación o almacén.
- País al que corresponde el inventario.
- Fecha y hora de consulta.

Es fundamental distinguir entre el stock general del producto y el stock individual de cada variante. No dupliques las existencias generales al desglosar las variantes.

### D. Variantes y atributos

Este apartado es obligatorio.

Extrae absolutamente todas las variantes existentes:

- Tallas.
- Colores.
- Modelos.
- Materiales.
- Dimensiones.
- Capacidades.
- Presentaciones.
- Referencias individuales.
- SKU individual por variante.
- ID de cada variante.
- Precio individual.
- Stock individual.
- Estado de disponibilidad.
- Imagen asociada a cada variante.
- Cualquier otro atributo configurable.

Un producto con 20 variantes debe tener sus 20 variantes registradas, no una sola fila que diga «disponible en varias tallas».

Conserva la relación entre cada producto principal y sus variantes.

## 4. Descarga masiva de imágenes

Necesito descargar absolutamente todas las imágenes disponibles del catálogo.

No basta con guardar las imágenes principales que aparecen en las tarjetas de los productos.

Debes investigar y obtener, siempre que estén disponibles:

- Imagen principal de cada producto.
- Galería completa de imágenes.
- Imágenes secundarias.
- Imágenes de cada variante.
- Imágenes específicas de colores o modelos.
- Imágenes adicionales disponibles en las fichas individuales.

Descarga las imágenes en su formato y resolución originales siempre que sea posible.

### Organización

Crea una carpeta principal llamada `IMAGENES_CATALOGO_DROPI_PANAMA`.

Dentro, organiza las imágenes en carpetas individuales por producto. Usa preferentemente el SKU o ID como identificador para evitar conflictos entre nombres repetidos.

Ejemplo:

```text
IMAGENES_CATALOGO_DROPI_PANAMA/
├── SKU-001/
│   ├── principal.jpg
│   ├── imagen-02.jpg
│   ├── imagen-03.jpg
│   └── variante-rojo.jpg
└── SKU-002/
    ├── principal.jpg
    └── imagen-02.jpg
```

Conserva la extensión original siempre que sea posible.

Evita descargar dos veces la misma imagen cuando se trate exactamente del mismo archivo. No obstante, conserva las referencias que relacionan esa imagen con diferentes productos o variantes.

Al finalizar, comprime toda la carpeta en `IMAGENES_CATALOGO_DROPI_PANAMA.zip`.

También genera un manifiesto que relacione cada archivo de imagen con su producto, SKU, variante y URL de origen cuando esté disponible.

No reemplaces imágenes faltantes con imágenes de otros productos ni utilices fotografías de referencia que no pertenezcan al catálogo original.

## 5. Entregable principal: Excel

Elabora un archivo Excel profesional, estructurado y listo para utilizar como base de datos de una tienda online.

Nombre: `INVENTARIO_COMPLETO_DROPI_PANAMA.xlsx`

El libro debe contener, como mínimo, las siguientes hojas:

**HOJA 1 — RESUMEN GENERAL**
- Proveedor.
- País.
- Fecha y hora de extracción.
- Total de productos.
- Total de variantes.
- Total de unidades disponibles.
- Productos agotados.
- Productos disponibles.
- Productos sin precio.
- Productos sin imágenes.
- Productos con información incompleta.
- Valor potencial de venta del inventario, si los datos permiten calcularlo.
- Ganancia bruta potencial, si los datos permiten calcularla.

**HOJA 2 — CATÁLOGO GENERAL**

Una fila por cada producto principal, con toda su información descriptiva, comercial y de inventario.

**HOJA 3 — VARIANTES**

Una fila por cada variante individual, vinculada con el ID y SKU del producto principal.

**HOJA 4 — PRECIOS Y RENTABILIDAD**

Costos, precios de venta, precios sugeridos, ganancias unitarias, márgenes porcentuales y recargos sobre costo.

**HOJA 5 — INVENTARIO Y STOCK**

Existencias generales y desglosadas por variante, sin duplicaciones.

**HOJA 6 — IMÁGENES**

Relación completa entre productos, variantes, nombres de archivos, rutas locales y URL originales disponibles.

**HOJA 7 — VALIDACIÓN Y ERRORES**

Productos con campos vacíos, imágenes inaccesibles, variantes incompletas, referencias duplicadas, errores de extracción y cualquier inconsistencia detectada.

Utiliza filtros, encabezados claros, formatos monetarios en USD, porcentajes correctamente formateados y paneles congelados donde sea conveniente.

No conviertas toda la información en una única celda. Cada atributo debe quedar en una columna o registro estructurado que permita filtrar, ordenar, analizar e importar los datos posteriormente.

## 6. Entregables adicionales

Además del Excel y el ZIP de imágenes, genera:

1. Un archivo CSV de productos.
2. Un archivo CSV de variantes.
3. Un archivo JSON estructurado con el catálogo completo y su relación entre productos y variantes.
4. Un documento HTML navegable con buscador, filtros por categoría, disponibilidad, precio y margen de ganancia.
5. Un informe técnico de extracción que explique el procedimiento utilizado, las fuentes de datos consultadas, los registros encontrados y las limitaciones existentes.

El JSON debe preservar las relaciones entre productos, variantes, precios, inventario e imágenes. No debe ser simplemente una copia desordenada de los datos de Excel.

## 7. Control de calidad y verificación

Antes de entregar los archivos, realiza una auditoría de integridad.

Comprueba:

- Que se hayan recorrido todas las páginas del catálogo.
- Que no se hayan omitido productos por paginación o carga dinámica.
- Que los productos estén correctamente identificados.
- Que las variantes estén vinculadas al producto correcto.
- Que los stocks individuales estén correctamente registrados.
- Que los precios originales coincidan con los datos obtenidos de Dropi.
- Que los cálculos de rentabilidad sean matemáticamente correctos.
- Que las imágenes descargadas correspondan a los productos correctos.
- Que no existan duplicaciones involuntarias.
- Que todos los archivos sean legibles y estén correctamente generados.

Compara el número de productos extraídos contra el total que informa la plataforma, cuando este dato esté disponible.

Si no es posible reconciliar los totales, explica exactamente qué falta y por qué.

No declares que la extracción está completa si no puedes demostrar razonablemente que lo está.

## 8. Preparación para migrar el inventario a una nueva tienda online

Una vez terminada la extracción, analiza la estructura completa del catálogo y prepara una especificación técnica para cargar estos mismos productos en una nueva página web o ecommerce.

Quiero que entregues un documento independiente llamado `INSTRUCCIONES_MIGRACION_CLAUDE_CODE.md`.

Este documento debe estar escrito específicamente para que Claude Code pueda utilizarlo como punto de partida para implementar la nueva tienda.

Debe incluir:

1. Estructura de los archivos generados.
2. Esquema de datos del catálogo.
3. Modelo de productos y variantes.
4. Relación entre productos, SKU, precios e inventario.
5. Estructura de directorios de las imágenes.
6. Mapeo de campos entre el inventario extraído y la nueva tienda.
7. Reglas para importar y actualizar productos.
8. Gestión de inventario y disponibilidad.
9. Gestión de precios y moneda.
10. Tratamiento de imágenes y galerías.
11. Manejo de productos sin variantes y con múltiples variantes.
12. Validaciones para evitar productos duplicados.
13. Registro de errores y productos que no puedan importarse.

### Instrucción para Claude Code

Incluye dentro del documento un prompt técnico completo que indique a Claude Code cómo:

- Inspeccionar el proyecto de la nueva página antes de modificarlo.
- Identificar su arquitectura, framework, base de datos y sistema de almacenamiento.
- Analizar los archivos Excel, CSV, JSON y las imágenes extraídas.
- Diseñar o adaptar el modelo de datos para recibir el catálogo.
- Importar todos los productos y sus variantes.
- Asociar correctamente las imágenes con cada producto y variante.
- Configurar precios, disponibilidad y existencias.
- Implementar búsqueda, filtros, categorías y páginas de productos.
- Evitar registros duplicados durante importaciones repetidas.
- Generar informes de importación y errores.
- Verificar que el catálogo de la nueva página coincida con el catálogo exportado.

Claude Code no debe modificar ni destruir datos existentes sin comprobar primero cómo está construido el proyecto. Debe preparar un plan, identificar riesgos y validar la migración antes de ejecutarla.

La tienda debe quedar preparada para administrar el catálogo de manera organizada y escalable.

## 9. Organización final de los archivos

Crea un directorio principal llamado `EXPORTACION_DROPI_PANAMA`, con esta estructura:

```text
EXPORTACION_DROPI_PANAMA/
│
├── INVENTARIO_COMPLETO_DROPI_PANAMA.xlsx
├── CATALOGO_PRODUCTOS.csv
├── CATALOGO_VARIANTES.csv
├── CATALOGO_COMPLETO.json
├── CATALOGO_NAVEGABLE.html
├── INFORME_TECNICO_EXTRACCION.md
├── INSTRUCCIONES_MIGRACION_CLAUDE_CODE.md
│
├── IMAGENES_CATALOGO_DROPI_PANAMA/
│   ├── SKU-001/
│   ├── SKU-002/
│   └── ...
│
└── IMAGENES_CATALOGO_DROPI_PANAMA.zip
```

Comprime también el directorio completo en un archivo `EXPORTACION_COMPLETA_DROPI_PANAMA.zip`.

## 10. Instrucción final

Quiero que ejecutes el trabajo de principio a fin, no que simplemente me expliques cómo hacerlo.

Investiga, extrae, procesa, calcula, descarga, organiza, verifica y genera los entregables.

Prioriza la integridad de los datos sobre la velocidad.

No inventes registros, no rellenes información desconocida, no elimines variantes y no omitas imágenes por comodidad.

Si encuentras alguna limitación técnica, documenta el problema y continúa con todo lo que sí sea posible extraer.

**El resultado esperado es una copia digital estructurada, completa y verificable del catálogo del proveedor de Dropi Panamá, con todos sus productos, variantes, precios, existencias e imágenes, lista para analizar comercialmente y migrar a una nueva tienda online.**

Al terminar, presenta un resumen con:
- Total de productos extraídos.
- Total de variantes.
- Total de unidades registradas.
- Total de imágenes descargadas.
- Cantidad de productos con información incompleta.
- Incidencias encontradas.
- Rutas exactas de todos los archivos generados.
- Confirmación de que los archivos Excel, JSON, HTML y ZIP pueden abrirse correctamente.
