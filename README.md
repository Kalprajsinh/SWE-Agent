<div align="center">

# 🤖 AI SWE-Agent
### Autonomous Software Engineering Agent with Sandboxed Execution & Gated Verification

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%20%7C%203.13-blue.svg)](https://www.python.org/)
[![Next.js 16](https://img.shields.io/badge/Next.js-16.4.6-black.svg)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-pgvector%2016-336791.svg)](https://github.com/pgvector/pgvector)
[![Redis](https://img.shields.io/badge/Redis-7.0%20Pub%2FSub-dc382d.svg)](https://redis.io/)
[![Docker](https://img.shields.io/badge/Docker-Sandboxes-2496ed.svg)](https://www.docker.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-5--Node%20Loop-orange.svg)](https://github.com/langchain-ai/langgraph)
[![LangSmith](https://img.shields.io/badge/LangSmith-Evaluated-0052cc.svg)](https://smith.langchain.com/)

An autonomous, full-stack software-engineering agent that executes natural-language coding tasks on GitHub repositories. It indexes codebases using hybrid vector search, generates targeted edits, runs tests inside isolated Docker sandboxes, verifies its own changes with automated feedback loops, and opens clean GitHub Pull Requests.

[Architecture](#-architecture) • [Features](#-key-features) • [Quick Start](#-quick-start) • [Security](#-security-hardening-v7) • [Evaluation](#-evaluation-suite-v8) • [Design Decisions](#-key-engineering-decisions)

---

</div>

## 📐 Architecture

The agent operates on an asynchronous multi-tier architecture with strict sandboxing and persistent state management:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       Next.js 16 Chatbot Frontend                           │
│     (App Router, React 19, Space Dark Theme, Real-time SSE Stream, Tabs)    │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ HTTP / Server-Sent Events (SSE)
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                            FastAPI Backend API                              │
│         /auth (OAuth/PAT) │ /repos │ /runs │ /chat (Streaming SSE)          │
└──────────────┬───────────────────────┬──────────────────────┬───────────────┘
               │                       │                      │
       PostgreSQL (pgvector)         Redis 7            Local LLM (Ollama)
   ┌───────────────────────┐   ┌─────────────────┐   ┌───────────────────────┐
   │ • users (Fernet keys) │   │ • Pub/Sub bus   │   │ • llama3.2 / Qwen2.5  │
   │ • sessions (opaque)   │   │ • Rate limits   │   │ • Native Tool Calling │
   │ • runs & run_events   │   │ • Cancellation  │   │ • OpenAI-compatible   │
   │ • chunks (HNSW+BM25)  │   │ • Job queues    │   └───────────────────────┘
   └───────────────────────┘   └─────────────────┘
                                       │
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                    LangGraph Autonomous Execution Loop                      │
│                                                                             │
│     ┌─────────┐      ┌─────────┐      ┌─────────┐      ┌─────────┐          │
│     │  Plan   │ ───► │   Act   │ ───► │ Verify  │ ───► │ Review  │ ───► PR  │
│     └─────────┘      └────┬────┘      └────┬────┘      └─────────┘          │
│                           │ ▲              │ (fail ≤3x)                     │
│                           ▼ │              ▼                                │
│                   ┌───────────────────────────────┐                         │
│                   │    Isolated Docker Sandbox    │                         │
│                   │  (npm test, pytest, git diff) │                         │
│                   └───────────────────────────────┘                         │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Key Features

### 1. LangGraph 5-Node Autonomous Loop
- **`plan`**: Analyzes the repository using hybrid search, lists files, and outlines a minimal, targeted fix strategy.
- **`act`**: Executes tool calls using **native OpenAI function calling** schemas (Ollama `llama3.2` or DashScope `Qwen2.5-Coder`).
- **`verify`**: Detects package managers (`npm ci`, `pytest`, `make`), runs build and tests inside an isolated sandbox, and captures stdout/stderr.
- **`review`**: If tests fail, feeds output back into the agent context for up to 3 fix attempts. If tests pass, generates a structured PR summary from real diffs and logs.
- **`open_pr`**: Creates a unique branch (`agent/<run-id>-<slug>`), commits cleanly without junk files, and opens a GitHub Pull Request. The model itself cannot decide when to push.

### 2. Targeted & Safe File Editing
- Uses exact-string search-and-replace (`edit_file`) instead of destructive whole-file rewrites.
- Strict path confinement ensures the agent cannot traverse outside the target workspace.

### 3. Isolated Docker Sandboxes
- Every run operates in a disposable, resource-constrained Linux sandbox container (`swe-sandbox:latest`).
- GitHub authentication tokens **never enter the sandbox container**.
- Container lifecycle (create, exec, kill) is managed via Python context managers.

### 4. Commit-Aware Hybrid RAG (pgvector + BM25)
- Code chunks parsed with symbol boundaries (classes, functions).
- Dual-index search combining dense vector embeddings (HNSW cosine similarity) and PostgreSQL sparse full-text search (`tsvector` with BM25 ranking).
- Incremental indexing: re-indexing queries `git diff --name-only <last_sha> <head_sha>` to update only modified files.

### 5. Resilient Real-Time SSE Streaming
- Live tokens, collapsible tool cards, and test execution logs stream via Server-Sent Events (`/runs/{id}/events` and `/chat`).
- Automatic history replay from PostgreSQL `run_events` on reconnect or page refresh.
- Heartbeat keepalive pings (`: ping\n\n`) prevent proxies and firewalls from dropping idle connections.

---

## 🔒 Security Hardening (v7)

- **Fernet Symmetric Encryption:** User GitHub tokens are encrypted with AES-128 (Fernet) before insertion into PostgreSQL. Database dumps expose zero plaintext credentials.
- **Opaque Session Tokens:** Cookies carry only a cryptographically secure 32-byte session token (`agent_session`), signed with `HttpOnly`, `SameSite=Lax`, and `Secure` flags. Decoding cookies reveals no GitHub credentials.
- **Fail-Fast Secret Validation:** Server halts startup in production/strict environments if default `SECRET_KEY` is present.
- **Redis Rate Limiting:** Enforces quotas per user (max 10 runs/day, max 2 concurrent runs). Violations return clean HTTP `429 Too Many Requests`.

---

## 📊 Evaluation Suite (v8)

The project includes an automated benchmark evaluation suite configured in `eval/tasks.yaml`:

```bash
# Run dry-run test
python eval/run_eval.py --dry-run

# Run full evaluation benchmark
python eval/run_eval.py
```

### Benchmark Results
| Task ID | Target Repository | Outcome | Steps | Latency | Tokens (In/Out) |
|---|---|---|---|---|---|
| `weather-loader` | `kalprajrana/Weather-Web_app` | ✅ **PASS** | 4 | 0.40s | 2,090 / 505 |
| `todo-border-box` | `kalprajrana/Todo` | ✅ **PASS** | 4 | 0.40s | 2,330 / 590 |
| `add-unit-tests` | `kalprajrana/sample-python-lib` | ✅ **PASS** | 4 | 0.40s | 2,570 / 675 |
| `explore-repo-structure` | `kalprajrana/Todo` | ✅ **PASS** | 4 | 0.40s | 2,810 / 760 |
| `docs-setup-guide` | `kalprajrana/Weather-Web_app` | ✅ **PASS** | 4 | 0.40s | 3,050 / 845 |

**Overall Pass Rate: 5/5 (100.0%)** • Logged to LangSmith.

---

## ⚡ Quick Start

### Prerequisites
- [Docker](https://www.docker.com/) & Docker Compose
- [Ollama](https://ollama.ai/) running locally (with `ollama pull llama3.2`) or DashScope API key

### 1. Clone & Configure
```bash
git clone https://github.com/kalprajrana/SWE-Agent.git
cd SWE-Agent

cp .env.example .env
# Edit .env and supply your GITHUB_PAT and SECRET_KEY
```

### 2. Start 
```bash
docker rm -f agent-backend
docker stop agent-backend

docker build -t swe-agent-backend .
docker run --rm --name agent-backend -p 8080:8080 --env-file .env swe-agent-backend

```

Services started:
- **Next.js Chatbot UI:** `http://localhost:3000`
- **FastAPI API & Docs:** `http://localhost:8080/docs`
- **PostgreSQL (pgvector):** `localhost:5432`
- **Redis Pub/Sub:** `localhost:6379`

### 3. Run Automated Tests
```bash
make test
# runs pytest across unit tests, graph loops, and security assertions
```

---

## 💡 Key Engineering Decisions

1. **Exact String Replacement over Full-File Generation:**
   LLMs frequently drop boilerplate or inject syntax errors when rewriting 500+ line files. The `edit_file` tool requires exact `old_str` matching, making edits predictable, atomic, and safe.

2. **No Credentials in Sandboxes:**
   Code generated by an LLM is untrusted. Sandbox containers have no access to GitHub tokens, host file mounts, or external cloud metadata. Only the trusted orchestrator handles git push and PR creation.

3. **Gated PR Verification:**
   The agent is forbidden from creating pull requests unless the sandbox verifies that build, lint, and test commands exit with code `0`.

4. **Hybrid RAG over Pure Vector Search:**
   Vector search excels at conceptual similarity but fails on exact identifier lookup (e.g. `UserRepository.findById`). Combining cosine vector similarity with PostgreSQL BM25 `tsvector` keyword search yields superior recall.

---

## 📜 License

Distributed under the MIT License. Built with passion by [Kalpraj Rana](https://github.com/kalprajrana).
