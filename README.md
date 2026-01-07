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