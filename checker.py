import re
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

VIEWPORTS = {
    "desktop": {"width": 1440, "height": 900},
    "mobile": {"width": 390, "height": 844},
}

INSPECT_JS = """async () => {
    await document.fonts.ready;
    const docEl = document.documentElement;
    const visible = [...document.querySelectorAll("body *")].filter((el) => {
        const r = el.getBoundingClientRect();
        const s = getComputedStyle(el);
        return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
    });

    const colors = new Set();
    let hasGradient = false;
    let noisyBoxes = 0;

    const bodyBg = getComputedStyle(document.body).backgroundColor;
    for (const el of visible) {
        const s = getComputedStyle(el);
        colors.add(s.backgroundColor);
        colors.add(s.color);
        if (s.backgroundImage && s.backgroundImage.includes("gradient")) {
            hasGradient = true;
        }
        const hasBg = s.backgroundColor !== "rgba(0, 0, 0, 0)" && s.backgroundColor !== bodyBg;
        const hasBorder = parseFloat(s.borderTopWidth) > 0 && s.borderTopStyle !== "none";
        if (hasBg || hasBorder) noisyBoxes++;
    }

    // 10x10 spatial footprint of main layout blocks
    const cells = new Set();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    for (const el of document.querySelectorAll("header, nav, main, aside, section, article, table, form, .card, .row")) {
        const r = el.getBoundingClientRect();
        if (r.width < 40 || r.height < 30 || (r.width > vw * 0.95 && r.height > vh * 0.95)) continue;
        const x1 = Math.max(0, Math.min(9, Math.floor((r.left / vw) * 10)));
        const x2 = Math.max(0, Math.min(9, Math.floor((r.right / vw) * 10)));
        const y1 = Math.max(0, Math.min(9, Math.floor((r.top / vh) * 10)));
        const y2 = Math.max(0, Math.min(9, Math.floor((r.bottom / vh) * 10)));
        for (let gx = x1; gx <= x2; gx++) {
            for (let gy = y1; gy <= y2; gy++) {
                cells.add(`${gx},${gy}`);
            }
        }
    }

    return {
        text_length: document.body.innerText.trim().length,
        overflow_px: Math.max(0, docEl.scrollWidth - docEl.clientWidth),
        element_count: visible.length,
        noisy_boxes: noisyBoxes,
        colors: [...colors],
        has_gradient: hasGradient,
        layout_cells: [...cells],
    };
}"""


def hex_to_rgb_str(hex_code: str) -> str:
    h = hex_code.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgb({r}, {g}, {b})"


def extract_design_tokens(design_path: Path) -> list[str]:
    if not design_path.exists():
        return []
    text = design_path.read_text(encoding="utf-8")
    hexes = re.findall(r"#[0-9A-Fa-f]{6}\b", text)
    return list({hex_to_rgb_str(h) for h in hexes})


def similarity(cells_a: list[str], cells_b: list[str]) -> float:
    a, b = set(cells_a), set(cells_b)
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def inspect_file(browser, target: Path, shot_dir: Path) -> dict:
    url = target.resolve().as_uri()
    name = target.stem
    errors = []

    page = browser.new_page()
    try:
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        data = {"name": name, "target": str(target), "errors": errors}
        for vp_name, size in VIEWPORTS.items():
            page.set_viewport_size(size)
            page.goto(url, wait_until="load")
            data[vp_name] = page.evaluate(INSPECT_JS)
            page.screenshot(path=str(shot_dir / f"{name}_{vp_name}.png"))
        return data
    finally:
        page.close()


def check_all(baseline_path: Path, variant_paths: list[Path], design_path: Path) -> list[dict]:
    shot_dir = Path("screenshots")
    shot_dir.mkdir(exist_ok=True)
    design_rgbs = extract_design_tokens(design_path)

    all_paths = [baseline_path, *variant_paths]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        reports = [inspect_file(browser, path, shot_dir) for path in all_paths]
        browser.close()

    base = reports[0]
    base_elems = base["desktop"]["element_count"]
    base_boxes = base["desktop"]["noisy_boxes"]

    for i, r in enumerate(reports):
        issues = []
        if r["errors"]:
            issues.append(f"JS console/page error ({len(r['errors'])}): {r['errors'][0]}")
        if r["desktop"]["text_length"] == 0:
            issues.append("Empty page on desktop (text_length == 0)")
        if r["mobile"]["overflow_px"] > 0:
            issues.append(f"Mobile horizontal overflow at 390px (+{r['mobile']['overflow_px']}px)")

        if i > 0 and design_rgbs:
            if r["desktop"]["has_gradient"]:
                issues.append("DESIGN.md violation: CSS gradient detected")
            matched_tokens = set(r["desktop"]["colors"]) & set(design_rgbs)
            if len(matched_tokens) < 2:
                issues.append("DESIGN.md violation: missing project palette tokens")

        r["issues"] = issues
        if i > 0:
            r["similarity_to_today"] = similarity(base["desktop"]["layout_cells"], r["desktop"]["layout_cells"])
            r["elem_diff_pct"] = ((r["desktop"]["element_count"] - base_elems) / max(1, base_elems)) * 100
            r["boxes_diff_pct"] = ((r["desktop"]["noisy_boxes"] - base_boxes) / max(1, base_boxes)) * 100

    return reports


def print_report(reports: list[dict]) -> bool:
    has_fail = False
    has_quiet = False

    print("\n=== DesignMaxx Harness Report ===")
    for i, r in enumerate(reports):
        if i == 0:
            status = "BASE"
        else:
            status = "FAIL" if r["issues"] else "PASS"
            if r["issues"]:
                has_fail = True

        extra = ""
        if i > 0:
            extra = (
                f" | Layout vs today: {r['similarity_to_today']*100:.0f}%"
                f" | DOM: {r['desktop']['element_count']} ({r['elem_diff_pct']:+.0f}%)"
                f" | Styled boxes: {r['desktop']['noisy_boxes']} ({r['boxes_diff_pct']:+.0f}%)"
            )
            if (r["elem_diff_pct"] <= -20 or r["boxes_diff_pct"] <= -40) and not r["issues"]:
                has_quiet = True

        print(f"[{status}] {r['name']:10} | Mobile overflow: {r['mobile']['overflow_px']}px{extra}")
        for issue in r["issues"]:
            print(f"       -> {issue}")

    # Pairwise distinctness check between generated variants
    for a_idx in range(1, len(reports)):
        for b_idx in range(a_idx + 1, len(reports)):
            sim_pair = similarity(
                reports[a_idx]["desktop"]["layout_cells"],
                reports[b_idx]["desktop"]["layout_cells"],
            )
            if sim_pair >= 0.85:
                print(
                    f"[WARN] {reports[a_idx]['name']} and {reports[b_idx]['name']} "
                    f"have near-identical layout geometry ({sim_pair*100:.0f}%)."
                )

    if not has_quiet:
        print("[WARN] No clear quiet/subtractive variant detected (-20% DOM or -40% styled boxes vs today).")

    return has_fail


if __name__ == "__main__":
    baseline = Path("demo/today.html")
    variants = sorted(Path("output").glob("variant_*.html"))
    if not variants:
        print("No variant_*.html files found in output/. Run: python generator.py")
        sys.exit(1)

    reports = check_all(baseline, variants, Path("demo/DESIGN.md"))
    has_fail = print_report(reports)
    sys.exit(1 if has_fail else 0)