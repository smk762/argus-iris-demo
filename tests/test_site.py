"""The built site in a real browser, with the CSP it ships."""

from __future__ import annotations

import json
import re
import shutil
from importlib.resources import files
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect, sync_playwright

from record.__main__ import TAPE
from scripts import build
from tests.serve import OUT, dash, start

KEYS = ["contention", "eviction", "spill", "crash", "stall", "rehearse"]
MARKER = "Recorded demo · simulated cards"
TABS = ["GPUs", "Services", "Suite", "Benchmark", "Connect", "Manage"]


@pytest.fixture(scope="module")
def site():
    build.main()
    server = start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    pg = browser.new_page(viewport={"width": 1400, "height": 900})
    problems: list[str] = []
    pg.on("console", lambda m: problems.append(m.text) if m.type in ("error", "warning") else None)
    pg.on("pageerror", lambda e: problems.append(str(e)))
    pg.problems = problems
    yield pg
    pg.close()
    assert [p for p in problems if "403" not in p] == []


def test_dashboard_is_the_published_one(site):
    ui = files("vramstoker") / "ui"
    for name in ("app.js", "app.css"):
        assert (dash() / "ui" / name).read_bytes() == (ui / name).read_bytes()
    with urlopen(site) as r:
        assert "default-src 'self'" in r.headers["Content-Security-Policy"]


def test_dashboard_html_marks_the_recording(site):
    html = (dash() / "ui/index.html").read_text()
    assert html.index('id="mode"') < html.index('id="demo-recorded"')
    assert MARKER in html
    with urlopen(f"{site}{dash().name}/ui/index.html") as r:
        assert MARKER in r.read().decode()


@pytest.mark.parametrize("key", KEYS)
def test_every_step_of_every_scene(site, page, key):
    beats = json.loads((TAPE / f"{key}.json").read_text())["beats"]
    page.goto(f"{site}#{key}")
    dash = page.frame_locator("#dash")
    expect(dash.locator("#node-rtx3090")).to_be_visible()
    expect(dash.locator("#live")).to_have_text("recorded")
    expect(dash.locator("#demo-recorded")).to_have_text(MARKER)
    for beat in beats:
        page.click("#next")
        expect(page.locator("#beat-title")).to_have_text(beat["title"])
        if beat["focus"]:
            expect(dash.locator(f"#node-{beat['focus']}.demo-focus")).to_have_count(1)


def test_the_dashboard_frame_gets_no_second_beacon(site):
    frame = (OUT / "_headers").read_text().split(f"/{dash().name}/ui/*")[1]
    assert "no-transform" in frame


def test_a_browser_with_an_old_deploy_cached_gets_the_new_scripts(site, monkeypatch, tmp_path):
    # Scripts and styles are cached for hours and the HTML is not, so whatever changes must change its address.
    html = (OUT / "index.html").read_text() + (OUT / "404.html").read_text()
    local = [u for u in re.findall(r'(?:src|href)="([^"]+\.(?:js|css)[^"]*)"', html) if not u.startswith("http")]
    assert len(local) >= 8 and all(re.search(r"\?v=\w{10}$", u) for u in local), local
    assert f'"{dash().name}/ui/index.html"' in (OUT / "demo.js").read_text()
    before, page = dash().name, re.search(r"demo\.js\?v=\w+", html)[0]

    root = tmp_path / "changed"
    shutil.copytree(build.ROOT / "web", root / "web")
    shutil.copytree(build.ROOT / "tape", root / "tape")
    (root / "web/dash/shim.js").write_text((root / "web/dash/shim.js").read_text() + "// changed\n")
    monkeypatch.setattr(build, "ROOT", root)
    monkeypatch.setattr(build, "OUT", root / "out")
    build.main()
    (after,) = (root / "out").glob("dash-*")
    assert after.name != before
    assert page not in (root / "out/index.html").read_text()  # demo.js names the new directory, so it changed too


def test_there_is_a_404_page(site):
    # Without one, Cloudflare Pages answers unknown paths with the tour and a 200.
    assert "Not found" in (OUT / "404.html").read_text()


def leases(page, node="rtx3090"):
    return page.frame_locator("#dash").locator(f"#node-{node} table.leases tbody")


