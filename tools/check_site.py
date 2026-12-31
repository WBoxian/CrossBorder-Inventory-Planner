"""Exercise published interactions against the same offline data, without external assets."""

import argparse
import csv
import io
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(
    description="Smoke-test the local dashboard or its published URL"
)
parser.add_argument("--url", default=(root / "docs/index.html").as_uri())
parser.add_argument("--channel", default=None, help="Optional installed Chrome or Edge channel")
parser.add_argument("--screenshots", action="store_true", help="Update the two README figures")
args = parser.parse_args()
base = args.url
assets = root / "assets"
if args.screenshots:
    assets.mkdir(exist_ok=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(channel=args.channel, headless=True)
    p = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    p.set_default_timeout(12000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda r: errors.append(r.text) if r.type == "error" else None)
    if base.startswith("file:"):
        p.context.set_offline(True)

    def view(name):
        p.goto(base + "#" + name)
        p.locator(f'nav [href="#{name}"][aria-current="page"]').wait_for()

    def click(s):
        p.locator(s).first.click()

    def find(s):
        return p.locator(s).first.inner_text()

    for w in (1440, 1280, 1024, 960, 820, 646, 430, 390, 360, 320):
        p.set_viewport_size({"width": w, "height": 900 if w > 1280 else 768})
        for name in ("overview", "forecast", "simulate", "orders", "ask"):
            view(name)
            assert p.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
                w,
                name,
                p.evaluate("document.documentElement.scrollWidth"),
            )
            if args.screenshots and w == 1440 and name == "overview":
                p.screenshot(path=assets / "overview.png", full_page=True)
    print("50 layouts pass", flush=True)
    p.set_viewport_size({"width": 1380, "height": 900})
    view("overview")
    assert "10,146" in find(".conclusion")
    click("g[data-hub=NL] .point")
    assert "多缺 1,508" in find(".conclusion") and "-2.7" in find(".numbers")
    click('[data-mode="plan"]')
    assert "少缺 2,958" in find(".conclusion")
    click('[data-hub="all"]')
    assert "22,730" in find(".conclusion") and "22.0%" in find(".conclusion")
    p.locator(".tip").press("ArrowLeft")
    assert "11/21" in find(".tip")
    view("forecast")
    assert "77.5%" in find(".numbers") and "6.6%" in find(".numbers")
    for m in p.locator("#selectModel option").evaluate_all("os => os.map(o=>o.value)"):
        p.select_option("#selectModel", m)
        assert p.locator("tr.sel [data-model]").get_attribute("data-model") == m
    click("[data-seg=AZ]")
    p.wait_for_selector("#segment")
    assert p.locator("#segment").input_value() == "AZ"
    click("#reset")
    assert "727" in find("#matched")
    click("#next")
    assert "2 /" in find(".pages")
    click("#prev")
    p.locator("#query").fill("22629")
    p.select_option("#hub", "NL")
    assert "47" in find("#matched")
    click("tr[data-id] button")
    assert "47 件" in find("dialog")
    if args.screenshots:
        p.screenshot(path=assets / "purchase.png")
    p.keyboard.press("Escape")
    with p.expect_download() as dl:
        click("#export")
    lines = list(csv.reader(io.StringIO(dl.value.path().read_text(encoding="utf-8-sig"))))
    assert len(lines) == 2 and lines[1][2] == "22629" and lines[1][-2] == "47"
    p.locator("#query").fill("xxxnotpresent")
    assert p.locator("#export").is_disabled()
    click("#reset")
    click("#risky")
    assert "357" in find("#matched") and "22492" in find("#order-table")
    click("tr[data-id] button")
    assert "64 件" in find("dialog") and "第 1 周" in find("dialog")
    p.keyboard.press("Escape")
    click("#risky")
    assert "727" in find("#matched")
    click("#uncovered")
    p.wait_for_url(base + "#review")
    p.locator("#uncovered[aria-pressed=true]").wait_for()
    assert "55 条" in find("#matched") and "0 件" in find("#matched")
    with p.expect_download() as drill:
        click("#export")
    checks = list(csv.reader(io.StringIO(drill.value.path().read_text(encoding="utf-8-sig"))))
    assert len(checks) == 56 and all(q[-2] == "0" and int(q[-3]) > 0 for q in checks[1:])
    click("#reset")
    p.wait_for_url(base + "#orders")
    p.locator("#uncovered[aria-pressed=false]").wait_for()
    assert "727 条" in find("#matched")
    view("simulate")
    for lead in (1, 3, 5):
        click(f'[data-lead="{lead}"]')
        for cover in (4, 6, 8):
            click(f'[data-cover="{cover}"]')
            for cross in (5, 15, 30):
                click(f'[data-cross="{cross}"]')
                assert "NaN" not in find("main") and "%" in find(".numbers")
    p.locator("#fee").fill("50")
    assert "−2,270" in find("#net")
    click("#defaults")
    assert "66.9%" in find(".numbers")
    view("ask")
    for example in p.locator("#samples button").all():
        example.click()
        assert "缩小查询" not in find("#reply")
    for bad in (
        "帮我自动下单",
        "日本库存多少",
        "法国和德国库存",
        "99999 库存",
        "查利润",
        "年度运费",
        "<script>alert(1)</script>",
    ):
        p.fill("#prompt", bad)
        click("#askform button")
        assert "缩小查询" in find("#reply"), bad
    p.fill("#prompt", "荷兰仓 22629 为什么只补 47 件？")
    click("#askform button")
    assert "47" in find("#reply")
    click("#goto")
    p.wait_for_selector("#matched")
    assert "47" in find("#matched")
    print(
        "27 scenarios, all methods, CSV, samples, unsafe or unknown queries, maps, drill down and order dialog pass."
    )
    assert not errors, errors
    view("overview")
    with p.expect_download() as report:
        click("a[download]")
    assert (
        report.value.path().read_bytes()
        == (root / "docs/CrossBorder-Inventory.zip").read_bytes()
    )
    b.close()
