
# SaaS RAG Chatbot

A multi-tenant AI-powered chatbot platform that allows businesses to upload their knowledge sources (PDF, DOCX, TXT) and build intelligent chatbots that answer questions based on their own data using Retrieval-Augmented Generation (RAG).

## Features

- **Multi-Tenant Architecture:** Isolated data and knowledge bases for each customer.
- **Document Upload:** Support for PDF, DOCX, and TXT files.
- **RAG Pipeline:** Document extraction, chunking, embedding, and retrieval.
- **Local LLM:** Run language models locally using Ollama or llama.cpp.
- **Vector Search:** Semantic search using Qdrant.
- **REST API:** Integrate chatbots with websites and external applications.
- **Authentication:** API key-based authentication and tenant isolation.
- **Background Processing:** Asynchronous document ingestion and processing.
- **CPU-Only Deployment:** Designed to run without a GPU.
- **No Docker Required:** Native Linux deployment.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| Vector Database | Qdrant |
| Cache / Queue | Redis |
| LLM Runtime | Ollama / llama.cpp |
| Embeddings | BGE-M3 or a multilingual embedding model |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| API Documentation | Swagger / OpenAPI |
| Deployment | Linux, Nginx, systemd |

## Project Structure

```text
saas-rag-chatbot/
│
├── app/
│   ├── api/
│   │   ├── routes/
│   │   └── dependencies.py
│   │
│   ├── ai/
│   │   ├── llm.py
│   │   └── embeddings.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   └── database.py
│   │
│   ├── rag/
│   │   ├── ingestion.py
│   │   ├── chunking.py
│   │   ├── retrieval.py
│   │   └── pipeline.py
│   │
│   ├── prompts/
│   │   └── system_prompt.txt
│   │
│   ├── models/
│   ├── schemas/
│   ├── services/
│   └── repositories/
│
├── migrations/
├── tests/
├── scripts/
├── storage/
│
├── .env.example
├── .gitignore
├── main.py
├── requirements.txt
└── README.md
```

## Requirements

- Python 3.11+
- PostgreSQL
- Qdrant
- Redis
- Ollama or llama.cpp
- Linux server recommended
- 32GB RAM recommended for the initial CPU-only deployment

## Installation

### 1. Clone the Repository

```bash
git clone <YOUR_REPOSITORY_URL>
cd saas-rag-chatbot
```

### 2. Create Virtual Environment

```bash
python -m venv venv
```

Activate it:

Linux / macOS:

```bash
source venv/bin/activate
```

Windows:

```bash
venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create your environment file:

```bash
cp .env.example .env
```

Example configuration:

```env
APP_NAME=SaaS RAG Chatbot
APP_ENV=development
DEBUG=True

DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/rag_db

QDRANT_URL=http://localhost:6333
REDIS_URL=redis://localhost:6379/0

LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434
LLM_MODEL=qwen3:8b

EMBEDDING_MODEL=BAAI/bge-m3

SECRET_KEY=change_this_secret
API_KEY_PREFIX=sk_

STORAGE_PATH=./storage
```

Replace all example credentials with your actual configuration.

### 5. Start Required Services

Ensure PostgreSQL, Qdrant, Redis, and your selected LLM runtime are installed and running.

Start Ollama model:

```bash
ollama pull qwen3:8b
```

Start the model service if it is not already running:

```bash
ollama serve
```

### 6. Run Database Migrations

```bash
alembic upgrade head
```

### 7. Start the API Server

```bash
uvicorn main:app --reload
```

The API will be available at:

```text
http://localhost:8000
```

Swagger documentation:

```text
http://localhost:8000/docs
```

## Main API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| POST | `/api/v1/auth/login` | Authenticate user |
| POST | `/api/v1/tenants` | Create tenant |
| GET | `/api/v1/tenants/me` | Get tenant information |
| POST | `/api/v1/knowledge-bases` | Create knowledge base |
| POST | `/api/v1/documents/upload` | Upload document |
| GET | `/api/v1/documents` | List documents |
| GET | `/api/v1/jobs/{job_id}` | Check ingestion status |
| POST | `/api/v1/chat` | Ask questions |
| GET | `/api/v1/health` | Health check |

*Endpoint availability depends on implementation progress.*

## RAG Workflow

```text
Customer Uploads Document
          |
          v
   Document Extraction
          |
          v
     Text Chunking
          |
          v
    Generate Embeddings
          |
          v
    Store in Qdrant
          |
          v
      User Question
          |
          v
   Generate Query Embedding
          |
          v
    Retrieve Relevant Chunks
          |
          v
   Build Context + Prompt
          |
          v
       Local LLM
          |
          v
   Generate Answer + Sources
```

## Multi-Tenancy and Security

The system is designed to support multiple customers on the same infrastructure.

Important security principles:

- Every customer must have a unique `tenant_id`.
- Every knowledge base and document must belong to a tenant.
- All database queries must enforce tenant isolation.
- Qdrant searches must apply mandatory tenant filters.
- API keys must be securely hashed and stored.
- Never expose privileged API keys in frontend applications.
- Validate uploaded files and enforce size limits.
- Apply rate limiting to public API endpoints.

## Testing

Run the test suite:

```bash
pytest
```

Run tests with coverage:

```bash
pytest --cov=app tests/
```

## Deployment

Production deployment is designed for a Linux server without Docker.

Recommended components:

- **Nginx:** Reverse proxy and HTTPS termination.
- **Gunicorn/Uvicorn:** Application server.
- **systemd:** Manage application and worker processes.
- **PostgreSQL:** Persistent relational data.
- **Qdrant:** Vector storage.
- **Redis:** Background job queue.
- **Ollama:** Local LLM inference.

Before production deployment:

1. Configure production environment variables.
2. Disable debug mode.
3. Configure HTTPS.
4. Set up database backups.
5. Configure logs and monitoring.
6. Test tenant isolation.
7. Benchmark CPU and RAM usage under concurrent requests.

## Development Roadmap

- [ ] Phase 1: Project setup and configuration
- [ ] Phase 2: Authentication and tenant management
- [ ] Phase 3: Document upload and management
- [ ] Phase 4: RAG ingestion pipeline
- [ ] Phase 5: Local LLM integration
- [ ] Phase 6: Chat API and retrieval
- [ ] Phase 7: Background processing
- [ ] Phase 8: Customer integration
- [ ] Phase 9: Security and testing
- [ ] Phase 10: Production deployment

## License

All rights reserved.

Commercial usage and distribution require authorization from the project owner.

## Author

**SaaS RAG Chatbot Project**

Built with Python, FastAPI, and Local AI.
