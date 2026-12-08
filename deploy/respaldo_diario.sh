#!/bin/bash
# Copia diaria cifrada de la base de datos. Programar con cron:  0 3 * * * /opt/safari/respaldo_diario.sh
set -euo pipefail
DESTINO=/var/backups/safari
FECHA=$(date +%F)
mkdir -p "$DESTINO"
pg_dump -U safari_app -h 127.0.0.1 parque_safari | gzip | gpg --batch --yes --symmetric --cipher-algo AES256 \
  --passphrase-file /opt/safari/.clave_respaldo -o "$DESTINO/parque_safari_$FECHA.sql.gz.gpg"
find "$DESTINO" -name "*.gpg" -mtime +30 -delete   # se conservan 30 días
echo "Respaldo $FECHA listo"
