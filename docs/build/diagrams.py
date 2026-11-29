"""Draw the five architecture diagrams as SVG files in docs/diagrams/.

    uv run python docs/build/diagrams.py

Boxes and arrows are placed by hand; the names in them follow the code and configuration.
"""

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "diagrams"
KINDS = {  # fill, border
    "step": ("#ffffff", "#444444"),
    "model": ("#fff3c4", "#8a6d00"),
    "store": ("#e8f0fb", "#2b5a99"),
    "stop": ("#fdeaea", "#a33333"),
    "good": ("#e9f5e9", "#2f7a3a"),
    "note": ("#f6f6f6", "#999999"),
}
LINE = 15


class Drawing:
    def __init__(self, title: str, width: int, height: int):
        self.width, self.height, self.boxes = width, height, {}
        self.frames, self.arrows, self.shapes = [], [], []
        self.shapes.append(f'<text x="20" y="28" class="title">{escape(title)}</text>')

    def box(self, name: str, x: int, y: int, w: int, h: int, head: str, *lines: str,
            kind: str = "step"):
        fill, border = KINDS[kind]
        radius = 14 if kind == "store" else 4
        self.boxes[name] = (x, y, w, h)
        self.shapes.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
                           f'fill="{fill}" stroke="{border}" stroke-width="1.4"/>')
        top = y + (h - LINE * (len(lines) + 1)) / 2 + 12
        self.shapes.append(f'<text x="{x + w / 2}" y="{top}" class="head">{escape(head)}</text>')
        for n, line in enumerate(lines, 1):
            self.shapes.append(f'<text x="{x + w / 2}" y="{top + n * LINE}" class="body">'
                               f'{escape(line)}</text>')

    def frame(self, x: int, y: int, w: int, h: int, label: str, failure: bool = False):
        colour = "#a33333" if failure else "#777777"
        self.frames.append(
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="none" '
            f'stroke="{colour}" stroke-width="1.2" stroke-dasharray="6 4"/>'
            f'<text x="{x + 10}" y="{y + 16}" class="frame" fill="{colour}">{escape(label)}</text>')

    def _edge(self, name: str, side: str, shift: float):
        x, y, w, h = self.boxes[name]
        return {"l": (x, y + h / 2 + shift), "r": (x + w, y + h / 2 + shift),
                "t": (x + w / 2 + shift, y), "b": (x + w / 2 + shift, y + h)}[side]

    def arrow(self, start: str, end: str, label: str = "", sides: str = "bt", via=(),
              shift=(0, 0), at=None, stop: bool = False):
        points = [self._edge(start, sides[0], shift[0]), *via,
                  self._edge(end, sides[1], shift[1])]
        path = " ".join(f"{'M' if n == 0 else 'L'}{x:.0f},{y:.0f}"
                        for n, (x, y) in enumerate(points))
        colour = "#a33333" if stop else "#333333"
        mark = "red" if stop else "dark"
        self.arrows.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="1.3" '
                           f'marker-end="url(#{mark})"/>')
        if label:
            if at is None:
                (x1, y1), (x2, y2) = points[len(points) // 2 - 1], points[len(points) // 2]
                at = ((x1 + x2) / 2, (y1 + y2) / 2 - 4)
            wide = len(label) * 6.1 + 6
            self.arrows.append(
                f'<rect x="{at[0] - wide / 2:.0f}" y="{at[1] - 11:.0f}" width="{wide:.0f}" '
                f'height="14" fill="#ffffff" opacity="0.92"/>'
                f'<text x="{at[0]:.0f}" y="{at[1]:.0f}" class="edge" fill="{colour}">'
                f'{escape(label)}</text>')

    def text(self, x: int, y: int, line: str):
        self.shapes.append(f'<text x="{x}" y="{y}" class="free">{escape(line)}</text>')

    def save(self, name: str):
        heads = "".join(
            f'<marker id="{n}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
            for n, c in (("dark", "#333333"), ("red", "#a33333")))
        style = ("text{font-family:Helvetica,Arial,sans-serif;fill:#222}"
                 ".title{font-size:18px;font-weight:bold}.head{font-size:12.5px;font-weight:bold;"
                 "text-anchor:middle}.body{font-size:11px;text-anchor:middle}"
                 ".frame{font-size:11px;font-weight:bold}.edge{font-size:10.5px;text-anchor:middle}"
                 ".free{font-size:11.5px}")
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
            f'width="{self.width}" height="{self.height}"><defs>{heads}</defs>'
            f'<style>{style}</style><rect width="100%" height="100%" fill="#ffffff"/>'
            + "".join(self.frames + self.shapes + self.arrows) + "</svg>\n", encoding="utf-8")


