"""Builds report/Assignment03_Report.docx from the text below + captured outputs/. Run: python report/build_report.py"""

from pathlib import Path

from docx import Document
from docx.shared import Pt, Cm

ROOT = Path(__file__).parent.parent
doc = Document()
for s in doc.sections:
    s.left_margin = s.right_margin = s.top_margin = s.bottom_margin = Cm(1.8)
doc.styles["Normal"].font.name = "Calibri"
doc.styles["Normal"].font.size = Pt(10)


def h(text, level=1):
    doc.add_heading(text, level=level)


def p(text):
    para = doc.add_paragraph()
    # **bold** spans
    for i, part in enumerate(text.split("**")):
        para.add_run(part).bold = i % 2 == 1
    para.paragraph_format.space_after = Pt(3)


def bullets(items):
    for it in items:
        para = doc.add_paragraph(style="List Bullet")
        for i, part in enumerate(it.split("**")):
            para.add_run(part).bold = i % 2 == 1
        para.paragraph_format.space_after = Pt(1)


def code(text):
    para = doc.add_paragraph()
    run = para.add_run(text.strip("\n"))
    run.font.name = "Consolas"
    run.font.size = Pt(7.5)
    para.paragraph_format.space_after = Pt(4)


def table(rows, widths=None):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    t.style = "Light Grid Accent 1"
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = t.cell(r, c)
            cell.text = str(val)
            for par in cell.paragraphs:
                for run in par.runs:
                    run.font.size = Pt(8.5)
                    run.bold = r == 0
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


# ---------------------------------------------------------------- title
doc.add_heading("Assignment 03: Knowledge Assistant Bot (MCP • RAG • ReAct)", 0)
p("Café: The Wandering Kettle. Starter: t-ishii66/mcp-rag-from-scratch. Stack: Python 3.12, ChromaDB, "
  "intfloat/multilingual-e5-small (384-d embeddings), MCP Python SDK v2, Ollama (qwen3:4b for Part C, "
  "qwen3:8b for Part D), RTX A4000 8 GB. All terminal outputs quoted here are saved in outputs/. Tests: 24 passed.")

h("Architecture")
code("""
 user ──► client (steps/04_rag.py | steps/07_react_agent.py)
            │  1. tools/list  ──────────────► MCP server (src/server/main.py, stdio JSON-RPC)
            │  2. ollama.chat(messages, tools)       tools: search · list_documents · get_document
            │     ◄─ LLM returns tool_call(name,args)          │
            │  3. tools/call(name,args) ─────────────►         ▼
            │                                   ChromaDB (35 section-chunks, cosine) ◄─ e5 embeddings
            │  4. ◄──────────── text result (source | section | distance + passage)
            └─ 5. LLM writes the answer from the retrieved text (Part D: loop back to 2)
""")

# ---------------------------------------------------------------- Part A
h("Part A: RAG pipeline")
p("**How documents flow (A.2).** Loading: indexer.py reads every data/documents/*.txt "
  "(load_text_files). Embedding: ChromaDB is created with SentenceTransformerEmbeddingFunction("
  "multilingual-e5-small); collection.add(documents=[...]) makes Chroma call the model on each text "
  "(prefixed 'passage: ') and store a 384-dimensional vector. Storing: PersistentClient writes vectors + "
  "text + metadata to chroma_db/. Searching: collection.query(query_texts=['query: ' + q], n_results=k) "
  "embeds the question with the same model and returns the k nearest vectors by cosine distance. "
  "Step 1 verifies this by recomputing the distance by hand: ChromaDB 0.194215 = numpy 0.194215.")
