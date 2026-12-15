Quiero un script de Python 3 (solo la biblioteca estándar, usando el módulo `secrets`) que yo voy a correr en MI computadora para generar claves al azar. Tú NO inventes ningún valor: solo escríbeme el script, para que las claves nunca pasen por este chat.

El script imprime dos bloques, uno que dice "=== STAGING ===" y otro "=== PRODUCCION ===". Cada bloque lleva líneas NOMBRE=valor, en ESTE orden y con ESTOS nombres exactos. Los valores de staging y de producción tienen que ser distintos entre sí, y ningún valor se repite dentro del mismo bloque. Sin comillas, sin espacios, sin saltos de línea dentro de un valor.

BLOQUE STAGING (en este orden):
1. PGBACKREST_CIPHER_PASS = 64 caracteres hexadecimales
2. DCASA_PIN_PEPPER = 64 caracteres hexadecimales
3. RESPALDO_TOKEN = 64 caracteres hexadecimales
4. ODOO_ADMIN_PASSWORD = 32 caracteres, solo letras y números
5. ODOO_MASTER_PASSWORD = 32 caracteres, solo letras y números
6. BRIAN_API_KEY = el texto "staging-sin-ia-" seguido de 32 caracteres hexadecimales (es un relleno: staging no usa inteligencia artificial)

BLOQUE PRODUCCION (en este orden):
1. PGBACKREST_CIPHER_PASS = 64 caracteres hexadecimales
2. DCASA_PIN_PEPPER = 64 caracteres hexadecimales
3. RESPALDO_TOKEN = 64 caracteres hexadecimales
4. ODOO_ADMIN_PASSWORD = 32 caracteres, solo letras y números
5. ODOO_MASTER_PASSWORD = 32 caracteres, solo letras y números
6. TIENDA_FEED_TOKEN = 64 caracteres hexadecimales
7. BRIAN_TELEGRAM_SECRETO = 40 caracteres, solo letras, números, guion y guion bajo
8. JUAN_ODOO_TOKEN = 64 caracteres hexadecimales
9. JUAN_WORKER_TOKEN = 64 caracteres hexadecimales
10. META_VERIFY_TOKEN = 40 caracteres, solo letras y números
11. TELEGRAM_WEBHOOK_SECRET_JUAN = 40 caracteres, solo letras, números, guion y guion bajo

Reglas del script: que use secrets.token_hex y secrets.choice (nunca random); que no escriba nada en archivos; que al final imprima una línea que diga "Copia cada valor a tu gestor de contraseñas y cierra esta ventana". Después del script, dime en 3 líneas cómo correrlo en Windows y en Mac (abrir la terminal, guardar el archivo como claves.py, escribir python3 claves.py).