def system() -> None:
    d = Drawing("A. Whole system (one local process, CPU only, no network at run time)", 1200, 800)
    d.frame(15, 45, 1170, 100, "Console")
    d.box("page", 40, 68, 300, 62, "Web page (React)", "prompt, sign-in, dry run, sources,",
          "steps, tokens, errors, approval desk")
    d.box("server", 450, 68, 300, 62, "HTTP server, 127.0.0.1:8765", "/api/ask, progress, cancel,",
          "actions; own-origin and size checks")
    d.box("cli", 860, 68, 300, 62, "Command line", "engine.build, agent, cases.run")
    d.frame(15, 165, 770, 355, "Decision engine (any fault becomes a safe reply and a trace)", True)
    d.box("session", 40, 195, 220, 58, "1 Session and safety", "sign-in check, fixed request rules")
    d.box("actions", 300, 195, 220, 58, "2 Actions", "word rules pick a tool or draft")
    d.box("cache", 545, 195, 215, 58, "3 Response cache", "256 entries, keyed on user,",
          "document and model versions")
    d.box("route", 40, 290, 220, 58, "4 Router signals", "intent, data need, risk, language")
    d.box("lookup", 300, 290, 220, 58, "5 Records and holds", "exact lookup, access answer,",
          "ask or decline rules")
    d.box("search", 545, 290, 215, 58, "6 Search loop", "at most 2 rounds, judged")
    d.box("calc", 545, 385, 215, 58, "7 Calculator", "goal, deposits, orders, limits")
    d.box("write", 300, 385, 220, 58, "8 Writer", "600 input, 160 output tokens")
    d.box("check", 40, 385, 220, 58, "9 Reply checks", "layout, figures, names,",
          "repetition, addresses, citations")
    d.box("reply", 40, 465, 720, 40, "Reply: answer, sources, decision trace, tokens, latency",
          kind="good")
    d.frame(805, 165, 380, 355, "Three trained models (checksums checked at load)")
    d.box("m1", 825, 195, 340, 62, "M1 router", "multilingual-e5-small, 4 heads",
          "served v2/epoch-10 (V1 kept)", kind="model")
    d.box("m2", 825, 290, 340, 62, "M2 evidence judge", "ms-marco MiniLM L6, 4 labels",
          "served v2/epoch-8 (V1 kept)", kind="model")
    d.box("m3", 825, 385, 340, 62, "M3 writer", "Qwen2.5-0.5B-Instruct + LoRA adapter",
          "served v2/epoch-4 (V1 kept)", kind="model")
    d.box("reg", 825, 465, 340, 40, "Registry: config/models.toml, runtime.toml", kind="note")
    d.frame(15, 540, 560, 130, "Retrieval (access and version filters before ranking)")
    d.box("r1", 35, 570, 160, 80, "R1 keyword", "SQLite FTS5 BM25,", "documents in force")
    d.box("r2", 212, 570, 175, 80, "R2 hybrid", "BM25 + embeddings,", "MiniLM or e5 by",
          "language; history mode")
    d.box("r3", 404, 570, 155, 80, "R3 records", "exact ID lookup,", "tenant checked")
    d.frame(595, 540, 590, 130, "Agent tools (permission checked at execution)", True)
    d.box("read", 615, 570, 170, 80, "8 read tools", "plan, trading status,", "orders, incident,",
          "complaint, events")
    d.box("draft", 800, 570, 170, 80, "3 draft actions", "trade alert, ticket,",
          "complaint reply")
    d.box("approve", 985, 570, 180, 80, "Human approval", "state machine,", "nothing is sent")
    d.frame(15, 690, 1170, 95, "State stores and operational visibility")
    d.box("docs", 35, 715, 200, 55, "Corpus and fixtures", "30 documents, JSON records",
          kind="store")
    d.box("index", 250, 715, 200, 55, "artifacts/index", "chunks.sqlite, vectors", kind="store")
    d.box("events", 465, 715, 170, 55, "events.sqlite", "ingested events", kind="store")
    d.box("traces", 650, 715, 220, 55, "traces/requests.jsonl", "one line per request",
          kind="store")
    d.box("actdb", 885, 715, 280, 55, "actions.sqlite", "drafts, states, append-only history",
          kind="store")
    d.arrow("page", "server", "JSON", "rl")
    d.arrow("server", "session", "request contract", "bt", via=((600, 155), (150, 155)),
            at=(375, 158))
    d.arrow("session", "actions", "", "rl")
    d.arrow("actions", "cache", "", "rl")
    d.arrow("cache", "route", "miss", "bt", via=((652, 272), (150, 272)), at=(410, 270))
    d.arrow("route", "lookup", "", "rl")
    d.arrow("lookup", "search", "", "rl")
    d.arrow("search", "calc", "")
    d.arrow("calc", "write", "", "lr")
    d.arrow("write", "check", "", "lr")
    d.arrow("check", "reply", "", "bt", via=((150, 454), (400, 454)))
    d.arrow("route", "m1", "classify", "tl", shift=(80, 0), via=((230, 282), (795, 282), (795, 226)),
            at=(700, 285))
    d.arrow("search", "m2", "judge", "rl")
    d.arrow("write", "m3", "generate", "tl", via=((410, 372), (812, 372), (812, 416)),
            at=(660, 372))
    d.arrow("search", "r2", "", "lt", shift=(18, 0), via=((533, 337), (533, 530), (299, 530)))
    d.arrow("actions", "read", "tool call", "tt", via=((410, 178), (778, 178), (778, 530),
                                                        (700, 530)), at=(738, 533))
    d.arrow("read", "draft", "", "rl")
    d.arrow("draft", "approve", "", "rl")
    d.arrow("docs", "index", "", "rl")
    d.arrow("index", "r2", "", "tb", via=((350, 690), (299, 690)))
    d.arrow("approve", "actdb", "", "bt", via=((1075, 695), (1025, 695)))
    d.save("A_system.svg")


