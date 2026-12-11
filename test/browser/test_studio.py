"""Browser smoke against the built React application and a real FastAPI worker."""
import json
import os
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import expect, sync_playwright

from core.state_manager import StateManager
from test.webui.test_workspace_workflow import FIXTURE, write_png
from webui.server import create_app

pytestmark = pytest.mark.browser


@pytest.fixture
def studio_url(tmp_path):
    app = create_app(tmp_path)
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        host, port = listener.getsockname()
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started, "Fixture studio failed to start"
            yield f"http://{host}:{port}"
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            assert not thread.is_alive(), "Fixture studio did not shut down"


def test_thumbnail_failure_retry_and_preview(studio_url, tmp_path):
    state = json.loads(FIXTURE.read_text(encoding="utf-8"))
    state.setdefault("status", {})["thumbnail_generation"] = "pending"
    StateManager(tmp_path).save_script_state("EG01", state)
    models = tmp_path / "input/images/thumbnail_models"
    models.mkdir(parents=True)

    with sync_playwright() as playwright:
        executable = os.getenv("STUDIO_TEST_CHROMIUM")
        browser = playwright.chromium.launch(executable_path=executable)
        page = browser.new_page()
        page.goto(studio_url)

        def launch_thumbnail():
            page.get_by_role("button", name="mass creation", exact=True).click()
            page.get_by_text("thumbnail image", exact=True).click()
            page.get_by_placeholder("Paste IDs separated", exact=False).fill("EG01")
            launch = page.get_by_role("button", name="Queue job", exact=True)
            expect(launch).to_be_enabled(timeout=10_000)
            with page.expect_response(lambda response: response.url.endswith("/api/jobs") and response.request.method == "POST") as response:
                launch.click()
            assert response.value.status == 202
            assert response.value.request.post_data_json["options"]["force"] is False

        launch_thumbnail()
        expect(page.get_by_text("failed", exact=True).first).to_be_visible(timeout=15_000)
        expect(page.get_by_text("Thumbnail model image not found", exact=False).first).to_be_visible()

        write_png(models / "english/english_thumbnail_model.png", "#234f41")
        launch_thumbnail()
        expect(page.get_by_text("completed", exact=True).first).to_be_visible(timeout=15_000)

        page.get_by_role("button", name="script catalog", exact=True).click()
        inspect = page.get_by_role("button", name="Inspect", exact=True)
        inspect.click()
        dialog = page.get_by_role("dialog", name="Script details for EG01")
        expect(dialog.get_by_role("button", name="Close script details")).to_be_focused()
        dialog.get_by_role("button", name="media players", exact=True).click()
        thumbnail = page.get_by_title("Click to view enlarged thumbnail")
        expect(thumbnail).to_be_visible()
        expect(thumbnail).to_have_js_property("complete", True)
        assert thumbnail.evaluate("(image) => image.naturalWidth") > 0
        page.keyboard.press("Escape")
        expect(dialog).to_be_hidden()
        expect(inspect).to_be_focused()
        browser.close()


def test_production_status_and_catalog_context(studio_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("STUDIO_TEST_CHROMIUM"))
        page = browser.new_page(viewport={"width": 1280, "height": 850})
        page.route("**/api/jobs", lambda route: route.fulfill(status=503))
        page.route("**/api/scripts?**", lambda route: route.fulfill(status=503))
        page.goto(studio_url)
        expect(page.get_by_text("Could not load scripts ready for assembly.")).to_be_visible()
        expect(page.get_by_text("Could not load jobs.", exact=True)).to_be_visible()

        page.unroute("**/api/scripts?**")
        page.unroute("**/api/jobs")
        page.get_by_role("region", name="Ready for assembly").get_by_role(
            "button", name="Retry"
        ).click()
        expect(page.get_by_text("No scripts are waiting for assembly.")).to_be_visible()
        expect(page.get_by_role("button", name="Find missing assets")).to_be_visible()
        expect(page.get_by_role("region", name="Production tools")).to_be_visible()

        page.get_by_role("button", name="View all ready scripts").click()
        expect(page.get_by_label("filter by pipeline stage status")).to_have_value("ready_for_assembly")
        search = page.get_by_label("search scripts by ID, topic, or title")
        search.fill("EG01")
        page.get_by_role("button", name="queue", exact=True).click()
        expect(page.get_by_text("No jobs yet.", exact=False)).to_be_visible()

        page.route("**/api/jobs", lambda route: route.fulfill(status=503))
        page.get_by_role("button", name="Refresh", exact=True).click()
        expect(page.get_by_text("Could not refresh jobs. Last updated at", exact=False)).to_be_visible()
        expect(page.get_by_text("No jobs yet.", exact=False)).to_be_hidden()
        page.set_viewport_size({"width": 390, "height": 844})
        workspace = page.get_by_role("region", name="job queue and worker console")
        assert len(workspace.evaluate("(element) => getComputedStyle(element).gridTemplateColumns.split(' ')")) == 1
        assert page.evaluate("document.documentElement.scrollWidth") == 390

        page.get_by_role("button", name="script catalog", exact=True).click()
        expect(search).to_have_value("EG01")
        expect(page.get_by_label("filter by pipeline stage status")).to_have_value("ready_for_assembly")
        browser.close()


def test_queue_allows_selecting_any_job_card_to_view_logs(studio_url):
    sample_jobs = [
        {
            "job_id": "8C1FD64B",
            "stage": "images",
            "status": "queued",
            "script_ids": ["IE21"],
            "options": {},
            "progress": {"current": 0, "total": 1, "current_script": None, "stage_label": "Queued"},
            "logs": ["[14:19:00] Job enqueued for 1 script(s)."],
            "error": None,
            "created_at": 1700000002.0,
        },
        {
            "job_id": "B2155BCA",
            "stage": "images",
            "status": "running",
            "script_ids": ["IR03"],
            "options": {"scene": "dialogue_part_4"},
            "progress": {"current": 0, "total": 1, "current_script": "IR03", "stage_label": "Running"},
            "logs": ["[14:18:45] Generating dialogue_part_4 for IR03..."],
            "error": None,
            "created_at": 1700000001.0,
        },
    ]

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("STUDIO_TEST_CHROMIUM"))
        page = browser.new_page(viewport={"width": 1280, "height": 850})
        page.route("**/api/jobs", lambda route: route.fulfill(json=sample_jobs))
        page.goto(studio_url)

        page.get_by_role("button", name="queue", exact=True).click()

        # Defaults to the currently running job rather than the newest queued card
        expect(page.get_by_text("live worker console (#B2155BCA")).to_be_visible()
        expect(page.get_by_text("[14:18:45] Generating dialogue_part_4 for IR03...")).to_be_visible()

        # Clicking anywhere on another job card switches the console to that job
        page.locator("[data-job-id='8C1FD64B']").click()
        expect(page.get_by_text("live worker console (#8C1FD64B")).to_be_visible()
        expect(page.get_by_text("[14:19:00] Job enqueued for 1 script(s).")).to_be_visible()

        # Clicking the running job card switches back to the running job
        page.locator("[data-job-id='B2155BCA']").click()
        expect(page.get_by_text("live worker console (#B2155BCA")).to_be_visible()
        expect(page.get_by_text("[14:18:45] Generating dialogue_part_4 for IR03...")).to_be_visible()
        browser.close()