p("**Concepts (A.4).** The **embedding model** maps text to a vector so that texts with similar meaning point "
  "in similar directions. The **vector database** stores those vectors and finds nearest neighbours fast. "
  "**Similarity search** ranks documents by cosine distance (1 − cos θ; smaller = closer), not by shared "
  "words. **Top-K** limits how many nearest results are returned and therefore how much context the LLM "
  "gets: too small risks missing evidence, too large adds noise and tokens. **Semantic > keyword example:** "
  "\"I want something warm to drink because it is freezing outside\" retrieves menu_drinks.txt (distance "
  "0.165) although none of 'warm', 'freezing', 'outside' appear in that file. Likewise \"Is there anything "
  "vegan to eat?\" retrieves allergens.txt → WITHOUT ANIMAL PRODUCTS, which never uses the word 'vegan'.")
p("**Improvement implemented (A.5): section chunking + metadata.** The starter stores one whole file per "
  "vector (7 vectors). I split each file at its CAPITAL headings (chunk_document in indexer.py), keep the "
  "file title on each chunk, and store metadata {source, section} → 35 vectors. The search tool now reports "
  "'source | section'. Compared with steps/05_retrieval_compare.py on 8 questions (top-3):")
table([
    ["Index", "Vectors", "Top-1 file correct", "Avg context sent to LLM (top-3)", "Typical top-1 distance"],
    ["Baseline (whole file)", "7", "8/8", "4,399 chars", "0.17–0.22"],
    ["Chunked (per section)", "35", "7/8", "1,079 chars (−75%)", "0.11–0.20"],
])
p("**Result.** Chunking sends ~4× less text and the top hit is the exact answering paragraph with a clearer "
  "distance margin (e.g. 'Is there gluten free bread?' → allergens.txt › WITHOUT WHEAT at 0.114 vs 0.173 for "
  "the whole file). Trade-off found: 'Where can I charge my laptop?' failed (the POWER OUTLETS section "
  "doesn't share vocabulary with 'charge/laptop', while the whole FAQ file also mentions laptops). "
  "Fixes: larger top_k (5, the server default), or hybrid keyword+vector search.")
p("**Test questions (A.3, excerpt of outputs/partA_05_retrieval_compare.txt, chunked index):**")
table([
    ["Question", "Top-1 retrieved (distance)", "Relevant?"],
    ["What time do you close on Friday?", "hours_access.txt › WHEN WE ARE OPEN (0.16)", "Yes, contains 'Friday: 8:00 to 22:00'"],
    ["Can I bring my dog?", "faq.txt › ANIMALS (0.17)", "Yes, terrace rule"],
    ["Is there anything vegan to eat?", "allergens.txt › WITHOUT ANIMAL PRODUCTS (0.15)", "Yes, semantic match"],
    ["How much is a flat white?", "menu_drinks.txt › ESPRESSO BAR (0.19)", "Yes, $4.00"],
    ["Who started the cafe and why?", "story.txt › THE OWNER (0.18)", "Yes"],
    ["How long are staff breaks?", "staff_handbook.txt › SHIFTS (0.14)", "Yes, 'thirty minutes'"],
    ["Where can I charge my laptop?", "hours_access.txt › PARKING AND BICYCLES (0.20)", "No (see trade-off)"],
])

# ---------------------------------------------------------------- Part B
h("Part B: Retrieval through MCP")
p("**Raw JSON-RPC (B.6–7, steps/02_mcp_raw.py).** The client starts the server as a child process and "
  "writes one JSON object per line to its stdin, reading one line from its stdout. **Initialization** is a "
  "3-message handshake: initialize request (id 1, client protocolVersion + capabilities) → response (same "
  "id, serverInfo 'rag-search-server', agreed version 2025-06-18, server capabilities incl. tools) → "
  "notifications/initialized (no id = notification, no reply). **tools/list** is discovery: it returns each "
  "tool's name, description (the docstring) and inputSchema (JSON Schema). This is what is later handed to "
  "the LLM. **tools/call** is invocation: name + arguments in, a typed content array (+ isError) out.")
