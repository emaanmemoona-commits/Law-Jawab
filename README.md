# Law-Jawab

Grounded Pakistani Legal Research & Case Analysis MVP.

## Quick Start
1. Copy environment variables: `cp .env.example .env`
2. Start all services: `docker compose up --build -d`
3. Run database migrations: `docker compose run --rm backend alembic upgrade head`
4. Open API docs: http://localhost:8000/docs
5. Open Frontend: http://localhost:3000

## Data & Ingestion (Person B)

Legal corpus from official sources: 6 statutes (Constitution, PPC, CrPC, QSO, Contract Act, MFLO) parsed into 1,798 provisions, plus 5 Supreme Court judgments. Includes the ingestion pipeline (file validation, SHA-256 duplicate blocking, Tesseract OCR fallback), legal parser, Trie autocomplete (/api/search/suggest) and citation detector.

Full details, how to run it, and known gaps: [docs/README_PERSON_B.md](docs/README_PERSON_B.md)
