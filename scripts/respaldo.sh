#!/bin/sh
# Copia diaria de la base en ./respaldos, se conservan DIAS_RESPALDO días.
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
  sleep 86400
done
