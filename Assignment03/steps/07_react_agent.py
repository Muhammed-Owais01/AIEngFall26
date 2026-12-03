"""
Step 7 (Assignment Part D): an iterative ReAct agent over the MCP tools

The loop is written out by hand, no agent framework:

    while step < MAX_STEPS:
        decision = ask_llm(messages, tools)          # REASON: thinking + choose action
        if no tool call: return final answer         # STOP
        for each tool call:
            observation = execute via MCP            # ACT (the app runs it, not the LLM)
            messages += [tool_call, tool_result]     # OBSERVE (fed back next iteration)
    return safe stop message

    uv run python steps/07_react_agent.py                     # the challenge request
    uv run python steps/07_react_agent.py "When do you close on Sunday?"
"""

import asyncio
import json
import os
import re
import subprocess
import sys

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")
MAX_STEPS = int(os.environ.get("MAX_STEPS", "8"))
SEED = int(os.environ.get("SEED", "7"))
OBS_PREVIEW = 400  # how much of each observation to print in the trace

SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "server.main"],
    env=dict(os.environ),
)

CHALLENGE = (
    "I'm planning to visit the café with my cat. Can I sit outside, what food "
    "options are available, and are there any allergy considerations I should know about?"
)

SYSTEM_PROMPT = """You are the question-answering assistant for The Wandering Kettle cafe.
You know NOTHING about this cafe except what the tools return.

How to work (one tool call per step):
1. Split the user's request into its separate parts. Details the user mentions
   about themselves (who or what they bring, their diet) are parts too.
2. Give every part its OWN `search` with a short, focused query, e.g.
   "pets animals terrace", "food menu prices", "allergens nuts dairy wheat".
3. Read each result. If it does not answer that part, search again with
   different words (synonyms) before deciding the documents do not say.
4. If you need a whole file, call list_documents and then get_document.
5. Never repeat a call you already made with the same arguments.
6. Before answering, check: has EVERY part had its own search? If not, search.

Final answer format:
  CONFIRMED (from the documents): one bullet per fact, quoting the concrete
    details (rules, item names, prices), each ending with its (source file).
  NOT FOUND in the documents: anything asked that the results did not answer.
Never invent cafe policies, prices or menu items. If the documents only mention a
related case (e.g. dogs but not cats), say exactly that instead of guessing."""

SAFE_STOP = (
    "I could not gather enough confirmed information within {n} steps, so I am stopping "
    "rather than guessing. Please ask the staff at the register, or try a narrower question."
)


def to_ollama_format(tools: list) -> list[dict]:
    """MCP tool definitions -> Ollama function-calling schema (same as steps/04)."""
    return [
        {"type": "function", "function": {
            "name": t.name, "description": t.description, "parameters": t.input_schema}}
        for t in tools
    ]


def validate_call(name: str, args, schemas: dict[str, dict]) -> tuple[dict | None, str | None]:
    """Check an LLM-proposed tool call before the application runs it.

    Returns (clean_args, None) if it is runnable, else (None, error message for the LLM).
    """
    if name not in schemas:
        return None, f"ERROR: unknown tool '{name}'. Available tools: {sorted(schemas)}."
    if isinstance(args, str):  # some models emit the arguments as a JSON string
        try:
            args = json.loads(args or "{}")
        except json.JSONDecodeError:
            return None, f"ERROR: arguments for '{name}' are not valid JSON: {args!r}"
    if not isinstance(args, dict):
        return None, f"ERROR: arguments for '{name}' must be an object, got {type(args).__name__}."

    props = schemas[name].get("properties", {})
    missing = [k for k in schemas[name].get("required", []) if k not in args]
    unknown = [k for k in args if k not in props]
    if missing or unknown:
        return None, (f"ERROR: bad arguments for '{name}'. missing={missing} unknown={unknown}. "
                      f"Expected: {list(props)}.")

    clean = {}
    for k, v in args.items():
        want = props[k].get("type")
        try:
            clean[k] = int(v) if want == "integer" else str(v) if want == "string" else v
        except (TypeError, ValueError):
            return None, f"ERROR: argument '{k}' of '{name}' must be {want}, got {v!r}."
    if "top_k" in clean:
        clean["top_k"] = max(1, min(clean["top_k"], 8))  # keep the context from exploding
    return clean, None


def cited_but_not_retrieved(answer: str, retrieved: set[str]) -> set[str]:
    """Source files named in the answer that no tool result ever returned."""
    return set(re.findall(r"\b[\w-]+\.txt\b", answer)) - retrieved


def short(text: str, n: int = OBS_PREVIEW) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[:n] + f" ... [{len(text)} chars total]"


