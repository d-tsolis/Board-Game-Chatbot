# Board Game Rule Assistant – Project Notes (MVP)

## MVP Scope
- FastAPI backend with /ask endpoint
- Streamlit chat UI
- RAG: ingest Unmatched PDFs + UMDB text into Chroma
- Answer generation via OpenAI (gpt-4.1-mini)
- Structured output via Instructor (Pydantic)

## Key Decisions
- Use OpenAI Responses API for generation
- Store local vector DB in ./chroma_db (persisted)
- Do not commit secrets (.env is gitignored)

## Running
- Ingest: python ingestion/ingest.py
- Backend: uvicorn backend.main:app --reload --port 8000
- Frontend: streamlit run frontend/app.py