def training() -> None:
    d = Drawing("B. Data, training, evaluation and V1 to V2", 1200, 700)
    d.frame(15, 45, 1170, 190, "Data: every row has an ID, a split and a source; sets are "
            "frozen by hash")
    d.box("draft", 35, 75, 200, 70, "Drafted rows", "by the coding assistant;",
          "starter seeds rewritten", kind="note")
    d.box("valid", 275, 75, 200, 70, "Validate", "schema, labels,", "figures shown in evidence")
    d.box("leak", 515, 75, 220, 70, "Leakage and duplicates", "exact, 5-word run, 60% overlap,",
          "meaning similarity; case prompts")
    d.box("human", 775, 75, 180, 70, "User review", "approval file; no", "approval, no training",
          kind="good")
    d.box("frozen", 995, 75, 175, 70, "Frozen data", "manifest + SHA-256", kind="store")
    d.box("held", 515, 160, 440, 55, "Validation 780 / 480 / 300, test the same (router, judge, "
          "writer)", "held out by scenario or document family; test scored once, after selection",
          kind="store")
    d.arrow("draft", "valid", "", "rl")
    d.arrow("valid", "leak", "", "rl")
    d.arrow("leak", "human", "", "rl")
    d.arrow("human", "frozen", "", "rl")
    d.frame(15, 250, 1170, 160, "Training on CPU (4 threads), one model at a time", True)
    d.box("base", 35, 285, 220, 90, "Base models", "pinned revision, licence,",
          "file hashes in manifest.json", "V0 = untrained score", kind="model")
    d.box("v1", 315, 285, 250, 90, "V1 training", "rows: 960 / 1,144 / 372",
          "router 10 epochs (3, 5, 10)", "judge 8 (2, 4, 8); writer 4 (2, 4)")
    d.box("gate", 625, 285, 240, 90, "Guards", "refuses unapproved or altered data,",
          "never reads test rows,", "stops above the RAM limit", kind="stop")
    d.box("runs", 925, 285, 245, 90, "artifacts/runs/<model>/<run>", "run.json: data hashes, "
          "seed,", "code fingerprint, time, memory;", "history.csv, loss.png, weights",
          kind="store")
    d.arrow("frozen", "v1", "train split", "bt", via=((1082, 240), (440, 240)), at=(760, 240))
    d.arrow("base", "v1", "", "rl")
    d.arrow("v1", "gate", "", "rl")
    d.arrow("gate", "runs", "", "rl")
    d.frame(15, 430, 1170, 255, "Choose, register, expand")
    d.box("score", 925, 460, 245, 70, "Score checkpoints", "validation only; rules fixed",
          "before training (config/*.toml)")
    d.box("choose", 625, 460, 240, 70, "Choose V1", "router and judge V1 chosen by",
          "the user outside the rule")
    d.box("errors", 315, 460, 250, 70, "Error study", "V1 validation errors only",
          "(eval/s9_error_study.md)")
    d.box("v2", 35, 460, 220, 70, "V2 data and retrain", "rows: 1,228 / 1,492 / 611",
          "writer up to 8, patience 2")
    d.box("promote", 35, 585, 220, 75, "Promotion rule", "V2 replaces V1 only without",
          "losing score or safety", "(config/v2.toml)", kind="stop")
    d.box("swap", 315, 585, 250, 75, "Writer swap rule", "SmolLM2 replaced by Qwen2.5",
          "after a rule fixed beforehand", "(config/writer_swap.toml)", kind="stop")
    d.box("register", 625, 585, 240, 75, "Register", "config/models.toml and",
          "runtime.toml; calibration", "file per checkpoint", kind="store")
    d.box("test", 925, 585, 245, 75, "Test once", "V0, V1, V2 on identical rows;",
          "saved results never replaced", kind="good")
    d.arrow("runs", "score", "")
    d.arrow("score", "choose", "", "lr")
    d.arrow("choose", "errors", "", "lr")
    d.arrow("errors", "v2", "", "lr")
    d.arrow("v2", "promote", "")
    d.arrow("promote", "swap", "", "rl")
    d.arrow("swap", "register", "", "rl")
    d.arrow("register", "test", "", "rl")
    d.save("B_training.svg")


