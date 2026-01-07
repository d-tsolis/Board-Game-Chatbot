# Board-Game-Chatbot

## Quickstart

### Prerequisites

- Docker and Docker Compose installed
- OpenAI API key

### Setup Steps

**Note:** All Docker commands must be run from the root of the cloned repository.

1. **Clone the repository**
   ```bash
   git clone <repository-url>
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