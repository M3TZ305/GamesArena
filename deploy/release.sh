set -eu
python manage.py check --deploy --fail-level WARNING
python manage.py check_cloud_storage
python manage.py migrate --noinput
if [ "${LOAD_SHOWCASE:-0}" = "1" ]; then
  python manage.py load_showcase
fi
