"""Capture README screenshots from a running demo (docker compose up) with Playwright + local Chrome.

    pip install playwright
    python scripts/screenshots.py --url http://localhost:8000
"""

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright

SAMPLE_CSV = """name,email,phone,company,notes
Hannah Whitfield,hannah.whitfield@example.com,+1 555 0144 2210,Copperline Auto,Wants a quote for a booking widget
Marcus Bell,marcus.bell@example.com,,Atlas Travel,Met at the trade fair
Hannah W.,HANNAH.WHITFIELD@example.com,,,Second form from the same person
Felix Carter,felix.carter@example.com,,,Already a client
Priya Nair,,+1 555 0187 4402,Lumen Clinic,Call in the afternoon
,no-name@example.com,,,Row without a name
Tom Reyes,tom.reyes@example,,Pixel & Pine,Typo in the email
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "docs" / "screenshots"))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = args.url.rstrip("/")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)

        def shot(name, full=False):
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / f"{name}.png"), full_page=full)

        page.goto(f"{base}/login")
        shot("01-login")

        page.get_by_text("Sales manager").click()
        page.wait_for_url(f"{base}/")
        shot("02-today")

        page.goto(f"{base}/leads")
        shot("03-leads")

        page.goto(f"{base}/pipeline")
        shot("04-pipeline")

        lead_id = page.evaluate(
            "fetch('/api/leads/?stage=qualified&ordering=created_at&page_size=1').then(r => r.json()).then(d => d.results[0].id)"
        )
        page.set_viewport_size({"width": 1440, "height": 1200})
        page.goto(f"{base}/leads/{lead_id}")
        shot("05-lead-card")
        page.set_viewport_size({"width": 1440, "height": 900})

        page.goto(f"{base}/import")
        csv_path = out.parent / "trade-fair-leads.csv"
        csv_path.write_text(SAMPLE_CSV, encoding="utf-8")
        page.set_input_files("input[type=file]", str(csv_path))
        page.get_by_text("What will happen").wait_for()
        shot("06-csv-preview")
        csv_path.unlink()

        page.goto(f"{base}/integrations")
        page.get_by_text("Send a new form submission").click()
        page.get_by_text("Created:").wait_for()
        page.get_by_text("Same person submits again").click()
        page.get_by_text("Duplicate:").wait_for()
        shot("07-webhooks")

        page.goto(f"{base}/automations")
        shot("08-automations")

        browser.close()
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
