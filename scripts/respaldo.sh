#!/bin/sh
# Copia diaria de la base en ./respaldos (se conservan DIAS_RESPALDO días) y
# copia de las fotos de los levantamientos en ./respaldos/fotos. Las fotos no
# cambian una vez guardadas, así que solo se copian las nuevas.
set -eu
while true; do
  archivo="/respaldos/generador-$(date +%Y%m%d-%H%M).sql.gz"
  if pg_dump --no-owner | gzip > "$archivo.tmp"; then
    mv "$archivo.tmp" "$archivo"
    echo "Respaldo listo: $archivo"
  else
    rm -f "$archivo.tmp"
    echo "Falló el respaldo" >&2
  fi
  find /respaldos -name 'generador-*.sql.gz' -mtime +"${DIAS_RESPALDO:-14}" -delete
  if [ -d /datos_app/fotos ]; then
    if (cd /datos_app/fotos && find . -type f | while IFS= read -r f; do
          [ -e "/respaldos/fotos/$f" ] && continue
          mkdir -p "/respaldos/fotos/$(dirname "$f")" && cp -p "$f" "/respaldos/fotos/$f"
        done); then
      echo "Fotos copiadas en /respaldos/fotos"
    else
      echo "Falló la copia de las fotos" >&2
    fi
  fi
  sleep 86400
done
