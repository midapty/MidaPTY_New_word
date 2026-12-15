Necesito que generes claves al azar para configurar una tienda. IMPORTANTE: usa tu herramienta de código (Python, módulo `secrets`: token_hex y secrets.choice, nunca `random`) para generarlas de verdad al azar, no las inventes escribiéndolas tú. Si no puedes ejecutar código, dímelo antes de dar nada.

Dame DOS bloques, uno que dice "=== STAGING ===" y otro "=== PRODUCCION ===", cada uno dentro de su propio bloque de código, con una línea NOMBRE=valor por clave, en ESTE orden y con ESTOS nombres exactos. Los valores de staging y de producción tienen que ser distintos entre sí, y ningún valor se repite. Sin comillas, sin espacios, sin saltos de línea dentro de un valor.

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

Cuando termines, no me des explicaciones largas: solo los dos bloques y, al final, una línea que diga "Copia cada valor a tu gestor de contraseñas y borra este chat".
