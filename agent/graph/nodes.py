import json
import inspect
from langsmith import traceable

from agent import llm as llm_module
from agent.graph.state import AgentState
from agent.tools.registry import TOOLS
from agent.tools.schemas import TOOL_SCHEMAS
from agent.runner import _truncate

MAX_STEPS = 35


def _trim_history(messages: list[dict], keep_last: int = 12) -> list[dict]:
    if len(messages) <= keep_last + 2:
        return messages
    head = [m for m in messages[:2] if m.get("role") in ("system", "user")]
    tail = messages[-keep_last:]
    skipped = len(messages) - len(head) - len(tail)
    summary = {"role": "user", "content": f"[{skipped} earlier messages summarized]"}
    return head + [summary] + tail


@traceable(run_type="llm", name="llm_node")
def llm_node(state: AgentState) -> dict:
    trimmed_messages = _trim_history(state["messages"])
    msg = llm_module.chat(trimmed_messages, tools=TOOL_SCHEMAS)

    if hasattr(msg, "model_dump"):
        dumped = msg.model_dump(exclude_none=True)
    elif isinstance(msg, dict):
        dumped = msg
    else:
        dumped = {
            "role": "assistant",
            "content": getattr(msg, "content", ""),
            "tool_calls": getattr(msg, "tool_calls", None),
        }

    return {
        "messages": [dumped],
        "steps": state["steps"] + 1,
    }


@traceable(run_type="tool", name="tool_node")
def tool_node(state: AgentState) -> dict:
    ctx = state.get("ctx")
    last = state["messages"][-1]
    tool_calls = last.get("tool_calls") or []
    new_messages = []
    last_tool_name = ""

    for tc in tool_calls:
        fn_data = tc.get("function", {})
        name = fn_data.get("name", "")
        last_tool_name = name
        args_raw = fn_data.get("arguments", "{}")

        try:
            args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
        except Exception:
            args = {}

        if name not in TOOLS:
            result = f"ERROR: Unknown tool '{name}'. Available tools: {', '.join(TOOLS.keys())}"
        else:
            try:
                fn_callable = TOOLS[name]["fn"]
                sig = inspect.signature(fn_callable)
                if "ctx" in sig.parameters and "ctx" not in args:
                    args["ctx"] = ctx
                result = fn_callable(**args)
            except TypeError as e:
                result = f"ERROR: Wrong arguments for '{name}': {e}"
            except Exception as e:
                result = f"ERROR: Tool execution failed: {e}"

        new_messages.append({
            "role": "tool",
            "tool_call_id": tc.get("id", ""),
            "content": _truncate(str(result)),
        })

    return {
        "messages": new_messages,
        "last_tool": last_tool_name,
    }


def decide_node(state: AgentState) -> dict:
    steps = state["steps"]

    if steps >= MAX_STEPS:
        return {
            "done": True,
            "final_answer": f"Max steps ({MAX_STEPS}) reached without a final answer.",
            "messages": [],
        }

    last = state["messages"][-1]
    if last.get("tool_calls"):
        return {"done": False, "messages": []}

    content = last.get("content") or ""
    return {
        "done": True,
        "final_answer": content.strip(),
        "messages": [],
    }