p("**SDK (B.8–9, steps/03_mcp_sdk.py).** Server = src/server/main.py (MCPServer('rag-search-server'); "
  "each @mcp.tool() function becomes a tool, mcp.run() speaks stdio). Client = ClientSession over "
  "stdio_client in steps/03, 04 and 07 (initialize(), list_tools(), call_tool()). Tools exposed: "
  "**search(query, top_k=5)**, **list_documents()**, **get_document(name)**.")
p("**One traced call (B.10), sanitized from outputs/partB_02_mcp_raw.txt:**")
code("""
→ {"jsonrpc":"2.0","id":3,"method":"tools/call",
   "params":{"name":"search","arguments":{"query":"can I bring a dog","top_k":1}}}
   [server: MCPServer dispatches to search() → embed "query: can I bring a dog" → Chroma query]
← {"jsonrpc":"2.0","id":3,"result":{"content":[{"type":"text",
   "text":"[1] source: faq.txt | section: ANIMALS (distance: 0.17)\\nThe Wandering Kettle - Questions We Get Asked
   ANIMALS  Dogs are welcome on the small terrace at the top of the stairs, but not inside ..."}],
   "isError":false}}
""")
p("**MCP vs the tool (B.11).** MCP is only the contract and the transport: how a client finds out which "
  "tools exist (tools/list + JSON Schema), how it calls one (tools/call), and how results and errors "
  "come back, with request ids matched. It doesn't search anything. The search is ordinary Python "
  "(embedding + ChromaDB query) inside search(). The same function could be exposed over HTTP or called "
  "directly. Swapping ChromaDB for another store would not change a single MCP message.")

# ---------------------------------------------------------------- Part C
h("Part C: LLM + RAG")
p("**Flow (C.14, steps/04_rag.py):** (1) user question → (2) the client sends the question + MCP tool "
  "definitions (converted to Ollama's function schema) to the LLM → (3) the LLM decides and returns "
  "tool_calls: search({'query':'opening hours','top_k':5}). It doesn't execute anything → (4) "
  "the client calls session.call_tool() over MCP → (5) the server returns the passages → (6) a second "
  "LLM call gets question + passages and writes the grounded answer.")
table([
    ["Question (qwen3:4b)", "LLM-chosen query", "Answer (source)"],
    ["What time do you close on Friday?", "opening hours", "22:00 (hours_access.txt)"],
    ["Do you have oat milk for lattes?", "oat milk for lattes", "Yes, no extra charge (allergens.txt)"],
    ["Can I bring my dog?", "can I bring a dog", "Terrace only, not inside; assistance animals anywhere (faq.txt)"],
    ["How much is the almond croissant?", "almond croissant", "$3.20 (menu_food.txt)"],
    ["Where is the cafe / how to get there?", "location", "3-14-2 Kitasawa, 2nd floor; south exit, toward river, right at 2nd light"],
])
p("**Unanswerable question (C.15): 'Do you have a vegan pizza and how much is it?'** Retrieval returned "
  "the nearest food/allergen sections (vector search always returns something). With the starter "
  "prompt (--no-guard) behaviour was inconsistent: in one run the model replied 'No, there is no vegan "
  "pizza on the menu' (a negative fact the documents never state); in the saved run it said it could not "
  "answer. No price was invented in either run. **Safeguard implemented:** "
  "the prompt rule 'use ONLY the reference; if it does not contain the answer reply exactly \"I'm sorry, "
  "that information is not in the cafe's documents.\"; cite the source file'. With it the answer was "
  "exactly that sentence in both runs. Further application-level options: a distance threshold (refuse if the best hit "
  "is > ~0.2), and checking that cited sources were actually retrieved (done in Part D).")

