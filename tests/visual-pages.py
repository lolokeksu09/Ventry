"""Browser regression checks for every public Ventry page and homepage sections."""
import base64
import json
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait

BASE = "http://127.0.0.1:18765"
OUTPUT = Path("artifacts")
OUTPUT.mkdir(exist_ok=True)
browser_options = Options()
for argument in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu", "--window-size=1440,900"):
    browser_options.add_argument(argument)
driver = webdriver.Chrome(options=browser_options)
driver.execute_cdp_cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-reduced-motion", "value": "reduce"}]})
wait = WebDriverWait(driver, 8)
report = {}


def js(code):
    return driver.execute_script(code)


def click_visible(element_id):
    element = driver.find_element(By.ID, element_id)
    driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest'})", element)
    wait.until(lambda _: driver.execute_script(
        "const r=arguments[0].getBoundingClientRect();const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return arguments[0].contains(hit)", element))
    element.click()


def capture(name):
    data = driver.execute_cdp_cmd("Page.captureScreenshot", {
        "format": "png", "fromSurface": True, "captureBeyondViewport": False
    })["data"]
    (OUTPUT / name).write_bytes(base64.b64decode(data))


SECTION_ROUTES = {"about": "/about/", "method": "/approach/", "projects": "/projects/", "contact": "/contact/"}
EXPECTED_NAVIGATION = ["/projects/", "/about/", "/support/"]


def open_home_section(section, width):
    route = SECTION_ROUTES[section]
    scope = "#main-nav"
    if section == "method":
        # Approach is a child page of Company, not another top-level destination.
        driver.find_element(By.CSS_SELECTOR, 'main a[href="/approach/"]').click()
    elif section == "contact":
        driver.find_element(By.CSS_SELECTOR, '.ventry-footer-group a[href="/contact/"]').click()
    else:
        if width <= 930:
            driver.find_element(By.CSS_SELECTOR, ".ventry-menu-toggle").click()
            assert js("return document.querySelector('#main-nav').classList.contains('is-open')")
        driver.find_element(By.CSS_SELECTOR, f'{scope} a[href="{route}"]').click()
    wait.until(lambda _: js("return location.pathname") == route)
    current = "/about/" if section in ("method","contact") else route
    state = "location" if section in ("method","contact") else "page"
    assert driver.find_element(By.CSS_SELECTOR, f'{scope} a[aria-current="{state}"]').get_attribute("href") == BASE + current
    assert driver.find_element(By.CSS_SELECTOR, "main h1").is_displayed()
    if section == "about":
        assert len(driver.find_elements(By.CSS_SELECTOR, ".about-details article")) == 2
        assert js("return document.querySelector('.about-details a').pathname") == "/projects/raschet/"
        assert js("return document.querySelector('.about-actions .hero-primary').pathname") == "/raschet/"
    if section == "method":
        assert len(driver.find_elements(By.CSS_SELECTOR, ".principle-list li")) == 4
        assert js("return document.querySelector('.method-next .hero-primary').pathname") == "/projects/raschet/"
        assert js("return document.querySelector('.method-next .hero-secondary').pathname") == "/raschet/"
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    if width <= 930:
        assert not js("return document.querySelector('#main-nav').classList.contains('is-open')")


def load(route, width, height):
    driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
        "width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 800
    })
    driver.get(BASE + route)
    driver.execute_async_script("const cb=arguments[0];document.fonts.ready.then(()=>cb(true))")
    record = js("""return {
      url:location.pathname,
      width:innerWidth,
      scrollWidth:document.documentElement.scrollWidth,
      background:getComputedStyle(document.body).backgroundColor,
      h1:document.querySelectorAll('h1').length
    }""")
    assert record["width"] == width, record
    assert record["scrollWidth"] <= width, record
    assert record["h1"] == 1, record
    assert record["background"] == "rgb(5, 9, 7)", record
    return record


