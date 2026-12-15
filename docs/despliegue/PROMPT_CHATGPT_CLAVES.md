Necesito que generes claves al azar para configurar una tienda en línea. IMPORTANTE: usa tu herramienta de código (Python, módulo `secrets`: secrets.token_hex y secrets.choice, nunca `random`) para generarlas de verdad al azar; no las escribas tú de memoria. Si no puedes ejecutar código, dímelo antes de dar nada.

Dame DOS bloques de código separados: el primero con el título "=== STAGING ===" y el segundo "=== PRODUCCION ===". Cada línea es NOMBRE=valor, en ESTE orden y con ESTOS nombres exactos. Todos los valores de ambos bloques tienen que ser distintos entre sí (nunca repitas uno). Sin comillas, sin espacios y sin saltos de línea dentro de un valor.

BLOQUE STAGING:
1. PGBACKREST_CIPHER_PASS = 64 caracteres hexadecimales
2. DCASA_PIN_PEPPER = 64 caracteres hexadecimales
3. RESPALDO_TOKEN = 64 caracteres hexadecimales
4. ODOO_ADMIN_PASSWORD = 32 caracteres, solo letras y números
5. ODOO_MASTER_PASSWORD = 32 caracteres, solo letras y números
6. BRIAN_API_KEY = el texto "staging-sin-ia-" seguido de 32 caracteres hexadecimales

BLOQUE PRODUCCION:
1. PGBACKREST_CIPHER_PASS = 64 caracteres hexadecimales
2. DCASA_PIN_PEPPER = 64 caracteres hexadecimales
3. RESPALDO_TOKEN = 64 caracteres hexadecimales
4. ODOO_ADMIN_PASSWORD = 32 caracteres, solo letras y números
5. ODOO_MASTER_PASSWORD = 32 caracteres, solo letras y números
6. TIENDA_FEED_TOKEN = 64 caracteres hexadecimales
7. JUAN_ODOO_TOKEN = 64 caracteres hexadecimales
8. JUAN_WORKER_TOKEN = 64 caracteres hexadecimales
9. BRIAN_TELEGRAM_SECRETO = 40 caracteres, solo letras, números, guion y guion bajo
10. TELEGRAM_WEBHOOK_SECRET_JUAN = 40 caracteres, solo letras, números, guion y guion bajo
11. META_VERIFY_TOKEN = 40 caracteres, solo letras y números
12. DCASA_PUERTA_SECRETO = 64 caracteres hexadecimales

Debajo de los dos bloques escribe una tabla corta con dos columnas: NOMBRE y DÓNDE SE PEGA, usando exactamente esto:
- PGBACKREST_CIPHER_PASS, DCASA_PIN_PEPPER, RESPALDO_TOKEN, ODOO_ADMIN_PASSWORD, ODOO_MASTER_PASSWORD, BRIAN_API_KEY de staging → GitHub, entorno staging
- PGBACKREST_CIPHER_PASS, DCASA_PIN_PEPPER, RESPALDO_TOKEN, ODOO_ADMIN_PASSWORD, ODOO_MASTER_PASSWORD, TIENDA_FEED_TOKEN, BRIAN_TELEGRAM_SECRETO de producción → GitHub, entorno production
- JUAN_ODOO_TOKEN y JUAN_WORKER_TOKEN → Cloudflare, en DOS lugares con el mismo valor (Worker midapty y Worker midapty-chatbot)
- TELEGRAM_WEBHOOK_SECRET_JUAN y META_VERIFY_TOKEN → Cloudflare, Worker midapty-chatbot
- DCASA_PUERTA_SECRETO → GitHub, entorno production (se usa más adelante)

No agregues explicaciones largas. Al final escribe una sola línea: "Copia cada valor a tu gestor de contraseñas con su nombre y borra este chat."
