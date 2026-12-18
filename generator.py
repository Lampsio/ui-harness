from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()  # loads GEMINI_API_KEY from .env

MODEL_NAME = "gemini-3.8-flash"
PRICE_INPUT_PER_1M = 0.50   # USD per 1M input tokens
PRICE_OUTPUT_PER_1M = 3.00  # USD per 1M output + thinking tokens


class Variant(BaseModel):
    id: str = Field(description="Exact identifier: variant_a, variant_b, or variant_c")
    bet: str = Field(
        description="One concise sentence stating the structural bet without vague words like 'cleaner' or 'better'"
    )
    html: str = Field(description="Complete, self-contained HTML file with inline <style> CSS")


class LabSpread(BaseModel):
    variants: list[Variant]


class FixedVariant(BaseModel):
    html: str = Field(description="Fixed, complete self-contained HTML+CSS document")


def extract_usage(response, step: str) -> dict:
    u = getattr(response, "usage_metadata", None)
    in_tok = (getattr(u, "prompt_token_count", 0) or 0) if u else 0
    out_tok = (getattr(u, "candidates_token_count", 0) or 0) if u else 0
    think_tok = (getattr(u, "thoughts_token_count", 0) or 0) if u else 0

    total_out = out_tok + think_tok
    cost_usd = (in_tok / 1_000_000) * PRICE_INPUT_PER_1M + (total_out / 1_000_000) * PRICE_OUTPUT_PER_1M

    return {
        "step": step,
        "input": in_tok,
        "output": out_tok,
        "thinking": think_tok,
        "cost_usd": cost_usd,
    }


def print_cost_summary(logs: list[dict]) -> str:
    print("\n=== Token & Cost Summary (gemini-3.8-flash) ===")
    if not logs:
        summary = "API tokens: 0 (check-only mode) | Playwright checks: 0 tokens ($0.0000)"
        print(summary)
        return summary

    total_in = sum(x["input"] for x in logs)
    total_out = sum(x["output"] for x in logs)
    total_think = sum(x["thinking"] for x in logs)
    total_cost = sum(x["cost_usd"] for x in logs)

    for row in logs:
        print(
            f"- {row['step']:24} | in={row['input']:,} | out={row['output']:,} "
            f"| think={row['thinking']:,} | est=${row['cost_usd']:.4f}"
        )
    print("- Playwright verification  | 0 tokens ($0.0000)")
    print(
        f"TOTAL                      | in={total_in:,} | out+think={total_out + total_think:,} "
        f"| est=${total_cost:.4f}"
    )

    total_all = total_in + total_out + total_think
    return f"Total API tokens: {total_all:,} (est. ${total_cost:.4f}) | Playwright checks: 0 tokens"


def generate_variants(
    today_html: str,
    design_md: str = "",
    goal: str = "Redesign this messy developer webhook and delivery logs console into a calm, scannable, mobile-safe UI",
) -> tuple[list[Variant], dict]:
    client = genai.Client()

    prompt = f"""
You are a senior UI engineer. Given the input HTML (`today.html`) and `DESIGN.md` rules below,
generate exactly 3 DISTINCT, complete, self-contained HTML+CSS files
(each must include `<meta name="viewport" content="width=device-width, initial-scale=1">`):

1. `variant_a` (Tightened baseline): Keep the current high-level layout model, fix visual hierarchy, spacing, and strictly apply `DESIGN.md` rules.
2. `variant_b` (Different layout bet): Change the primary layout and navigation model (e.g., left sidebar + scannable row list, or search-first split layout). Do NOT just recolour `today.html`.
3. `variant_c` (Quiet / subtractive variant): Strip ~40-50% of visual chrome (remove card borders, drop heavy button fills, remove banners) so the screen feels calm and lightweight.

User goal: {goal}

DESIGN.md rules:
{design_md if design_md else "No DESIGN.md provided—use a calm neutral palette and clean typography."}

Input HTML (today.html):
{today_html}
"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=LabSpread,
        ),
    )

    variants = LabSpread.model_validate_json(response.text).variants
    usage = extract_usage(response, "generate_variants")
    return variants, usage


def fix_variant(old_html: str, issues: list[str], design_md: str = "", name: str = "variant") -> tuple[str, dict]:
    client = genai.Client()
    issues_text = "\n".join(f"- {err}" for err in issues)

    prompt = f"""
Fix the HTML+CSS document below so that it resolves every automated browser check failure listed here:
{issues_text}

Follow these DESIGN.md rules strictly:
{design_md}

Current HTML to fix:
{old_html}
"""
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=FixedVariant,
        ),
    )
    html = FixedVariant.model_validate_json(response.text).html
    usage = extract_usage(response, f"fix:{name}")
    return html, usage


if __name__ == "__main__":
    today_path = Path("demo/today.html")
    if not today_path.exists():
        print("Missing demo/today.html! Create it first.")
        raise SystemExit(1)

    design_path = Path("demo/DESIGN.md")
    design_text = design_path.read_text(encoding="utf-8") if design_path.exists() else ""

    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)

    print(f"Generating 3 UI variants with {MODEL_NAME}...")
    variants, usage = generate_variants(today_path.read_text(encoding="utf-8"), design_md=design_text)

    for v in variants:
        file_path = out_dir / f"{v.id}.html"
        file_path.write_text(v.html, encoding="utf-8")
        print(f"[OK] Saved {file_path} | Bet: {v.bet}")

    print_cost_summary([usage])