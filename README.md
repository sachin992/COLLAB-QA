# COLLAB-QA

> An AI-powered  platform that leverages MCP servers to give the response to the users. 

![Project Status](https://img.shields.io/badge/status-active-green)

![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.109-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

## What I Built


### 1) Multi-Agent GenAI Backend

- Built a LangGraph supervisor pipeline for:
	- intent classification
	- MCP tool dispatch through gateway
	- validation/retry/circuit-breaker handling
	- final answer synthesis
- Added activity streaming via WebSocket for live stage visibility in UI.
- Implemented deterministic routing logic:
	- GitHub-specific queries route to GitHub MCP tools
	- non-GitHub queries default to document `search_docs`
- Implemented role-aware document retrieval focused on admin global knowledge base visibility.

### 2) Local MCP Server Ecosystem

I implemented and integrated local MCP JSON-RPC servers:

- Document MCP server
	- exposes only `search_docs`
	- semantic + keyword + reranked hybrid retrieval
- GitHub MCP server
	- profile + repository intelligence from GitHub API
	- generic structured payloads for open-ended chat questions

### 3) Reliable Gateway Layer

- Dynamic MCP tool discovery (`initialize`, `tools/list`)
- Retry with exponential backoff
- Circuit breaker for unstable tools
- Dead-letter queue logging for failed MCP calls
- Result size guardrails/truncation

### 4) Document Intelligence Pipeline

- Admin upload pipeline (single + bulk) with metadata capture
- Local backend ingestion/indexing flow (no MCP call for upload/delete/update)
- Versioned file tracking in registry with incremental reindex support
- Multi-format text extraction support:
	- pdf, docx, doc
	- txt/md/log/code files
	- csv/tsv
	- json/jsonl
	- xml
	- html
	- xlsx/xlsm
- Vector persistence via FAISS + manifest metadata

### 5) Frontend Product Experience

- Role-aware workspace (user/admin)
- Left-sidebar navigation with chat and dashboard tabs
- Scrollable GPT-style chat area with bottom composer
- Admin dashboards:
	- knowledge base management
	- user management/offboarding
- GitHub MCP dashboard with:
	- URL input
	- summary flow
	- free-form MCP question textarea

## Tech Stack

- LLM / Orchestration
	- LangChain
	- LangGraph
	- LangSmith (tracing-ready)
	- OpenAI models + embeddings
- Backend
	- FastAPI
	- Pydantic
	- PostgreSQL + SQLAlchemy
	- HTTPX / Requests
- Retrieval / Data
	- FAISS
	- BM25 hybrid retrieval
	- Recursive text chunking
	- Metadata-based filtering + reranking
- MCP
	- Custom local MCP HTTP servers
	- JSON-RPC tool interfaces
- Frontend
	- React
	- Vite
	- TypeScript
- Observability / Evaluation
	- Streamlit dashboard
	- Golden dataset evaluation runner

## Skills Demonstrated

- GenAI Engineering, LLM Application Development, Prompt Engineering
- Multi-Agent Orchestration (LangGraph), Tool Calling, MCP Integration
- Retrieval-Augmented Generation (RAG), Hybrid Search, Reranking
- Vector Databases (ChromaDB), Embeddings, Semantic Search
- FastAPI, Python, Pydantic, REST APIs, WebSockets
- React, TypeScript, Vite, Role-Based Access Control (RBAC)
- Reliability Engineering: Retry, Circuit Breaker, Dead-Letter Queue (DLQ)
- Document Intelligence: Parsing, Metadata Modeling, Versioned Storage
- GitHub API Integration, JSON-RPC, Microservice Architecture
- Docker, End-to-End Debugging, Production-Style System Design

## Architecture Snapshot

1. User sends a query from frontend.
2. Backend supervisor plans tasks and calls tools through MCP gateway.
3. Gateway routes to local MCP servers (document/github only).
4. Non-GitHub queries default to document `search_docs`; GitHub-specific queries route to GitHub tools.
5. Results are validated/retried and synthesized into final answer.
6. Activity events stream back to frontend in real time.

## Project Structure

- frontend/: React + Vite UI
- backend/: FastAPI app, supervisor graph, gateway
- mcp_servers/: local MCP specialist servers
- observability/: monitoring dashboard
- eval/: dataset + score runner
- docs/: UI screenshots

## Local Run

### Backend

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn backend.app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Full Stack (Docker)

```bash
docker compose up --build
```

Services:

- Frontend: http://localhost:3102
- Backend API: http://localhost:8102
- Document MCP endpoint (internal): http://document-mcp:9001/mcp
- GitHub MCP endpoint: http://localhost:3333/mcp

## Key APIs

- POST /auth/signup
- POST /auth/token
- GET /auth/me
- POST /documents/upload
- POST /documents/upload-bulk
- GET /documents
- GET /documents/kb
- GET /documents/users
- DELETE /documents/users/{user_id}
- DELETE /documents/{doc_id}
- POST /documents/bulk-delete
- POST /chat/query
- WS /chat/activity_ws
- GET /mcp/tools
- POST /mcp/github/profile-summary

## UI Screenshots

### Home Page
![Home Page](docs/HOME_Page.png)

### Login Page
![Login Page](docs/LOGIN_Page.png)

### Chat Section
![Chat Section](docs/Chat_Section.png)

### GitHub MCP Dashboard
![GitHub MCP Dashboard](docs/GIT_DETAILS_DASHBOARD.png)

### Admin Knowledge Base Dashboard
![Admin Knowledge Base Dashboard](docs/ADMIN_Knowledge_Base_Dashboard.png)

### Admin User Management Dashboard
![Admin User Management Dashboard](docs/ADMIN_User_Management_Dashboard.png)

## Evaluation

```bash
python eval/run_eval.py
```

Generates eval/scorecard.json for quality tracking.