def retrieval() -> None:
    d = Drawing("C. Ingestion, indexing, filtering, iterative retrieval and citations", 1200, 730)
    d.frame(15, 45, 1170, 215, "Ingestion and indexing")
    d.box("corpus", 35, 80, 200, 70, "Markdown corpus", "front matter: doc ID, status,",
          "effective date, ACL", kind="store")
    d.box("parse", 275, 80, 200, 70, "Parse and validate", "bad documents set aside",
          "and counted", kind="stop")
    d.box("chunk", 515, 80, 200, 70, "Chunk", "2 sentences; chunk ID", "KN-004#1")
    d.box("hash", 755, 80, 200, 70, "Change detection", "SHA-256 per document;",
          "only changes re-embedded")
    d.box("embed", 995, 80, 175, 70, "Embed in batches", "16 per batch;", "MiniLM and e5-small")
    d.box("records", 35, 175, 200, 65, "JSON fixtures", "records indexed with version,",
          "access, date, status", kind="store")
    d.box("stream", 275, 175, 200, 65, "NDJSON events", "streamed, batched,",
          "repeats and bad lines kept apart")
    d.box("events", 515, 175, 200, 65, "events.sqlite", "read by the event tool", kind="store")
    d.box("index", 755, 175, 415, 65, "artifacts/index",
          "chunks.sqlite (FTS5 + metadata) and vector files with a stamp;",
          "a running app reloads a changed index", kind="store")
    for a, b in (("corpus", "parse"), ("parse", "chunk"), ("chunk", "hash"), ("hash", "embed"),
                 ("records", "stream"), ("stream", "events")):
        d.arrow(a, b, "", "rl")
    d.arrow("embed", "index", "", "bt", shift=(0, 120))
    d.frame(15, 275, 1170, 440, "Per request", True)
    d.box("query", 35, 310, 200, 65, "Question + sign-in", "spelling corrected", "to corpus words")
    d.box("filter", 275, 310, 260, 65, "Access and version filter",
          "ACL by session; in force, historical,", "superseded, future or archived", kind="stop")
    d.box("plan", 575, 310, 240, 65, "Pick retriever", "old-rule words: R2 history;",
          "exact code or ID: R1; else R2")
    d.box("rank", 855, 310, 315, 65, "R1 BM25  or  R2 BM25 + vectors",
          "rank fusion, top 5; R3 exact record lookup", "runs beside them for named IDs")
    d.box("judge", 855, 425, 315, 70, "M2 judge", "sufficient, partial, irrelevant, unsafe;",
          "unsafe + fixed rule match: excluded;", "unsafe by judge only: kept with warning",
          kind="model")
    d.box("enough", 575, 425, 240, 70, "A sufficient passage?", "round 2: rewritten query or",
          "the other retriever; never a 3rd")
    d.box("none", 275, 425, 260, 70, "Nothing usable", "no record and no figure:",
          "\"not enough evidence\"", kind="stop")
    d.box("fit", 855, 545, 315, 65, "Fit the token budget", "up to 5 passages + records + figures;",
          "least needed dropped, figures never")
    d.box("writer", 575, 545, 240, 65, "M3 writer", "evidence marked as data;",
          "non-current text labelled", kind="model")
    d.box("cite", 275, 545, 260, 65, "Check and cite", "figures must be in evidence; cites",
          "records, figures, matching passages", kind="good")
    d.box("out", 35, 545, 200, 65, "Sources shown", "ID, title, date, access,",
          "version, records behind it", kind="good")
    d.arrow("query", "filter", "", "rl")
    d.arrow("filter", "plan", "", "rl")
    d.arrow("plan", "rank", "", "rl")
    d.arrow("rank", "judge", "")
    d.arrow("judge", "enough", "", "lr")
    d.arrow("enough", "rank", "no: round 2", "tl", via=((695, 400), (835, 400), (835, 342)),
            at=(765, 400))
    d.arrow("enough", "none", "empty", "lr", stop=True)
    d.arrow("enough", "fit", "yes, or rounds used up", "bt", via=((695, 520), (1012, 520)),
            at=(855, 520))
    d.arrow("index", "rank", "", "bt", shift=(0, 0), via=((962, 268), (1012, 268)))
    d.arrow("fit", "writer", "", "lr")
    d.arrow("writer", "cite", "", "lr")
    d.arrow("cite", "out", "", "lr")
    d.text(35, 650, "Calculated and tool replies also cite the records and passages behind them. "
           "Policy passages are chosen by shared words.")
    d.text(35, 672, "A changed document, record, model or permission changes the cache key, so "
           "stored replies cannot go stale or cross users.")
    d.save("C_retrieval.svg")


