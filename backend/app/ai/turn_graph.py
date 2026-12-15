"""Shared ephemeral execution graph, independent of qualification and transport."""

from collections.abc import Callable
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.ai.reading_contract import ProseReading


class State(TypedDict, total=False):
    retry: bool
    eligible: bool
    candidate: ProseReading | None
    decision: Literal["repair", "validate", "fallback", "release"]


Step = Callable[[State], State]


def run_graph(prepare: Step, dispatch: Step, validate: Step, finish: Step, stop: Step) -> None:
    with tracing_context(enabled=False):
        graph = StateGraph(State)
        graph.add_node("prepare", lambda state: prepare(state))
        graph.add_node("generate", lambda state: dispatch(state))
        graph.add_node("validate", lambda state: validate(state))
        graph.add_node("recheck", lambda state: finish(state))
        graph.add_node("fallback", lambda state: stop(state))
        graph.add_edge(START, "prepare")
        graph.add_conditional_edges(
            "prepare", lambda s: "generate" if s["eligible"] else "fallback"
        )
        graph.add_conditional_edges(
            "generate",
            lambda s: s["decision"],
            {"repair": "prepare", "validate": "validate", "fallback": "recheck"},
        )
        graph.add_edge("validate", "recheck")
        graph.add_edge("recheck", END)
        graph.add_edge("fallback", END)
        graph.compile().invoke({"retry": False}, config={"recursion_limit": 10, "callbacks": []})
