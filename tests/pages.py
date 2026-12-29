"""Checks that every page fits the screen it is on.

At phone, tablet and desktop widths nothing scrolls sideways; on a phone
each section spans the page, the text doesn't move when the photos arrive,
the contact form's text is big enough that an iPhone doesn't zoom in on a
tapped field, and the hover images of Recent Work and Past Events, which a
touch screen never shows, aren't downloaded.
Files are served from this repo and every other request is blocked.

Run from the repo root (the first time, `uv run --with playwright==1.65.3
playwright install chromium`):

    uv run --with playwright==1.65.3 python tests/pages.py
"""

import pathlib
import sys
import urllib.parse

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = 'http://site.test'
# 641 is the first width past the phone layout; 768 and 820 are iPads.
WIDTHS = (360, 390, 641, 768, 820, 1280)
PHONE = {'viewport': {'width': 390, 'height': 844}, 'is_mobile': True, 'has_touch': True}
failures = []


def case(name, ok, detail=''):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {detail}'}")
    if not ok:
        failures.append(name)


def serve(route):
    url = urllib.parse.urlsplit(route.request.url)
    file = (ROOT / urllib.parse.unquote(url.path).lstrip('/')).resolve()
    if url.netloc == 'site.test' and file.is_relative_to(ROOT) and file.is_file():
        route.fulfill(path=str(file))
    else:
        route.abort()


def check_widths(browser, name):
    context = browser.new_context()
    context.route('**/*', serve)
    page = context.new_page()
    page.goto(f'{SITE}/{name}')
    sideways = {}
    for width in WIDTHS:
        page.set_viewport_size({'width': width, 'height': 800})
        # How far it really scrolls: hidden scrollbars skew scrollWidth.
        # At once: the pages glide by default, and would not have moved yet.
        moved = page.evaluate('''() => {
            scrollTo({left: 999, behavior: 'instant'});
            const x = scrollX;
            scrollTo({left: 0, behavior: 'instant'});
            return x;
        }''')
        if moved:
            sideways[width] = moved
    case('nothing scrolls sideways', not sideways, sideways)
    context.close()


def check_phone(browser, name):
    context = browser.new_context(**PHONE)
    held, asked = [], []
    holding = True
    # Photos are held back at first, as if still on their way.
    context.route('**/*', lambda r: held.append(r) if holding and r.request.resource_type == 'image' else serve(r))
    page = context.new_page()
    page.on('request', lambda r: asked.append(r.url))
    page.goto(f'{SITE}/{name}', wait_until='domcontentloaded')
    page.wait_for_function("document.querySelector('link[rel=stylesheet]').sheet")
    height = 'document.documentElement.scrollHeight'
    before = page.evaluate(height)
    holding = False
    for route in held:
        serve(route)
    page.evaluate("document.querySelectorAll('img').forEach(i => { i.loading = 'eager'; })")
    page.wait_for_function("Array.from(document.querySelectorAll('img[src]')).every(i => i.naturalWidth)")
    after = page.evaluate(height)
    case('phone: nothing moves when the photos arrive', before == after, (before, after))

    narrow = page.evaluate("""() => {
        const full = document.body.clientWidth - 20;
        return Array.from(document.querySelectorAll('.content'))
            .filter(e => e.clientWidth < full).map(e => [e.parentElement.id, e.clientWidth, full]);
    }""")
    case('phone: every section spans the page', not narrow, narrow)
    shots = page.evaluate("""() => Array.from(document.querySelectorAll('[style*="--entry-shot"]'))
        .map(e => e.getAttribute('style').match(/([^/]+\\.\\w+)/)[1])""")
    if shots:
        got = [s for s in shots if any(url.endswith('/' + s) for url in asked)]
        case(f'phone: none of its {len(shots)} hover images is downloaded', not got, got)
    small = page.evaluate("""() => Array.from(document.querySelectorAll('input, textarea'))
        .filter(e => parseFloat(getComputedStyle(e).fontSize) < 16).map(e => e.id)""")
    if page.locator('form').count():
        case('phone: no field small enough for an iPhone to zoom in on', not small, small)
    context.close()


def main():
    pages = sorted(p.name for p in ROOT.glob('*.html'))
    case(f'found the pages ({len(pages)})', len(pages) >= 5, pages)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name in pages:
            print(name)
            check_widths(browser, name)
            check_phone(browser, name)
        browser.close()
    print('\nall passed' if not failures else '\nFAILED:\n  ' + '\n  '.join(failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