def test_going_back_undoes_what_happened(site, page):
    page.goto(f"{site}#contention")
    page.click("#next")
    page.click("#next")
    expect(leases(page)).to_contain_text("argus-forge")
    page.click("#prev")
    expect(leases(page)).not_to_contain_text("argus-forge")
    expect(leases(page)).to_contain_text("argus-proof")


def test_it_plays_by_itself(site, page):
    page.goto(f"{site}#contention")
    expect(page.locator("#play")).to_be_enabled()
    page.click("#play")
    expect(page.locator("#beat-title")).to_have_text("A batch job takes most of the card", timeout=8000)
    expect(leases(page)).to_contain_text("argus-proof")
    expect(page.locator("#beat-title")).to_have_text("The next one does not fit, so it waits", timeout=30000)


def test_the_stall_is_marked(site, page):
    page.goto(f"{site}#stall")
    for _ in range(4):
        page.click("#next")
    expect(leases(page)).to_contain_text("granted · stalled")
    expect(leases(page)).to_contain_text("asked to yield")


def test_leases_come_first_on_the_card(site, page):
    page.goto(f"{site}#contention")
    for _ in range(3):
        page.click("#next")
    deck = page.frame_locator("#dash").locator("#node-rtx3090 .stoker-deck")
    expect(deck.locator('[data-item-key^="l:"]')).to_have_count(3)
    tops = deck.locator(".stoker-item").evaluate_all(
        "els => els.map(e => [e.dataset.itemKey.startsWith('l:'), e.getBoundingClientRect().top])"
    )
    assert max(y for lease, y in tops if lease) < min(y for lease, y in tops if not lease)


def test_actions_say_it_is_a_recording(site, page):
    page.goto(f"{site}#eviction")
    page.frame_locator("#dash").get_by_role("button", name="Evict").first.click()
    expect(page.frame_locator("#dash").locator(".result").first).to_contain_text("This is a recording")


def test_dashboard_alone_goes_to_the_tour(site, page):
    page.goto(f"{site}{dash().name}/ui/index.html")
    page.wait_for_url(lambda u: u.split("#")[0] == site)
    expect(page.locator("#play")).to_be_enabled()


def test_every_dashboard_tab_shows_the_recording_marker(site, page):
    page.goto(f"{site}#contention")
    dash = page.frame_locator("#dash")
    expect(dash.locator("#demo-recorded")).to_be_visible()
    for name in TABS:
        dash.get_by_role("tab", name=name).click()
        expect(dash.locator("#demo-recorded")).to_be_visible()
        expect(dash.locator("#demo-recorded")).to_have_text(MARKER)


def test_a_system_theme_change_is_not_stored_as_a_choice(site, page):
    theme = "document.cookie + '|' + dhTheme.effective()"
    page.emulate_media(color_scheme="dark")
    page.goto(f"{site}#contention")
    expect(page.frame_locator("#dash").locator("#node-rtx3090")).to_be_visible()
    for scheme in ("light", "dark"):
        page.emulate_media(color_scheme=scheme)
        for frame in page.frames:
            frame.wait_for_function(f"{theme} === '|{scheme}'", timeout=5000)
    page.click("[data-dh-theme-toggle]")  # a choice reaches the dashboard, and so does taking it back
    for frame in page.frames:
        frame.wait_for_function(f"{theme} === 'dh-theme=light|light'", timeout=5000)
    page.click("[data-dh-theme-toggle]")
    for frame in page.frames:
        frame.wait_for_function(f"{theme} === '|dark'", timeout=5000)


def test_a_missing_tape_is_reported(site, browser):
    pg = browser.new_page()
    pg.route("**/tape/*.json", lambda r: r.abort())
    pg.goto(site)
    expect(pg.locator("#beat-title")).to_have_text("The recording did not load")
    pg.close()


def test_phone_width_does_not_scroll_sideways(site, browser):
    pg = browser.new_page(viewport={"width": 390, "height": 844})
    for key in KEYS:
        pg.goto(f"{site}#{key}")
        expect(pg.locator("#play")).to_be_enabled()
        expect(pg.frame_locator("#dash").locator("#demo-recorded")).to_be_visible()
        assert pg.evaluate("document.documentElement.scrollWidth") <= 390
    pg.close()
