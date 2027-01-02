"""Checks for the photos on the site, and for photos.html's viewer.

Files: no photo in static/ holds a location, and those in static/photos/
hold no metadata at all; every photo the page names exists; the menu and
footer are the same on every page. Browser: the photos load, nothing runs
off the side, and a photo opens, steps on and back, and closes. Files are
served from this repo and every other request is blocked.

Run from the repo root (the first time, `uv run --with playwright==1.65.3
playwright install chromium webkit`; WebKit is skipped if it can't run):

    uv run --with playwright==1.65.3 python tests/photos.py
    uv run --with playwright==1.65.3 python tests/photos.py --shots DIR
"""

import pathlib
import re
import sys
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = 'http://site.test'
WIDTHS = (1280, 641, 375, 360)
failures = []


def case(name, ok, detail=''):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {detail}'}")
    if not ok:
        failures.append(name)


def metadata(path):
    """What a JPEG carries beside its picture. In static/photos/ nothing may
    be there but the plain JFIF header. The older pictures in static/ hold a
    harmless Exif block and colour profile, so there only a location, XMP
    and anything after the picture (phones hide a second image there) count."""
    data, i, found = path.read_bytes(), 2, []
    strict = path.parent.name == 'photos'
    while data[i] == 0xFF and data[i + 1] != 0xDA:
        size = int.from_bytes(data[i + 2:i + 4], 'big')
        body = data[i + 4:i + 2 + size]
        if strict and (0xE1 <= data[i + 1] <= 0xEF or data[i + 1] == 0xFE):
            found.append(f'a {data[i + 1]:X} block: {body[:10]}')
        elif data[i + 1] == 0xE1 and not body.startswith(b'Exif\0\0'):
            found.append('XMP')
        elif data[i + 1] == 0xE1:
            order = 'little' if body[6:8] == b'II' else 'big'
            start = 6 + int.from_bytes(body[10:14], order)
            for n in range(int.from_bytes(body[start:start + 2], order)):
                at = start + 2 + 12 * n
                if int.from_bytes(body[at:at + 2], order) == 0x8825:
                    found.append('GPS')
        i += 2 + size
    if not data.endswith(b'\xff\xd9') or b'MPF\0' in data:
        found.append('data after the picture')
    return found


def check_files():
    print('files')
    photos = sorted(p for p in (ROOT / 'static').rglob('*')
                    if p.suffix.lower() in ('.jpg', '.jpeg'))
    bad = {str(p.relative_to(ROOT)): m for p in photos if (m := metadata(p))}
    case(f'no location in {len(photos)} photos, nothing at all in static/photos/', photos and not bad, bad)
    html = ''.join(p.read_text() for p in ROOT.glob('*.html'))
    named = set(re.findall(r'(?:href|src)="(static/[^"]+\.jpg)"', html))
    missing = [n for n in named if not (ROOT / n).is_file()]
    case(f'all {len(named)} photo files the pages name exist', named and not missing, missing)
    kept = {str(p.relative_to(ROOT)) for p in (ROOT / 'static/photos').iterdir()}
    case('nothing in static/photos/ is unused', kept <= named, kept - named)
    menus = {p.name: re.sub(' aria-current="page"', '', re.search(r'<nav.*?</nav>', p.read_text(), re.S)[0])
             for p in ROOT.glob('*.html')}
    case(f'same menu on {len(menus)} pages', len(set(menus.values())) == 1, menus)
    # GitHub Pages shows members.html at /members, so that is how we link to it.
    lost, canonical = [], []
    for p in ROOT.glob('*.html'):
        text, own = p.read_text(), '' if p.stem == 'index' else p.stem
        for link in re.findall(r'<a [^>]*?href="([^"]*)"', text):
            if re.match(r'https?:|mailto:|tel:|static/', link):
                continue
            to, _, anchor = link.partition('#')
            to = ROOT / f"{'index' if to == './' else to or p.stem}.html"
            if link.partition('#')[0].endswith('.html') or not to.is_file() or anchor and f'id="{anchor}"' not in to.read_text():
                lost.append(f'{p.name}: {link}')
        if re.findall(r'<link rel="canonical" href="([^"]*)">', text) != [f'https://sydneyaisafetyspace.org/{own}']:
            canonical.append(p.name)
    case('links between pages have no .html, and lead somewhere', not lost, lost)
    case('each page gives its own address to search engines', not canonical, canonical)
    footers = {p.name: re.findall(r'<footer.*?</footer>', p.read_text(), re.S) for p in ROOT.glob('*.html')}
    case(f'same footer on {len(footers)} pages',
         all(len(f) == 1 for f in footers.values()) and len({f[0] for f in footers.values()}) == 1, footers)


