"""Verify the live wearer workflow in Chromium using a provisioned study's accounts."""

import argparse
import io
import json
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from run import CATALOG


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8127")
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--chrome", help="Optional installed Chromium executable")
    parser.add_argument("--out", type=Path, help="New evidence file")
    args = parser.parse_args()
    passwords = json.loads((args.state / "accounts.json").read_text())
    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome)
        for width in (1280, 390):
            page = browser.new_page(viewport={"width": width, "height": 860})
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(args.url)
            assert page.url.endswith("/study/")
            for user in ("alice", "bob"):
                page.select_option("#user", user)
                page.fill("#password", passwords[user])
                page.get_by_role("button", name="Sign in", exact=True).click()
                expect(page.locator("#signed")).to_have_text("Signed in as " + user)
                for mode in ("marker", "appearance"):
                    page.select_option("#mode", mode)
                    page.click("#sample")
                    expect(page.locator("#result")).to_be_visible()
                    observed = page.locator("#labels li").all_text_contents()
                    name, note = CATALOG["A" if mode == "marker" else "B"]
                    assert observed == [
                        name + " · " + note if user == "alice" else name
                    ], (mode, user, observed)
                    results.append(
                        dict(width=width, wearer=user, sample=mode, labels=observed)
                    )
                buf = io.BytesIO()
                Image.new("RGB", (320, 240), "white").save(buf, format="JPEG")
                page.locator("#file").set_input_files(
                    dict(name="blank.jpg", mimeType="image/jpeg", buffer=buf.getvalue())
                )
                expect(page.locator("#labels li")).to_have_text(
                    "No enrolled drive recognized."
                )
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
                if width == 390 and user == "bob":
                    page.select_option("#mode", "marker")
                    page.click("#sample")
                    expect(page.locator("#labels li")).to_have_text(CATALOG["A"][0])
                page.click("#switch")
                expect(page.locator("#result")).to_be_hidden()
                expect(page.locator("#labels li")).to_have_count(0)
                assert page.locator("#photo").evaluate(
                    "el=>el.width===1 && el.height===1"
                )
            page.get_by_role("link", name="Experiment results").click()
            expect(page.locator("#scope")).to_be_visible()
            page.select_option("#scope", "covered")
            expect(page.locator("#scope-covered")).to_be_visible()
            assert not errors, errors
            page.close()
        browser.close()
    record = dict(
        samples=results,
        empty_upload_checks=4,
        handoff_clear_checks=4,
        results_filter_checks=2,
        browser="Chromium",
        physical_wearer_trials=0,
    )
    if args.out:
        with args.out.open("x") as f:
            json.dump(record, f, indent=2)
            f.write("\n")
    print(
        "Passed 8 signed-in sample checks, 4 empty uploads, 4 wearer clears and 2 results-filter checks."
    )


if __name__ == "__main__":
    main()
