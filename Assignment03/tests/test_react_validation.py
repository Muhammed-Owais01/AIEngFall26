"""Part D safeguards: the app rejects bad tool calls before running them (no LLM needed)."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "react_agent", Path(__file__).parent.parent / "steps" / "07_react_agent.py")
agent = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(agent)

SCHEMAS = {
    "search": {"properties": {"query": {"type": "string"}, "top_k": {"type": "integer"}},
               "required": ["query"]},
    "list_documents": {"properties": {}},
}


def test_valid_call_passes_and_top_k_is_coerced_and_clamped():
    args, err = agent.validate_call("search", {"query": "cats", "top_k": "50"}, SCHEMAS)
    assert err is None and args == {"query": "cats", "top_k": 8}


def test_unknown_tool_is_rejected():
    args, err = agent.validate_call("order_coffee", {}, SCHEMAS)
    assert args is None and "unknown tool" in err


def test_missing_and_unknown_arguments_are_rejected():
    _, err = agent.validate_call("search", {"q": "cats"}, SCHEMAS)
    assert "missing=['query']" in err and "unknown=['q']" in err


def test_json_string_arguments_are_parsed_or_rejected():
    assert agent.validate_call("search", '{"query": "x"}', SCHEMAS) == ({"query": "x"}, None)
    assert "not valid JSON" in agent.validate_call("search", "{oops", SCHEMAS)[1]


def test_bad_type_is_rejected():
    assert "must be integer" in agent.validate_call("search", {"query": "x", "top_k": "five"}, SCHEMAS)[1]


def test_answer_citing_unretrieved_file_is_caught():
    answer = "Dogs on the terrace (faq.txt). Pizza is $9 (menu_food.txt)."
    assert agent.cited_but_not_retrieved(answer, {"faq.txt"}) == {"menu_food.txt"}
    assert agent.cited_but_not_retrieved(answer, {"faq.txt", "menu_food.txt"}) == set()
