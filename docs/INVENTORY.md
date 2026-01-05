# Board-Game-Chatbot: Repository Inventory

## Current Status

- Streamlit UI exists at `ui/streamlit_app.py`
- Core is game-agnostic; Unmatched logic isolated under `backend/app/games/unmatched/`
- Fixed regression: Unmatched PDF/FAQ rules questions no longer get blocked by deck guardrails
- Current vector store is Chroma; Postgres+pgvector is next
- Adapter architecture: game-specific logic routed through adapters
- Deck intent gating: `deck_slug` alone doesn't trigger deck-scoped filtering; requires `deck_intent=True`
- Deck-scope guardrail validates only UMDB/deck-header chunks; PDF/FAQ chunks bypass validation
- Chroma limitation: only one metadata condition per query; additional filtering done in Python
- Pre-LLM gate requires non-empty chunks/citeable ids
- Post-LLM citation integrity: cited chunk_ids must be in allowed_chunk_ids
- Testing layout: `tests/core/` and `tests/games/unmatched/` (pending full migration)

## 1) Execution Map (End-to-End)

### Server Startup
- **Entrypoint**: `backend/app/main.py` (FastAPI app)
- **Command**: `uvicorn backend.app.main:app --host 0.0.0.0 --port 8000`
- **Initialization**: Services initialized at module level: `EmbeddingProvider`, `ChromaVectorStore`, `RetrievalEngine`, `AskService`
- Lazy loading: Embedding model loaded on first use via `ingestion.embeddings.get_model()`

### /ask Lifecycle (Adapter Architecture)

1. **Request Reception** → `backend/app/main.py` → `ask_question()` → delegates to controller
2. **Controller** → `backend/app/controllers/ask_controller.py` → HTTP exception handling
3. **Service Orchestration** → `backend/app/services/ask_service.py` → `AskService.handle_ask()`:
   - Get game adapter via `get_adapter()` → `adapter.route()` → `RoutingDecision` (deck_slug, deck_intent, is_enumeration)
   - Build retrieval plan via `adapter.build_retrieval_plan()` → `RetrievalPlan`
   - Execute plan via `retrieval_engine.execute(plan)` → (chunks, citations)
   - Pre-LLM gate: empty chunks/citeable ids → return "I don't know"
   - Render prompt via `render_system_prompt()` → adapter chooses template via `adapter.get_prompt_template()` (renderer is generic; adapter selects game-specific template)
   - LLM call via `answer_question()` → `AskResponse`
   - Map citations back to full Citation objects (normalize chunk_id by stripping)
   - Post-LLM validation via `adapter.post_llm_validate()` (game-specific guardrails)
   - Core citation integrity: cited chunk_ids must be in allowed_chunk_ids
   - Post-process via `adapter.postprocess()` (optional, e.g., totals postprocess for Unmatched)
   - Return `AskResponse`

4. **Game Adapter Routing**:
   - Base: `backend/app/games/base/adapter.py` (`BaseGameAdapter`)
   - Unmatched: `backend/app/games/unmatched/adapter.py` (`UnmatchedAdapter`)
   - Methods: `route()`, `build_retrieval_plan()`, `get_prompt_template()`, `post_llm_validate()`, `postprocess()`

5. **Deck Intent Gating (New Logic)**:
   - File: `backend/app/games/unmatched/routing.py` → `has_deck_intent()`
   - Behavior: Detects `deck_slug` but only treats as deck-scoped when `deck_intent=True`
   - Possessive like "Shredder's ..." alone does NOT trigger deck-scoped filtering unless deck/card intent keywords exist

6. **Retrieval Engine** → `backend/app/services/retrieval_engine.py` → `RetrievalEngine.execute()`:
   - Executes queries from plan (embedding-based or metadata-only)
   - Applies post-filter if specified (Python-based for multi-condition logic)
   - Applies ordering (prefer_umdb, prefer_pdf, deck_match_first, none)
   - Builds citations (deduplicated by chunk_id)

7. **Unmatched Retrieval Plan** → `backend/app/games/unmatched/retrieval.py`:
   - Metadata enumeration (deck_slug + enumeration): metadata-only query, post-filter by entity_type/deck_slugs
   - Deck-scoped (deck_slug + deck_intent): query with max(top_k, 250), ordering `deck_match_first`
   - Enumeration: query with max(top_k, 120), ordering `prefer_umdb`
   - Default: query with top_k, ordering `none`

