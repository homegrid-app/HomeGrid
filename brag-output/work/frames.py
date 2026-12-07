import sys, os
from playwright.sync_api import sync_playwright
times = [float(x) for x in sys.argv[2:]] if sys.argv[1]=="stills" else None
with sync_playwright() as p:
    b=p.chromium.launch(); pg=b.new_page(viewport={"width":1920,"height":1080})
    pg.goto("file://"+os.path.abspath("video.html")); pg.evaluate("ready"); pg.wait_for_timeout(500)
    if times:
        os.makedirs("stills",exist_ok=True)
        for t in times:
            pg.evaluate(f"render({t})"); pg.screenshot(path=f"stills/{t:05.2f}.png")
    else:
        os.makedirs("frames",exist_ok=True)
        for i in range(630):
            pg.evaluate(f"render({i/30})"); pg.screenshot(path=f"frames/{i:04d}.png")
    b.close()