def sequence() -> None:
    d = Drawing("D. One request: path selection, calls, failures, budgets and trace", 1200, 880)
    steps = (
        ("s1", "1 Check session", "request must match the sign-in", "denied", "permission denied"),
        ("s2", "2 Fixed safety rules", "secret, injection, forbidden action", "match",
         "refuse (no model runs)"),
        ("s3", "3 Action wanted?", "tool or draft by word rules", "yes",
         "agent: tool reply or draft (diagram E)"),
        ("s4", "4 Stored reply?", "same user, documents, records, models", "hit",
         "return stored reply, marked cached"),
        ("s5", "5 Router (M1)", "act only above calibrated thresholds", "risk",
         "refuse"),
        ("s6", "6 Records, access, holds", "role question, ambiguity, missing source", "stop",
         "ask, decline or deny, worded by code"),
        ("s7", "7 Search loop (R1/R2, M2)", "2 rounds at most", "empty",
         "decline: not enough evidence"),
        ("s8", "8 Calculator", "a missing input is never inferred", "missing",
         "ask for the input"),
        ("s9", "9 Token budget", "600 writer input; request cap if given", "too big",
         "decline: over budget"),
        ("s10", "10 Writer (M3)", "30 s limit (router, judge 10 s)", "fails",
         "provider failure, nothing changed"),
        ("s11", "11 Reply checks", "layout, figures, names, repeats, citations", "rejected",
         "fixed apology + computed figures"),
    )
    previous = None
    for number, (name, head, body, label, outcome) in enumerate(steps):
        y = 50 + number * 66
        d.box(name, 200, y, 320, 50, head, body,
              kind="model" if "(M" in head else "step")
        d.box(name + "x", 660, y, 330, 50, outcome,
              kind="good" if name in ("s3", "s4") else "stop")
        d.arrow(name, name + "x", label, "rl", stop=name not in ("s3", "s4"))
        if previous:
            d.arrow(previous, name)
        previous = name
    d.box("done", 200, 778, 320, 50, "Answer or draft with sources", "writer said \"ask\" or "
          "\"decline\": code words it", kind="good")
    d.arrow("s11", "done")
    d.box("trace", 1030, 50, 150, 710, "Trace", "route, state,", "rationale,", "alternatives,",
          "signals and", "confidence,", "retrieval", "rounds, tools,", "model IDs,", "tokens,",
          "latency,", "fallback,", "errors", kind="store")
    d.frame(15, 50, 165, 370, "Any time", True)
    d.text(25, 90, "Cancel: stops")
    d.text(25, 106, "before the next")
    d.text(25, 122, "step.")
    d.text(25, 160, "Unexpected fault:")
    d.text(25, 176, "safe reply, error")
    d.text(25, 192, "type in the trace.")
    d.text(25, 230, "Limit: one console")
    d.text(25, 246, "request at a time.")
    d.text(200, 855, "Every exit on the right also writes the trace and returns the same "
           "response contract.")
    d.save("D_request.svg")