8. **Storage** → `backend/app/storage/chroma_vector_store.py` → `ChromaVectorStore`:
   - `query()`: Vector similarity search
   - `get_by_metadata()`: Metadata-based query (single condition only, Chroma limitation)

9. **Validation Gates**:
   - Pre-LLM: empty chunks/citeable ids → "I don't know"
   - Post-LLM: `adapter.post_llm_validate()` → core citation integrity → answer validity → deduplication → enumeration evidence → `adapter.postprocess()` (totals postprocess for Unmatched)

10. **Unmatched Deck-Scope Guardrail**:
    - File: `backend/app/games/unmatched/guardrails.py` → `unmatched_deck_scope_guardrail()`
    - Applies only when `deck_intent=True` AND `deck_slug` present
    - Validates only UMDB/deck-header chunks (checks "Deck/Hero" header or UMDB source); does NOT block PDF/FAQ chunks
    - Result: Rules questions answered from PDFs are allowed again (regression fixed)

11. **Unmatched Totals Postprocess**:
    - File: `backend/app/games/unmatched/postprocess.py` → `unmatched_apply_totals_postprocess()`
    - Applied via `adapter.postprocess()` hook
    - Computes total discard effects across cited chunks for deck-wide totals questions

### Architecture Layers

1. **API/Controller** → FastAPI endpoints, request/response handling
2. **Service** → `AskService` (orchestration), `RetrievalEngine` (generic)
3. **Game Adapter** → Game-specific logic isolation (`BaseGameAdapter`, `UnmatchedAdapter`)
4. **Provider** → `EmbeddingProvider` (wraps embedding functionality)
5. **Storage** → `VectorStore` interface, `ChromaVectorStore` implementation
6. **LLM** → OpenAI + Instructor, structured output
7. **Prompt** → Jinja2 templates (game-specific, adapter chooses template via `get_prompt_template()`)

### Ingestion Lifecycle

1. **Entrypoint**: `ingestion/ingest.py` → Generic orchestrator that delegates to game-specific adapters
   - Resolves game adapter via `_get_game_adapter()` → `ingestion/games/{game}/ingest.py`
   - Calls `adapter.ingest_sources()` to load game-specific sources
   - Orchestrates generic pipeline: chunking → embedding → vector upsert

2. **Generic Components** (`ingestion/`):
   - **PDF Loading**: `ingestion/sources/pdf_rules.py` → Generic PDF extraction
   - **Chunking**: `ingestion/chunking.py` → Generic paragraph-aware chunking (delegates to game-specific chunking if available)
   - **Embedding**: `ingestion/embeddings.py` → `sentence-transformers/all-MiniLM-L6-v2`
   - **Vector Store**: `ingestion/vectorstore.py` → Chroma client/collection management
   - **Settings**: `ingestion/settings.py` → Generic configuration (CHROMA_DIR, CHUNK_SIZE, etc.)

3. **Unmatched-Specific** (`ingestion/games/unmatched/`):
   - **Source Loading**: `ingestion/games/unmatched/ingest.py` → `ingest_sources()` loads PDFs from `data/raw/unmatched/` and optionally UMDB from cache
   - **UMDB Fetch/Cache**: `ingestion/games/unmatched/umdb_ingest.py` → UMDB API fetch and caching logic
   - **UMDB Formatting**: `ingestion/games/unmatched/umdb_ingest.py` → Formats UMDB data into page dicts
   - **Chunking**: `ingestion/games/unmatched/chunking.py` → Unmatched-specific chunking (handles UMDB metadata extraction)
   - **Settings**: `ingestion/games/unmatched/settings.py` → `RAW_UNMATCHED_DIR = data/raw/unmatched`

4. **Filesystem Paths**:
   - Raw Unmatched PDFs: `data/raw/unmatched/*.pdf`
   - UMDB cache: `data/raw/unmatched/umdb/`
   - Chroma DB: `data/chroma/`

---

## 2) Storage Touchpoints

### Chroma Vector Store
- **Collection**: `"board_game_rules_mvp"` (from `ingestion/vectorstore.py`)
- **Metadata Fields**: `source_type`, `source_name`, `page`, `chunk_index`, `game`, `page_key`, `entity_type` (UMDB only), `deck_slugs` (UMDB only, JSON string array)
- **Operations**: `get_collection()`, `upsert_chunks()`, `query()`, `get_by_metadata()` (single condition only)
- **Location**: `data/chroma/` (SQLite DB + binary index files)

