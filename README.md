# Collab-QA

Collab-QA is a production-style GenAI platform that I built as a GenAI Engineer to demonstrate multi-agent orchestration, MCP tool integration, document intelligence, and GitHub-aware chat workflows.

The platform combines local MCP specialist servers, a LangGraph supervisor, a FastAPI backend, and a React frontend to provide role-aware document chat and MCP-powered knowledge workflows.

## What I Built

### 1) Multi-Agent GenAI Backend

- Built a LangGraph supervisor pipeline for:
	- query deconstruction
	- tool dispatch
	- validation/retry
	- final answer synthesis
- Added activity streaming via WebSocket for live agent stage visibility in UI.
- Implemented role-aware retrieval logic for:
	- personal files
	- admin global knowledge base

### 2) Local MCP Server Ecosystem

I implemented and integrated local MCP JSON-RPC servers:

- Document MCP server
	- semantic + keyword + reranked hybrid search
	- chunk retrieval and document add capabilities
- Analysis MCP server
	- comparative and section-level analysis tools
- Enrichment MCP server
	- entity/context enrichment tools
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

- Upload and indexing pipeline with metadata capture and dedup checks
- Versioned file storage layout for admin and user scopes
- Multi-format text extraction support:
	- pdf, docx, doc
	- txt/md/log/code files
	- csv/tsv
	- json/jsonl
	- xml
	- html
	- xlsx/xlsm
- Vector persistence via Chroma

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
	- SQLite
	- HTTPX / Requests
- Retrieval / Data
	- ChromaDB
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
3. Gateway routes to local MCP servers (document/analysis/enrichment/github).
4. Results are validated/retried and synthesized into final answer.
5. Activity events stream back to frontend in real time.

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
- GitHub MCP endpoint: http://localhost:3333/mcp

## Key APIs

- POST /auth/signup
- POST /auth/token
- GET /auth/me
- POST /documents/upload
- GET /documents
- DELETE /documents/{doc_id}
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