try:
    for width, height in ((320, 760), (360, 800), (390, 844), (430, 900), (768, 1000), (900, 600), (1024, 768), (1440, 900), (1920, 1080)):
        label = str(width)
        page = load("/", width, height)
        header_selector = ".ventry-header"
        assert driver.find_element(By.CSS_SELECTOR, header_selector).is_displayed()
        assert js("return document.querySelectorAll('.ventry-footer-group').length") == 3
        assert js("return !document.querySelector('main footer')")
        if width <= 620:
            assert js("return document.querySelector('.work-detail').getBoundingClientRect().width >= document.querySelector('.work-item').getBoundingClientRect().width - 40")
        assert js("return document.querySelectorAll('.ventry-footer a[href=\"/explore/\"]').length") == 1
        assert js("return [...document.querySelectorAll('#main-nav a')].map(a=>a.pathname)") == EXPECTED_NAVIGATION
        assert js("return [...document.querySelectorAll('#main-nav a')].map(a=>a.textContent)") == ["Проекты", "О Ventry", "Поддержка"]
        assert js("""return ['/docs/','/releases/'].every(path=>[...document.querySelectorAll('.ventry-footer a')].some(a=>a.pathname===path))""")
        assert driver.find_element(By.CSS_SELECTOR, header_selector+" .header-search").is_displayed()
        assert js("return document.querySelectorAll('header .header-search[href=\"/explore/\"]').length") == 1
        assert js("""return [...document.querySelectorAll('main > section')].map(s => s.id)""") == [
            "start", "projects", "about", "method", "contact"
        ]
        assert not js("return !!document.querySelector('dialog, .chapter-strip')")
        assert js("return !document.querySelector('.opening-content').textContent.includes('Расчёт')")
        assert js("return document.querySelector('.opening-actions a.hero-primary').getAttribute('href')") == "#projects"
        assert js("return !document.querySelector('#projects .demo-note, #projects .work-features')")
        assert js("""const org=document.querySelector('footer[itemtype="https://schema.org/Organization"]');return !!org && org.querySelector('[itemprop="name"]').textContent==='Ventry' && org.querySelector('[itemprop="email"]').href.startsWith('mailto:')""")
        assert js("return document.querySelector('.opening-actions a.hero-secondary').getAttribute('href')") == "/contact/#request"
        if width > 620:
            assert js("""return document.querySelector('.identity-object').getBoundingClientRect().left >
                document.querySelector('.opening-content').getBoundingClientRect().right"""), width
        assert js("return document.querySelector('#projects .work-actions a.hero-primary').pathname") == "/projects/raschet/"
        assert js("return document.querySelector('#projects .work-item').dataset.product") == "raschet"
        assert js("""const rows=[...document.querySelectorAll('#method .ledger-example [data-example-amount]')];
            return rows.length===3&&Number(rows[0].dataset.exampleAmount)-Number(rows[1].dataset.exampleAmount)===Number(rows[2].dataset.exampleAmount)&&rows[2].textContent==='250 ₽';""")
        js("document.querySelector('#projects .work-preview img').loading='eager'")
        wait.until(lambda _: js("return document.querySelector('#projects .work-preview img').naturalWidth === 540"))
        assert js("return document.querySelector('#projects .work-preview>a').hash") == "#gallery-title"
        composition = js("""const hero = document.querySelector('.opening').getBoundingClientRect();
          return {
            heroHeight: Math.round(hero.height),
            gapAfterActions: Math.round(hero.bottom - document.querySelector('.opening-actions').getBoundingClientRect().bottom),
            projectTop: Math.round(document.querySelector('#projects').getBoundingClientRect().top),
            brandShape: document.querySelector('.identity-construction use').getAttribute('href'),
            ctas: [...document.querySelectorAll('.opening-actions a')].map(a => Math.round(a.getBoundingClientRect().height))
          }""")
        assert composition["gapAfterActions"] <= 110, (width, composition)
        assert composition["projectTop"] < height, (width, composition)
        assert composition["brandShape"] == "#ventry-brand-shape", (width, composition)
        assert all(h >= 44 for h in composition["ctas"]), (width, composition)
        page["composition"] = composition
        capture(f"ui-{label}-home.png")
        if width in (390, 1440):
            js("document.querySelector('#method').scrollIntoView({block:'start',behavior:'instant'})")
            capture(f"ui-{label}-team-case.png")
            js("window.scrollTo({top:0,behavior:'instant'})")

        for section in ("about", "method", "projects", "contact"):
            open_home_section(section, width)
            if section == "method":
                principles = driver.find_elements(By.CSS_SELECTOR, ".principle-list li p")
                assert len(principles) == 4 and all(p.is_displayed() for p in principles)
            if section == "projects":
                wait.until(lambda _: js("""return document.querySelector('#projects img').naturalWidth > 0"""))
                assert js("""return document.querySelector('#projects .work-item a[href="/projects/raschet/"]').pathname""") == "/projects/raschet/"
                assert js("return document.querySelectorAll('#projects .work-features li').length") == 3
                assert js("""return ['/docs/','/releases/'].every(path=>[...document.querySelectorAll('.work-resource-links a')].some(a=>a.pathname===path))""")
            if section == "contact":
                topics = driver.find_elements(By.CSS_SELECTOR, ".contact-topics li a")
                assert len(topics) == 3
                assert all(a.get_attribute("href").startswith("mailto:ventrybusinesswork@gmail.com?subject=") for a in topics)
                assert driver.find_element(By.ID, "request-controls").is_displayed()
                assert js("return !!(document.querySelector('#request').compareDocumentPosition(document.querySelector('.contact-route-list')) & Node.DOCUMENT_POSITION_FOLLOWING)")
                assert js("return !!(document.querySelector('#request-message').compareDocumentPosition(document.querySelector('#request-context')) & Node.DOCUMENT_POSITION_FOLLOWING)")
                assert js("return document.querySelector('#request-message').maxLength") == 800
                assert js("return !document.querySelector('#request-controls form')")
                assert js("return document.querySelector('#request-mail').protocol") == "mailto:"
            if width in (390, 1440):
                capture(f"ui-{label}-{section}.png")

        product = load("/projects/raschet/", width, height)
        assert not js("return !!document.querySelector('.product-faq .all-projects')"), "Duplicate Projects backlink"
        wait.until(lambda _: js("return document.querySelector('.hero-screen').complete && document.querySelector('.hero-screen').naturalWidth === 540 && document.querySelector('.hero-screen').naturalHeight === 1200"))
        assert js("return document.querySelector('.screen-dialog').open") is False
        assert js("""return document.querySelector('.product-page .product-copy h1').textContent""") == "Расчёт"
        assert js("""const app=document.querySelector('main[itemtype="https://schema.org/SoftwareApplication"]');return !!app && app.querySelector('[itemprop="name"]').textContent==='Расчёт' && app.querySelector('[itemprop="operatingSystem"]').content==='Android'""")
        assert js("return [...document.querySelectorAll(\'section[aria-labelledby=\"android-features-title\"] .android-feature-list dt\')].map(e=>e.textContent)") == ["Книга клиентов", "Возврат долгов", "Статистика магазина", "Статистика клиента", "Отчёты", "Сохранность книги"]
        assert js("""return [...document.querySelectorAll('section[aria-labelledby="subscription-title"] .android-feature-list dt')].map(e=>e.textContent)""") == ["Рабочий учёт", "Обновления и помощь", "Данные остаются у владельца", "Без автоматических списаний"]
        assert js("""return document.querySelector('a[href="#subscription-title"]').hash""") == "#subscription-title"
        assert js("""const section=document.querySelector('section[aria-labelledby="subscription-title"]');return section.innerText.includes('Публичная продажа и автоматическая оплата пока не запущены') && section.innerText.includes('После окончания срока сохраняются просмотр книги, погашение долгов, исправления, экспорт и восстановление') && section.innerText.includes('72 часами')""")
        assert js("""const section=document.querySelector('section[aria-labelledby="subscription-title"]');return [...section.querySelectorAll('dt,dd')].every(e=>{const r=e.getBoundingClientRect();return r.left>=0 && r.right<=innerWidth+1 && r.width>0})"""), "Subscription content overflows viewport"

        assert js("return [...document.querySelectorAll('.scenario-grid a')].map(a=>new URL(a.href).searchParams.get('scenario'))") == ["debt","payment","deadlines","history","calendar","statistics"]
        assert js("return [...document.querySelectorAll('.guided-demo-steps li')].map(e=>e.textContent)") == [
            "Отметьте оплату", "Найдите запись в истории", "Проверьте статистику",
        ]
        assert js("""return [...document.querySelectorAll('.product-actions .primary-button, .guided-demo .primary-button')].every(a=>{
            const u=new URL(a.href),r=a.getBoundingClientRect();
            return u.pathname==='/raschet/'&&u.searchParams.get('demo')==='1'&&u.searchParams.get('scenario')==='training'&&r.height>=44&&r.left>=0&&r.right<=innerWidth;
        })""")
        assert js("""const copy=document.querySelector('[data-copy-link]'), figure=document.querySelector('.ledger-stage');
            const before=figure.getBoundingClientRect();
            copy.hidden=true;
            const reserved=copy.getBoundingClientRect(), hidden=figure.getBoundingClientRect();
            const invisible=getComputedStyle(copy).visibility==='hidden';
            copy.hidden=false;
            return invisible&&reserved.height>=44&&hidden.top===before.top&&hidden.width===before.width;"""), (width,"share action layout")
        screenshots = driver.find_elements(By.CSS_SELECTOR, ".android-gallery-grid img")
        assert len(screenshots) == 3
        js("document.querySelectorAll('.android-gallery-grid img').forEach(img => img.loading = 'eager')")
        wait.until(lambda _: js("return [...document.querySelectorAll('.android-gallery-grid img')].every(img => img.complete && img.naturalWidth === 540 && img.naturalHeight === 1200)"))
        assert js("return [...document.querySelectorAll('.android-gallery-grid a')].every(a => a.getAttribute('href') === a.querySelector('img').getAttribute('src'))")
        # All three screenshots must stay compact, side by side and fully inside the viewport.
        gallery_rects = js("""return [...document.querySelectorAll('.android-gallery-grid a')].map(a=>{const r=a.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right}})""")
        assert len(gallery_rects) == 3
        assert max(r["y"] for r in gallery_rects) - min(r["y"] for r in gallery_rects) < 1, (width, gallery_rects)
        assert all(44 <= r["w"] <= 220 and r["x"] >= 0 and r["right"] <= width for r in gallery_rects), (width, gallery_rects)
        assert all(a["right"] <= b["x"] for a,b in zip(gallery_rects,gallery_rects[1:])), (width,gallery_rects)
        if width <= 620:
            assert max(r["w"] for r in gallery_rects) <= width / 3, (width,gallery_rects)
        assert js("return document.querySelectorAll('[data-screen-preview]').length") == 4
        driver.find_element(By.CSS_SELECTOR, ".hero-screen-link").click()
        wait.until(lambda _: js("return document.querySelector('#screen-dialog').open"))
        assert "долговая книга" in js("return document.querySelector('#screen-dialog-image').alt").lower()
        assert js("return document.querySelector('#screen-dialog-position').textContent") == "Экран 1 из 3"
        driver.find_element(By.ID, "screen-next").click()
        assert js("return document.querySelector('#screen-dialog-position').textContent") == "Экран 2 из 3"
        assert js("return document.querySelector('#screen-dialog-image').src.endsWith('/android-statistics.webp')")
        driver.switch_to.active_element.send_keys(Keys.ARROW_RIGHT)
        assert js("return document.querySelector('#screen-dialog-position').textContent") == "Экран 3 из 3"
        driver.find_element(By.ID, "screen-next").click()
        assert js("return document.querySelector('#screen-dialog-position').textContent") == "Экран 1 из 3"
        driver.find_element(By.ID, "screen-prev").click()
        assert js("return document.querySelector('#screen-dialog-position').textContent") == "Экран 3 из 3"
        driver.switch_to.active_element.send_keys(Keys.ESCAPE)
        wait.until(lambda _: not js("return document.querySelector('#screen-dialog').open"))
        wait.until(lambda _: js("return document.activeElement === document.querySelector('.hero-screen-link')"))
        driver.find_element(By.CSS_SELECTOR, ".android-gallery-grid a[data-screen-preview]").click()
        wait.until(lambda _: js("return document.querySelector('#screen-dialog').open"))
        assert "Долговая книга" in js("return document.querySelector('#screen-dialog-caption').textContent")
        assert "Общий остаток" in js("return document.querySelector('#screen-dialog-caption').textContent")
        driver.find_element(By.CSS_SELECTOR, ".screen-dialog-close").click()
        wait.until(lambda _: not js("return document.querySelector('#screen-dialog').open"))
        if width <= 620:
            third_preview = driver.find_elements(By.CSS_SELECTOR, ".android-gallery-grid a[data-screen-preview]")[2]
            driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})", third_preview)
            third_preview.click()
            wait.until(lambda _: js("return document.querySelector('#screen-dialog').open"))
            assert js("return document.querySelector('#screen-dialog-position').textContent") == "Экран 3 из 3"
            driver.find_element(By.CSS_SELECTOR, ".screen-dialog-close").click()
            wait.until(lambda _: not js("return document.querySelector('#screen-dialog').open"))
        assert js("return document.documentElement.scrollWidth <= innerWidth")
        assert driver.find_element(By.CSS_SELECTOR, ".preview-note").is_displayed()
        assert len(driver.find_elements(By.CSS_SELECTOR, ".work-summary")) == 0
        assert js("return document.querySelector('.demo-boundary-grid article:first-child a').pathname") == "/raschet/"
        assert js("return document.querySelector('.demo-boundary-grid article:last-child a.primary-button').pathname") == "/contact/"
        assert js("""return [...document.querySelectorAll('.product-actions a.hero-secondary, .demo-boundary-grid article:last-child a.primary-button')].every(a=>{
            const u=new URL(a.href);
            return u.pathname==='/contact/'&&u.searchParams.get('topic')==='raschet'&&u.searchParams.get('purpose')==='first'&&u.hash==='#request';
        })""")
        assert not js("return !!document.querySelector('.product-next')")
        assert js("return document.querySelector('#next-title').closest('.demo-boundary') !== null")
        js("""document.querySelector('.faq-list summary').click()""")
        assert js("""return document.querySelector('.faq-list details').open""")
        assert js("return [...document.querySelectorAll('#main-nav a')].map(a=>a.pathname)") == EXPECTED_NAVIGATION
        assert js("return document.querySelector('#main-nav [aria-current=location]').pathname") == "/projects/"
        assert js("return [...document.querySelectorAll('.product-section-nav a')].map(a=>a.hash)") == ["#possibilities-title", "#android-features-title", "#gallery-title", "#next-title", "#subscription-title", "#faq-title"]
        assert js("return document.querySelectorAll('.demo-boundary-grid article').length") == 2
        assert js("""return [...document.querySelectorAll('.product-section-nav a')].map(a=>document.querySelector(a.hash).getBoundingClientRect().top).every((y,i,ys)=>i===0||y>ys[i-1])"""), "Product navigation must follow content order"
        assert js("""const rows=[...document.querySelectorAll('.ledger-example [data-example-amount]')];return rows.length===3&&Number(rows[0].dataset.exampleAmount)-Number(rows[1].dataset.exampleAmount)===Number(rows[2].dataset.exampleAmount)&&rows[2].textContent==='1 000 ₽'"""), "Illustrative ledger arithmetic"
        assert js("return document.querySelector('.ledger-example').innerText.includes('Вымышленные данные')")
        assert js("return document.querySelector('.ledger-example').innerText.includes('не данные из приложения')")
        assert js("""const guide=getComputedStyle(document.querySelector('.guided-demo')), example=getComputedStyle(document.querySelector('.ledger-example'));
            return guide.backgroundColor===example.backgroundColor&&guide.borderRightColor===example.borderRightColor&&
              guide.borderRightWidth===example.borderRightWidth&&guide.borderInlineStartColor===example.borderTopColor;""")
        assert js("""return [...document.querySelectorAll('.scenario-grid a')].every(a=>{const u=new URL(a.href),r=a.getBoundingClientRect();return u.pathname==='/raschet/'&&u.searchParams.get('demo')==='1'&&r.height>=44&&r.left>=0&&r.right<=innerWidth})""")
        assert js("""const table=document.querySelector('.product-comparison');return table.tHead.rows[0].cells.length===3&&table.tBodies[0].rows.length===5&&[...table.tBodies[0].rows].every(row=>row.cells.length===3&&row.cells[0].scope==='row')""")
        assert js("""const table=document.querySelector('.product-comparison');return [...table.querySelectorAll('th,td')].every(cell=>{const r=cell.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1&&cell.scrollWidth<=cell.clientWidth+1})"""), "Comparison must fit every viewport"
        assert js("return document.querySelector('.product-release-route a').pathname") == "/releases/"
        gallery_link = driver.find_element(By.CSS_SELECTOR, '.product-section-nav a[href="#gallery-title"]')
        driver.execute_script("arguments[0].scrollIntoView({block:'start',behavior:'instant'})", gallery_link)
        assert driver.execute_script("""const a=arguments[0],r=a.getBoundingClientRect(),h=document.querySelector('.ventry-header').getBoundingClientRect();return r.top>=h.bottom && a.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))""", gallery_link)
        gallery_link.click()
        wait.until(lambda _: js("return location.hash") == "#gallery-title")
        wait.until(lambda _: js("const h=document.querySelector('#gallery-title').getBoundingClientRect();return h.top >= 72 && h.top < innerHeight"))
        js("window.scrollTo(0,0)")
        if width <= 930:
            driver.find_element(By.CSS_SELECTOR, ".ventry-menu-toggle").click()
            assert js("""return document.querySelector('#main-nav').classList.contains('is-open')""")
            driver.switch_to.active_element.send_keys(Keys.ESCAPE)
            assert not js("""return document.querySelector('#main-nav').classList.contains('is-open')""")
        if width in (390, 1440):
            capture(f"ui-{label}-raschet.png")
            js("document.querySelector('.android-gallery').scrollIntoView({block: 'start', behavior: 'instant'})")
            capture(f"ui-{label}-android-gallery.png")
            js("document.querySelector('#possibilities-title').scrollIntoView({block:'start',behavior:'instant'})")
            capture(f"ui-{label}-product-story.png")
            js("document.querySelector('.scenario-heading').scrollIntoView({block:'start',behavior:'instant'})")
            capture(f"ui-{label}-product-scenarios.png")
            js("document.querySelector('.guided-demo').scrollIntoView({block:'center',behavior:'instant'})")
            capture(f"ui-{label}-product-guided-demo.png")
            js("document.querySelector('.product-comparison').scrollIntoView({block:'start',behavior:'instant'})")
            capture(f"ui-{label}-product-comparison.png")
            js("window.scrollTo({top:0,behavior:'instant'})")

        for route, headings in (
            ("/legal/", ["legal-status", "legal-contact", "legal-service", "legal-data"]),
            ("/privacy/", ["privacy-owner", "privacy-scope", "privacy-data", "privacy-grounds", "privacy-services", "privacy-retention", "privacy-rights", "privacy-protection"]),
        ):
            record = load(route, width, height)
            assert js("return [...document.querySelectorAll('#main-nav a')].map(a=>a.pathname)") == EXPECTED_NAVIGATION
            links = js("""return [...document.querySelectorAll('.document-toc a')].map(a=>a.getAttribute('href').slice(1))""")
            assert links == headings, (route, links)
            first = driver.find_element(By.CSS_SELECTOR, ".document-toc a")
            driver.execute_script("arguments[0].scrollIntoView({block:'start',behavior:'instant'})", first)
            assert driver.execute_script("return arguments[0].getBoundingClientRect().top >= document.querySelector('.ventry-header').getBoundingClientRect().bottom", first)
            first.click()
            assert js("return location.hash") == "#" + headings[0]
            wait.until(lambda _: js("const h=document.getElementById(location.hash.slice(1)).getBoundingClientRect();return h.top >= 72 && h.top < innerHeight"))
            assert js("""return document.querySelector('h1').innerText.length>10""")
            if width in (390, 1440):
                js("window.scrollTo(0,0)")
                capture(f"ui-{label}-{route.strip('/')}.png")

        for route in ("/releases/", "/docs/", "/support/", "/status/"):
            resource = load(route, width, height)
            assert js("return [...document.querySelectorAll('#main-nav a')].map(a=>a.pathname)") == EXPECTED_NAVIGATION
            assert not js("return !!document.querySelector('.resource-tabs')")
            current = "/projects/" if route == "/releases/" else "/support/"
            state = "page" if route == "/support/" else "location"
            assert js("return document.querySelector('#main-nav [aria-current="+state+"]').pathname") == current
            assert driver.find_element(By.CSS_SELECTOR,"header .header-search").is_displayed()
            if route == "/releases/":
                assert js("return document.querySelectorAll('.release-entry a').length") == 0
                candidate = json.loads((Path(__file__).resolve().parents[1] / "data/projects.json").read_text(encoding="utf-8"))[0]["review"]["signed_candidate"]
                assert js("return document.querySelector('#signed-candidate h3').textContent") == candidate["version"]
                assert js("return [...document.querySelectorAll('#signed-candidate li')].map(li=>li.textContent)") == candidate["changes"]
                assert js("return document.querySelector('#signed-candidate time').dateTime") == candidate["verified_on"]
                assert js("return !document.querySelector('#signed-candidate .release-entry')")
                assert js("return document.querySelector('#signed-candidate').getBoundingClientRect().right<=innerWidth")
                assert js("return !document.body.innerText.toLowerCase().includes('github')")
                root = Path(__file__).resolve().parents[1]
                snapshot = json.loads((root / "data/raschet-releases.json").read_text(encoding="utf-8"))
                notes = json.loads((root / "data/raschet-release-notes.json").read_text(encoding="utf-8"))
                expected = []
                for item in snapshot:
                    note = notes.get(item["tag"])
                    expected.append({
                        "title": note["title"] if note else "Расчёт " + item["tag"].removeprefix("raschet-v"),
                        "date": item["published_at"],
                        "kind": "Предварительный релиз" if item["prerelease"] else "Опубликованный релиз",
                        "changes": note["changes"] if note else [],
                        "pending": note is None,
                    })
                actual = js("""return [...document.querySelectorAll('.release-entry')].map(card=>({
                    title:card.querySelector('h3').textContent.trim(),
                    date:card.querySelector('time').dateTime,
                    kind:card.querySelector('.release-kind').textContent.trim(),
                    changes:[...card.querySelectorAll('.release-changes li')].map(li=>li.textContent.trim()),
                    pending:!!card.querySelector('.release-notes-pending')
                }))""")
                assert actual == expected, (actual, expected)
                assert js("return document.querySelector('.release-list').innerText.length > 10")
            elif route == "/docs/":
                assert js("return document.querySelectorAll('.guide-steps li').length") == 4
                assert js("return document.querySelectorAll('[data-knowledge-item]').length") == 5
                assert driver.find_element(By.ID, "docs-search").is_displayed()
                assert js("return !!(document.querySelector('#docs-controls').compareDocumentPosition(document.querySelector('.knowledge-index')) & Node.DOCUMENT_POSITION_FOLLOWING)")
                assert js("return document.querySelector('#backup').textContent.includes('копии')")
            elif route == "/support/":
                assert js("return document.querySelectorAll('.resource-route-grid article').length") == 3
                assert js("return !!(document.querySelector('#support-faq').compareDocumentPosition(document.querySelector('#support-routes')) & Node.DOCUMENT_POSITION_FOLLOWING)")
                faq = driver.find_element(By.CSS_SELECTOR, ".resource-faq summary")
                driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})", faq)
                faq.click()
                assert js("return document.querySelector('.resource-faq details').open")
            else:
                wait.until(lambda _: js("return document.querySelectorAll('.availability-state[data-state=available]').length") == 3)
                assert js("return !document.querySelector('#availability-refresh').disabled")
            if width in (390,1440):
                js("window.scrollTo(0,0)")
                capture(f"ui-{label}-{route.strip('/')}.png")

        load("/explore/", width, height)
        assert js("return [...document.querySelectorAll('#main-nav a')].map(a=>a.pathname)") == EXPECTED_NAVIGATION
        assert js("return document.querySelectorAll('.directory-entry').length") == 27
        assert js("return document.querySelectorAll('.ventry-footer-group').length") == 3
        assert driver.find_element(By.ID, "directory-search").is_displayed()
        assert driver.find_element(By.CSS_SELECTOR,'header .header-search[aria-current="page"]').is_displayed()
        if width in (390,1440):
            capture(f"ui-{label}-explore.png")
        report[label] = {"home": page, "product": product}

    # Compare actual rendered shared-component geometry and styles at the same viewport.
    corporate_routes = ("/", "/about/", "/approach/", "/projects/", "/contact/",
                        "/projects/raschet/", "/legal/", "/privacy/", "/releases/",
                        "/docs/", "/support/", "/status/", "/explore/")
    for width, height in ((320,760), (360,800), (390,844), (430,900), (768,1000), (900,600), (1024,768), (1440,900), (1920,1080)):
        baseline = None
        footer_baseline = None
        skip_baseline = None
        primary_baseline = None
        secondary_baseline = None
        field_baseline = None
        intro_baseline = None
        design_signatures = {}
        for route in corporate_routes:
            load(route, width, height)
            assert js("return document.querySelectorAll('.ventry-header').length") == 1
            assert js("return document.querySelectorAll('#main-nav').length") == 1
            # Same computed button/field tokens on all corporate pages, independent of layout width.
            # Keep pointer off controls so hover state cannot pollute the default signature.
            driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type":"mouseMoved","x":0,"y":0})
            signature_controls = js("""return {
              primary:[...document.querySelectorAll('main .hero-primary,main .primary-button')].filter(e=>e.getBoundingClientRect().width>0).map(e=>{
                const c=getComputedStyle(e),r=e.getBoundingClientRect();
                return {bg:c.backgroundColor,color:c.color,radius:c.borderRadius,minHeight:c.minHeight,font:c.fontFamily,size:c.fontSize,weight:c.fontWeight,line:c.lineHeight,h:Math.round(r.height)};
              }),
              secondary:[...document.querySelectorAll('main .hero-secondary')].filter(e=>e.getBoundingClientRect().width>0).map(e=>{
                const c=getComputedStyle(e),r=e.getBoundingClientRect();
                return {bg:c.backgroundColor,color:c.color,border:c.borderTopColor,radius:c.borderRadius,minHeight:c.minHeight,font:c.fontFamily,size:c.fontSize,weight:c.fontWeight,line:c.lineHeight,h:Math.round(r.height)};
              }),
              fields:[...document.querySelectorAll('.knowledge-search-row input,#request-topic,#request-purpose,#request-device,#request-android,#request-version')].filter(e=>e.getBoundingClientRect().width>0).map(e=>{
                const c=getComputedStyle(e);return {bg:c.backgroundColor,color:c.color,border:c.borderTopColor,radius:c.borderRadius,minHeight:c.minHeight,size:c.fontSize};
              })
            }""")
            for item in signature_controls["primary"]:
                height_actual = item.pop("h")
                assert height_actual >= 44, (width,route,item,height_actual)
                if primary_baseline is None:
                    primary_baseline = item
                assert item == primary_baseline, (width,route,item,primary_baseline)
                assert item == {"bg":"rgb(241, 240, 232)","color":"rgb(20, 51, 35)","radius":"6px","minHeight":"46px","font":'"Golos Text", system-ui, sans-serif',"size":"14px","weight":"600","line":"19.6px"}, (width,route,item,"accepted V-11 primary baseline")
            for item in signature_controls["secondary"]:
                height_actual = item.pop("h")
                assert height_actual >= 46, (width,route,item,height_actual)
                if secondary_baseline is None:
                    secondary_baseline = item
                assert item == secondary_baseline, (width,route,item,secondary_baseline)
                assert item == {"bg":"rgba(0, 0, 0, 0)","color":"rgb(238, 242, 233)","border":"rgb(85, 118, 98)","radius":"6px","minHeight":"46px","font":'"Golos Text", system-ui, sans-serif',"size":"14px","weight":"600","line":"19.6px"}, (width,route,item,"shared secondary action")
            for item in signature_controls["fields"]:
                if field_baseline is None:
                    field_baseline = item
                assert item == field_baseline, (width,route,item,field_baseline)
                assert item == {"bg":"rgb(5, 9, 7)","color":"rgb(238, 242, 233)","border":"rgb(85, 118, 98)","radius":"6px","minHeight":"48px","size":"16px"}, (width,route,item,"accepted V-11 field baseline")
            if route not in ("/", "/projects/raschet/"):
                intro = js("""const block=document.querySelector('.section-page #main > .frame,.document-page .legal-intro,.resource-heading');
                    const title=block.querySelector('h1'),r=block.getBoundingClientRect(),t=title.getBoundingClientRect(),c=getComputedStyle(title);
                    return {x:Math.round(r.x),w:Math.round(r.width),
                        top:Math.round(r.top+parseFloat(getComputedStyle(block).paddingTop)-document.querySelector('.ventry-header').getBoundingClientRect().bottom),
                        titleInset:Math.round(t.left-r.left), font:c.fontFamily,size:c.fontSize,line:c.lineHeight,
                        weight:c.fontWeight,tracking:c.letterSpacing,color:c.color};""")
                if intro_baseline is None:
                    intro_baseline = intro
                assert intro == intro_baseline, (width,route,intro,intro_baseline)
                assert intro["titleInset"] == 0 and intro["weight"] == "400", (width,route,intro)
                design_signatures[route] = {"intro": intro, **signature_controls}
            if route == "/contact/":
                assert js("""const e=document.querySelector('#request-message'),c=getComputedStyle(e);return c.backgroundColor==='rgb(5, 9, 7)'&&c.color==='rgb(238, 242, 233)'&&c.borderRadius==='6px'&&c.fontSize==='16px'&&parseFloat(c.minHeight)>=112""")
            design_signatures.setdefault(route, signature_controls)
            if width <= 930:
                driver.find_element(By.CSS_SELECTOR, ".ventry-menu-toggle").click()
                assert js("return document.querySelector('.ventry-menu-toggle').getAttribute('aria-expanded')") == "true"
            signature = js("""return ['.ventry-header','.ventry-header-brand','.header-search','.ventry-menu-toggle','#main-nav','#main-nav a'].map(s=>{
                const e=document.querySelector(s),r=e.getBoundingClientRect(),c=getComputedStyle(e);
                return {x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height),
                    font:c.fontFamily,size:c.fontSize,bg:c.backgroundColor,radius:c.borderRadius,
                    display:c.display,padding:c.padding,gap:c.gap};
            })""")
            if baseline is None:
                baseline = signature
            assert signature == baseline, (width,route,signature,baseline)
            if width == 390 and route in ("/","/releases/","/projects/raschet/"):
                capture("shared-header-" + (route.strip("/").replace("/","-") or "home") + ".png")
            if width <= 930:
                driver.switch_to.active_element.send_keys(Keys.ESCAPE)
                assert js("return !document.querySelector('#main-nav').classList.contains('is-open') && document.activeElement===document.querySelector('.ventry-menu-toggle')")
            footer_signature = js("""return ['.ventry-footer','.ventry-footer-grid','.ventry-footer-brand','.ventry-footer-group h2','.ventry-footer-group a'].map(s=>{
                const e=document.querySelector(s),r=e.getBoundingClientRect(),c=getComputedStyle(e);
                return {x:Math.round(r.x),w:Math.round(r.width),h:Math.round(r.height),font:c.fontFamily,
                    size:c.fontSize,bg:c.backgroundColor,padding:c.padding,gap:c.gap,marginTop:c.marginTop};
            })""")
            if footer_baseline is None:
                footer_baseline = footer_signature
            assert footer_signature == footer_baseline, (width,route,footer_signature,footer_baseline)
            skip = driver.find_element(By.CSS_SELECTOR, ".ventry-skip")
            assert js("return document.querySelector('.ventry-skip').getBoundingClientRect().bottom <= 0"), (width,route,"skip not hidden")
            js("document.querySelector('.ventry-skip').focus()")
            wait.until(lambda _: js("""const e=document.querySelector('.ventry-skip');
                return document.activeElement===e && Math.round(e.getBoundingClientRect().top)===12 &&
                    getComputedStyle(e).transitionDuration.split(',').every(t=>parseFloat(t)===0)"""))
            skip_signature = js("""const e=document.querySelector('.ventry-skip'),r=e.getBoundingClientRect(),c=getComputedStyle(e);
                return {x:Math.round(r.x),y:Math.round(r.y),w:Math.round(r.width),h:Math.round(r.height),
                    font:c.fontFamily,bg:c.backgroundColor,radius:c.borderRadius};""")
            if skip_baseline is None:
                skip_baseline = skip_signature
            assert skip_signature == skip_baseline, (width,route,skip_signature,skip_baseline)
            skip.send_keys(Keys.ENTER)
            wait.until(lambda _: js("return location.hash==='#main' && document.activeElement===document.querySelector('#main')"))
            assert js("return document.querySelector('.ventry-skip').getBoundingClientRect().bottom <= 0"), (width,route,"skip still visible")
        report[str(width)]["design_tokens"] = design_signatures
    report["shared_action_and_field_tokens"] = "PASS"
    report["shared_informational_page_intro"] = "PASS"
    report["shared_header_cross_page"] = "PASS"
    report["shared_footer_and_skip_cross_page"] = "PASS"

    # Test real computed hover/focus states, not token names or screenshots alone.
    for width,height in ((390,844),(1440,900)):
        for route,selector,hover in (("/",".hero-primary","rgb(206, 229, 204)"),
                                     ("/projects/raschet/",".primary-button","rgb(206, 229, 204)"),
                                     ("/",".hero-secondary","rgb(20, 39, 28)"),
                                     ("/projects/raschet/",".hero-secondary","rgb(20, 39, 28)"),
                                     ("/contact/","#request-mail","rgb(206, 229, 204)")):
            load(route,width,height)
            action=driver.find_element(By.CSS_SELECTOR,selector)
            driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})",action)
            point=driver.execute_script("const r=arguments[0].getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}",action)
            if width > 800:
                driver.execute_cdp_cmd("Input.dispatchMouseEvent",{"type":"mouseMoved",**point})
                assert driver.execute_script("return getComputedStyle(arguments[0]).backgroundColor===arguments[1]",action,hover), (width,route,selector,"hover paint")
            driver.execute_cdp_cmd("Input.dispatchMouseEvent",{"type":"mouseMoved","x":0,"y":0})
            # Tab establishes keyboard modality, then target receives focus without an action.
            driver.switch_to.active_element.send_keys(Keys.TAB)
            driver.execute_script("arguments[0].focus()",action)
            assert driver.execute_script("const c=getComputedStyle(arguments[0]);return arguments[0].matches(':focus-visible')&&c.outlineStyle==='solid'&&c.outlineWidth==='2px'&&c.outlineColor==='rgb(197, 225, 162)'",action), (width,route,"keyboard focus")
        load("/contact/",width,height)
        field=driver.find_element(By.ID,"request-message")
        driver.execute_script("arguments[0].focus()",field)
        assert driver.execute_script("const c=getComputedStyle(arguments[0]);return c.outlineWidth==='2px'&&c.outlineStyle==='solid'&&c.outlineOffset==='2px'",field), (width,"textarea focus")
        capture(f"design-{width}-contact-focus.png")
    report["shared_control_states"] = "PASS"

    # The demo has its own app visual language but shares touch/focus contracts.
    for width,height in ((320,760),(360,800),(390,844),(430,900),(768,1000),(900,600),(1024,768),(1440,900),(1920,1080)):
        driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width":width,"height":height,"deviceScaleFactor":1,"mobile":width<800})
        driver.get(BASE+"/raschet/?demo=1")
        wait.until(lambda _: js("return location.hash")== "#book")
        driver.execute_async_script("const cb=arguments[0];document.fonts.ready.then(()=>cb(true))")
        assert js("return document.documentElement.scrollWidth <= innerWidth"), (width,"demo overflow")
        if width <= 700:
            header_geometry = js("""return ['#today','#mode-label','#tablet-mode','#switch-mode'].map(s=>{
              const r=document.querySelector(s).getBoundingClientRect();
              return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,bottom:r.bottom};
            })""")
            date,badge,size,reset=header_geometry
            assert date["right"] <= badge["x"]+1 and size["right"] <= reset["x"]+1, (width,header_geometry)
            assert max(date["bottom"],badge["bottom"]) <= min(size["y"],reset["y"])+1, (width,header_geometry)
            assert min(size["h"],reset["h"]) >= 44 and abs(size["y"]-reset["y"]) <= 1, (width,header_geometry)
        capture(f"design-{width}-demo.png")
        if width in (390,1440):
            # Always use Tuesday of a completed week. Today's week may start with
            # the selected Monday and contain only disabled future dates.
            click_visible("calendar-prev")
            week=driver.find_elements(By.CSS_SELECTOR,"#week-grid .week-day")
            assert len(week)==7 and all(day.is_enabled() for day in week)
            preceding_day=week[0].get_attribute("data-day")
            selected_day=week[1].get_attribute("data-day")
            driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})",week[1])
            wait.until(lambda _: driver.execute_script("const e=arguments[0],r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))",week[1]))
            week[1].click()
            selected=driver.find_element(By.CSS_SELECTOR,f'#week-grid .week-day[data-day="{selected_day}"][aria-pressed="true"]')
            assert selected.is_enabled()
            assert driver.execute_script("return document.activeElement===arguments[0]",selected)
            assert driver.execute_script("return getComputedStyle(arguments[0]).transitionDuration.split(',').every(t=>parseFloat(t)===0)",selected), (width,"reduced motion must not create transitions")
            # Real reverse/forward keyboard traversal through the enabled Monday.
            ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.TAB).key_up(Keys.SHIFT).perform()
            wait.until(lambda _: js("return document.activeElement.dataset.day") == preceding_day)
            ActionChains(driver).send_keys(Keys.TAB).perform()
            wait.until(lambda _: driver.execute_script("return document.activeElement===arguments[0]",selected))
            signature=driver.execute_script("""const e=arguments[0],c=getComputedStyle(e);
              return {active:document.activeElement===e,visible:e.matches(':focus-visible'),style:c.outlineStyle,width:c.outlineWidth,color:c.outlineColor,offset:c.outlineOffset}""",selected)
            expected_focus = {"active":True,"visible":True,"style":"solid","width":"3px","color":"rgb(227, 213, 189)","offset":"3px"}
            if signature != expected_focus:
                evidence=driver.execute_script("""const e=arguments[0],c=getComputedStyle(e),matches=[];
                  function visit(rules){for(const rule of rules){if(rule.selectorText&&rule.style&&rule.style.cssText.includes('outline')&&e.matches(rule.selectorText))matches.push([rule.selectorText,rule.style.cssText]);else if(rule.cssRules&&(!rule.conditionText||matchMedia(rule.conditionText).matches))visit(rule.cssRules);}}
                  for(const sheet of document.styleSheets)visit(sheet.cssRules);
                  return {html:e.outerHTML,rootClass:document.documentElement.className,transition:c.transitionDuration,vars:['--ventry-native-action-focus-width','--ventry-focus','--ventry-focus-offset'].map(k=>[k,c.getPropertyValue(k)]),matches};""",selected)
                capture(f"design-{width}-demo-selected-date-failure.png")
                raise AssertionError((width,"selected date keyboard focus",signature,evidence))
            capture(f"design-{width}-demo-selected-date-focus.png")
            # Move focus away: selected-state border must not masquerade as keyboard focus.
            # The selected date may be the last enabled day; reverse traversal has a preceding control.
            ActionChains(driver).key_down(Keys.SHIFT).send_keys(Keys.TAB).key_up(Keys.SHIFT).perform()
            wait.until(lambda _: driver.execute_script("return document.activeElement!==arguments[0]",selected))
            blur_signature=driver.execute_script("""const e=arguments[0],c=getComputedStyle(e);
              return {active:document.activeElement===e,focused:e.matches(':focus'),width:c.outlineWidth,style:c.outlineStyle,pressed:e.getAttribute('aria-pressed'),next:document.activeElement.outerHTML.slice(0,200)}""",selected)
            # Chromium can retain a computed outline-width even when outline-style is none.
            # The rendering contract is no visible outline, preserved selection, and actual focus departure.
            assert not blur_signature["active"] and not blur_signature["focused"] and (blur_signature["style"]=="none" or blur_signature["width"]=="0px") and blur_signature["pressed"]=="true", (width,"selected date blur",blur_signature)
            assert js("return document.activeElement.dataset.day") == preceding_day
            assert js("""const e=document.activeElement,c=getComputedStyle(e);return e.matches('#week-grid .calendar-day:focus-visible')&&c.outlineStyle==='solid'&&c.outlineWidth==='3px'&&c.outlineColor==='rgb(227, 213, 189)'"""), (width,"adjacent date keyboard focus")
            # Programmatic restoration after changing dates also remains visible.
            driver.execute_script("arguments[0].focus()",selected)
            assert driver.execute_script("const c=getComputedStyle(arguments[0]);return document.activeElement===arguments[0]&&c.outlineWidth==='3px'&&c.outlineStyle==='solid'",selected)
    report["demo_header_geometry"] = "PASS"
    report["demo_selected_date_focus"] = "PASS"

    # Full workspace theme and form contract, sampled at phone and desktop density.
    for width,height in ((390,844),(1440,900)):
        driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width":width,"height":height,"deviceScaleFactor":1,"mobile":width<800})
        driver.get(BASE+"/raschet/?demo=1")
        wait.until(lambda _: js("return location.hash==='#book'"))
        palette=js("""const c=getComputedStyle(document.documentElement);return Object.fromEntries(['background','surface','elevated','line','text','muted','primary','on-primary','warning','error','selected'].map(key=>[key,c.getPropertyValue('--ventry-'+key).trim()]))""")
        assert palette=={"background":"#101113","surface":"#191a1d","elevated":"#24262a","line":"#45474d","text":"#f2f1ee","muted":"#b0b2b8","primary":"#e3d5bd","on-primary":"#191715","warning":"#e9b66f","error":"#ffa5a5","selected":"#343237"}, (width,palette)
        check_field = """const e=arguments[0],c=getComputedStyle(e);return {background:c.backgroundColor,color:c.color,border:c.borderTopColor,radius:c.borderRadius,height:c.minHeight}"""
        expected_field={"background":"rgb(16, 17, 19)","color":"rgb(242, 241, 238)","border":"rgb(69, 71, 77)","radius":"10px","height":"48px"}
        click_visible("quick-debt")
        assert js("return document.querySelector('#quick-dialog').open")
        assert driver.execute_script(check_field,driver.find_element(By.ID,"quick-client")) == expected_field
        click_visible("quick-continue")
        assert js("return document.querySelector('#entry-dialog').open")
        assert driver.execute_script(check_field,driver.find_element(By.CSS_SELECTOR,'#entry-form [name=amount]')) == expected_field
        capture(f"design-{width}-demo-entry-field.png")
        driver.switch_to.active_element.send_keys(Keys.ESCAPE)
        wait.until(lambda _: not js("return document.querySelector('#entry-dialog').open"))
        for view,selector in (("history","#history-client"),("statistics","#stats-period"),("collections","#collection-mode")):
            driver.get(BASE+"/raschet/?demo=1#"+view)
            wait.until(lambda _: js("return !document.querySelector('#view-"+view+"').hidden"))
            field=driver.find_element(By.CSS_SELECTOR,selector)
            actual=driver.execute_script(check_field,field)
            assert actual==expected_field,(width,view,actual)
            assert js("return document.documentElement.scrollWidth <= innerWidth"),(width,view,"overflow")
        driver.get(BASE+"/raschet/?demo=1")
        wait.until(lambda _: js("return location.hash==='#book'"))
        driver.execute_cdp_cmd("Emulation.setEmulatedMedia",{"media":"print","features":[{"name":"prefers-reduced-motion","value":"reduce"}]})
        assert js("return getComputedStyle(document.documentElement).getPropertyValue('--paper').trim()")== "white"
        driver.execute_cdp_cmd("Emulation.setEmulatedMedia",{"media":"screen","features":[{"name":"prefers-reduced-motion","value":"reduce"}]})
    report["demo_theme_and_fields"] = "PASS"

    load("/", 390, 844)
    driver.find_element(By.CSS_SELECTOR, ".opening-actions a.hero-secondary").click()
    wait.until(lambda _: js("return location.pathname==='/contact/' && location.hash==='#request' && !document.querySelector('#request-controls').hidden"))
    load("/", 390, 844)
    menu = driver.find_element(By.CSS_SELECTOR, ".ventry-menu-toggle")
    menu.click()
    menu.send_keys(Keys.ESCAPE)
    assert js("return !document.querySelector('#main-nav').classList.contains('is-open') && document.activeElement === document.querySelector('.ventry-menu-toggle')")
    open_home_section("about", 390)
    open_home_section("projects", 390)
    driver.back()
    wait.until(lambda _: js("return location.pathname") == "/about/")
    driver.forward()
    wait.until(lambda _: js("return location.pathname") == "/projects/")

    driver.get(BASE + "/?direct=1#about")
    wait.until(lambda _: js("""const top = document.querySelector('#about h2').getBoundingClientRect().top;
      return top >= 65 && top < innerHeight;"""))
    open_home_section("contact", 390)
    driver.execute_cdp_cmd("Browser.grantPermissions", {"origin": BASE, "permissions": ["clipboardSanitizedWrite"]})
    copy = driver.find_element(By.CSS_SELECTOR, "[data-copy-email]")
    assert copy.accessible_name.startswith("Копировать")
    copy.click()
    wait.until(lambda _: js("return document.querySelector('#copy-email-status').textContent") == "Адрес скопирован")
    js("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
    copy.click()
    wait.until(lambda _: "вручную" in js("return document.querySelector('#copy-email-status').textContent"))
    assert js("return window.getSelection().toString()") == "ventrybusinesswork@gmail.com"

    load("/contact/?topic=support#request", 390, 844)
    assert js("return document.querySelector('#request-topic').value") == "support"
    stored_before_draft = js("return [Object.entries(localStorage), Object.entries(sessionStorage)]")
    js("performance.clearResourceTimings()")
    js("document.querySelector('#request-message').value='Проверка & ? #';document.querySelector('#request-message').dispatchEvent(new Event('input'))")
    assert js("""const href=document.querySelector('#request-mail').getAttribute('href');const query=new URLSearchParams(href.split('?')[1]);return query.get('body')==='Проверка & ? #' && query.get('subject')==='Ventry: вопрос или ошибка'""")
    assert js("return document.querySelector('#request-limit').textContent") == "14 / 800 символов"
    js("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
    click_visible("request-copy")
    wait.until(lambda _: js("return !document.querySelector('#request-fallback').hidden"))
    assert "Проверка & ? #" in js("return document.querySelector('#request-text').value")
    js("document.querySelector('#request-topic').value='partner';document.querySelector('#request-topic').dispatchEvent(new Event('change'))")
    assert js("return document.querySelector('#request-fallback').hidden")
    assert js("return document.querySelector('#request-message').value") == "Проверка & ? #"
    assert js("return [Object.entries(localStorage), Object.entries(sessionStorage)]") == stored_before_draft
    assert js("""return performance.getEntriesByType('resource').filter(entry =>
        ['fetch', 'xmlhttprequest', 'beacon'].includes(entry.initiatorType)).map(entry => entry.name)""") == []
    driver.refresh()
    assert js("return document.querySelector('#request-message').value") == ""
    click_visible("request-privacy")
    wait.until(lambda _: js("return location.pathname + location.hash") == "/privacy/#privacy-data")
    assert driver.find_element(By.ID, "privacy-data").is_displayed()
    report["local_email_draft"] = "PASS"
    load("/contact/?topic=support&issue=update&message=SECRET#request",390,844)
    assert "Точный текст ошибки" in js("return document.querySelector('#request-message').value")
    assert "SECRET" not in js("return document.querySelector('#request-message').value")
    assert js("return document.querySelector('#request-preview').getAttribute('aria-expanded')==='false'")
    click_visible("request-preview")
    assert js("return !document.querySelector('#request-fallback').hidden && document.querySelector('#request-preview').getAttribute('aria-expanded')==='true'")
    assert "Точный текст ошибки" in js("return document.querySelector('#request-text').value")
    js("const m=document.querySelector('#request-message');m.value='Проверка';m.dispatchEvent(new Event('input'))")
    assert js("return document.querySelector('#request-fallback').hidden")
    assert js("return document.querySelector('#request-text').value")==""
    assert js("return document.querySelector('#request-preview').getAttribute('aria-expanded')==='false'")
    report["diagnostic_template_and_preview"]="PASS"
    # Optional device information is included only for product/support drafts.
    load("/contact/?topic=support#request", 390, 844)
    for field, value in (("request-device", "Test & model"), ("request-android", "15"), ("request-version", "0.29")):
        driver.find_element(By.ID, field).send_keys(value)
    assert js("""const q=new URLSearchParams(document.querySelector('#request-mail').getAttribute('href').split('?')[1]);return q.get('body')==='Модель: Test & model\\r\\nAndroid: 15\\r\\nВерсия приложения: 0.29'""")
    js("document.querySelector('#request-topic').value='partner';document.querySelector('#request-topic').dispatchEvent(new Event('change'))")
    assert js("return document.querySelector('#request-context').hidden")
    assert js("""return new URLSearchParams(document.querySelector('#request-mail').getAttribute('href').split('?')[1]).get('body')===''""")
    driver.refresh()
    assert js("return document.querySelector('#request-device').value") == ""
    report["structured_local_draft"] = "PASS"
    load("/contact/?topic=raschet#request",390,844)
    assert js("return !document.querySelector(\'#request-purpose-group\').hidden")
    js("document.querySelector(\'#request-purpose\').value=\'update\';document.querySelector(\'#request-purpose\').dispatchEvent(new Event(\'change\'))")
    assert js("""return new URLSearchParams(document.querySelector(\'#request-mail\').getAttribute(\'href\').split(\'?\')[1]).get(\'body\')===\'Цель обращения: Обновление установленного приложения\'""")
    for other in ("support", "partner"):
        driver.execute_script("document.querySelector(\'#request-topic\').value=arguments[0];document.querySelector(\'#request-topic\').dispatchEvent(new Event(\'change\'))", other)
        assert js("return document.querySelector(\'#request-purpose-group\').hidden")
        assert js("""return new URLSearchParams(document.querySelector(\'#request-mail\').getAttribute(\'href\').split(\'?\')[1]).get(\'body\')===\'\'""")
    report["apk_request_purpose"] = "PASS"
    load("/projects/raschet/",390,844)
    driver.find_element(By.CSS_SELECTOR, ".product-actions a.hero-secondary").click()
    wait.until(lambda _: js("return document.querySelector('#request-purpose')?.value") == "first")
    assert js("return location.pathname==='/contact/' && location.hash==='#request'")
    assert js("return document.querySelector('#request-help').hash") == "#get-app"
    load("/contact/?topic=raschet&purpose=update#request",390,844)
    assert js("return document.querySelector('#request-help').hash") == "#update-error"
    assert js("return !document.querySelector('#request-template').disabled")
    click_visible("request-template")
    draft_message = js("return document.querySelector('#request-message').value")
    assert "обновлении" in draft_message
    assert js("return document.querySelector('#request-template').disabled")
    assert js("return document.activeElement.id") == "request-message"
    js("document.querySelector('#request-purpose').value='compatibility';document.querySelector('#request-purpose').dispatchEvent(new Event('change'))")
    assert js("return document.querySelector('#request-help').hash") == "#android-compatibility"
    assert js("return document.querySelector('#request-message').value") == draft_message
    assert js("return document.querySelector('#request-template').disabled")
    click_visible("request-preview")
    assert draft_message.strip() in js("return document.querySelector('#request-text').value").replace("\\r\\n","\\n")
    assert js("""const u=new URL(document.querySelector('#request-mail').href);return u.protocol==='mailto:'&&u.pathname==='ventrybusinesswork@gmail.com'&&u.searchParams.get('body').includes('Цель обращения: Совместимость с устройством')""")
    js("const m=document.querySelector('#request-message');m.value='';m.dispatchEvent(new Event('input'))")
    assert js("return !document.querySelector('#request-template').disabled")
    click_visible("request-template")
    assert "совместимости" in js("return document.querySelector('#request-message').value")
    js("document.querySelector('#request-topic').value='partner';document.querySelector('#request-topic').dispatchEvent(new Event('change'))")
    assert js("return document.querySelector('#request-help').pathname") == "/about/"
    assert js("return document.querySelector('#request-template').disabled")
    assert js("return document.querySelector('#request-context').hidden")
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    driver.refresh()
    assert js("return document.querySelector('#request-message').value") == ""
    report["contextual_request_assistance"] = "PASS"

    load("/docs/",390,844)
    search = driver.find_element(By.ID,"docs-search")
    search.send_keys("JSON")
    assert js("return [...document.querySelectorAll('[data-knowledge-item]')].some(el=>!el.hidden)")
    search.clear()
    search.send_keys("no-result-7d128")
    assert js("return [...document.querySelectorAll('[data-knowledge-item]')].every(el=>el.hidden)")
    assert js("return !document.querySelector('[data-knowledge-empty]').hidden")
    js("location.hash='backup'")
    wait.until(lambda _: js("return !document.querySelector('#backup').closest('[data-knowledge-item]').hidden"))
    assert js("return document.querySelector('#docs-search').value") == ""
    load("/support/",390,844)
    filter_button = driver.find_element(By.CSS_SELECTOR, '[data-knowledge-filter="data"]')
    driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})",filter_button)
    filter_button.click()
    assert js("return document.querySelectorAll('[data-knowledge-item]:not([hidden])').length") == 3
    assert js("return [...document.querySelectorAll('[data-knowledge-item]:not([hidden])')].every(el=>el.dataset.knowledgeItem==='data')")
    reset = driver.find_element(By.CSS_SELECTOR, "[data-knowledge-reset]")
    driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})",reset)
    reset.click()
    assert js("return document.querySelectorAll('[data-knowledge-item]:not([hidden])').length") == 9
    load("/support/#restore-csv",390,844)
    wait.until(lambda _: js("return document.querySelector(\'#restore-csv\').open"))
    js("document.querySelector(\'[data-knowledge-filter=demo]\').click()")
    assert js("return document.querySelector(\'#update-error\').hidden")
    js("location.hash=\'update-error\'")
    wait.until(lambda _: js("return document.querySelector(\'#update-error\').open && !document.querySelector(\'#update-error\').hidden"))
    assert js("return document.querySelector(\'[data-knowledge-filter=all]\').getAttribute(\'aria-pressed\')") == "true"
    search = driver.find_element(By.ID,"support-search")
    search.send_keys("конфликт—подписи")
    assert js("return !document.querySelector('#update-error').hidden")
    assert js("return document.querySelectorAll('[data-knowledge-item]:not([hidden])').length")==1
    report["knowledge_search"] = "PASS"
    report["contextual_help"] = "PASS"
    load("/",390,844)
    driver.find_element(By.CSS_SELECTOR,".ventry-header .header-search").click()
    wait.until(lambda _: js("return location.pathname") == "/explore/")
    assert driver.find_element(By.ID,"directory-search").is_displayed()
    directory = driver.find_element(By.ID, "directory-search")
    directory.send_keys("БЭКАП")
    assert js("return document.querySelector('.directory-entry:not([hidden]) a').hash") == "#backup"
    directory.clear()
    directory.send_keys("резервная копия")
    assert js("return document.querySelectorAll('.directory-entry:not([hidden])').length") == 1
    assert js("return document.querySelector('.directory-entry:not([hidden]) a').hash") == "#backup"
    directory.clear()
    directory.send_keys("неизвестный-запрос-123")
    assert js("return document.querySelectorAll('.directory-entry:not([hidden])').length") == 0
    assert js("return !document.querySelector('[data-knowledge-empty]').hidden")
    reset = driver.find_element(By.CSS_SELECTOR, "[data-knowledge-reset]")
    driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})", reset)
    reset.click()
    demo_filter = driver.find_element(By.CSS_SELECTOR, '[data-knowledge-filter="demo"]')
    driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})",demo_filter)
    demo_filter.click()
    assert js("return document.querySelectorAll('.directory-entry:not([hidden])').length") == 7
    assert js("return [...document.querySelectorAll('.directory-entry:not([hidden])')].every(e=>e.dataset.knowledgeItem==='demo')")
    stats = driver.find_element(By.CSS_SELECTOR, '.directory-entry a[href*="scenario=statistics"]')
    driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})", stats)
    stats.click()
    wait.until(lambda _: js("return location.pathname") == "/raschet/")
    wait.until(lambda _: js("return location.hash") == "#statistics")
    report["directory_search_and_scenario"] = "PASS"

    # Actual HTTP responses in the local preview, then a browser network error and recovery.
    load("/status/",390,844)
    wait.until(lambda _: js("return document.querySelectorAll('.availability-state[data-state=available]').length") == 3)
    driver.execute_cdp_cmd("Network.enable", {})
    try:
        driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": [BASE + "/healthz"]})
        click_visible("availability-refresh")
        wait.until(lambda _: js("return !document.querySelector('#availability-refresh').disabled"))
        assert js("return document.querySelector('[data-service=health] .availability-state').dataset.state") == "unknown"
        assert js("return document.querySelectorAll('.availability-state[data-state=available]').length") == 2
    finally:
        driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": []})
    click_visible("availability-refresh")
    wait.until(lambda _: js("return document.querySelectorAll('.availability-state[data-state=available]').length") == 3)
    assert js("return document.querySelector('#availability-time').textContent.includes('местное время')")
    report["availability_success_failure_retry"] = "PASS"

    driver.execute_cdp_cmd("Emulation.setScriptExecutionDisabled", {"value": True})
    driver.get(BASE + "/explore/")
    assert len(driver.find_elements(By.CSS_SELECTOR, ".directory-entry")) == 27
    assert not driver.find_element(By.CSS_SELECTOR, "[data-knowledge-controls]").is_displayed()
    driver.get(BASE + "/status/")
    assert driver.find_element(By.ID, "availability-summary").text == "Проверка ещё не выполнена."
    assert not driver.find_element(By.ID, "availability-refresh").is_displayed()
    driver.get(BASE + "/docs/")
    assert driver.find_element(By.ID, "backup").is_displayed()
    assert not driver.find_element(By.ID, "docs-controls").is_displayed()
    driver.get(BASE + "/support/")
    assert driver.find_element(By.CSS_SELECTOR, ".knowledge-faq summary").is_displayed()
    driver.get(BASE + "/?no-js=1")
    assert not driver.find_element(By.CSS_SELECTOR, ".ventry-menu-toggle").is_displayed()
    driver.find_element(By.CSS_SELECTOR, '#main-nav a[href="/projects/"]').click()
    assert driver.current_url == BASE + "/projects/"
    assert driver.find_element(By.CSS_SELECTOR, "#projects .work-item").is_displayed()
    driver.get(BASE + "/contact/")
    assert not driver.find_element(By.CSS_SELECTOR, "[data-copy-email]").is_displayed()
    assert not driver.find_element(By.ID, "request-controls").is_displayed()
    assert len(driver.find_elements(By.CSS_SELECTOR, ".contact-topics li a")) == 3
    driver.get(BASE + "/projects/raschet/")
    assert driver.find_element(By.CSS_SELECTOR, '#main-nav a[href="/about/"]').is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, 'header .header-search[href="/explore/"]').is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, '.product-section-nav a[href="#gallery-title"]').is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, '.ledger-example').is_displayed()
    assert driver.find_element(By.CSS_SELECTOR, '.product-comparison').is_displayed()
    assert not driver.find_element(By.CSS_SELECTOR, '.product-actions [data-copy-link]').is_displayed()
    assert len(driver.find_elements(By.CSS_SELECTOR, '.scenario-grid a[href*="demo=1"]')) == 6
    driver.execute_cdp_cmd("Emulation.setScriptExecutionDisabled", {"value": False})

    driver.get((OUTPUT / "Ventry-ui-audit.html").resolve().as_uri())
    driver.find_element(By.CSS_SELECTOR, ".hero-primary").click()
    assert js("return location.hash") == "#projects"
    # The mobile bottom navigation hides its desktop text, but retains accessible names.
    for width, height in ((320,760),(390,844),(1440,900)):
        driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
            "width":width,"height":height,"deviceScaleFactor":1,"mobile":width<800
        })
        driver.get(BASE + "/raschet/?demo=1")
        wait.until(lambda _: js("return location.hash") == "#book")
        for view, name in (("book","Книга"),("clients","Клиенты"),("history","История"),("settings","Настройки")):
            button=driver.find_element(By.CSS_SELECTOR, f'.sidebar [data-view="{view}"]')
            assert button.accessible_name == name, (width,view,button.accessible_name)
        brand = driver.find_element(By.CSS_SELECTOR, ".sidebar .brand")
        assert "Расчёт" in brand.accessible_name and "Ventry" in brand.accessible_name
        assert brand.get_dom_attribute("aria-label") is None
        for day in driver.find_elements(By.CSS_SELECTOR, "#week-grid button.calendar-day"):
            parts = [child.get_attribute("textContent") for child in day.find_elements(By.XPATH, "./small|./strong")]
            name = " ".join(day.accessible_name.split())
            assert all(part in name for part in parts), (width, name, parts)
            assert day.get_dom_attribute("aria-label") is None
            desc = driver.find_element(By.ID, day.get_dom_attribute("aria-describedby"))
            assert "записей:" in desc.get_attribute("textContent")
        driver.find_element(By.TAG_NAME,"body").send_keys(Keys.TAB)
        assert js("return document.activeElement.classList.contains('demo-skip')")
        driver.switch_to.active_element.send_keys(Keys.ENTER)
        assert js("return document.activeElement.id") == "demo-main"
        for dialog_id in ("client-dialog","detail-dialog","reverse-dialog"):
            assert js("return !!document.querySelector('#"+dialog_id+"').getAttribute('aria-labelledby')")
            assert js("return !!document.getElementById(document.querySelector('#"+dialog_id+"').getAttribute('aria-labelledby'))")
    driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
        "width":390,"height":844,"deviceScaleFactor":1,"mobile":True
    })
    report["demo_accessible_navigation"] = "PASS"
    # Every public scenario is an explicit, safe entry into the demo.
    for scenario, view in (("debt","book"),("payment","book"),("deadlines","collections"),("history","history"),("calendar","book"),("statistics","statistics")):
        driver.get(BASE + "/raschet/?demo=1&scenario=" + scenario)
        wait.until(lambda _: js("return !document.querySelector('#scenario-panel').hidden"))
        assert js("return location.hash") == "#" + view
        assert js("return !document.querySelector('dialog[open]')")
        assert js("return document.querySelector('#client-count').textContent") == "4"
        assert js("return document.documentElement.scrollWidth <= innerWidth")
        click_visible("scenario-action")
        if scenario in ("debt","payment"):
            dialog = "#quick-dialog" if scenario == "debt" else "#entry-dialog"
            wait.until(lambda _: js("return document.querySelector(" + json.dumps(dialog) + ").open"))
            driver.switch_to.active_element.send_keys(Keys.ESCAPE)
            wait.until(lambda _: not js("return document.querySelector(" + json.dumps(dialog) + ").open"))
        elif scenario == "deadlines":
            assert js("return document.querySelector('#collection-mode').value") == "soon"
        elif scenario == "calendar":
            assert js("return !document.querySelector('#calendar-panel').hidden")
        elif scenario == "statistics":
            assert js("return document.activeElement.id") == "stats-period"
        click_visible("scenario-dismiss")
        assert js("return document.querySelector('#scenario-panel').hidden")
        assert not js("return new URLSearchParams(location.search).has('scenario')")
    driver.get(BASE + "/raschet/?demo=1&scenario=invalid&scenario=payment")
    wait.until(lambda _: js("return location.hash") == "#book")
    assert js("return document.querySelector('#scenario-panel').hidden && !document.querySelector('dialog[open]')")
    report["demo_scenarios"] = "PASS"
    # Voluntary three-step training: actual ledger operation, exact history row, same client's statistics.
    load("/",390,844)
    case = driver.find_element(By.CSS_SELECTOR, "#projects .work-actions a.hero-primary")
    driver.execute_script("arguments[0].scrollIntoView({block:'center',behavior:'instant'})",case)
    case.click()
    wait.until(lambda _: js("return location.pathname==='/projects/raschet/'"))
    driver.find_element(By.CSS_SELECTOR, ".product-actions a.primary-button").click()
    wait.until(lambda _: js("return !document.querySelector('#training-panel').hidden"))
    assert js("return document.querySelector('#training-progress').textContent") == "Шаг 1 из 3"
    assert js("return !document.querySelector('dialog[open]')")
    assert js("return !new URLSearchParams(location.search).has('scenario')")
    js("localStorage.setItem('dolgbook-v1-own','training-isolation-test')")
    before = js("return document.querySelector('#total').textContent")
    capture("ui-390-demo-training-start.png")
    click_visible("training-action")
    wait.until(lambda _: js("return document.querySelector('#entry-dialog').open"))
    driver.switch_to.active_element.send_keys(Keys.ESCAPE)
    wait.until(lambda _: not js("return document.querySelector('#entry-dialog').open"))
    assert js("return document.querySelector('#training-progress').textContent") == "Шаг 1 из 3"
    assert js("return document.querySelector('#total').textContent") == before
    assert js("return document.activeElement.id") == "training-action"
    click_visible("training-action")
    js("const i=document.querySelector('#entry-form [name=amount]');i.value='99999999';i.dispatchEvent(new Event('input'))")
    click_visible("entry-submit")
    assert js("return document.querySelector('#entry-dialog').open")
    assert js("return document.querySelector('#training-progress').textContent") == "Шаг 1 из 3"
    assert js("return document.querySelector('#total').textContent") == before
    js("const i=document.querySelector('#entry-form [name=amount]');i.value='1000';i.dispatchEvent(new Event('input'))")
    click_visible("entry-submit")
    wait.until(lambda _: js("return document.querySelector('#training-progress').textContent==='Шаг 2 из 3'"))
    assert js("return document.querySelector('#total').textContent") != before
    assert "2 350" in driver.find_element(By.ID,"training-feedback").text.replace("\\xa0"," ").replace("\\u202f"," ")
    click_visible("training-action")
    wait.until(lambda _: js("return document.querySelector('#training-progress').textContent==='Шаг 3 из 3'"))
    assert js("return location.hash") == "#history"
    assert js("return document.activeElement.hasAttribute('data-operation-id')")
    assert "1 000" in driver.switch_to.active_element.text.replace("\\xa0"," ").replace("\\u202f"," ")
    click_visible("training-history-next")
    assert js("return location.hash") == "#statistics"
    assert js("return document.querySelector('#stats-client').value") == "demo-0"
    assert js("return document.querySelector('#stats-period').value") == "today"
    assert js("return document.querySelector('#training-progress').textContent") == "3 из 3 · завершено"
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    click_visible("training-action")
    assert js("return document.querySelector('#training-panel').hidden && location.hash==='#book'")
    after = js("return document.querySelector('#total').textContent")
    assert after != before
    click_visible("training-start")
    assert js("return document.querySelector('#training-progress').textContent") == "Шаг 1 из 3"
    click_visible("training-close")
    assert js("return document.querySelector('#training-panel').hidden")
    assert js("return document.querySelector('#total').textContent") == after
    assert js("return localStorage.getItem('dolgbook-v1-own')") == "training-isolation-test"
    # A reversed training payment invalidates progress; reset requires confirmation.
    click_visible("training-start")
    click_visible("training-action")
    click_visible("entry-submit")
    wait.until(lambda _: js("return document.querySelector('#training-progress').textContent==='Шаг 2 из 3'"))
    js("document.querySelector('[data-view=clients]').click()")
    wait.until(lambda _: driver.find_element(By.CSS_SELECTOR, '[data-detail=demo-0]').is_displayed())
    # Selenium's default edge scroll can leave the target under fixed mobile navigation.
    client = driver.find_element(By.CSS_SELECTOR, '[data-detail=demo-0]')
    driver.execute_script("arguments[0].scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})", client)
    wait.until(lambda _: driver.execute_script(
        "const r=arguments[0].getBoundingClientRect();return arguments[0].contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))", client))
    client.click()
    click_visible("detail-reverse")
    driver.find_element(By.CSS_SELECTOR, '#reverse-form button[type=submit]').click()
    wait.until(lambda _: js("return document.querySelector('#training-progress').textContent==='Шаг 1 из 3'"))
    assert "отменена" in driver.find_element(By.ID,"training-feedback").get_attribute("textContent")
    driver.find_element(By.CSS_SELECTOR, '#detail-dialog [data-close]').click()
    assert js("return document.querySelector('#total').textContent") == after
    click_visible("switch-mode")
    click_visible("confirm-cancel")
    assert js("return !document.querySelector('#training-panel').hidden")
    click_visible("switch-mode")
    click_visible("confirm-import")
    wait.until(lambda _: js("return document.querySelector('#training-panel').hidden && location.hash==='#book'"))
    assert js("return document.querySelector('#total').textContent") == before
    assert js("return localStorage.getItem('dolgbook-v1-own')") == "training-isolation-test"
    # Duplicate/contradictory entry hints cannot activate training.
    driver.get(BASE + "/raschet/?demo=1&scenario=training&scenario=payment")
    wait.until(lambda _: js("return !document.querySelector('#training-start').disabled"))
    assert js("return document.querySelector('#training-panel').hidden && !document.querySelector('dialog[open]')")
    assert js("return document.querySelector('#total').textContent") == before
    report["demo_training"] = "PASS"
    # The public preview must never load or mutate legacy personal records.
    driver.get(BASE + "/raschet/")
    assert js("return [...document.querySelectorAll('.demo-site-route a')].map(a=>a.pathname)") == ["/projects/raschet/", "/contact/"]
    assert js("return document.querySelector('.demo-site-route a[href*=\"topic=raschet\"]').hash") == "#request"
    assert driver.find_element(By.CSS_SELECTOR, ".demo-site-route").is_displayed()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "4")
    legacy = '{"version":2,"clients":[{"id":"legacy","name":"Старый тест","phone":""}],"entries":[]}'
    js("localStorage.setItem('dolgbook-v1-own', " + json.dumps(legacy) + ")")
    js("localStorage.setItem('dolgbook-v1-demo', " + json.dumps(legacy) + ")")
    driver.refresh()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "4")
    assert "Старый тест" not in driver.find_element(By.ID, "clients").text
    assert not js("return !!document.querySelector('input[type=file],input[type=tel]')")
    driver.find_element(By.ID, "quick-debt").click()
    assert js("return document.querySelector('#quick-dialog').open")
    assert js("return [...document.querySelectorAll('#quick-client option')].every(e=>e.textContent.includes('₽'))")
    driver.find_element(By.ID, "quick-continue").click()
    assert js("return document.querySelector('#entry-dialog').open")
    js("const i=document.querySelector('#entry-form [name=amount]');i.value='12,34';i.dispatchEvent(new Event('input'))")
    assert "После записи:" in js("return document.querySelector('#payment-remaining').textContent")
    driver.find_element(By.CSS_SELECTOR, "#entry-dialog [data-close]").click()
    wait.until(lambda _: not js("return document.querySelector('#entry-dialog').open"))
    assert js("return document.activeElement.id")== "quick-debt"
    assert js("return document.querySelectorAll('.sidebar nav button').length") == 4
    assert driver.find_element(By.ID, "book-statistics-entry").is_displayed()
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    capture("ui-390-demo.png")
    # Populate the statistics projection first so the node identity check
    # cannot pass merely because both references are null after lazy rendering.
    click_visible("book-statistics-entry")
    wait.until(lambda _: js("return document.querySelector('#stats-content').firstElementChild !== null"))
    click_visible("stats-back")
    js("document.querySelector('[data-view=clients]').click()")
    wait.until(lambda _: driver.find_element(By.ID, "add-client").is_displayed())
    # Search must not rebuild other screens, and the empty state has a reset.
    js("window.__demoStatsNode=document.querySelector('#stats-content').firstElementChild;const q=document.querySelector('#search');q.value='несуществующий';q.dispatchEvent(new Event('input'))")
    assert js("return document.querySelector('#client-filter-count').textContent")=="Найдено: 0 из 4"
    assert js("return document.querySelector('#stats-content').firstElementChild===window.__demoStatsNode") is True
    assert js("return !document.querySelector('#client-filter-reset').hidden")
    click_visible("client-filter-reset")
    assert js("return document.querySelector('#client-filter-count').textContent")=="Найдено: 4 из 4"
    js("document.querySelector('[data-detail=demo-0]').click()")
    click_visible("detail-debt")
    driver.find_element(By.CSS_SELECTOR,"#entry-dialog [data-close]").click()
    wait.until(lambda _: js("return document.querySelector('#detail-dialog').open"))
    assert js("return document.activeElement.id")=="detail-debt"
    click_visible("detail-reverse")
    assert js("return document.querySelector('#reverse-dialog').open")
    driver.switch_to.active_element.send_keys(Keys.ESCAPE)
    wait.until(lambda _: js("return document.querySelector('#detail-dialog').open"))
    assert js("return document.activeElement.id")=="detail-reverse"
    driver.find_element(By.CSS_SELECTOR,"#detail-dialog [data-close]").click()
    report["demo_interaction_contract"]="PASS"
    click_visible("add-client")
    assert js("return document.querySelector('#client-form [name=name]').readOnly")
    driver.find_element(By.ID, "client-submit").click()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "5")
    wait.until(lambda _: not js("return document.querySelector('#client-dialog').open"))
    js("document.querySelector('[data-view=book]').click()")
    wait.until(lambda _: driver.find_element(By.ID, "demo-payment").is_displayed())
    click_visible("demo-payment")
    driver.find_element(By.ID, "entry-submit").click()
    wait.until(lambda _: driver.find_element(By.ID, "demo-operation").is_displayed())
    click_visible("demo-operation")
    assert "2 350" in driver.find_element(By.ID, "demo-result-summary").text.replace("\\xa0", " ").replace("\\u202f", " ")
    assert js("return !!document.querySelector('#history [data-operation-id]')")
    js("document.querySelector('[data-view=book]').click()")
    wait.until(lambda _: driver.find_element(By.ID, "book-statistics-entry").is_displayed())
    click_visible("book-statistics-entry")
    wait.until(lambda _: driver.find_element(By.ID, "stats-content").is_displayed())
    js("document.querySelector('#stats-period').value='all';document.querySelector('#stats-period').dispatchEvent(new Event('change'))")
    assert "7 010" in driver.find_element(By.ID, "stats-content").text.replace("\xa0", " ").replace("\u202f", " ")
    assert js("return !!document.querySelector('.chart-balance')")
    assert js("return document.querySelectorAll('#chart-interval option').length") >= 1
    js("const s=document.querySelector('#chart-interval');s.value='0';s.dispatchEvent(new Event('change'))")
    assert js("return document.querySelector('#chart-prev').disabled")
    js("document.querySelector('[data-stats-section=details]').click()")
    js("document.querySelector('[data-stats-client=demo-0]').click()")
    assert js("return document.querySelector('#stats-client').value") == "demo-0"
    assert "2 350" in driver.find_element(By.ID, "stats-content").text.replace("\xa0", " ").replace("\u202f", " ")
    js("document.querySelector('[data-stats-section=reports]').click()")
    assert js("return !document.querySelector('#stats-csv').disabled && !document.querySelector('#stats-actions').hidden")
    click_visible("stats-history")
    assert js("return location.hash") == "#history"
    assert js("return document.querySelector('#history-client').value") == "demo-0"
    assert js("return !!document.querySelector('#history-filters [name=from]').value")
    js("document.querySelector('[data-view=book]').click()")
    click_visible("book-statistics-entry")
    js("document.querySelector('#stats-client').value='';document.querySelector('#stats-client').dispatchEvent(new Event('change'))")
    js("document.querySelector('[data-stats-section=details]').click()")
    js("document.querySelector('#stats-rank').value='debtCount';document.querySelector('#stats-rank').dispatchEvent(new Event('change'))")
    assert js("return document.querySelectorAll('[data-stats-client]').length") >= 1
    assert not js("return !!document.querySelector('.chart-balance')")
    assert "Активность клиентов" in driver.find_element(By.ID, "stats-content").text
    assert js("return document.documentElement.scrollWidth <= innerWidth")
    capture("ui-390-demo-statistics.png")
    report["demo_statistics"] = "PASS"
    js("document.querySelector('[data-view=book]').click()")
    wait.until(lambda _: driver.find_element(By.ID, "date-entries").is_displayed())
    assert js("return document.querySelectorAll('#date-entries details').length") >= 1
    click_visible("dates-payment")
    click_visible("dates-calendar")
    click_visible("calendar-today")
    assert js("return document.querySelectorAll('#date-entries [data-operation-id]').length") >= 1
    capture("ui-390-demo-calendar.png")
    report["demo_calendar"] = "PASS"
    js("document.querySelector('#book-filter-panel').open=true;document.querySelector('#book-client').value='demo-0';document.querySelector('#book-client').dispatchEvent(new Event('change'))")
    assert js("return !document.querySelector('#book-filter-status').hidden")
    assert js("return [...document.querySelectorAll('#date-entries [data-operation-id]')].every(e=>e.textContent.includes('Амина'))")
    click_visible("book-filter-reset")
    assert js("return document.querySelector('#book-filter-status').hidden")
    click_visible("book-collections")
    assert js("return location.hash") == "#collections"
    assert js("return document.querySelectorAll('[data-collection-client]').length") == 3
    js("document.querySelector('[data-collection-client=demo-0]').click()")
    assert js("return document.querySelector('#detail-dialog').open")
    assert driver.find_element(By.ID,"detail-payment").is_enabled()
    click_visible("detail-debt")
    assert js("return document.querySelector('#entry-dialog').open")
    js("document.querySelector('#entry-dialog [name=amount]').value='10';document.querySelector('#entry-dialog [name=amount]').dispatchEvent(new Event('input'))")
    click_visible("entry-submit")
    wait.until(lambda _: js("return document.querySelector('#detail-dialog').open"))
    assert "2 360" in driver.find_element(By.ID,"detail-balance").text.replace("\xa0"," ").replace("\u202f"," ")
    click_visible("detail-history")
    assert js("return location.hash") == "#history"
    assert js("return document.querySelector('#history-client').value") == "demo-0"
    assert js("return [...document.querySelectorAll('#history [data-operation-id]')].every(e=>e.textContent.includes('Амина'))")
    report["demo_workspace_parity"] = "PASS"
    js("document.querySelector('[data-view=settings]').click()")
    wait.until(lambda _: not js("return document.querySelector('#legacy-export').disabled"))
    assert js("return localStorage.getItem('dolgbook-v1-own')") == legacy
    assert js("return localStorage.getItem('dolgbook-v1-demo')") == legacy
    driver.get(BASE + "/raschet/?demo=1")
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "4")
    js("document.querySelector('[data-view=clients]').click()")
    wait.until(lambda _: driver.find_element(By.ID, "add-client").is_displayed())
    click_visible("add-client")
    driver.find_element(By.ID, "client-submit").click()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "5")
    click_visible("switch-mode")
    driver.find_element(By.ID, "confirm-import").click()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "4")
    assert js("return localStorage.getItem('dolgbook-v1-own')") == legacy
    assert js("return localStorage.getItem('dolgbook-v1-demo')") == legacy
    js("document.querySelector('[data-view=clients]').click()")
    click_visible("add-client")
    driver.find_element(By.ID, "client-submit").click()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "5")
    driver.refresh()
    wait.until(lambda _: js("return document.querySelector('#client-count').textContent") == "4")
    assert js("return localStorage.getItem('dolgbook-v1-own')") == legacy
    assert js("return localStorage.getItem('dolgbook-v1-demo')") == legacy
    report["demo_reload_preserves_legacy"] = "PASS"
    # A reversed guided payment must not continue to show a success result.
    js("document.querySelector('[data-view=book]').click()")
    click_visible("demo-payment")
    click_visible("entry-submit")
    wait.until(lambda _: js("return !document.querySelector('#demo-result').hidden"))
    js("document.querySelector('[data-view=clients]').click()")
    js("document.querySelector('[data-detail=demo-0]').click()")
    click_visible("detail-reverse")
    driver.find_element(By.CSS_SELECTOR, "#reverse-form button[type=submit]").click()
    wait.until(lambda _: js("return document.querySelector('#detail-dialog').open"))
    assert js("return document.querySelector('#demo-result').hidden && document.querySelector('#demo-operation').hidden")
    click_visible("detail-statistics")
    assert js("return document.querySelector('#stats-back').textContent") == "← Клиенты"
    click_visible("stats-back")
    assert js("return location.hash") == "#clients"
    report["demo_reversal_and_stats_return"] = "PASS"
    report["demo_only_and_legacy_preservation"] = "PASS"
    report["navigation"] = "PASS"

    # Cold start defers hidden statistics/collections and the read-only legacy backup module.
    driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})
    try:
        driver.get(BASE+"/raschet/?demo=1")
        wait.until(lambda _: js("return document.querySelector('#client-count').textContent==='4'"))
        assert js("return document.querySelector('#stats-content').childElementCount===0")
        assert js("return document.querySelector('#collection-list').childElementCount===0")
        assert js("return document.querySelector('#stats-client').options.length===5")
        assert js("return !document.querySelector('#training-start').disabled && document.querySelector('#training-start').getAttribute('aria-hidden')==='false'")
        assert js("return !performance.getEntriesByType('resource').some(e=>new URL(e.name).pathname==='/raschet/backups.js')")
        click_visible("book-statistics-entry")
        wait.until(lambda _: js("return document.querySelector('#stats-content').childElementCount>0"))
        before_stats=js("return document.querySelector('#stats-content').textContent")
        click_visible("stats-back")
        click_visible("demo-payment")
        click_visible("entry-submit")
        wait.until(lambda _: js("return !document.querySelector('#demo-result').hidden"))
        assert js("return document.querySelector('#stats-content').textContent")==before_stats
        click_visible("book-statistics-entry")
        assert js("return document.querySelector('#stats-content').textContent")!=before_stats
        click_visible("stats-back")
        click_visible("book-collections")
        assert js("return document.querySelector('#collection-list').childElementCount>0")
        js("document.querySelector('[data-view=settings]').click()")
        wait.until(lambda _: js("return performance.getEntriesByType('resource').some(e=>new URL(e.name).pathname==='/raschet/backups.js')"))
        assert js("return location.hash")== "#settings"
    finally:
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": False})
    report["demo_deferred_views_and_legacy_module"] = "PASS"

    # A missing deferred runtime must preserve plain links on mobile.
    driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {"width":390,"height":844,"deviceScaleFactor":1,"mobile":True})
    driver.execute_cdp_cmd("Network.enable", {})
    driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})
    driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": ["*company-nav.js*"]})
    try:
        driver.get(BASE+"/")
        wait.until(lambda _: js("return !document.documentElement.classList.contains('ventry-js')"))
        assert driver.find_element(By.CSS_SELECTOR, '#main-nav a[href="/projects/"]').is_displayed()
    finally:
        driver.execute_cdp_cmd("Network.setBlockedURLs", {"urls": []})
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": False})
    report["company_runtime_network_fallback"] = "PASS"

    # Cold-cache browser laboratory samples; not production Core Web Vitals.
    observer = driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {"source": """
      window.__ventryLab = {lcp_ms:null, layout_shift_sum:0};
      if (PerformanceObserver.supportedEntryTypes.includes('largest-contentful-paint')) {
        new PerformanceObserver(list=>{for(const e of list.getEntries())window.__ventryLab.lcp_ms=e.startTime;}).observe({type:'largest-contentful-paint', buffered:true});
      }
      if (PerformanceObserver.supportedEntryTypes.includes('layout-shift')) {
        new PerformanceObserver(list=>{for(const e of list.getEntries())if(!e.hadRecentInput)window.__ventryLab.layout_shift_sum+=e.value;}).observe({type:'layout-shift', buffered:true});
      }
    """})["identifier"]
    samples = []
    driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": True})
    try:
        for width, height in ((390,844),(1440,900)):
            for route in ("/","/projects/raschet/","/docs/","/raschet/"):
                driver.execute_cdp_cmd("Emulation.setDeviceMetricsOverride", {
                    "width":width,"height":height,"deviceScaleFactor":1,"mobile":width<800
                })
                driver.get(BASE+route)
                driver.execute_async_script("const done=arguments[0];document.fonts.ready.then(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(done,150))))")
                sample = js("""
                    const n=performance.getEntriesByType('navigation')[0];
                    const r=performance.getEntriesByType('resource');
                    return {route:location.pathname, width:innerWidth, requests:r.length+1,
                      third_party:r.filter(e=>new URL(e.name).origin!==location.origin).map(e=>e.name),
                      decoded_bytes:n.decodedBodySize+r.reduce((s,e)=>s+e.decodedBodySize,0),
                      transferred_bytes:n.transferSize+r.reduce((s,e)=>s+e.transferSize,0),
                      load_ms:n.loadEventEnd, fcp_ms:performance.getEntriesByName('first-contentful-paint')[0]?.startTime??null,
                      ...window.__ventryLab};
                """)
                assert not sample["third_party"], sample
                assert 0 < sample["decoded_bytes"] <= 300*1024, sample
                assert sample["requests"] <= 24, sample
                if route=="/raschet/":
                    assert js("return !performance.getEntriesByType('resource').some(e=>new URL(e.name).pathname==='/raschet/backups.js')"),sample
                    assert js("""return document.querySelector('link[href^="/brand.css"]').getAttribute('href')==='/brand.css?v=ventry-audit-4'"""),sample
                else:
                    assert js("""return (()=>{const early=document.querySelector('script[src^="/company-shell.js"]'),runtime=document.querySelector('script[src^="/company-nav.js"]'),css=document.querySelector('link[rel=stylesheet]');return early&&!early.defer&&!early.async&&runtime&&runtime.defer&&Boolean(early.compareDocumentPosition(css)&Node.DOCUMENT_POSITION_FOLLOWING)&&document.documentElement.classList.contains('ventry-js')&&performance.getEntriesByType('resource').filter(e=>new URL(e.name).pathname==='/company-shell.js').length===1})()"""),sample
                    if route=="/":
                        assert js("""return ['/fonts/golos-cyrillic.woff2','/fonts/golos-latin.woff2'].every(path=>document.querySelector('link[rel=preload][as=font][href="'+path+'"]')&&performance.getEntriesByType('resource').filter(e=>new URL(e.name).pathname===path).length===1)"""),sample
                samples.append(sample)
    finally:
        driver.execute_cdp_cmd("Network.setCacheDisabled", {"cacheDisabled": False})
        driver.execute_cdp_cmd("Page.removeScriptToEvaluateOnNewDocument", {"identifier": observer})
    (OUTPUT / "browser-performance.json").write_text(json.dumps({"environment":"local preview, cold browser cache, no network/CPU throttling; timings diagnostic only","samples":samples},ensure_ascii=False,indent=2),encoding="utf-8")
    report["browser_payload_budget"] = "PASS"
    (OUTPUT / "all-pages-QA.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print("PASS: 9 viewports, 13 corporate pages, resource centers, availability, browser payload budgets, demo routes, history, focus, clipboard and no-JS",flush=True)
finally:
    driver.quit()
