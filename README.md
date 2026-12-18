# DesignMaxx Self-Healing UI Harness

A lightweight, framework-free Python + Playwright harness that turns UI design guidelines (`DESIGN.md` and `spread.md` concepts from [`viktor-com/designmaxx`](https://github.com/viktor-com/designmaxx)) into an executable **generate → verify → self-heal → trace** loop.

Built with pure Python, Google Gemini (`google-genai` structured outputs), and Playwright—zero agent frameworks.

---

## Why This Exists

Prompt-only UI skills instruct an agent to follow `DESIGN.md`, avoid generic templates, and check mobile layouts. In practice, models still make quiet mistakes: breaking `390px` mobile viewports, leaking forbidden CSS gradients, or producing near-identical "padding-only" variants.

This harness enforces those rules deterministically in code **for 0 tokens** before a human reviews anything:

```text
demo/today.html + demo/DESIGN.md
        │
        ▼
[1. Generator] (gemini-3.8-flash + Pydantic JSON schema)
   └─ produces 3 distinct structural bets:
      • variant_a (tightened baseline)
      • variant_b (different layout/navigation bet)
      • variant_c (quiet / subtractive variant)
        │
        ▼
[2. Verification Gate] (Playwright at 1440×900 & 390×844 — 0 tokens)
   ├─ JS console / page errors
   ├─ Empty render detection
   ├─ Mobile horizontal overflow (scrollWidth > clientWidth)
   ├─ DESIGN.md compliance (extracted hex tokens & gradient ban)
   └─ 10×10 spatial grid Jaccard similarity + styled-box reduction
        │
        ├── Failed variant? ──► [3. Self-Healing Loop] (fix_variant, max 2 retries) ──┐
        │                                                                            │
        ◄────────────────────────────────────────────────────────────────────────────┘
        │ All variants PASS
        ▼
[4. Outputs]
   ├─ output/index.html     (LabGrid iframe comparison view)
   ├─ output/run_trace.json (step metrics, issues, latency, token/USD cost trace)
   └─ screenshots/          (desktop & mobile PNGs)
```

---

## Key Features & Engineering Choices

- **Framework-free loop:** Built directly with `google-genai`, `pydantic`, and `playwright.sync_api`—no LangChain or orchestration wrappers.
- **Zero-token deterministic checks:** Layout overflow, JS errors, palette compliance, and clone detection run locally in Chromium (`0 tokens`), avoiding expensive VLM vision calls on every pass.
- **Token & cost accounting:** Tracks `prompt_token_count`, `candidates_token_count`, and `thoughts_token_count` across initial generation and each `fix_variant` retry.
- **Observability (`run_trace.json`):** Inspired by [`viktor-com/tracequest`](https://github.com/viktor-com/tracequest), every run exports structured metrics per attempt, execution time, and USD cost breakdown.
- **Three CLI modes:**
  - `python main.py` — full generate + verify + self-heal loop
  - `python main.py --check-only` — offline verification of `output/` (requires **no API key**)
  - `python main.py --fix-only` — runs browser checks and triggers Gemini self-healing only on failing variants

---

## Sample Run Result (`output/run_trace.json`)

Tested against a cluttered baseline (`demo/today.html` with fixed-width tables and promo gradients):

```text
=== DesignMaxx Harness Report ===
[BASE] today      | Mobile overflow: 350px
       -> Mobile horizontal overflow at 390px (+350px)
[PASS] variant_a  | Mobile overflow: 0px | Layout vs today: 33% | DOM: 87 | Styled boxes: 10
[PASS] variant_b  | Mobile overflow: 0px | Layout vs today: 30% | DOM: 95 | Styled boxes: 14
[PASS] variant_c  | Mobile overflow: 0px | Layout vs today: 27% | DOM: 79 | Styled boxes: 4

=== Token & Cost Summary (gemini-3.8-flash) ===
- generate_variants        | in=2,333 | out=9,024 | think=726 | est=$0.0304
- Playwright verification  | 0 tokens ($0.0000)
TOTAL                      | in=2,333 | out+think=9,750 | est=$0.0304
```

---

## Project Structure

```text
├── demo/
│   ├── today.html          # Input baseline UI
│   └── DESIGN.md           # Design tokens, voice, and do/don't rules
├── output/
│   ├── index.html          # Side-by-side LabGrid comparison page
│   ├── run_trace.json      # Structured execution & cost trace
│   ├── variant_a.html      # Tightened baseline
│   ├── variant_b.html      # Distinct layout bet
│   └── variant_c.html      # Quiet / subtractive variant
├── checker.py              # Playwright DOM, layout, and DESIGN.md verifier
├── generator.py            # Gemini structured-output generator, fixer, and cost tracker
├── main.py                 # Self-healing orchestrator and LabGrid builder
├── requirements.txt
└── .env.example
```

---

## Quickstart

### 1. Clone & install
```bash
git clone https://github.com/Lampsio/ui-harness.git
python -m venv .venv
```

Activate the virtual environment:
- **Windows (PowerShell):** `.\.venv\Scripts\Activate.ps1`
- **Linux/macOS:** `source .venv/bin/activate`

Install dependencies and Chromium:
```bash
pip install -r requirements.txt
playwright install chromium
# On Ubuntu/Linux also run: playwright install --with-deps chromium
```

### 2. Run without an API key (verify included `output/` artifacts)
```bash
python main.py --check-only
```
Then open `output/index.html` in your browser to inspect the side-by-side LabGrid.

### 3. Run full generation + self-healing loop
Copy `.env.example` to `.env` and add your Google AI Studio key:
```env
GEMINI_API_KEY=your_key_here
```
Run the full harness:
```bash
python main.py
```

---