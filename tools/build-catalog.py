#!/usr/bin/env python3
"""Deterministic build-time cards for the reviewed Ventry project catalog."""
import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/projects.json"
SITE = ROOT / "site"
START = "      <!-- PROJECTS:START -->"
END = "      <!-- PROJECTS:END -->"
FIELDS = {"id", "name", "category", "platform", "description", "features", "product",
          "demo", "icon", "image", "image_alt", "image_width", "image_height", "gallery",
          "releases", "docs", "featured", "review"}

def validate_review(review):
    if not isinstance(review, dict) or set(review) != {
        "docs_tag", "android_min", "api_min", "screenshot_date", "signed_candidate",
        "physical_acceptance", "distribution", "cloud_backup", "book_sync",
    }:
        raise ValueError("Invalid reviewed product evidence")
    tag = review["docs_tag"]
    if not isinstance(tag, str) or not re.fullmatch(r"raschet-v\d+\.\d+\.\d+-beta\.\d+-rc\.\d+", tag):
        raise ValueError("Invalid documentation baseline tag")
    # Historical reviewed notes survive when the recent-release window advances.
    notes = json.loads((ROOT / "data/raschet-release-notes.json").read_text(encoding="utf-8"))
    if tag not in notes:
        raise ValueError("Documentation baseline has no reviewed release notes")
    if review["android_min"] != "8.0" or type(review["api_min"]) is not int or review["api_min"] != 26:
        raise ValueError("Unreviewed compatibility baseline")
    candidate = review["signed_candidate"]
    if not isinstance(candidate, dict) or set(candidate) != {"version", "code", "verified_on", "revision", "run", "changes"}:
        raise ValueError("Invalid signed candidate evidence")
    if not isinstance(candidate["version"], str) or not re.fullmatch(r"\d+\.\d+\.\d+-beta\.\d+", candidate["version"]):
        raise ValueError("Invalid candidate version")
    if type(candidate["code"]) is not int or candidate["code"] <= 0 or type(candidate["run"]) is not int or candidate["run"] <= 0:
        raise ValueError("Invalid candidate identifiers")
    if not isinstance(candidate["revision"], str) or not re.fullmatch(r"[a-f0-9]{40}", candidate["revision"]):
        raise ValueError("Invalid candidate revision")
    changes = candidate["changes"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= 6 or any(
        not isinstance(x, str) or not x.strip() or len(x) > 200 for x in changes
    ):
        raise ValueError("Invalid reviewed candidate changes")
    for value in (review["screenshot_date"], candidate["verified_on"]):
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Invalid evidence date")
        date.fromisoformat(value)
    # A different availability claim needs a reviewed contract change, not a JSON toggle.
    for field, permitted in (("physical_acceptance", "unconfirmed"), ("distribution", "unconfirmed"),
                             ("cloud_backup", "closed_test"), ("book_sync", "not_available")):
        if review[field] != permitted:
            raise ValueError("Unreviewed availability claim: " + field)
    return review


def reviewed_fragments(item):
    r = validate_review(item["review"])
    baseline = html.escape(r["docs_tag"].removeprefix("raschet-v").replace("-rc.", " RC "))
    android = html.escape(r["android_min"])
    api = r["api_min"]
    candidate = r["signed_candidate"]
    signed = html.escape(candidate["version"])
    checked = date.fromisoformat(candidate["verified_on"]).strftime("%d.%m.%Y")
    captured = date.fromisoformat(r["screenshot_date"]).strftime("%d.%m.%Y")
    changes = "".join(f"<li>{html.escape(change)}</li>" for change in candidate["changes"])
    return {
        "product-compat": f'''<p><strong>Для рабочего учёта:</strong> реальные карточки и операции, планы возврата, архив, защита входа и резервные копии. Подписанный кандидат {signed} рассчитан на Android {android} и новее; проверка на физических устройствах ещё не подтверждена. <a href="/releases/#signed-candidate">Что изменилось</a> · <a href="/docs/#get-app">Порядок получения и обновления</a>.</p>''',
        "product-gallery": f'''<p>Архивные снимки от {captured}: интерфейс ранней Android-сборки, а не кандидата {signed}. На экранах — вымышленные записи. Нажмите на снимок, чтобы увеличить.</p>''',
        "product-cloud": '<p class="feature-source">Облачное резервное копирование проходит закрытое тестирование. Это копии для восстановления, а не синхронизация книги между устройствами. Облачная синхронизация книги и автоматические списания не входят в текущую реализацию. О готовности лицензируемой версии сообщит Ventry.</p>',
        "docs-compat": f'''<p>Подписанный кандидат {signed} рассчитан на Android {android} (API {api}) и новее. Проверка конкретных моделей ещё не подтверждена; версия не означает доступность выдачи.</p>''',
        "docs-backup": f'''<p>Порядок действий основан на проверенной инструкции для {baseline}; названия кнопок в кандидате {signed} могут отличаться. Перед обновлением сохраните внешнюю JSON-копию. Облачные копии проходят закрытый тест и не синхронизируют книгу.</p>''',
        "support-compat": f'''<p>Подписанный кандидат {signed} рассчитан на Android {android} и новее. Физическая совместимость конкретных моделей ещё не подтверждена. <a href="/releases/#signed-candidate">Статус проверки</a>.</p>''',
        "releases-evidence": f'''<div class="candidate-summary" id="signed-candidate"><div class="candidate-identity"><p class="resource-kicker">Подписанный кандидат</p><h3>{signed}</h3><dl><div><dt>Код версии</dt><dd>{candidate["code"]}</dd></div><div><dt>Проверка CI</dt><dd><time datetime="{candidate['verified_on']}">{checked}</time></dd></div><div><dt>Android</dt><dd>{android}+ (API {api})</dd></div></dl></div><div class="candidate-details"><p class="candidate-heading">Что изменилось с ранними публичными версиями</p><ul>{changes}</ul><p>Подпись подтверждена CI; это не подтверждение физической приёмки или активной выдачи. Публичная история ниже — отдельные опубликованные релизы. Условия получения уточняйте в Ventry.</p></div></div>''',
        "releases-compat": f'''<div class="resource-note"><strong>Совместимость и получение</strong><p>Для {signed} требуется Android {android} (API {api}) или новее. Совместимость каждого устройства не гарантируется. Кандидат подписан для приёмки, а не для автоматической выдачи.</p></div>''',
    }


# Inline markers preserve surrounding semantics, search indexes, layout and no-JS.
REVIEW_PAGES = {
    "projects/raschet/index.html": ("product-compat", "product-gallery", "product-cloud"),
    "docs/index.html": ("docs-compat", "docs-backup"),
    "support/index.html": ("support-compat",),
    "releases/index.html": ("releases-evidence", "releases-compat"),
}


def replace_review_blocks(page, keys, fragments):
    for key in keys:
        start, end = f"<!-- REVIEW:{key}:START -->", f"<!-- REVIEW:{key}:END -->"
        if page.count(start) != 1 or page.count(end) != 1:
            raise ValueError("Expected one reviewed fragment: " + key)
        before, remaining = page.split(start)
        _, after = remaining.split(end)
        page = before + start + fragments[key] + end + after
    return page


def validate(data):
    if not isinstance(data, list) or not data:
        raise ValueError("Catalog must be a nonempty array")
    ids = set()
    for item in data:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("Invalid catalog record")
        slug = item["id"]
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,50}", slug) or slug in ids:
            raise ValueError("Invalid or duplicate project id")
        ids.add(slug)
        for key in ("name", "category", "platform", "description", "image_alt"):
            if not isinstance(item[key], str) or not item[key].strip() or len(item[key]) > 300:
                raise ValueError("Invalid catalog text")
        if not isinstance(item["features"], list) or not 1 <= len(item["features"]) <= 8 or any(
            not isinstance(x, str) or not x.strip() or len(x) > 180 for x in item["features"]
        ):
            raise ValueError("Invalid project features")
        for key in ("product", "demo", "icon", "image", "gallery", "releases", "docs"):
            value = item[key]
            if not isinstance(value, str) or not re.fullmatch(r"/[A-Za-z0-9._/?=&-]+(?:#[A-Za-z0-9_-]+)?", value):
                raise ValueError("Invalid local URL")
            u = urlsplit(value)
            if u.scheme or u.netloc or value.startswith("//") or ".." in u.path.split("/"):
                raise ValueError("Only local project URLs permitted")
            target = SITE / u.path.lstrip("/")
            if target.is_dir():
                target /= "index.html"
            if not target.is_file() or not target.resolve().is_relative_to(SITE):
                raise ValueError("Missing or unsafe project resource")
        if item["product"] != f"/projects/{slug}/":
            raise ValueError("Product route must match project id")
        if urlsplit(item["gallery"]).path != item["product"]:
            raise ValueError("Gallery must belong to product")
        validate_review(item["review"])
        if type(item["featured"]) is not bool:
            raise ValueError("Invalid featured flag")
        for k in ("image_width", "image_height"):
            if type(item[k]) is not int or not 1 <= item[k] <= 4096:
                raise ValueError("Invalid image dimensions")
    if not any(x["featured"] for x in data):
        raise ValueError("At least one featured project is required")
    return data