def serve(route):
    url = urllib.parse.urlsplit(route.request.url)
    file = (ROOT / urllib.parse.unquote(url.path).lstrip('/')).resolve()
    if url.netloc == 'site.test' and file.is_relative_to(ROOT) and file.is_file():
        route.fulfill(path=str(file))
    else:
        route.abort()


def check_browser(browser, label, device, shots):
    print(label)
    context = browser.new_context(**device)
    context.route('**/*', serve)
    page = context.new_page()
    # While its photos are still on their way (held back here, not refused,
    # which would show their alt text) the grid must already be full width: in
    # a narrow one every photo is on screen, so a phone loads them all.
    held = browser.new_context(viewport={'width': 390, 'height': 844})
    held.route('**/*', lambda r: None if r.request.resource_type == 'image' else serve(r))
    empty = held.new_page()
    empty.goto(SITE + '/photos.html', wait_until='domcontentloaded')
    width = empty.locator('.photo-grid').evaluate('g => g.clientWidth')
    case('on a phone the grid is full width before its photos load', width > 340, width)
    held.close()

    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(SITE + '/photos.html')
    links = page.locator('.photo-grid a')
    count = links.count()
    for i in range(count):
        links.nth(i).scroll_into_view_if_needed()
    page.wait_for_function("Array.from(document.querySelectorAll('.photo-grid img'))"
                           ".every(i => i.complete && i.naturalWidth)")
    # Whether the menu fits depends on the font, and a test machine's own can be
    # much wider than a phone's. Arial is close, and Liberation Sans is as wide.
    page.add_style_tag(content="body { font-family: Arial, 'Liberation Sans' !important; }")
    for width in WIDTHS:
        page.set_viewport_size({'width': width, 'height': 800})
        page.evaluate('scrollTo(0, 0)')
        wide = page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')
        rows = page.evaluate("new Set(Array.from(document.querySelectorAll('.site-nav a'))"
                             ".map(a => a.offsetTop)).size")
        case(f'{width}px: nothing runs off the side, menu on one line',
             wide <= 0 and rows == 1, (wide, rows))
        if shots:
            page.screenshot(path=shots / f'{label}-{width}.png', full_page=True)

    # The photo on screen, once the strip has come to rest on it.
    def shows(i):
        want = links.nth(i % count).get_attribute('href')
        try:
            page.wait_for_function("""want => {
                const s = document.querySelector('.viewer-strip'), n = s.scrollLeft / s.clientWidth;
                const img = s.children[Math.round(n)].firstChild;
                return Math.abs(n - Math.round(n)) < .01 && img.src.endsWith(want) && img.naturalWidth;
            }""", arg=want, timeout=5000)
            return True
        except Exception:
            return False

    def is_open():
        return page.locator('.viewer').evaluate('v => v.open')

    page.set_viewport_size({'width': 1280 if label == 'chromium' else 390, 'height': 800})
    links.nth(3).click()
    case('a photo opens', is_open() and shows(3))
    if shots:
        page.screenshot(path=shots / f'{label}-viewer.png')
    page.click('.viewer-next')
    case('next', shows(4))
    page.click('.viewer-prev')
    case('previous', shows(3))
    page.evaluate("for (let n = 0; n < 2; n++) document.querySelector('.viewer-next').click()")
    case('two quick taps move two photos', shows(5))
    page.click('.viewer-prev')
    page.click('.viewer-prev')
    page.keyboard.press('ArrowRight')
    case('arrow key', shows(4))
    page.keyboard.press('Escape')
    case('Escape closes', not is_open())
    links.nth(0).click()
    case('the first photo opens', shows(0))
    page.click('.viewer-prev')
    case('before the first is the last', shows(count - 1))
    page.click('.viewer-close')
    case('the close button closes', not is_open() and page.url == SITE + '/photos.html')
    case('no script errors', not errors, errors)
    context.close()


def main():
    shots = pathlib.Path(sys.argv[sys.argv.index('--shots') + 1]) if '--shots' in sys.argv else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    check_files()
    with sync_playwright() as p:
        for label, kind, device in (('chromium', p.chromium, {}),
                                    ('webkit-iphone', p.webkit, p.devices['iPhone 15 Pro Max'])):
            try:
                browser = kind.launch()
            except Exception as e:
                if label == 'webkit-iphone' and ("Executable doesn't exist" in str(e) or
                                                 'missing dependencies' in str(e)):
                    print(f'{label}\n  skipped: WebKit is not installed, or not all of it')
                    continue
                raise
            check_browser(browser, label, device, shots)
            browser.close()
    print('\nall passed' if not failures else '\nFAILED:\n  ' + '\n  '.join(failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
