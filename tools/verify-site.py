"""Check the static site's internal routes, fragments, assets and page metadata."""
from html.parser import HTMLParser
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1] / 'site'
SITE_ORIGIN = 'https://ventrylab.top'


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.path, self.ids, self.refs, self.headings = path, set(), [], 0
        self.canonical = []
        self.og_urls, self.og_images = [], []
        self.metadata = defaultdict(list)
        self.titles, self.languages, self.links = [], [], []
        self.in_title = False
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'html':
            self.languages.append(attrs.get('lang'))
        if tag == 'title':
            self.titles.append('')
            self.in_title = True
        if tag == 'meta':
            key = attrs.get('property') or attrs.get('name')
            if key:
                self.metadata[key].append(attrs.get('content', ''))
        if tag == 'a' and attrs.get('href'):
            self.links.append(attrs['href'])
        if 'id' in attrs:
            assert attrs['id'] not in self.ids, f'{self.path}: duplicate ID {attrs["id"]}'
            self.ids.add(attrs['id'])
        if tag == 'meta' and attrs.get('property') == 'og:url':
            self.og_urls.append(attrs.get('content'))
        if tag == 'meta' and attrs.get('property') == 'og:image':
            self.og_images.append(attrs.get('content'))
        if tag == 'h1':
            self.headings += 1
        if tag == 'link' and attrs.get('rel') == 'canonical':
            self.canonical.append(attrs['href'])
        if tag in ('a', 'link', 'script', 'img'):
            ref = attrs.get('href') or attrs.get('src')
            if ref:
                self.refs.append(ref)

    def handle_data(self, data):
        if self.in_title:
            self.titles[-1] += data

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False

    def meta(self, key):
        values = self.metadata[key]
        assert len(values) == 1 and values[0].strip(), f'{self.path}: expected one nonempty {key}'
        return values[0].strip()


def image_dimensions(path):
    """Read declared social-preview image dimensions from the actual local bytes."""
    data = path.read_bytes()
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        assert len(data) >= 24 and data[12:16] == b'IHDR', f'{path}: invalid PNG'
        return 'image/png', int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    assert data.startswith(b'\xff\xd8'), f'{path}: unsupported social image format'
    offset = 2
    sof = {0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf}
    while offset < len(data):
        assert data[offset] == 0xff, f'{path}: invalid JPEG marker'
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        assert offset < len(data), f'{path}: truncated JPEG marker'
        marker = data[offset]
        offset += 1
        if marker in (0xd8, 0xd9, 0xda):
            break
        if marker == 1 or 0xd0 <= marker <= 0xd7:
            continue
        length = int.from_bytes(data[offset:offset+2], 'big')
        assert length >= 2 and offset + length <= len(data), f'{path}: invalid JPEG segment'
        if marker in sof:
            assert length >= 8, f'{path}: invalid JPEG frame'
            height = int.from_bytes(data[offset+3:offset+5], 'big')
            width = int.from_bytes(data[offset+5:offset+7], 'big')
            assert width > 0 and height > 0, f'{path}: zero image dimensions'
            return 'image/jpeg', width, height
        offset += length
    raise AssertionError(f'{path}: missing JPEG frame dimensions')


# Google Search Console verification files are plain-text responses with a .html suffix.
# Check the exact token instead of treating them as normal HTML documents.
verification = ROOT / 'google9048871eda96ab4a.html'
assert verification.read_text().strip() == f'google-site-verification: {verification.name}'
pages = {p.resolve(): Page(p) for p in ROOT.rglob('*.html') if p != verification}
titles, descriptions = set(), set()
preview_images = {}
for path, page in pages.items():
    assert page.headings == 1, f'{path}: expected exactly one h1'
    route = '/' + path.parent.relative_to(ROOT).as_posix().strip('.')
    route = route.rstrip('/') + '/'
    assert page.canonical == [SITE_ORIGIN + route], f'{path}: wrong canonical'
    assert page.languages == ['ru'], f'{path}: missing/wrong document language'
    assert len(page.titles) == 1 and page.titles[0].strip(), f'{path}: missing/duplicate title'
    title = page.titles[0].strip()
    description = page.meta('description')
    assert title not in titles, f'{path}: duplicate title {title}'
    assert description not in descriptions, f'{path}: duplicate description'
    titles.add(title)
    descriptions.add(description)
    assert page.og_urls == page.canonical, f'{path}: wrong or missing og:url'
    assert page.meta('og:title') == title, f'{path}: stale og:title'
    page.meta('og:description')
    assert page.meta('og:site_name') == 'Ventry', f'{path}: wrong brand'
    assert page.meta('og:type') == 'website' and page.meta('og:locale') == 'ru_RU', f'{path}: wrong social type/locale'
    assert page.meta('twitter:card') == 'summary_large_image', f'{path}: wrong social card type'
    page.meta('og:image:alt')
    image_url = page.meta('og:image')
    parsed_image = urlsplit(image_url)
    assert image_url.startswith(SITE_ORIGIN + '/') and not parsed_image.query and not parsed_image.fragment, f'{path}: wrong og:image URL'
    image = (ROOT / unquote(parsed_image.path).lstrip('/')).resolve()
    assert image.is_relative_to(ROOT) and image.is_file(), f'{path}: missing/unsafe social image'
    if image not in preview_images:
        preview_images[image] = image_dimensions(image)
    actual = preview_images[image]
    declared = (page.meta('og:image:type'), int(page.meta('og:image:width')), int(page.meta('og:image:height')))
    assert declared == actual, f'{path}: social image metadata {declared} != {actual}'
    for ref in page.refs:
        parsed = urlsplit(ref)
        if parsed.scheme or parsed.netloc:
            continue
        target = (ROOT / unquote(parsed.path).lstrip('/') if parsed.path.startswith('/')
                  else path.parent / unquote(parsed.path)) if parsed.path else path
        target = target.resolve()
        assert target.is_relative_to(ROOT), f'{path}: route leaves site: {ref}'
        if target.is_dir():
            target /= 'index.html'
        assert target.is_file(), f'{path}: missing target {ref}'
        if parsed.fragment and target.suffix == '.html':
            assert unquote(parsed.fragment) in pages[target].ids, f'{path}: missing fragment {ref}'
