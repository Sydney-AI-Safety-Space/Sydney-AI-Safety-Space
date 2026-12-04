"""Checks for the upcoming events on events.html, which are Luma's own
embed of our calendar (an iframe), not rows written here.

By default nothing leaves this machine: the page's own files are served
from the repo and every other request is blocked, which is also what a
visitor sees when Luma is slow or blocked. It checks that:
- Upcoming Events holds one frame, showing EMBED (our calendar, dark,
  compact list) in a sandbox that keeps it from navigating this page, and
  no hand-written event rows are left over;
- the link to the calendar on Luma sits above the frame and shows with
  Luma blocked and with JavaScript off;
- on a 390 px phone the frame spans the column (the layout once shrank it
  to an iframe's default 300 px).

With --luma it also loads the real embed (reading Luma, no sign-in) and
checks that the calendar id is still ours and that the frame is at least
as tall as Luma's content: at desktop width, at 641 px (Luma's tall layout
starts there, before the site's 640 px phone breakpoint) and on a 390 px
phone, each in four time zones spread round the world. Luma groups
events by the visitor's own day, so a time zone can add day headings, and
which zone is tallest depends on the events' times (New York, for
4-11 Dec 2026). Luma never tells
the page its height, so a frame that is too short becomes a scroll box
inside the page; one far too tall is an empty panel. Either way the fix is
the heights under .calendar-embed in static/css/style.css.

Run from the repo root (the first time, `uv run --with playwright==1.58.0
playwright install chromium`):

    uv run --with playwright==1.58.0 python tests/events.py
    uv run --with playwright==1.58.0 python tests/events.py --luma
"""

import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = 'http://site.test'
CALENDAR_ID = 'cal-D8aO8zk0eilCwAc'
LUMA_CALENDAR = 'https://luma.com/sydney-ai-safety-space'
EMBED = f'https://luma.com/embed/calendar/{CALENDAR_ID}/events?lt=dark&compact=true'
# What the embed itself loads; with --luma these are let through.
LUMA_HOSTS = ('luma.com', 'lu.ma', 'lumacdn.com', 'fonts.googleapis.com', 'fonts.gstatic.com')
# A fixed locale and zone, so results don't depend on this machine; Luma
# prints "10:00 AM" in en-US.
BASE = {'locale': 'en-US', 'timezone_id': 'Australia/Sydney'}
DESKTOP = {**BASE, 'viewport': {'width': 1280, 'height': 900}}
NARROW = {**BASE, 'viewport': {'width': 641, 'height': 900}}
PHONE = {**BASE, 'viewport': {'width': 390, 'height': 844}, 'is_mobile': True, 'has_touch': True}
ZONES = ('Australia/Sydney', 'America/New_York', 'America/Los_Angeles', 'Europe/London')
EMPTY_PANEL = 400  # px of frame below Luma's content worth a note


def serve(context, allow_luma=False):
    """Serve SITE from the repo; block every other request, except Luma's
    when allow_luma."""
    def route(r):
        url = r.request.url
        host = urllib.parse.urlsplit(url).hostname or ''
        if url.startswith(SITE + '/'):
            path = urllib.parse.unquote(urllib.parse.urlsplit(url).path).lstrip('/')
            file = (ROOT / path).resolve()
            if file.is_relative_to(ROOT) and file.is_file():
                r.fulfill(path=str(file))
            else:
                r.fulfill(status=404, body='')
        elif allow_luma and any(host == h or host.endswith('.' + h) for h in LUMA_HOSTS):
            r.continue_()
        else:
            r.abort()
    context.route('**/*', route)


def load(browser, device, allow_luma=False, javascript=True, zone=None):
    context = browser.new_context(java_script_enabled=javascript,
                                  **{**device, **({'timezone_id': zone} if zone else {})})
    serve(context, allow_luma)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda err: errors.append(str(err)))
    page.goto(SITE + '/events.html')
    return context, page, errors


def same_embed(src):
    """True if src is EMBED, whatever the order of its query."""
    a, b = urllib.parse.urlsplit(src or ''), urllib.parse.urlsplit(EMBED)
    return ((a.scheme, a.netloc, a.path) == (b.scheme, b.netloc, b.path)
            and sorted(urllib.parse.parse_qsl(a.query, keep_blank_values=True))
            == sorted(urllib.parse.parse_qsl(b.query, keep_blank_values=True)))


