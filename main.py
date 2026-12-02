import os
from contextlib import asynccontextmanager
from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from routers.auth import router as auth_router
from routers.repos import router as repos_router
from routers.chat import router as chat_router
from routers.runs import router as runs_router
from utils.session import load_session, dump_session, SESSION_COOKIE
from agent import llm
from db.session import init_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    print("[INFO] Coverage Agent starting...")
    secret_key = os.getenv("SECRET_KEY", "change-me")
    if secret_key in ("change-me", "change-me-to-a-long-random-string-in-production", ""):
        if os.getenv("STRICT_SECURITY", "false").lower() == "true" or os.getenv("ENV") == "production":
            raise RuntimeError("FATAL: Startup aborted. Insecure default SECRET_KEY detected in production/strict mode.")
        else:
            print("[WARN] Insecure default SECRET_KEY. Configure a random SECRET_KEY for production.")

    await init_db()
    base_url, _, model = llm._get_config()
    if llm.is_available():
        print(f"[OK] LLM ready: {model} ({base_url})")
    else:
        print(f"[WARN] LLM not reachable at {base_url}. Check GEMINI_API_KEY / LLM_BASE_URL in .env")
    yield
    print("[INFO] Shutting down.")


app = FastAPI(
    title="Coverage Agent",
    description="A from-scratch coding agent that improves test coverage via GitHub + Ollama.",
    version="1.0.0",
    lifespan=lifespan,
)

allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "")
allowed_origins = [o.strip() for o in allowed_origins_env.split(",") if o.strip()]
if not allowed_origins:
    allowed_origins = [
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://swe-agent-three.vercel.app",
        "https://swe-agent-syyu.onrender.com",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"https://.*\.vercel\.app|http://localhost:\d+|http://127\.0\.0\.1:\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def session_middleware(request: Request, call_next):
    session = load_session(request)
    request.state.session = session

    response = await call_next(request)

    clean_session = {k: v for k, v in request.state.session.items() if k not in ("github_token", "token")}
    new_value = dump_session(clean_session)
    old_value = request.cookies.get(SESSION_COOKIE, "")
    if new_value != old_value:
        is_render = os.getenv("RENDER", "").lower() == "true"
        same_site = os.getenv("COOKIE_SAMESITE", "none" if is_render else "lax")
        cookie_secure = os.getenv("COOKIE_SECURE", "true" if is_render else "false").lower() == "true"
        response.set_cookie(
            SESSION_COOKIE,
            new_value,
            httponly=True,
            samesite=same_site,
            secure=cookie_secure,
            max_age=86400 * 7,
        )

    return response


app.include_router(auth_router)
app.include_router(repos_router)
app.include_router(chat_router)
app.include_router(runs_router)

@app.get("/health")
async def health():
    base_url, _, model = llm._get_config()
    if "oneaiapikey" in base_url:
        provider = "OneAI API"
    elif "generativelanguage" in base_url or "gemini" in model.lower():
        provider = "Google Gemini"
    elif "11434" in base_url or "ollama" in base_url.lower():
        provider = "Ollama"
    else:
        provider = "OpenAI-Compatible"
    return {
        "status": "ok",
        "llm_available": llm.is_available(),
        "model": model,
        "provider": provider,
        "endpoint": base_url,
    }


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    return FileResponse("static/index.html")


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8080))
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=port,
        reload=False,
        log_level="info",
    )
