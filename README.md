# Law-Jawab

Grounded Pakistani Legal Research & Case Analysis MVP.

## Quick Start
1. Copy environment variables: `cp .env.example .env`
2. Set strong values for `SECRET_KEY` and `POSTGRES_PASSWORD` in `.env`.
3. Start PostgreSQL, apply migrations, and start the API: `docker compose up --build -d`
4. Open API docs: http://localhost:8000/docs

This checkout currently provides the API and database only; it does not include a runnable frontend.

## Deploy an API Preview to Render

The repository includes a Render Blueprint for the FastAPI service and PostgreSQL database.
Push the project to GitHub, create a Blueprint in Render from that repository, and apply
`render.yaml`. After deployment, Render provides a stable service URL; append `/docs` for
the API documentation and `/health` to check the service and database.

The Blueprint uses free instances for a low-cost preview. Render free web services can sleep
when idle, and free PostgreSQL databases expire after 30 days. Review Render's current limits
before deploying important data. Never put secrets in this repository; the Blueprint generates
the application secret and reads the database URL from Render.

The API can start without an AI model endpoint, but assistant generation needs an Ollama
service reachable from the cloud deployment. Set `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, and
`OLLAMA_FALLBACK_MODEL` in the Render service environment to a secured, reachable Ollama
instance. Do not expose an unauthenticated Ollama server to the public internet. Update
`CORS_ORIGINS` to the frontend's origin when a frontend is deployed.

The deployment does not seed the legal corpus or embeddings. Until those are loaded, the
assistant will correctly report insufficient legal evidence even when a model endpoint is
configured.

## Data & Ingestion (Person B)
Legal corpus from official sources: 6 statutes (Constitution, PPC, CrPC, QSO, Contract Act, MFLO) parsed into 1,798 provisions, plus 5 Supreme Court judgments. Includes the ingestion pipeline (file validation, SHA-256 duplicate blocking, Tesseract OCR fallback), legal parser, Trie autocomplete (/api/search/suggest) and citation detector.

Full details, how to run it, and known gaps: [docs/README_PERSON_B.md](docs/README_PERSON_B.md)
