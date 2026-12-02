"""
agent/llm.py — Native function-calling LLM client.

Supports OneAI API Key (with sequential automatic model failover),
Google Gemini (commented out), local Ollama, or any OpenAI-compatible provider.
Returns full ChatCompletionMessage with .content and .tool_calls.
"""

import logging
import os
from typing import Optional
from openai import OpenAI
from langsmith import traceable
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

ONEAI_MODELS = [
    "qwen-qwen3.8-27b:free",
    "dealignai-deepseek-v4.1-flash-uncensored-fp8:free",
    "dealignai-glm-5.3-uncensored-fp8:free",
]
_active_model_index = 0


def _is_in_docker() -> bool:
    return os.path.exists("/.dockerenv") or os.environ.get("RUNNING_IN_DOCKER") == "true"


def _get_config():
    # # 1. Google Gemini priority (commented out)
    # gemini_key = os.getenv("GEMINI_API_KEY")
    # if gemini_key:
    #     base_url = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    #     api_key = gemini_key
    #     model = os.getenv("GEMINI_MODEL") or os.getenv("LLM_MODEL") or "gemini-2.5-flash"
    #     return base_url, api_key, model

    # 1. OneAI API Key priority (uses one active model at a time; auto-switches on failure)
    oneai_key = os.getenv("ONEAIAPIKEY_API_KEY", "")
    if oneai_key:
        oneai_base = os.getenv("ONEAIAPIKEY_BASE_URL", "https://api.oneaiapikey.com/v1")
        active_model = ONEAI_MODELS[_active_model_index]
        return oneai_base, oneai_key, active_model

    # 2. General LLM / Local Ollama fallback
    default_host = "host.docker.internal" if _is_in_docker() else "localhost"
    default_url = f"http://{default_host}:11434/v1"

    base_url = (
        os.getenv("LLM_BASE_URL")
        or default_url
    )

    # If running inside Docker and URL points to host localhost for Ollama, auto-remap to host.docker.internal
    if _is_in_docker() and ("localhost:11434" in base_url or "127.0.0.1:11434" in base_url):
        base_url = base_url.replace("localhost:11434", "host.docker.internal:11434").replace("127.0.0.1:11434", "host.docker.internal:11434")

    api_key = (
        os.getenv("LLM_API_KEY")
        or "ollama"
    )
    model = (
        os.getenv("LLM_MODEL")
        or "llama3.2:latest"
    )
    return base_url, api_key, model


def _client() -> OpenAI:
    base_url, api_key, _ = _get_config()
    return OpenAI(base_url=base_url, api_key=api_key)


@traceable(run_type="llm")
def chat(messages: list[dict], tools: Optional[list[dict]] = None, model: Optional[str] = None):
    """
    Call LLM with messages and optional tool definitions (native function calling).
    Uses one model at a time; if the active model fails, automatically switches to
    the next model in ONEAI_MODELS.
    Returns the message object (which has .tool_calls and .content).
    """
    global _active_model_index

    client = _client()

    if model:
        candidates = [(None, model)] + [
            (i, m) for i, m in enumerate(ONEAI_MODELS) if m != model
        ]
    else:
        start = _active_model_index
        candidates = [
            ((start + offset) % len(ONEAI_MODELS), ONEAI_MODELS[(start + offset) % len(ONEAI_MODELS)])
            for offset in range(len(ONEAI_MODELS))
        ]

    last_error = None
    for idx, chosen_model in candidates:
        kwargs = {
            "model": chosen_model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        try:
            response = client.chat.completions.create(**kwargs)
            if not getattr(response, "choices", None):
                raise RuntimeError(f"Empty choices returned by model {chosen_model}")
            if idx is not None and idx != _active_model_index:
                logger.info(f"[LLM] Switched active model to {chosen_model}")
                _active_model_index = idx
            return response.choices[0].message
        except Exception as e:
            last_error = e
            logger.warning(f"[LLM] Model {chosen_model} failed ({type(e).__name__}: {e}); trying next fallback model.")

    # raise last_error
    if last_error is not None:
        raise last_error
    raise RuntimeError("No models available to process the chat request.")


def is_available() -> bool:
    """Check if the configured LLM endpoint is reachable."""
    try:
        base_url, api_key, _ = _get_config()
        client = OpenAI(base_url=base_url, api_key=api_key, timeout=3.0)
        client.models.list()
        return True
    except Exception:
        return False
