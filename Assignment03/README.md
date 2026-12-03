# Assignment 03: Knowledge Assistant Bot (MCP • RAG • ReAct)

A question-answering assistant for the fictional café **The Wandering Kettle**, built on the
starter project [t-ishii66/mcp-rag-from-scratch](https://github.com/t-ishii66/mcp-rag-from-scratch).
The report is in `report/Assignment03_Report.docx`.

## What I changed or added

| Part | File | What |
|---|---|---|
| A.5 | `src/server/indexer.py` | **Improvement:** each file is split into its HEADING sections (35 chunks instead of 7 whole files), with `{source, section}` metadata |
| A.3/A.5 | `steps/05_retrieval_compare.py` | 8 test questions run against the baseline and the chunked index, side by side |
| B | `src/server/main.py` | The `search` result shows `source \| section`. `list_documents` and `get_document` work with chunked storage |
| B | `steps/02_mcp_raw.py`, `steps/03_mcp_sdk.py` | The server starts with `sys.executable`, so the steps also run without `uv`/Docker on Windows |
| C | `steps/04_rag.py` | Takes the question from the CLI, prints the retrieved sources, and adds an **anti-hallucination guard** (`--no-guard` turns it off for comparison) |
| D | `steps/07_react_agent.py` | **ReAct agent loop**, written by hand: reason → tool call (run by the app over MCP) → observation → repeat. It has MAX_STEPS, tool/argument validation, repeat-call detection and error handling |
| D | `tests/test_react_validation.py` | Unit tests for the agent's safeguards (no LLM needed) |
| – | `outputs/` | Captured terminal output from every run that the report uses |

## Setup (Windows, local Python: what I used)

```powershell
# Python 3.11+ with: chromadb sentence-transformers torch ollama "mcp>=2" pytest pytest-asyncio
pip install chromadb sentence-transformers torch ollama "mcp>=2,<3" pytest pytest-asyncio

# Ollama on the host
ollama pull qwen3:4b   # Part C
ollama pull qwen3:8b   # Part D (agent default; set OLLAMA_MODEL to override)

# Every new terminal:
$env:PYTHONPATH="src"; $env:PYTHONIOENCODING="utf-8"
$env:OLLAMA_MODEL="qwen3:4b"   # before steps/04; set it to "qwen3:8b" before steps/07
$env:HF_HUB_OFFLINE="1"   # after the embedding model has been downloaded once
```

Docker also still works, as in the starter (`docker compose up -d`, then `docker compose exec app uv run python steps/...`).

## Run

```powershell
python steps/01_chromadb.py                 # Part A: vector DB basics
python -m server.indexer                    # build the persistent (chunked) index
python steps/05_retrieval_compare.py        # Part A: 8 questions, baseline vs chunked
python steps/02_mcp_raw.py                  # Part B: raw JSON-RPC
python steps/03_mcp_sdk.py                  # Part B: SDK client/server
python steps/04_rag.py "Do you have oat milk?"                 # Part C
python steps/04_rag.py --no-guard "Do you have a vegan pizza?" # Part C, guard off
python steps/04_rag.py "Do you have a vegan pizza?"            # Part C, guard on
python steps/07_react_agent.py              # Part D: the challenge request
python steps/07_react_agent.py "What time do you close on Sunday?"
python -m pytest -q                         # tests
```
