import argparse
import csv
import inspect
import json
import sys
import time
from pathlib import Path

import webview

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from shadhi_solver.desktop_app import ICON_PATH, _set_windows_app_id, _start_loopback_server


def _load_csv_guests() -> list[dict]:
    csv_path = REPO_ROOT / "data" / "shaadi_400_guests.csv"
    guests: list[dict] = []
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            guests.append(
                {
                    "id": row["id"].strip(),
                    "name": row["name"].strip(),
                    "side": row["side"].strip().lower(),
                    "group": row.get("group", "").strip() or None,
                    "vip": row.get("vip", "false").strip().lower() == "true",
                    "dietary": row.get("dietary", "").strip() or None,
                    "notes": None,
                    "fixed_table_id": row.get("fixed_table_id", "").strip() or None,
                }
            )
    return guests[:400]


def _run_demo(window: webview.Window, keep_open: bool) -> None:
    # Wait for React #root and demo hook to mount
    for _ in range(50):
        ready = window.evaluate_js("Boolean(window.__shaadiDemo && document.querySelector('#root h1'))")
        if ready:
            break
        time.sleep(0.2)

    time.sleep(1.0)

    # Action 1: Step 1 — Load 400 guests from data/shaadi_400_guests.csv
    guests = _load_csv_guests()
    window.evaluate_js(f"window.__shaadiDemo.loadGuests({json.dumps(guests)})")
    print("[Demo] Action 1: Loaded 400 guests into Step 1 (Guests).")
    time.sleep(1.8)

    # Action 2: Step 2 — Add 4 rules and show Rules screen
    window.evaluate_js("window.__shaadiDemo.setStep(2)")
    time.sleep(0.6)
    rules = [
        {
            "id": "DEMO_SEP_1",
            "type": "must_separate",
            "guest_a": "G041",
            "guest_b": "G191",
            "weight": 100.0,
            "reason": "Demo Hard Grudge",
        },
        {
            "id": "DEMO_TOG_1",
            "type": "must_sit_together",
            "guest_a": "G001",
            "guest_b": "G042",
            "weight": 100.0,
            "reason": "Pinned-Anchor Couple",
        },
        {
            "id": "DEMO_PREF_1",
            "type": "prefer_together",
            "guest_a": "G055",
            "guest_b": "G056",
            "weight": 85.0,
            "reason": "College Friends",
        },
        {
            "id": "DEMO_ZONE_1",
            "type": "zone_preference",
            "guest_a": "G100",
            "target_zone": "garden_lounge",
            "weight": 75.0,
            "reason": "Garden Lounge Request",
        },
    ]
    for r in rules:
        window.evaluate_js(f"window.__shaadiDemo.addRule({json.dumps(r)})")
    print("[Demo] Action 2: Added 4 rules (Grudge, Pinned-Anchor Couple, Soft Bond, Zone Preference).")
    time.sleep(2.0)

    # Action 3: Step 3 — Switch to Floor Plan, click Optimize, and highlight G042
    window.evaluate_js("window.__shaadiDemo.setStep(3)")
    time.sleep(0.8)
    window.evaluate_js(
        """
        (() => {
          const btn = Array.from(document.querySelectorAll('button')).find(
            b => b.textContent && b.textContent.includes('Optimize')
          );
          if (btn) btn.click();
        })()
        """
    )
    for _ in range(60):
        solved = window.evaluate_js(
            "document.body.innerText.includes('MANDAP & WEDDING STAGE')"
        )
        if solved:
            break
        time.sleep(0.25)

    # Highlight G042 in Find Guest / Highlight Table input
    window.evaluate_js(
        """
        (() => {
          const input = document.querySelector('input[placeholder*="Find Guest"]');
          if (input) {
            const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
            setter.call(input, 'G042');
            input.dispatchEvent(new Event('input', { bubbles: true }));
          }
        })()
        """
    )
    print("[Demo] Action 3: Optimized 400-guest seating (Auto mode) & highlighted G042 on Sacred Marriage Mandap.")
    time.sleep(3.2)

    if not keep_open:
        # Action 4: Trigger Reset / New and close cleanly
        window.evaluate_js(
            """
            (() => {
              const btn = Array.from(document.querySelectorAll('button')).find(
                b => b.textContent && b.textContent.includes('Reset / New')
              );
              if (btn) btn.click();
            })()
            """
        )
        print("[Demo] Action 4: Triggered Reset / New -> Step 1 (0 guests, 0 rules).")
        time.sleep(1.5)
        window.destroy()
        print("[Demo] Closed desktop window cleanly.")
    else:
        print("[Demo] Leaving desktop window open on solved 400-guest Sacred Marriage Mandap map.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Live visual demo for Shaadi Seating Solver")
    parser.add_argument("--keep-open", action="store_true", help="Leave the window open after solving")
    args = parser.parse_args()

    _set_windows_app_id()
    server, port = _start_loopback_server()
    url = f"http://127.0.0.1:{port}/"
    print(f"[Demo] Loopback server running on {url}")

    win = webview.create_window(
        title="Shaadi Seating Solver",
        url=url,
        width=1400,
        height=900,
        min_size=(1100, 720),
        resizable=True,
    )

    start_kwargs: dict[str, object] = {}
    if ICON_PATH.exists():
        sig = inspect.signature(webview.start)
        if "icon" in sig.parameters:
            start_kwargs["icon"] = str(ICON_PATH)

    try:
        webview.start(_run_demo, (win, args.keep_open), **start_kwargs)
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
