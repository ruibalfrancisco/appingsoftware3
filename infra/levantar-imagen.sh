#!/usr/bin/env bash
# Levanta la imagen de un commit para probarla: la api y la web desde sus imágenes de Docker, con
# PostGIS, RustFS (S3) y Mailpit al lado. Lo usa deploy.yml antes de QA y sirve igual en tu compu:
#
#   IMAGEN_API=ghcr.io/<dueño>/reclamos-api:<commit> \
#   IMAGEN_WEB=ghcr.io/<dueño>/reclamos-web:<commit> \
#   bash infra/levantar-imagen.sh [--con-operadora]
#
# deploy.yml las pasa por digest (ghcr.io/<dueño>/reclamos-api@sha256:<digest>): así prueba
# exactamente la imagen que publicó el job imagenes. En tu compu sirve cualquiera de las dos.
#
# Queda la web en http://localhost:8080, la api en :8000, Mailpit en :8025 y el bucket en :9000.
# Usa los mismos puertos que el entorno de desarrollo (infra/docker-compose.yml): bajalo antes.
# Para borrar todo: docker compose -p reclamos-imagen down -v
set -euo pipefail
cd "$(dirname "$0")/.."

: "${IMAGEN_API:?Falta IMAGEN_API}"
: "${IMAGEN_WEB:?Falta IMAGEN_WEB}"
compose=(docker compose -p reclamos-imagen -f infra/docker-compose.yml -f infra/docker-compose.imagen.yml)

# Las migraciones las corre la imagen, igual que el pre-deploy de Railway.
"${compose[@]}" run --rm api alembic upgrade head

# Personal municipal para los e2e del back office: solo existe en esta base de prueba.
if [[ "${1:-}" == "--con-operadora" ]]; then
  "${compose[@]}" run --rm -e CLAVE_INICIAL="${OPERADOR_CLAVE:?Falta OPERADOR_CLAVE}" api \
    python -m app.municipales --dni "${OPERADOR_DNI:?Falta OPERADOR_DNI}" \
    --nombre Olga --apellido Operadora --email operadora@villaallende.gob.ar --rol operador
fi

"${compose[@]}" up -d api web

for _ in $(seq 1 60); do
  if curl -fsS http://localhost:8080/api/health; then
    echo
    exit 0
  fi
  sleep 1
done
"${compose[@]}" logs api web
exit 1
