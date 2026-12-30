"""The page in a headless browser, on a phone screen: python page.py <url> <epub> <folder for pictures>. Needs a test copy: it removes the EPUB book that is there."""
import sys
from playwright.sync_api import sync_playwright
URL, EPUB, OUT = sys.argv[1:4]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=1)
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
    shot = lambda n: pg.screenshot(path=f"{OUT}/{n}.png")
    head = lambda: pg.inner_text("#where").replace("\n", " | ")
    pg.goto(URL); pg.wait_for_function("!document.querySelector('#where').innerText.includes('Finding')")
    if "No books" not in head():
        pg.click("#gear"); pg.click("#sb"); pg.click("#px"); shot("0-remove"); pg.click("#px"); pg.wait_for_selector("#first")
    print("start:", head()); shot("1-empty")
    pg.click("#first"); pg.set_input_files("#ef", {"name": "x.epub", "mimeType": "application/epub+zip", "buffer": b"nonsense"})
    pg.wait_for_function("document.querySelector('#ei').innerText.includes('EPUB')"); print("bad file:", pg.inner_text("#ei"), "| Add off:", pg.is_disabled("#eg"))
    pg.set_input_files("#ef", EPUB); pg.wait_for_selector("#et", state="visible"); print("found:", pg.inner_text("#ei"), "|", pg.input_value("#et"), "|", pg.input_value("#es"), "|", pg.input_value("#en")); shot("2-add")
    pg.click("#eg"); pg.wait_for_selector("#pc"); print("choices:", pg.locator("#pc option").all_inner_texts()); shot("3-place")
    pg.click("#pn"); pg.wait_for_function("!document.querySelector('#dlg').open"); pg.wait_for_function("document.querySelector('#where').innerText.includes('Finished')"); print("one more:", head())
    pg.click("#gear"); pg.click("#sb"); pg.wait_for_selector("#pc"); pg.select_option("#pc", "3"); pg.click("#ps"); pg.wait_for_function("!document.querySelector('#dlg').open"); pg.wait_for_timeout(500); print("forward to 3:", head())
    pg.click("#gear"); pg.click("#sb"); pg.wait_for_selector("#pc"); pg.select_option("#pc", "2"); pg.click("#ps"); pg.wait_for_function("!document.querySelector('#dlg').open"); pg.wait_for_timeout(500); print("back to 2:", head())
    pg.click("#gear"); pg.click("#sb"); pg.wait_for_selector("#pc"); print("choices now:", pg.locator("#pc option").all_inner_texts()); pg.click("[data-close]")
    for t in ("ask", "people", "story"):
        pg.click(f"[data-tab={t}]"); pg.wait_for_timeout(500); shot(f"4-{t}")
    pg.click("#gear"); pg.wait_for_timeout(300); shot("5-settings")
    print("errors on the page:", errs or "none"); b.close()
