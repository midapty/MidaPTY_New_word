#!/usr/bin/env bash
# Busca datos de otros negocios (D'CASA, Baby Caleb) que no deben estar en el repositorio de Tommalo. Se corre antes de
# cada push: scripts/revisar_datos_ajenos.sh. Sale con error (1) si encuentra algo de la lista DURA. La lista BLANDA
# (nombres de marca y de producto) solo avisa: puede aparecer en comentarios sobre la plantilla o en las listas de
# «prohibido» de las pruebas, pero nunca en contenido que ve el cliente.
#
# Esta lista no contiene los datos que busca (teléfonos, RUC): usa trozos que no dan la cifra completa.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
if ! command -v rg >/dev/null 2>&1; then
  echo "✖ Falta ripgrep (rg): sin él la revisión no revisa nada. Instálalo y vuelve a correrla." >&2
  exit 2
fi
EXCLUIR=(--glob '!.git' --glob '!vendor/**' --glob '!node_modules' --glob '!scripts/revisar_datos_ajenos.sh' --glob '!docs/MIDAPTY.md' --glob '!docs/superpowers/**' --glob '!docs/replicar/VALORES_DE_LA_EMPRESA.md')

# DURA: teléfonos (en sus formas con o sin separador), RUC, dirección, cuentas y dominios de otros negocios.
# Los datos duros se arman con trozos: este archivo es público y no debe contener completos el teléfono, el RUC ni la
# dirección que busca (ver la nota de arriba). Un trozo suelto no identifica a nadie.
telefono() { printf '%s%s[ -]?%s[ -]?%s' "$1" "$2" "$3" "$4"; }
DURA="bien ${A:-amueblada}|$(telefono 60 26 19 19)|$(telefono 67 57 50 65)|1557${B:-}79346|Liber${C:-}tadores|Discoteca${D:- }Seven"
DURA+='|juanarrietabusiness|babycalebpanama|babycaleb\.com|dcasapty\.com|dcasapty\.workers|sistemabk|vivimahechagarcia'
DURA+='|info@dcasapty|ventas@dcasapty'
# BLANDA: nombres de marca y de producto de los otros negocios.
BLANDA="Baby ?Caleb|babycaleb|Nateen|Velvee|Dany Baby|Fular Moon|pañal|toallitas húmedas|D'CASA|D&#39;CASA|La Chorrera"

dura=$(rg -n -i "${EXCLUIR[@]}" -e "$DURA" . 2>/dev/null || true)
if [[ -n "$dura" ]]; then
  echo "✖ Datos de otros negocios (lista DURA):"
  echo "$dura" | cut -c1-200 | head -60
fi
blanda=$(rg -c -i "${EXCLUIR[@]}" -e "$BLANDA" . 2>/dev/null | sort -t: -k2 -rn | head -25 || true)
if [[ -n "$blanda" ]]; then
  echo "⚠ Nombres de marca o producto de otros negocios (lista BLANDA; revisar que no los vea el cliente):"
  echo "$blanda"
fi
# Claves o secretos con pinta de valor real (no se imprime el valor).
claves=$(rg -l -i "${EXCLUIR[@]}" -e '(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|xox[abp]-[A-Za-z0-9-]{10,})' . 2>/dev/null || true)
if [[ -n "$claves" ]]; then
  echo "✖ Posibles claves en: $claves"
  dura="$dura$claves"
fi
# Imágenes heredadas de los moldes: se compara la huella (sha256) de cada imagen del repositorio con la de todas las imágenes de
# Baby Caleb y D'CASA (scripts/huellas_imagenes_ajenas.txt). Las permitidas a mano están en imagenes_heredadas_permitidas.txt.
imagenes=""
while IFS= read -r f; do
  [[ -f "$f" ]] || continue
  grep -qxF "$f" <(grep -v '^#' scripts/imagenes_heredadas_permitidas.txt) && continue
  h=$(sha256sum "$f" | cut -d' ' -f1)
  grep -qxF "$h" <(grep -v '^#' scripts/huellas_imagenes_ajenas.txt) && imagenes="$imagenes$f"$'\n'
done < <(git ls-files | grep -iE '\.(jpe?g|png|webp|gif|svg|ico)$' | grep -v '^vendor/')
if [[ -n "$imagenes" ]]; then
  echo "✖ Imágenes heredadas de otro negocio (misma huella que en un molde):"
  echo "$imagenes"
  dura="$dura$imagenes"
fi
# Cero D'CASA visible (CLAUDE.md): el escáner busca el nombre del molde en lo que llega a un cliente o a un agente
# (código, plantillas, textos de los agentes). Los identificadores técnicos y las excepciones con motivo están en
# scripts/escaner_permitidos.txt. Cualquier hallazgo nuevo es un error.
if ! command -v python3 >/dev/null 2>&1; then
  echo "✖ Falta python3: sin él el escáner «Cero D'CASA visible» no revisa nada." >&2
  exit 2
fi
escaner=$(python3 scripts/escaner_dcasa.py --ejecucion 2>&1) || {
  echo "✖ Cero D'CASA visible: el nombre del molde aparece en el código que ve un cliente o un agente:"
  echo "$escaner" | cut -c1-200 | head -60
  dura="$dura$escaner"
}
[[ -z "$dura" ]] || exit 1
echo "✔ Sin datos duros de otros negocios."