### Filesystem
- PDFs: `data/raw/unmatched/*.pdf`
- UMDB cache: `data/raw/unmatched/umdb/`
- Chroma DB: `data/chroma/`

---

## 3) Data Model

### Chunk Metadata
- Required: `source_type` ("pdf" or "umdb"), `source_name`
- Optional: `page`/`page_number`, `chunk_index`, `game`, `page_key`, `entity_type` (UMDB), `deck_slugs` (UMDB, JSON string)

### Chunk ID
- Format: `"chunk_" + hashlib.sha1(base.encode()).hexdigest()[:12]`
- Base: `f"pdf:{source_name}:{page_number}:{chunk_index}"` or `f"umdb:{id}:{chunk_index}"`

### Citation Schema
```python
class Citation(BaseModel):
    source: str      # PDF filename or UMDB source name
    page: int       # Page number
    chunk_id: str   # chunk_id (required)
    game: str       # Game identifier
```

### Response Schema
```python
class AskResponse(BaseModel):
    answer: str
    citations: list[Citation]
    needs_clarification: bool
    clarification_question: str | None
    confidence: float
```

---

## 4) Key Files

### API/Runtime
- `backend/app/main.py` - FastAPI app, endpoints
- `backend/app/controllers/ask_controller.py` - Controller
- `backend/app/schemas.py` - Pydantic models

### Services
- `backend/app/services/ask_service.py` - RAG orchestration
- `backend/app/services/retrieval_engine.py` - Generic retrieval engine

### Game Adapters
- `backend/app/games/registry.py` - Adapter registry
- `backend/app/games/base/adapter.py` - Base adapter
- `backend/app/games/unmatched/adapter.py` - Unmatched adapter
- `backend/app/games/unmatched/routing.py` - Deck slug/intent detection
- `backend/app/games/unmatched/retrieval.py` - Retrieval plan building
- `backend/app/games/unmatched/guardrails.py` - Deck-scope guardrail
- `backend/app/games/unmatched/postprocess.py` - Totals postprocess

### Storage
- `backend/app/storage/vector_store.py` - VectorStore interface
- `backend/app/storage/chroma_vector_store.py` - Chroma implementation

### Ingestion
- **Generic** (`ingestion/`):
  - `ingestion/ingest.py` - Generic entrypoint/orchestrator
  - `ingestion/chunking.py` - Generic text chunking (delegates to game-specific if available)
  - `ingestion/embeddings.py` - Embedding model
  - `ingestion/vectorstore.py` - Chroma client/collection
  - `ingestion/settings.py` - Generic configuration
  - `ingestion/sources/pdf_rules.py` - Generic PDF loading
- **Unmatched-Specific** (`ingestion/games/unmatched/`):
  - `ingestion/games/unmatched/ingest.py` - UMDB fetch/cache/formatting + source loading
  - `ingestion/games/unmatched/umdb_ingest.py` - UMDB API fetch and formatting
  - `ingestion/games/unmatched/chunking.py` - Unmatched-specific chunking + metadata extraction
  - `ingestion/games/unmatched/settings.py` - Unmatched paths (RAW_UNMATCHED_DIR)

### Testing
- `tests/core/` - Core tests (adapter boundaries, smoke tests)
- `tests/games/unmatched/` - Unmatched-specific tests (routing, guardrails, ingestion, etc.)
- Execution: `python -m pytest`

---

## 5) Roadmap (Defined Here)

### Phase 1: Postgres+pgvector Migration
- Migrate from Chroma to Postgres+pgvector
- Implement `PostgresVectorStore` implementing `VectorStore` interface
- Support multiple metadata conditions in queries (remove Chroma limitation)
- Maintain backward compatibility during migration

### Phase 2: Enhanced Retrieval
- Improve metadata filtering capabilities with Postgres
- Optimize query performance for large-scale data
- Add support for complex filtering conditions

### Phase 3: Multi-Game Support
- Extend adapter architecture for additional games
- Create game-specific adapters following Unmatched pattern
- Test game-agnostic core with multiple games

### Phase 4: Testing Infrastructure
- Complete test migration to `tests/core/` and `tests/games/*/` layout
- Add integration tests for adapter architecture
- Improve test coverage for guardrails and validation

### Phase 5: Production Readiness
- Performance optimization and monitoring
- Enhanced error handling and logging
- Documentation and deployment guides
