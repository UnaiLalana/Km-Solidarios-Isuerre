#!/usr/bin/env bash
set -o errexit

uv sync

uv run python manage.py tailwind install
uv run python manage.py tailwind build

uv run python manage.py collectstatic --noinput
uv run python manage.py migrate