# ---------------------------------------------------------------- Part D
h("Part D: Iterative ReAct agent (steps/07_react_agent.py)")
p("**Implementation (16–20).** A hand-written loop, no framework. Each iteration calls ollama.chat with the "
  "full message history + the MCP tool list (**Reason/Decide**, line ~145; qwen3's thinking is printed as "
  "THOUGHT). If the reply has no tool call it's a candidate final answer (**Stop**). Otherwise the "
  "**application** validates every call (validate_call: unknown tool name, non-JSON or non-object arguments, "
  "missing/unknown keys, wrong types, top_k clamped 1–8), refuses exact repeats (seen_calls), and runs it "
  "with session.call_tool inside try/except, including isError (**Act**). The result is appended as a "
  "role:'tool' message (**Observe**), so the next decision sees it. MAX_STEPS = 8, then a safe stop message. "
  "Before a final answer is accepted the app checks it: (1) every cited .txt file must have been "
  "retrieved; (2) it must separate CONFIRMED from NOT FOUND; (3) one self-check round (move inferences to "
  "NOT FOUND, retry weak searches). These checks are unit-tested in tests/test_react_validation.py.")
p("**Trace for the challenge request (qwen3:8b, outputs/partD_challenge_trace.txt, thoughts shortened):**")
code("""
ITERATION 1  THOUGHT: "cat → check pets/terrace; then food; then allergies"
  ACTION  search({"query":"pets animals terrace","top_k":5})
  OBSERVE faq.txt > ANIMALS (0.13); faq.txt > DO YOU TAKE RESERVATIONS? (0.22); ...
  ACTION  search({"query":"food menu prices","top_k":5})
  OBSERVE menu_food.txt > SANDWICHES (0.12); > ALL DAY PLATES (0.12); > PASTRY CASE (0.13); ...
  ACTION  search({"query":"allergens nuts dairy wheat","top_k":5})
  OBSERVE allergens.txt > NUTS (0.13); > WITHOUT WHEAT (0.16); > WITHOUT MILK (0.18); > EGGS ...
ITERATION 2  THOUGHT: "dogs welcome on terrace ... document doesn't mention cats"
  DECISION final answer → REJECTED by app (self-check: no inferences, retry weak parts)
ITERATION 3  THOUGHT: "cats not mentioned → NOT FOUND; food and allergens are from tool results"
  DECISION final answer ACCEPTED
FINAL  CONFIRMED: dogs welcome on the small terrace (faq.txt); sandwiches/plates/pastries with prices
       (menu_food.txt); almond paste + shared surface → nut traces, all pastries contain wheat,
       drinking chocolate has dairy, oat/soy milk available (allergens.txt)
       NOT FOUND: any policy about cats. Only dogs on the terrace are documented.
""")
p("**Multiple tools vs. stop-and-answer.** The challenge needed 3 complementary searches. 'What time do you "
  "close on Sunday?' needed one search (hours_access.txt › WHEN WE ARE OPEN), then the agent stopped: "
  "'closes at 17:00 on Sundays (hours_access.txt); NOT FOUND: nothing' (outputs/partD_simple_trace.txt).")
p("**One-shot vs ReAct.** Part C is one-shot: exactly one LLM decision → one tool call → answer, whatever "
  "the result was. In ReAct the observation goes back into the history and the LLM decides again: search "
  "more, search differently, read a whole document, or stop. That allows multi-part and dependent "
  "questions (list_documents → get_document) and recovery from a poor search. Reasoning/decision happens in "
  "the LLM call (thinking + tool choice), action in the application's MCP call, observation in the "
  "role:'tool' message added to the history.")
p("**Limitation & fix.** The agent depends on the model's judgement. qwen3:4b (outputs/partD_challenge_"
  "trace_qwen3-4b.txt) stopped after too few searches and over-inferred ('assistance animals' → 'cats "
  "allowed'). Even qwen3:8b paraphrased one allergen line loosely (porridge 'may contain gluten' vs "
  "'usually safe'). The app-level checks reduced this but can't verify meaning. Fixes: a larger model; "
  "a final **verifier pass** that checks every CONFIRMED bullet against the retrieved text (an LLM judge or "
  "string overlap); and, for context growth, keep only the source/section lines of older observations.")

doc.save(ROOT / "report" / "Assignment03_Report.docx")
print("saved report/Assignment03_Report.docx")
