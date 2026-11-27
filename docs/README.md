# Board Game Rule Assistant – Project Notes (MVP)

## MVP Scope
- FastAPI backend with /ask endpoint
- Streamlit chat UI
- RAG: ingest Unmatched PDFs + UMDB text into Postgres
- Answer generation via OpenAI (gpt-4.1-mini)
- Structured output via Instructor (Pydantic)

## Key Decisions
- Use OpenAI Chat Completions through Instructor for structured answers
- Store vector DB in Postgres with pgvector
- Do not commit secrets (.env is gitignored)

## Running
- Ingest: python -m ingestion.ingest --with-umdb
- Backend: uvicorn backend.app.main:app --reload --port 8000
- Frontend: streamlit run ui/streamlit_app.py
