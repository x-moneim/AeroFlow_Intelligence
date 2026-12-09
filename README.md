# AeroFlow Intelligence

Airport data intelligence project scaffold. The React frontend, FastAPI backend, and independent Python simulation service run in Docker Compose. Aircraft movements, weather integration, pipelines, database schemas, and dashboard pages are future work.

## Start development services

1. Copy `.env.example` to `.env` and adjust ports if needed.
2. Run `docker compose up --build`.
3. Open the frontend at <http://localhost:5173> and the backend health endpoint at <http://localhost:8000/health>.

All three services use bind mounts and development hot reload. Stop services with `docker compose down`.

## Layout

- `frontend/`: existing React and Vite scaffold
- `backend/`: FastAPI service with `/health`
- `simulation/`: idle Python service ready for future movement generation
- `pipelines/`, `orchestration/`, `database/`, `storage/`, `contracts/`, `monitoring/`, `tests/`, `docs/`: reserved project directories
