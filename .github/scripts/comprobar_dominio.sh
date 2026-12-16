#!/usr/bin/env bash
# Antes de desplegar producción con dominio propio (DOMINIO_PROPIO, docs/DOMINIO.md): ¿Cloudflare ya puede
# conectarlo al Worker? Se pregunta ANTES de tocar nada, porque `wrangler deploy` conecta el dominio al final
# (después de subir el Worker y el contenedor): si ahí falla, la versión nueva queda puesta, el despliegue sale
# en rojo y Odoo ya estaría armando sus enlaces con un dominio que no abre.
#
# Qué comprueba, con el mismo token del despliegue:
#   1. que el token VE la zona del dominio en esta cuenta (si no la ve: el dominio no está agregado a Cloudflare,
#      o al token le falta «Zone › Workers Routes › Edit» sobre esa zona);
#   2. que la zona está «active» (con «pending», los servidores de nombres todavía no apuntan a Cloudflare y
#      Cloudflare no crea dominios de Worker);
#   3. (solo avisa) si el dominio o su www ya tienen un registro DNS A, AAAA o CNAME: en CI wrangler lo
#      REEMPLAZA sin preguntar. Si el token no puede leer el DNS, este punto se salta.
#
# Entradas: DOMINIO_PROPIO, CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID. Opcional: CF_API (para las pruebas).
# Sale con 0 si se puede desplegar; con 1 y el motivo si no. Sin DOMINIO_PROPIO no hace nada.
set -euo pipefail

dominio="${DOMINIO_PROPIO:-}"
if [[ -z "$dominio" ]]; then
  echo "Sin DOMINIO_PROPIO: el sitio sigue solo en su dirección workers.dev."
  exit 0
fi
: "${CLOUDFLARE_API_TOKEN:?}" "${CLOUDFLARE_ACCOUNT_ID:?}"
api="${CF_API:-https://api.cloudflare.com/client/v4}"
etiqueta='[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?'
if ! [[ "$dominio" =~ ^${etiqueta}(\.${etiqueta})+$ ]] || [[ "$dominio" == www.* || "$dominio" == *.workers.dev ]]; then
  echo "::error::DOMINIO_PROPIO = «${dominio}» no es un dominio propio: minúsculas, sin https://, sin www. y sin barra (p. ej. midapty.com)."
  exit 1
fi

cuerpo="$(mktemp)"
trap 'rm -f "$cuerpo"' EXIT
# pedir <ruta con consulta>: deja el cuerpo en $cuerpo y escribe el código HTTP.
pedir() {
  curl -sS --max-time 30 -o "$cuerpo" -w '%{http_code}' \
    -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" "${api}$1" 2>/dev/null || true
}

# La zona es el dominio o uno de sus padres (tienda.midapty.com vive en la zona midapty.com).
zona_id="" zona_nombre="" zona_estado="" candidato="$dominio"
while [[ "$candidato" == *.* ]]; do
  codigo="$(pedir "/zones?name=${candidato}&account.id=${CLOUDFLARE_ACCOUNT_ID}")"
  if [[ "$codigo" != "200" ]]; then
    echo "::error::Cloudflare respondió ${codigo:-nada} al buscar la zona «${candidato}»: el token de despliegue no puede leer zonas. Dale «Zone › Workers Routes › Edit» sobre ${dominio} (docs/DOMINIO.md, paso 2). No se desplegó nada."
    exit 1
  fi
  zona_id="$(jq -r '.result[0].id // empty' "$cuerpo")"
  if [[ -n "$zona_id" ]]; then
    zona_nombre="$(jq -r '.result[0].name' "$cuerpo")"
    zona_estado="$(jq -r '.result[0].status' "$cuerpo")"
    break
  fi
  candidato="${candidato#*.}"
done

if [[ -z "$zona_id" ]]; then
  echo "::error::El token de despliegue no ve ninguna zona para «${dominio}» en esta cuenta de Cloudflare. O el dominio todavía no está agregado a la cuenta, o al token le falta «Zone › Workers Routes › Edit» sobre esa zona (docs/DOMINIO.md, pasos 1 y 2). No se desplegó nada."
  exit 1
fi
if [[ "$zona_estado" != "active" ]]; then
  echo "::error::La zona «${zona_nombre}» está «${zona_estado}», no «active»: los servidores de nombres todavía no apuntan a Cloudflare (docs/DOMINIO.md, paso 1). Espera a que Cloudflare diga «Active» y vuelve a desplegar. No se desplegó nada."
  exit 1
fi
echo "Zona «${zona_nombre}» activa y visible para el token."

for nombre in "$dominio" "www.${dominio}"; do
  codigo="$(pedir "/zones/${zona_id}/dns_records?name=${nombre}")"
  if [[ "$codigo" != "200" ]]; then
    echo "No pude leer el DNS de ${nombre} (HTTP ${codigo:-nada}): se salta el aviso de registros previos."
    continue
  fi
  previos="$(jq -r '[.result[] | select(.type == "A" or .type == "AAAA" or .type == "CNAME") | "\(.type) → \(.content)"] | join(", ")' "$cuerpo")"
  if [[ -n "$previos" ]]; then
    echo "::warning::${nombre} ya tiene DNS (${previos}). Si no es el del propio Worker, este despliegue lo reemplaza por el del Worker."
  fi
done
echo "Dominio propio listo para conectar: ${dominio} y www.${dominio}."
