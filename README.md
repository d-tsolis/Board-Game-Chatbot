# Board Game Rules Assistant

Ask a rules question about a board game and get an answer with citations to the rulebook, FAQ or card data it came from. The first supported game is [Unmatched](https://restorationgames.com/unmatched/). Game-specific logic sits behind an adapter, so adding a game doesn't change the core pipeline.

## How it works

1. **Ingestion**: the rulebook and rulings PDFs, plus card data from the UMDB API, are chunked, embedded locally with sentence-transformers (`all-MiniLM-L6-v2`) and stored in PostgreSQL with pgvector.
2. **Routing**: the game's adapter reads the question (which deck it's about, whether it asks for a list or a total) and builds a retrieval plan.
3. **Retrieval**: vector search over pgvector, scoped to one deck when the question is about that deck.
4. **Answer**: the prompt is rendered from Jinja templates and sent to OpenAI. Instructor returns a structured answer that lists the chunks it cites.
5. **Checks**: with no relevant chunks the assistant says it doesn't know. Every cited chunk must be one that was retrieved, and deck guardrails reject chunks from another deck.

When Langfuse keys are set, every step is traced (see [Observability](#observability-langfuse)).

## Tech stack

Python, FastAPI, Streamlit, PostgreSQL + pgvector, sentence-transformers, OpenAI + Instructor (Pydantic), Jinja2, Langfuse, Docker Compose, pytest.

## Project layout

```
backend/app/         FastAPI app: controllers, services, prompts (Jinja), storage (pgvector), observability
backend/app/games/   one adapter per game (routing, retrieval plan, guardrails, post-processing)
ingestion/           PDF and UMDB ingestion, chunking, embeddings
ui/streamlit_app.py  chat UI
tests/               core tests and per-game tests
docs/INVENTORY.md    detailed map of the /ask request path
```

## Quickstart

### Prerequisites

- Docker and Docker Compose installed
- OpenAI API key

### Setup Steps

**Note:** All Docker commands must be run from the root of the cloned repository.

1. **Clone the repository**
   ```bash
   git clone https://github.com/jimen7/Board-Game-Chatbot.git
   cd Board-Game-Chatbot
   ```

2. **Create `.env` file**
   ```bash
   cp .env.example .env
   ```

3. **Configure environment variables**
   
   Edit `.env` and set:
   - `OPENAI_API_KEY` (required)
   - `OPENAI_MODEL` (optional, defaults to `gpt-4.1-mini`)

4. **Start services**
   ```bash
   docker compose up --build
   ```

   This will:
   - Build the Docker images
   - Run ingestion automatically on first startup (fetches UMDB data from the Unmatched API)
   - Build the vector database in Postgres
   - Start the FastAPI backend service on port 8000
   - Start the Streamlit UI on port 8501

### Verify Installation

Check the health endpoint:
```bash
curl http://localhost:8000/health
```

Expected response:
```json
{"status":"ok"}
```

### Using the Streamlit UI (Primary Interface)

The Streamlit UI is the main way to interact with and test the system. After running `docker compose up --build`, the UI becomes available at **http://localhost:8501**.

The UI allows you to:
- Ask questions about board games
- View answers with citations
- See human-readable citations for the sources used in responses

### Query the API (Optional / Advanced Usage)

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "How many health points does Robin Hood have?",
    "game": "unmatched",
    "top_k": 30
  }'
```

## Running tests

```bash
pip install -r requirements.txt pytest
pytest
```

The PostgreSQL integration tests run when the database is reachable (for example after `docker compose up db`) and are skipped otherwise.

## Rebuild Procedures

### Start
```bash
docker compose up --build
```

### Rebuild Data
To rebuild the vector database (e.g., when rules or UMDB data change):
```bash
docker compose run --rm ingest python -m ingestion.ingest --reset --with-umdb
```

### Full Wipe
To completely remove all containers and volumes (fresh start):
```bash
docker compose down -v
```

## Observability (Langfuse)

The application supports optional observability and tracing via [Langfuse](https://langfuse.com/). When configured, Langfuse captures traces and spans for each `/ask` request, including:

- Request routing decisions
- Retrieval plan execution
- LLM calls with token usage
- Prompt rendering metadata
- Response validation and post-processing

### Setup Steps

1. **Create a Langfuse account** (if you don't have one)
   - Sign up at https://cloud.langfuse.com/ or deploy self-hosted
   - Create a new project and obtain your API keys

2. **Configure environment variables**
   
   Edit your `.env` file and add:
   ```bash
   LANGFUSE_PUBLIC_KEY=pk-...
   LANGFUSE_SECRET_KEY=sk-...
   LANGFUSE_HOST=https://cloud.langfuse.com  # Optional: defaults to cloud.langfuse.com
   LANGFUSE_LOG_CONTENT=false  # Set to 'true' to log prompt/response content (not recommended)
   ```

3. **Restart the API service**
   ```bash
   docker compose restart api
   ```

### Safety Notes

- **No-op by default**: If Langfuse credentials are not configured, the application operates in no-op mode with zero performance impact
- **No sensitive data logged**: By default, the system does NOT log:
  - Full prompt content
  - Full LLM responses
  - API keys or secrets
  - Full chunk text content
- **Content logging**: Setting `LANGFUSE_LOG_CONTENT=true` enables logging of prompt and response content. Use with caution in production environments
- **Metadata only**: The default configuration logs only metadata (model names, token counts, chunk IDs, routing decisions) for debugging and monitoring
- **Request IDs**: Each request includes an `X-Request-Id` header for correlation across services