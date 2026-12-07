from playwright.sync_api import sync_playwright
import sys
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width":1920,"height":1080}, device_scale_factor=1)
    pg.goto("http://127.0.0.1:8123/app.html"); pg.wait_for_timeout(2500)
    pg.screenshot(path="shots/00-empty.png")
    pg.click("text=Bedroom") if pg.locator("#types >> text=Bedroom").count() else None
    pg.fill("#total","900"); pg.wait_for_timeout(300)
    pg.screenshot(path="shots/01-filled.png")
    pg.click("button[type=submit]"); pg.wait_for_timeout(5000)
    pg.screenshot(path="shots/02-3d.png")
    for t in ["plan","elevations","isometric"]:
        pg.click(f"[data-tab={t}]"); pg.wait_for_timeout(1500); pg.screenshot(path=f"shots/03-{t}.png")
    pg.click("#shuffle"); pg.wait_for_timeout(2500); pg.screenshot(path="shots/04-iso-shuffle.png")
    pg.click("[data-tab=plan]"); pg.wait_for_timeout(1200); pg.screenshot(path="shots/04-plan-shuffle.png")
    # element boxes for later
    for sel in ["#form","button[type=submit]","#stats","#stage","#total","#shuffle"]:
        bb = pg.locator(sel).first.bounding_box(); print(sel, bb)
    print(pg.locator("#stats").inner_text())
    b.close()
