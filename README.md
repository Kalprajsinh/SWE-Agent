<div align="center">

# 🤖 AI SWE-Agent
### Autonomous Software Engineering Agent with Hybrid RAG, Sandboxed Execution & Real-Time SSE

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%20%7C%203.13-blue.svg)](https://www.python.org/)
[![Next.js 16](https://img.shields.io/badge/Next.js-16.4.6-black.svg)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector-336791.svg)](https://github.com/pgvector/pgvector)
[![Redis](https://img.shields.io/badge/Redis-Pub%2FSub-dc382d.svg)](https://redis.io/)
[![LangGraph](https://img.shields.io/badge/LangGraph-3--Node%20Loop-orange.svg)](https://github.com/langchain-ai/langgraph)
[![LangSmith](https://img.shields.io/badge/LangSmith-Traced-0052cc.svg)](https://smith.langchain.com/)

An autonomous, full-stack software engineering agent that connects to your GitHub repositories, indexes codebases using hybrid vector + keyword search (`pgvector` + `tsvector`), makes targeted edits, executes commands in isolated environments, and opens clean Pull Requests with live Server-Sent Events (SSE) streaming.

[Demos](#-agent-output-demos) • [Architecture](#-architecture) • [Key Features](#-key-features) • [Project Structure](#-project-structure) • [Local Quick Start](#-local-quick-start) • [Deployment](#-deployment-render--vercel) • [Security & Eval](#-security--evaluation)

</div>

---

## 🌐 Live Deployment

- **Web UI (Next.js on Vercel):** https://swe-agent-three.vercel.app/

---

## 🎬 Agent Output Demos

<table>
  <tr>
    <th width="50%">Run 1 — <code>kalprajrana/Weather-Web_app</code> (°C / °F Toggle + PR #2)</th>
    <th width="50%">Run 2 — <code>Kalprajsinh/Weather-Web</code> (Geolocation Button + PR #1)</th>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="SWE-Agent%20working%20(1).html">
        <img src="docs/demo-1.gif" alt="SWE-Agent Working Demo 1 — Weather °C/°F Toggle & PR #2" width="100%" />
      </a>
      <br/>
      <sub>Task: Add °C/°F unit toggle → <code>edit_file</code> → <code>git_diff</code> → <code>npm run build</code> → <a href="SWE-Agent%20working%20(1).html">View full HTML snapshot</a></sub>
    </td>
    <td width="50%" valign="top">
      <a href="SWE-Agent%20working%20(2).html">
        <img src="docs/demo-2.gif" alt="SWE-Agent Working Demo 2 — Geolocation Weather Button & PR #1" width="100%" />
      </a>
      <br/>
      <sub>Task: Add "Use my location" button → <code>edit_file</code> → <code>git_diff</code> → <a href="SWE-Agent%20working%20(2).html">View full HTML snapshot</a></sub>
    </td>
  </tr>
</table>

---

## 📐 Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="AI SWE-Agent Architecture Diagram" width="100%" />
</p>

---

## 🚀 Key Features

- **LangGraph 3-Node Loop:** `llm_node` → `tool_node` → `decide_node` executes single or parallel native tool calls (`edit_file`, `read_file`, `run_command`, `git_diff`, `create_pr`) up to `35` steps.
- **Sequential LLM Failover:** Calls one active OneAI model at a time (`qwen-qwen3.8-27b:free` → `dealignai-deepseek-v4.1-flash-uncensored-fp8:free` → `dealignai-glm-5.3-uncensored-fp8:free`), auto-switching on errors with Ollama fallback and LangSmith tracing.
- **Commit-Aware Hybrid RAG:** Combines `pgvector` HNSW cosine search and PostgreSQL `tsvector` BM25 via Reciprocal Rank Fusion (`k=60`), with incremental commit-SHA re-indexing.
- **Isolated Docker Sandboxes:** Executes untrusted repo commands inside resource-capped containers (`swe-sandbox:latest`, no GitHub tokens mounted), with path-contained fallback when Docker is disabled.
- **Next.js 16 UI + Live SSE:** Real-time token and tool-call streaming via Redis Pub/Sub (plus in-memory fallback) with PostgreSQL `run_events` replay and Fernet-encrypted GitHub credentials.

---

## 📂 Project Structure

```
Agent/
├── main.py                  # FastAPI entrypoint, CORS, session middleware, /health
├── worker.py                # Async background run worker + arq settings
├── Dockerfile               # Production Docker image (Python 3.11 + Node 20 + Git)
├── docker-compose.yml       # Full stack: postgres (pgvector), redis, api, worker, web
├── Makefile                 # Convenience commands (up, down, test, eval)
├── agent/
│   ├── llm.py               # Sequential model failover client (OneAI / Ollama)
│   ├── runner.py            # System prompt, pre-cloning, SSE graph streaming
│   ├── sandbox.py           # Docker sandbox container lifecycle
│   ├── github_auth.py       # GitHub OAuth & PAT validation + repo listing
│   ├── core/                # RunContext & path containment
│   ├── graph/               # LangGraph state, nodes, edges, compiled graph
│   ├── retrieval/           # Parser, embeddings, pgvector store, indexer, RRF retriever
│   └── tools/               # Filesystem, git, GitHub PR, shell, code search, schemas
├── core/
│   ├── crypto.py            # Fernet encryption for stored GitHub tokens
│   └── events.py            # PostgreSQL event persistence + Redis Pub/Sub emitter
├── db/
│   ├── models.py            # User, Session, Run, RunEvent, Chunk, RepoIndexState
│   └── session.py           # Asyncpg + PgBouncer pooler setup and init_db()
├── infrastructure/
│   └── redis.py             # Redis sync/async clients, Pub/Sub, rate limiting, fallback
├── routers/                 # /auth, /repos, /chat, /runs endpoints
├── eval/                    # Benchmark tasks (tasks.yaml) and runner (run_eval.py)
├── tests/                   # Unit, integration, security, and e2e test suites
└── frontend/                # Next.js 16 App Router UI (deployed on Vercel)
```

---

## ⚡ Local Quick Start

### 1. Configure Environment
Create `.env` in the project root with your credentials:

```env
GITHUB_PAT=ghp_...
ONEAIAPIKEY_BASE_URL=https://api.oneaiapikey.com/v1
ONEAIAPIKEY_API_KEY=sk-...
SECRET_KEY=replace-with-a-long-random-secret
DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres
DIRECT_URL=postgresql://postgres:postgres@localhost:5432/postgres
REDIS_URL=redis://127.0.0.1:6379
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_...
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_PROJECT=pr-smug-project-20
```

### 2. Run with Docker Compose
```bash
make up        # Starts postgres (pgvector), redis, api (:8080), worker, web (:3000)
make logs      # Follow logs
make down      # Stop containers
```

### 3. Or Run Locally (Backend + Frontend)
```bash
# Terminal 1 — Backend API
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8080 --reload

# Terminal 2 — Next.js Frontend
cd frontend
npm install
npm run dev
```
- **Frontend:** `http://localhost:3000`
- **Backend API & Docs:** `http://localhost:8080/docs`

---

## ☁️ Deployment (Render + Vercel)

### Backend Docker Service on Render 
- **Runtime:** Docker (`./Dockerfile`)
- **Health Check Path:** `/health`
- **Required Environment Variables:**
  - `DATABASE_URL` & `DIRECT_URL` (Supabase PostgreSQL with `pgvector`)
  - `REDIS_URL` (Hosted Redis, e.g. Render Key Value or Upstash)
  - `ONEAIAPIKEY_API_KEY` & `ONEAIAPIKEY_BASE_URL=https://api.oneaiapikey.com/v1`
  - `SECRET_KEY` (strong random secret)
  - `DISABLE_DOCKER_SANDBOX=true`
  - `COOKIE_SAMESITE=none` & `COOKIE_SECURE=true` *(auto-enabled when `RENDER=true`)*
  - `ALLOWED_ORIGINS=https://swe-agent-three.vercel.app`

---

## 🔒 Security & Evaluation

- **Token Encryption ([`core/crypto.py`](core/crypto.py)):** GitHub PAT/OAuth tokens are encrypted with Fernet before saving to PostgreSQL; cookies store only an opaque `session_id` signed via `itsdangerous` (`HttpOnly`, `SameSite`, `Secure`).
- **Rate Limiting ([`infrastructure/redis.py`](infrastructure/redis.py)):** Enforces per-user limits (`10` runs/day, `2` concurrent runs), returning `HTTP 429` when exceeded.
- **Tests & Eval:**
  ```bash
  make test                         # Run pytest suites in tests/
  python eval/run_eval.py --dry-run # Run dry-run benchmark evaluation
  ```

---
