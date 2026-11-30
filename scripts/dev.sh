#!/usr/bin/env bash
# Запуск всего стека локально без Docker для разработки (Postgres — в Docker).
#   scripts/dev.sh        запустить
#   scripts/dev.sh stop   остановить
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"; mkdir -p logs
stop() {
  pkill -f "scripts/run-worker.sh" || true
  pkill -f "app.worker" || true
  pkill -f "uvicorn app.main:app" || true
  pkill -f "uvicorn app.api:app" || true
}
if [ "$1" = "stop" ]; then stop; exit 0; fi
stop; sleep 1
docker compose up -d db
(cd sim && nohup ../.venv/bin/uvicorn app.main:app --port 8001 > ../logs/sim.log 2>&1 &)
(cd backend && nohup ../.venv/bin/uvicorn app.api:app --port 8000 > ../logs/api.log 2>&1 &)
sleep 3
nohup scripts/run-worker.sh > logs/worker-1.log 2>&1 &
nohup scripts/run-worker.sh > logs/worker-2.log 2>&1 &
echo "API http://localhost:8000/docs · Поставщики http://localhost:8001/docs · Фронт: cd web && npm run dev"