async def run_agent(session: ClientSession, question: str) -> str:
    tools = (await session.list_tools()).tools
    schemas = {t.name: t.input_schema for t in tools}
    ollama_tools = to_ollama_format(tools)
    print(f"tools discovered via MCP tools/list: {sorted(schemas)}\n")

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    seen_calls: set[str] = set()
    retrieved: set[str] = set()  # source files that some tool result actually contained
    rechecked = False

    for step in range(1, MAX_STEPS + 1):
        print("=" * 78)
        print(f"ITERATION {step}")
        print("=" * 78)

        # ---- REASON / DECIDE: the LLM sees the whole history and picks the next action
        response = ollama.chat(model=MODEL, messages=messages, tools=ollama_tools, think=True,
                               options={"seed": SEED})  # fixed seed -> repeatable demo runs
        msg = response.message
        if msg.thinking:
            print(f"THOUGHT : {short(msg.thinking, 600)}")

        # ---- STOP: no tool requested -> this is the final answer
        if not msg.tool_calls:
            answer = msg.content.strip()
            # App-level checks on the proposed final answer (the LLM does not get the last word).
            unsupported = cited_but_not_retrieved(answer, retrieved)
            if unsupported:      # 1. grounding: every cited file must have been retrieved
                feedback = (f"Your answer cites {sorted(unsupported)}, but no tool result "
                            "contained them. Search for that evidence, or remove those claims.")
            elif "CONFIRMED" not in answer or "NOT FOUND" not in answer:   # 2. format
                feedback = ("Use the required format: a CONFIRMED section and a NOT FOUND section "
                            "(write 'nothing' if everything was found). Any part you have not "
                            "searched for yet: search for it first.")
            elif not rechecked:   # 3. one self-check round before the answer is accepted
                rechecked = True
                feedback = ("Self-check before finishing: (a) is every CONFIRMED bullet stated in "
                            "a tool result, not inferred? Move inferences to NOT FOUND. (b) For each "
                            "NOT FOUND item and each part with only one search, search again with "
                            "different words. Then give the final answer.")
            else:
                feedback = None
            if feedback and step < MAX_STEPS:
                print(f"DECISION: final answer REJECTED by app -> {feedback}\n")
                messages.append({"role": "assistant", "content": answer})
                messages.append({"role": "user", "content": feedback})
                continue
            print("DECISION: final answer ACCEPTED (no tool call)\n")
            return answer

        # Keep the assistant's tool request in the history, so the model knows what it did.
        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [{"function": {"name": c.function.name, "arguments": c.function.arguments}}
                           for c in msg.tool_calls],
        })

        for call in msg.tool_calls:
            name, raw_args = call.function.name, call.function.arguments
            print(f"ACTION  : {name}({json.dumps(raw_args, ensure_ascii=False)})")

            # ---- ACT: the application (not the LLM) validates and runs the tool over MCP
            args, error = validate_call(name, raw_args, schemas)
            key = f"{name}:{json.dumps(args, sort_keys=True)}"
            if error:
                observation = error
            elif key in seen_calls:
                observation = ("NOTE: you already made this exact call; its result is above. "
                               "Use it, try a different query, or give the final answer.")
            else:
                seen_calls.add(key)
                try:
                    result = await session.call_tool(name, args)
                    text = "\n".join(getattr(c, "text", "") for c in result.content)
                    observation = f"ERROR from tool: {text}" if result.is_error else text
                except Exception as exc:  # server crash, timeout, transport error
                    observation = f"ERROR: tool '{name}' failed: {exc}"
                if not observation.startswith("ERROR"):
                    retrieved |= set(re.findall(r"\b[\w-]+\.txt\b", observation))
                    if name == "get_document":
                        retrieved.add(args["name"])

            # ---- OBSERVE: the result goes back into the history for the next decision
            hits = re.findall(r"source: (\S+) \| section: (.+?) \(distance: ([\d.]+)\)", observation)
            if hits:
                print("OBSERVE : " + "; ".join(f"{s} > {sec} ({d})" for s, sec, d in hits))
            else:
                print(f"OBSERVE : {short(observation)}")
            print()
            messages.append({"role": "tool", "tool_name": name, "content": observation})

    print(f"!! reached MAX_STEPS={MAX_STEPS} without a final answer")
    return SAFE_STOP.format(n=MAX_STEPS)


async def main() -> None:
    question = " ".join(sys.argv[1:]) or CHALLENGE
    print(f"model: {MODEL}   max steps: {MAX_STEPS}")
    print(f"USER  : {question}\n")
    async with stdio_client(SERVER, errlog=subprocess.DEVNULL) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            answer = await run_agent(session, question)
    print("=" * 78)
    print("FINAL ANSWER")
    print("=" * 78)
    print(answer)


if __name__ == "__main__":
    asyncio.run(main())
