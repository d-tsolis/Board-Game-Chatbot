# Board-Game-Chatbot

## Quickstart

### Prerequisites

- Docker and Docker Compose installed
- OpenAI API key

### Setup Steps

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
   - Build the vector database (Chroma) locally in `data/chroma/`
   - Start the API service on port 8000

   **Note:** The vector database is built locally and is NOT committed to git. Chroma data is stored in `data/chroma/`.

### Verify Installation

Check the health endpoint:
```bash
curl http://localhost:8000/health
```

Expected response:
```json
{"status":"ok"}
```

### Query the API

```bash
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{
    "question": "How many health points does Robin Hood have?",
    "game": "unmatched",
    "top_k": 30
  }'
```

## Rebuilding the database (optional)

Ingestion runs automatically on first startup. To force a full rebuild when rules or UMDB data change, use one of the following methods:

**Option 1: Use docker compose run with flags**

```bash
docker compose run --rm ingest python -m ingestion.ingest --reset --refresh-umdb --with-umdb
docker compose up
```

**Option 2: Delete the database directory**

```bash
rm -rf data/chroma
docker compose up
```

The `--reset` flag clears the existing Chroma collection, and `--refresh-umdb` forces a fresh fetch from the Unmatched API.