def check_offline(browser, case):
    for label, javascript in (('Luma blocked', True), ('JavaScript off', False)):
        context, page, errors = load(browser, PHONE, javascript=javascript)
        if javascript:
            frames = page.eval_on_selector_all('#upcoming iframe',
                                               'els => els.map(e => e.getAttribute("src"))')
            case('Upcoming Events holds one frame, showing our calendar (dark, compact)',
                 len(frames) == 1 and same_embed(frames[0]))
            sandbox = page.get_attribute('#upcoming iframe', 'sandbox')
            case('the frame is sandboxed, so Luma can never navigate this page',
                 sandbox is not None and 'allow-top-navigation' not in sandbox.lower())
            case('no hand-written event rows are left over',
                 page.locator('.event-item, .event-register, .no-events').count() == 0)
        link = page.locator('#upcoming .events-note a')
        frame = page.locator('#upcoming iframe')
        above = (link.count() == 1 and frame.count() == 1
                 and link.bounding_box()['y'] < frame.bounding_box()['y'])
        case(f'{label}: the link to Luma shows above the frame',
             above and link.is_visible() and link.get_attribute('href') == LUMA_CALENDAR)
        if javascript:
            # The nav bar always spans the page's column; the section
            # holding the frame can shrink with it, so it can't be the yardstick.
            column = page.evaluate("document.querySelector('.site-nav').clientWidth")
            width = page.evaluate("document.querySelector('#upcoming iframe').clientWidth")
            case(f'390 px phone: the frame spans the page column ({width} of {column} px)', width == column)
            case(f'{label}: no script errors', not errors)
        context.close()


def luma_calendar_id():
    request = urllib.request.Request(LUMA_CALENDAR, headers={
        # Luma refuses Python's default User-Agent.
        'User-Agent': 'sass-events-check/1.0 (+https://sydneyaisafetyspace.org)'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            html = response.read().decode('utf-8')
    except OSError:
        return None  # Luma unreachable; the case below says so
    found = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                      html, re.S)
    try:
        return json.loads(found.group(1))['props']['pageProps']['initialData']['data']['calendar']['api_id']
    except (AttributeError, KeyError, TypeError, ValueError):
        return None  # Luma changed its page; the case below says so


def check_luma(browser, case, notes):
    found = luma_calendar_id()
    case(f'{LUMA_CALENDAR} is still calendar {CALENDAR_ID} (Luma says {found!r})',
         found == CALENDAR_ID)
    for (label, device), zone in ((d, z) for d in (('desktop', DESKTOP), ('641 px', NARROW),
                                                   ('390 px phone', PHONE)) for z in ZONES):
        label = f'{label}, {zone.split("/")[-1].replace("_", " ")} time'
        context, page, errors = load(browser, device, allow_luma=True, zone=zone)
        inner = page.frame_locator('#upcoming iframe')
        try:
            inner.locator('text=/ AM| PM|No Upcoming Events/').first.wait_for(timeout=30000)
            loaded = True
        except Exception:
            loaded = False
        case(f'{label}: Luma\'s embed loads and lists events (or says there are none)', loaded)
        if loaded:
            page.wait_for_timeout(1000)
            frame = next(f for f in page.frames if 'embed/calendar' in f.url)
            height = page.evaluate("document.querySelector('#upcoming iframe').clientHeight")
            # A document is never shorter than its frame, so shrink the
            # frame to measure what Luma draws.
            page.evaluate("document.querySelector('#upcoming iframe').style.height = '50px'")
            page.wait_for_timeout(500)
            content = frame.evaluate('document.scrollingElement.scrollHeight')
            page.evaluate("document.querySelector('#upcoming iframe').style.height = ''")
            shown = len(re.findall(r'\b\d{1,2}:\d{2}\s[AP]M\b', frame.evaluate('document.body.innerText')))
            case(f'{label}: the {height} px frame fits Luma\'s {content} px of content '
                 f'({shown} events), so there is no scroll box inside the page', content <= height)
            if height - content > EMPTY_PANEL:
                notes.append(f'{label}: the frame is {height - content} px taller than Luma\'s '
                             'content (an empty panel); lower .calendar-embed\'s height in '
                             'style.css if that lasts')
        context.close()


def main():
    failures, notes = [], []

    def case(name, ok):
        print(f'  {"ok  " if ok else "FAIL"} {name}')
        if not ok:
            failures.append(name)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            print('offline (Luma blocked)')
            check_offline(browser, case)
            if '--luma' in sys.argv:
                print('\nwith Luma')
                check_luma(browser, case, notes)
        finally:
            browser.close()

    for n in notes:
        print(f'  NOTE {n}')
    print('\nall passed' if not failures else f'\nFAILED: {len(failures)}')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
