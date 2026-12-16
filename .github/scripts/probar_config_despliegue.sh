#!/usr/bin/env bash
# En cada PR: comprueba que edge/wrangler.jsonc se puede desplegar con una imagen YA
# construida (I-08), sin credenciales ni Docker: genera la configuración de despliegue de
# producción y de staging con referencias de registro ficticias y la valida con
# `wrangler deploy --dry-run --containers-rollout=none` (no sube nada).
# Se corre desde la raíz del repo, con `npm ci` ya hecho en edge/.
set -euo pipefail
export WRANGLER_SEND_METRICS=false

cuenta=00000000000000000000000000000000
digest="sha256:$(printf '0%.0s' $(seq 64))"
ref_digest="registry.cloudflare.com/${cuenta}/midapty-odoo@${digest}"
ref_tag="registry.cloudflare.com/${cuenta}/midapty-odoo:0000000000000000000000000000000000000000"
salida="$(mktemp -d)"
trap 'rm -rf "$salida" edge/wrangler.desplegar.json' EXIT

for entorno in production staging; do
  echo "== ${entorno}"
  node .github/scripts/preparar_config.mjs edge/wrangler.jsonc edge/wrangler.desplegar.json \
    "$entorno" "$ref_digest" "$ref_tag"
  if [[ "$entorno" == "production" ]]; then destino=""; else destino="$entorno"; fi
  (
    cd edge
    CLOUDFLARE_ACCOUNT_ID="$cuenta" npx wrangler deploy --config wrangler.desplegar.json \
      --env="$destino" --dry-run --containers-rollout=none --outdir "$salida/$entorno" \
      | tee "$salida/$entorno.log"
  )
  if ! grep -q "$ref_tag\|$ref_digest" "$salida/$entorno.log"; then
    echo "::error::El dry-run de ${entorno} no muestra la imagen fijada: revisa edge/wrangler.jsonc."
    exit 1
  fi
done

# Dominio propio (docs/DOMINIO.md): con DOMINIO_PROPIO, producción sale con el dominio y su www como Custom Domains y
# workers.dev encendido; staging nunca se lo lleva. Sin la variable (lo de arriba) nada cambia.
rutas() { node -e 'const c = JSON.parse(require("fs").readFileSync("edge/wrangler.desplegar.json", "utf8")); console.log(JSON.stringify([c.routes ?? null, c.workers_dev ?? null, c.env.staging.routes ?? null]));'; }
echo "== production con DOMINIO_PROPIO"
DOMINIO_PROPIO=midapty.com node .github/scripts/preparar_config.mjs edge/wrangler.jsonc edge/wrangler.desplegar.json \
  production "$ref_digest" "$ref_tag"
esperado='[[{"pattern":"midapty.com","custom_domain":true},{"pattern":"www.midapty.com","custom_domain":true}],true,[]]'
if [[ "$(rutas)" != "$esperado" ]]; then
  echo "::error::Con DOMINIO_PROPIO, producción debía salir con ${esperado} y salió con $(rutas)."
  exit 1
fi
(
  cd edge
  CLOUDFLARE_ACCOUNT_ID="$cuenta" npx wrangler deploy --config wrangler.desplegar.json \
    --env="" --dry-run --containers-rollout=none --outdir "$salida/dominio" >/dev/null
)
echo "== staging con DOMINIO_PROPIO (se ignora)"
DOMINIO_PROPIO=midapty.com node .github/scripts/preparar_config.mjs edge/wrangler.jsonc edge/wrangler.desplegar.json \
  staging "$ref_digest" "$ref_tag" | tee "$salida/staging-dominio.log"
if [[ "$(rutas)" != '[[],true,[]]' ]] || ! grep -q "solo vale en «production»" "$salida/staging-dominio.log"; then
  echo "::error::Staging no debe llevarse el dominio de producción: $(rutas)."
  exit 1
fi
echo "== DOMINIO_PROPIO mal escrito"
for malo in "https://midapty.com" "www.midapty.com" "midapty.com/" "MIDAPTY.COM" "midapty" "midapty.midapty.workers.dev"; do
  if DOMINIO_PROPIO="$malo" node .github/scripts/preparar_config.mjs edge/wrangler.jsonc edge/wrangler.desplegar.json \
    production "$ref_digest" "$ref_tag" >/dev/null 2>&1; then
    echo "::error::DOMINIO_PROPIO = «${malo}» debía rechazarse."
    exit 1
  fi
done
echo "Configuración de despliegue válida para production y staging, con y sin dominio propio."