def render_card(item, heading, *, compact=False):
    if heading not in ("h2", "h3"):
        raise ValueError("Invalid heading")
    p = {k: html.escape(str(v)) for k, v in item.items() if isinstance(v, (str, int))}
    features = "\n".join(f"            <li>{html.escape(s)}</li>" for s in item["features"])
    if compact:
        details = f'''          <div class="work-actions">
            <a class="hero-primary" href="{p["product"]}">О проекте</a>
          </div>'''
        caption_link = ""
    else:
        details = f'''          <ul class="work-features" aria-label="Возможности приложения">
{features}
          </ul>
          <div class="work-actions">
            <a class="hero-primary" href="{p["demo"]}">Открыть демо <span aria-hidden="true">↗</span></a>
            <a class="hero-secondary" href="{p["product"]}">О приложении</a>
          </div>
          <p class="demo-note">Без установки и регистрации. Только вымышленные записи; изменения сбрасываются при перезагрузке.</p>
          <nav class="work-resource-links" aria-label="Ресурсы приложения"><a href="{p["releases"]}">Версии и обновления</a><a href="{p["docs"]}">Инструкции</a></nav>'''
        caption_link = f' <a href="{p["gallery"]}">Все снимки ↗</a>'
    variant = " work-item--featured" if compact else ""
    return f'''      <article class="work-item{variant}" data-product="{p["id"]}">
        <img class="work-mark" src="{p["icon"]}" width="72" height="72" decoding="async" alt="">
        <div class="work-detail">
          <p class="work-category">{p["category"]}</p>
          <{heading} class="work-name">{p["name"]}</{heading}><span class="work-type">{p["platform"]}</span>
          <p class="work-lead">{p["description"]}</p>
{details}
        </div>
        <figure class="work-preview">
          <a href="{p["gallery"]}" aria-label="Посмотреть настоящие экраны приложения {p["name"]}">
            <img src="{p["image"]}" width="{p["image_width"]}" height="{p["image_height"]}" alt="{p["image_alt"]}" loading="lazy" decoding="async">
          </a>
          <figcaption>Архивный снимок от {date.fromisoformat(item["review"]["screenshot_date"]).strftime("%d.%m.%Y")}{caption_link}</figcaption>
        </figure>
      </article>'''

