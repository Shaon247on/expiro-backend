#!/bin/sh

# Exit immediately if a command exits with a non-zero status
set -e

# Run database migrations
echo "Applying database migrations..."
python manage.py migrate --noinput

# Collect static files (optional, good for production)
# echo "Collecting static files..."
# python manage.py collectstatic --noinput

# Execute the main command (from CMD or docker-compose command)
exec "$@"