sitemap_ns = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
sitemap_urls = [item.text for item in ElementTree.parse(ROOT / 'sitemap.xml')
                .findall(f'{sitemap_ns}url/{sitemap_ns}loc')]
expected_urls = {page.canonical[0] for page in pages.values()}
assert len(sitemap_urls) == len(set(sitemap_urls)), 'Sitemap includes duplicate URLs'
assert set(sitemap_urls) == expected_urls, f'Sitemap differs from public pages: {set(sitemap_urls) ^ expected_urls}'

assert f'Sitemap: {SITE_ORIGIN}/sitemap.xml' in (ROOT / 'robots.txt').read_text().splitlines(), 'Robots.txt has a stale sitemap address'

# Confirm discovery through real static anchor links, not just sitemap or JavaScript.
home = (ROOT / 'index.html').resolve()
depths = {home: 0}
queue = deque([home])
while queue:
    current = queue.popleft()
    for ref in pages[current].links:
        parsed = urlsplit(ref)
        if not parsed.path or (parsed.scheme or parsed.netloc) and not ref.startswith(SITE_ORIGIN + '/'):
            continue
        target = (ROOT / unquote(parsed.path).lstrip('/') if parsed.path.startswith('/')
                  else current.parent / unquote(parsed.path)).resolve()
        if target.is_dir():
            target /= 'index.html'
        if target in pages and target not in depths:
            depths[target] = depths[current] + 1
            queue.append(target)
assert set(depths) == set(pages), f'Pages not reachable through static anchors: {set(pages) - set(depths)}'
print(f'PASS: {len(titles)} unique titles/descriptions; {len(preview_images)} actual social images; all pages reachable, max depth {max(depths.values())}')

public_email = 'ventrybusinesswork@gmail.com'
for route in ('index.html', 'projects/raschet/index.html', 'legal/index.html', 'privacy/index.html'):
    content = (ROOT / route).read_text()
    assert 'href="/legal/"' in content, f'{route}: missing legal footer link'
    assert 'href="/privacy/"' in content, f'{route}: missing privacy policy link'
    assert f'mailto:{public_email}' in content, f'{route}: missing contact email'

assert 'Google (Gmail)' in (ROOT / 'privacy/index.html').read_text(), 'Privacy policy must disclose mail provider'

# Every corporate page uses the same shell and early progressive-enhancement script.
for path in pages:
    if path == (ROOT / 'raschet/index.html').resolve():
        continue
    content = path.read_text(encoding='utf-8')
    assert content.count('class="ventry-header"') == 1, f'{path}: duplicate/missing header'
    assert content.count('class="ventry-skip"') == 1, f'{path}: duplicate/missing skip link'
    assert content.count('class="site-footer ventry-footer"') == 1, f'{path}: duplicate/missing footer'
    head = content.split('</head>', 1)[0]
    shell = '<script src="/company-shell.js?v=ventry-15"></script>'
    runtime = '<script defer src="/company-nav.js?v=ventry-audit-4"></script>'
    assert head.count(shell) == 1, f'{path}: missing/duplicate synchronous shell initialization'
    assert head.count(runtime) == 1, f'{path}: missing/duplicate deferred corporate runtime'
    assert head.index(shell) < head.index('<link rel="stylesheet"') < head.index(runtime), f'{path}: invalid critical resource order'
    assert content.count('/company-shell.js?') == 1 and content.count('/company-nav.js?') == 1, f'{path}: duplicate corporate scripts'
    assert not any(token in content for token in ('class="mobile-top"', 'class="rail"', 'class="site-header"', 'class="skip-link"')), f'{path}: legacy shell'

# Product help routes are stable, real links (including without JavaScript).
product = pages[(ROOT / 'projects/raschet/index.html').resolve()]
docs = pages[(ROOT / 'docs/index.html').resolve()]
support = pages[(ROOT / 'support/index.html').resolve()]
for anchor in ('get-android', 'android-compatibility', 'demo-data', 'demo-reset',
               'backup-json', 'restore-csv', 'transfer-phone', 'update-error', 'report-error'):
    assert anchor in support.ids, f'Missing support answer: {anchor}'
for page in (product, docs):
    assert '/support/#restore-csv' in page.refs, f'{page.path}: missing recovery help'
    assert '/support/#update-error' in page.refs, f'{page.path}: missing update help'
assert '/support/#demo-data' in product.refs, 'Product demo boundary must link to help'
assert '/docs/#backup' in support.refs, 'Support must link to safe backup instructions'

print(f'PASS: {len(pages)} pages; routes, fragments, canonical URLs, sitemap, legal links and product help')