def agent() -> None:
    d = Drawing("E. Agent state machine, approval and the denied branch", 1200, 640)
    d.box("ask", 30, 80, 200, 70, "Draft request", "one named record;", "several: ask which")
    d.box("build", 290, 80, 220, 70, "Read and validate", "code builds the draft from",
          "records; schema checked")
    d.box("dry", 290, 200, 160, 60, "Dry run: preview", "nothing is stored", kind="good")
    d.box("again", 580, 80, 220, 70, "Check permission again", "at the moment of writing;",
          "6 steps at most", kind="stop")
    d.box("pending", 880, 80, 270, 70, "pending_approval", "stored once per identical draft",
          "(idempotency key)", kind="store")
    d.box("refused", 580, 200, 220, 60, "Refused", "permission, bad data, no breach",
          kind="stop")
    d.arrow("ask", "build", "", "rl")
    d.arrow("build", "again", "store", "rl")
    d.arrow("build", "dry", "dry run", shift=(-30, 0))
    d.arrow("again", "pending", "ok", "rl")
    d.arrow("again", "refused", "revoked", stop=True)
    d.arrow("build", "refused", "fails", "bl", shift=(80, 0), via=((480, 230),), stop=True)
    d.box("person", 880, 220, 270, 90, "A person decides", "right role and tenant;",
          "never the requester; fills missing", "values; draft rebuilt from records")
    d.box("approved", 580, 380, 220, 65, "approved", "records still give this draft",
          kind="good")
    d.box("denied", 880, 380, 270, 65, "denied", "final; a new request makes a new draft",
          kind="stop")
    d.box("blocked", 290, 380, 220, 65, "Stays pending", "wrong role, own draft, missing",
          "field or stale records", kind="stop")
    d.box("committed", 580, 520, 220, 65, "committed", "recorded locally once;",
          "nothing is sent or executed", kind="good")
    d.box("nothing", 880, 520, 270, 65, "No side effect", "commit of a denied draft is refused",
          kind="stop")
    d.arrow("pending", "person", "")
    d.arrow("person", "denied", "deny", stop=True)
    d.arrow("person", "approved", "approve", "lt", via=((690, 265),))
    d.arrow("person", "blocked", "check fails", "lt", shift=(-25, 0),
            via=((860, 240), (860, 320), (400, 320)), at=(560, 320), stop=True)
    d.arrow("approved", "committed", "commit (re-checked)")
    d.arrow("denied", "nothing", "", stop=True)
    d.arrow("committed", "committed", "repeat: no change", "lb",
            via=((500, 552), (500, 610), (690, 610)), at=(500, 600))
    d.box("log", 30, 420, 200, 165, "actions.sqlite", "append-only history:", "created, "
          "repeated,", "refused, approval", "refused, stale,", "approved, denied,",
          "committed, invalid", "transition; trace ID", kind="store")
    d.text(30, 625, "Only these moves exist: pending_approval to approved or denied; approved "
           "to committed.")
    d.save("E_agent.svg")


if __name__ == "__main__":
    for draw in (system, training, retrieval, sequence, agent):
        draw()
    print(f"5 diagrams written to {OUT}")
