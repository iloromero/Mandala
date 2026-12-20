"""Run with Python Playwright and Chromium installed, after npm ci and backend uv sync.

Builds and serves the editor in a temporary directory with a fresh project database.
"""

import os
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def editor():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        root = Path(folder)
        backend = root / "backend"
        for package in ("mandala_core", "mandala_api"):
            shutil.copytree(ROOT / "backend" / package, backend / package)
        subprocess.run(
            ["npm", "run", "build", "--", "--outDir", str(root / "frontend/dist")],
            cwd=ROOT / "frontend",
            check=True,
        )
        sock.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{sock.getsockname()[1]}"
        with subprocess.Popen(
            [
                ROOT / "backend/.venv/bin/python",
                "-m",
                "uvicorn",
                "mandala_api.main:app",
                "--fd",
                str(sock.fileno()),
                "--log-level",
                "error",
            ],
            pass_fds=(sock.fileno(),),
            cwd=backend,
            env={
                **os.environ,
                "MANDALA_DATA_DIR": str(root / "data"),
                "MANDALA_AI_ENABLED": "false",
            },
        ) as server:
            try:
                for _ in range(100):
                    if server.poll() is not None:
                        raise RuntimeError("Test server exited")
                    try:
                        with urlopen(address + "/health", timeout=1):
                            break
                    except URLError:
                        time.sleep(0.1)
                else:
                    raise RuntimeError("Test server did not start")
                yield address
            finally:
                server.terminate()


def exercise(page, base):
    recipe = page.request.get(base + "/api/presets/compass_12").json()["recipe"]
    recipe["name"] = "Beta"
    assert page.request.post(
        base + "/api/projects", data={"name": "Beta", "recipe": recipe}
    ).ok
    page.goto(base)
    slider = page.locator("input[type=range]:visible:enabled").first
    with page.expect_request(
        lambda req: (
            req.url.endswith("/api/preview")
            and not req.post_data_json["draft"]
            and req.post_data_json["recipe"]["parameters"]["global.width_mm"] == 1200
        )
    ):
        slider.press("End")
        slider.press("Tab")
    undo = page.get_by_label("Undo", exact=True)
    expect(undo).to_be_enabled()
    undo.click()
    expect(undo).to_be_disabled()
    name = page.get_by_label("Project name", exact=True).first
    name.fill("Alpha")
    page.get_by_title("Toggle Creative / Layers / AI Drawer").click()

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    click("AI")
    prompt = page.locator("textarea").last
    prompt.fill(
        "Prepare seven layers. Introduce circles on layer three and make the back solid."
    )
    click("Propose Parameter Changes")
    apply = page.get_by_text("Apply (1 Undo Step)", exact=True)
    expect(apply).to_be_visible()
    click("Files")
    page.locator('button[title="Open"]').filter(has_text="Beta").first.click()
    expect(name).to_have_value("Beta")
    click("AI")
    expect(apply).to_have_count(0)

    # Hold an in-flight response until the user edits the recipe.
    held = []
    page.route("**/api/ai/propose", lambda route: held.append(route))
    with page.expect_request("**/api/ai/propose"):
        click("Propose Parameter Changes")
    name.fill("Changed")
    with page.expect_response("**/api/ai/propose") as response:
        held.pop().continue_()
    assert response.value.json()["accepted"]
    page.evaluate(
        "() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
    )
    expect(apply).to_have_count(0)
    page.unroute("**/api/ai/propose")

    prompt.fill("Generate 4 variations of Luna with fewer cuts")
    click("Propose Parameter Changes")
    with page.expect_response("**/api/creative/variations", timeout=60000) as result:
        apply.click()
    request = result.value.request.post_data_json
    assert request["count"] == 4 and request["recipe"]["preset_id"] == "luna"
    count = result.value.json()["generated"]
    assert 0 <= count <= 4
    expect(
        page.get_by_text(
            f"{count} designs generated." if count else "Found 0 different designs."
        )
    ).to_be_visible()


if __name__ == "__main__":
    with editor() as base, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        exercise(browser.new_page(viewport={"width": 1600, "height": 1000}), base)
        browser.close()
        print("Editor checks passed")
