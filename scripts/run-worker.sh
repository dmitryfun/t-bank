#!/usr/bin/env bash
# Локальный «супервизор» воркера: после аварийного падения (демо) поднимает его снова,
# как это делает restart: always в docker-compose.
cd "$(dirname "$0")/../backend"
while true; do
  ../.venv/bin/python -m app.worker
  echo "[supervisor] воркер завершился с кодом $?, перезапуск через 1 с"
  sleep 1
done
