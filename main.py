import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from checker import check_all, print_report
from generator import MODEL_NAME, fix_variant, generate_variants, print_cost_summary

MAX_RETRIES = 2


def build_lab_grid(out_dir: Path, meta: dict[str, str], reports: list[dict], cost_line: str):
    tiles = []
    for i, r in enumerate(reports):
        name = r["name"]
        badge = "BASELINE" if i == 0 else ("FAIL" if r["issues"] else "PASS")
        default_bet = "Current baseline UI (today.html)." if i == 0 else "Generated UI direction."
        bet = meta.get(name, default_bet)
        src = f"./{name}.html"

        tiles.append(f"""
        <div class="tile">
          <div class="tile-head">
            <a href="{src}" target="_blank"><strong>{name}</strong></a>
            <span class="tag tag-{badge.lower()}">{badge}</span>
          </div>
          <p class="bet">{bet}</p>
          <div class="frame-wrap">
            <iframe src="{src}" title="{name}"></iframe>
          </div>
        </div>""")

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>DesignMaxx Harness — LabGrid</title>
  <style>
    body {{ margin: 0; padding: 24px; font-family: system-ui, sans-serif; background: #f3f4f6; color: #111827; }}
    h1 {{ margin: 0 0 6px; font-size: 20px; }}
    .sub {{ margin: 0 0 20px; font-size: 13px; color: #4b5563; }}
    .grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 24px; }}
    .tile {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 10px; padding: 14px; }}
    .tile-head {{ display: flex; justify-content: space-between; align-items: center; }}
    .tile-head a {{ color: #111827; text-decoration: none; font-size: 15px; }}
    .bet {{ margin: 6px 0 12px; font-size: 13px; color: #4b5563; min-height: 36px; }}
    .tag {{ font-size: 11px; padding: 2px 8px; border-radius: 99px; font-weight: 600; }}
    .tag-pass {{ background: #dcfce7; color: #166534; }}
    .tag-fail {{ background: #fee2e2; color: #991b1b; }}
    .tag-baseline {{ background: #e5e7eb; color: #374151; }}
    .frame-wrap {{ width: 100%; height: 405px; overflow: hidden; border: 1px solid #e5e7eb; border-radius: 6px; }}
    iframe {{ width: 1440px; height: 900px; border: 0; transform: scale(0.45); transform-origin: 0 0; }}
    @media (max-width: 1100px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <h1>DesignMaxx Harness — Variant Lab</h1>
  <p class="sub">Verified in Playwright (1440x900 &amp; 390x844) · {cost_line}</p>
  <div class="grid">{''.join(tiles)}</div>
</body>
</html>"""
    (out_dir / "index.html").write_text(html, encoding="utf-8")


def summarize_attempt(attempt: int, reports: list[dict]) -> dict:
    variants_summary = []
    for i, r in enumerate(reports):
        entry = {
            "name": r["name"],
            "status": "BASE" if i == 0 else ("FAIL" if r["issues"] else "PASS"),
            "mobile_overflow_px": r["mobile"]["overflow_px"],
            "issues": r["issues"],
        }
        if i > 0:
            entry["similarity_to_today"] = round(r["similarity_to_today"], 3)
            entry["dom_elements"] = r["desktop"]["element_count"]
            entry["styled_boxes"] = r["desktop"]["noisy_boxes"]
        variants_summary.append(entry)
    return {"attempt": attempt, "variants": variants_summary}


def main():
    t0 = time.perf_counter()
    started_at = datetime.now(timezone.utc).isoformat()

    check_only = "--check-only" in sys.argv
    fix_only = "--fix-only" in sys.argv
    today_path = Path("demo/today.html")
    design_path = Path("demo/DESIGN.md")
    out_dir = Path("output")
    out_dir.mkdir(exist_ok=True)
    meta_path = out_dir / "meta.json"

    design_text = design_path.read_text(encoding="utf-8") if design_path.exists() else ""
    shutil.copyfile(today_path, out_dir / "today.html")

    meta: dict[str, str] = {}
    usage_logs: list[dict] = []
    trace_attempts: list[dict] = []

    if not check_only and not fix_only:
        print(f"1. Generating 3 UI variants with Gemini ({MODEL_NAME})...")
        variants, gen_usage = generate_variants(today_path.read_text(encoding="utf-8"), design_md=design_text)
        usage_logs.append(gen_usage)

        for v in variants:
            (out_dir / f"{v.id}.html").write_text(v.html, encoding="utf-8")
            meta[v.id] = v.bet
            print(f"   [Generated] {v.id}: {v.bet}")
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    elif meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    variant_paths = sorted(out_dir.glob("variant_*.html"))
    if not variant_paths:
        print("No variant_*.html files found in output/. Run `python main.py` first.")
        sys.exit(1)

    for attempt in range(MAX_RETRIES + 1):
        reports = check_all(today_path, variant_paths, design_path)
        has_fail = print_report(reports)
        trace_attempts.append(summarize_attempt(attempt, reports))

        if not has_fail or check_only or attempt == MAX_RETRIES:
            break

        print(f"\n[Self-healing loop — retry {attempt + 1}/{MAX_RETRIES}] Fixing failed variants...")
        for r in reports[1:]:
            if r["issues"]:
                target_file = Path(r["target"])
                fixed_html, fix_usage = fix_variant(
                    target_file.read_text(encoding="utf-8"),
                    r["issues"],
                    design_text,
                    name=r["name"],
                )
                usage_logs.append(fix_usage)
                target_file.write_text(fixed_html, encoding="utf-8")
                print(f"   -> Fixed {target_file.name}")

    cost_line = print_cost_summary(usage_logs)
    build_lab_grid(out_dir, meta, reports, cost_line)

    trace = {
        "started_at": started_at,
        "duration_sec": round(time.perf_counter() - t0, 2),
        "mode": "check-only" if check_only else ("fix-only" if fix_only else "full"),
        "model": MODEL_NAME if usage_logs else None,
        "attempts": trace_attempts,
        "token_usage": usage_logs,
        "total_cost_usd": round(sum(x["cost_usd"] for x in usage_logs), 6),
    }
    trace_path = out_dir / "run_trace.json"
    trace_path.write_text(json.dumps(trace, indent=2), encoding="utf-8")

    print(f"\nDone! Open in browser: {(out_dir / 'index.html').resolve()}")
    print(f"Execution trace saved: {trace_path.resolve()}")


if __name__ == "__main__":
    main()