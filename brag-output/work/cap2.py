from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":1920,"height":1080})
    pg.goto("http://127.0.0.1:8123/app.html"); pg.wait_for_timeout(2500)
    pg.fill("#total",""); pg.evaluate("document.activeElement.blur()")
    pg.screenshot(path="shots/05-total-empty.png")
    print(pg.evaluate("""(()=>{const s=getComputedStyle(document.querySelector('#total'));const r=document.querySelector('#total').getBoundingClientRect();return [s.font,s.color,s.paddingLeft,s.backgroundColor,r.x,r.y,r.width,r.height, getComputedStyle(document.body).backgroundColor]})()"""))
    b.close()
