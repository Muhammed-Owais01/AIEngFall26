"""
Step 4: RAG

The LLM arrives here. Everything before this was the retrieval half; this
adds the model that reads what came back and writes the answer.

    uv run python steps/04_rag.py

Ollama is called twice, and the two calls want different things:

    1. question + tool definitions  ->  "call search with these arguments"
    2. question + search results     ->  the answer

The LLM never runs anything. It asks for a tool, and this script makes the
call over MCP.
"""

import asyncio
import os
import subprocess
import sys

import ollama
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:1.7b")

# sys.executable = the same Python running this script (the uv venv inside Docker,
# or a plain local Python on Windows), so the server needs no `uv` on PATH.
SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "server.main"],
    env=dict(os.environ),
)

# Assignment Part C: the question comes from the command line.
#   python steps/04_rag.py "Do you have oat milk?"
#   python steps/04_rag.py --no-guard "Do you sell pizza?"   (starter prompt, for comparison)
ARGS = [a for a in sys.argv[1:] if a != "--no-guard"]
GUARD = "--no-guard" not in sys.argv
QUESTION = " ".join(ARGS) or "Can I bring my dog to the cafe?"

# Part C.15 safeguard: without it, a small model may invent a plausible answer when
# the retrieved passages do not contain one.
GUARD_RULES = (
    "Rules: use ONLY the reference material. If the reference does not contain the "
    "answer, reply exactly: \"I'm sorry, that information is not in the cafe's documents.\" "
    "Do not guess. End with the source file(s) you used, e.g. (source: faq.txt).\n\n"
)


def to_ollama_format(tools: list) -> list[dict]:
    """Repack the MCP tool definitions into the shape Ollama expects."""
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.input_schema,
            },
        }
        for tool in tools
    ]


async def main() -> None:
    print("=" * 72)
    print("Step 4: RAG")
    print("=" * 72)
    print(f"\nQuestion: {QUESTION}")

    async with stdio_client(SERVER, errlog=subprocess.DEVNULL) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            # =================================================================
            # [1] Ask the server what it offers, and repack it for Ollama
            # =================================================================
            tools = (await session.list_tools()).tools
            ollama_tools = to_ollama_format(tools)
            print(f"\n[1] tools from the server: {[t.name for t in tools]}")

            # =================================================================
            # [2] First call: hand the question and the tools to the LLM
            #
            # What comes back is a request to call a tool, not a result.
            # =================================================================
            print("\n[2] asking the LLM what to do")
            # Thinking is left on. qwen3:1.7b picks the tool far more reliably
            # when it is allowed to reason first.
            decision = ollama.chat(
                model=MODEL,
                messages=[{"role": "user", "content": QUESTION}],
                tools=ollama_tools,
            )

            # ollama returns objects, not dicts. message.tool_calls is None
            # when the model chose to answer instead of calling anything.
            calls = decision.message.tool_calls
            if not calls:
                print("    the LLM answered without the tool:")
                print(f"    {decision.message.content}")
                return

            name = calls[0].function.name
            arguments = calls[0].function.arguments
            print(f"    it asked for: {name}({arguments})")

            # =================================================================
            # [3] Run the tool over MCP
            # =================================================================
            print("\n[3] calling the tool through the MCP server")
            result = await session.call_tool(name, arguments)
            passages = result.content[0].text
            print(f"    got {len(passages)} characters back, from:")
            for line in passages.splitlines():
                if line.startswith("[") and "source:" in line:
                    print(f"      {line}")

            # =================================================================
            # [4] Second call: hand the question and the passages to the LLM
            # =================================================================
            print(f"\n[4] asking the LLM to answer from them (guard {'ON' if GUARD else 'OFF'})")
            prompt = (
                "Answer the question using only the reference material below.\n\n"
                + (GUARD_RULES if GUARD else "")
                + f"[Reference]\n{passages}\n\n"
                f"[Question]\n{QUESTION}\n\n"
                "[Answer]"
            )
            answer = ollama.chat(
                model=MODEL,
                messages=[{"role": "user", "content": prompt}],
                think=False,
            )

    print("\n" + "=" * 72)
    print("Answer")
    print("=" * 72)
    # Some qwen3 builds still emit their reasoning before </think> even with think=False.
    print(answer.message.content.split("</think>")[-1].strip())


if __name__ == "__main__":
    asyncio.run(main())
