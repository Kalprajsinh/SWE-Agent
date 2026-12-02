from agent.graph.state import AgentState


def route_after_llm(state: AgentState) -> str:
    last_msg = state["messages"][-1]
    if last_msg.get("tool_calls"):
        return "tool_node"
    return "decide_node"


def route_after_decide(state: AgentState) -> str:
    if state.get("done"):
        return "END"
    return "llm_node"
