#!/bin/sh
set -e

echo "Esperando PostgreSQL..."
until python -c "
import os, psycopg2
psycopg2.connect(
    dbname=os.environ['POSTGRES_DB'],
    user=os.environ['POSTGRES_USER'],
    password=os.environ['POSTGRES_PASSWORD'],
    host=os.environ['POSTGRES_HOST'],
    port=os.environ.get('POSTGRES_PORT', '5432'),
)
" 2>/dev/null; do
  sleep 1
done

echo "Aplicando migraciones..."
python manage.py migrate --noinput

echo "Creando la tabla de la caché..."
python manage.py createcachetable

# SPEC 13: envío real a CORREO_LUFEP_VALIDACION. Ni un fallo ni un proveedor que no responde
# impiden arrancar la web.
echo "Verificando el sistema de correos..."
timeout 30 python manage.py verificar_correo \
  || echo "AVISO: falló la verificación del sistema de correos. La web arranca igualmente."

exec "$@"