def replace_block(page, items, heading, *, compact=False):
    if page.count(START) != 1 or page.count(END) != 1:
        raise ValueError("Expected one catalog block")
    before, remainder = page.split(START)
    _, after = remainder.split(END)
    cards = "\n".join(render_card(p, heading, compact=compact) for p in items)
    return before + START + "\n" + cards + "\n" + END + after

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = validate(json.loads(DATA.read_text(encoding="utf-8")))
    for path, items, heading, compact in ((SITE / "index.html", [p for p in data if p["featured"]], "h3", True),
                                          (SITE / "projects/index.html", data, "h2", False)):
        old = path.read_text(encoding="utf-8")
        new = replace_block(old, items, heading, compact=compact)
        if args.check and old != new:
            raise SystemExit(f"FAIL: catalog differs from reviewed metadata: {path.name}")
        if args.write:
            path.write_text(new, encoding="utf-8")
    # Raschet evidence is held in its catalog record, not another public registry.
    raschet = next((p for p in data if p["id"] == "raschet"), None)
    if raschet is None:
        raise ValueError("Missing Raschet product evidence")
    fragments = reviewed_fragments(raschet)
    for path, keys in REVIEW_PAGES.items():
        target = SITE / path
        old = target.read_text(encoding="utf-8")
        new = replace_review_blocks(old, keys, fragments)
        if args.check and old != new:
            raise SystemExit("FAIL: reviewed product evidence differs: " + path)
        if args.write:
            target.write_text(new, encoding="utf-8")
    print(f"PASS: {len(data)} reviewed project records, {len(fragments)} product evidence fragments")

if __name__ == "__main__":
    main()
