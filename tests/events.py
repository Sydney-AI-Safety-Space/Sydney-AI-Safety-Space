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
4-11 Dec 2026). It measures two lists: the calendar's upcoming events
today, and SAMPLE of its past events moved into the future, one a day,
as tall as SAMPLE of our events have ever been (Luma's own embed draws
them; only its answer to "which events are upcoming" is replaced). Luma never tells
the page its height, so a frame that is too short becomes a scroll box
inside the page; one far too tall is an empty panel. Either way the fix is
the heights under .calendar-embed in static/css/style.css.

Run from the repo root (the first time, `uv run --with playwright==1.65.3
playwright install chromium`):

    uv run --with playwright==1.65.3 python tests/events.py
    uv run --with playwright==1.65.3 python tests/events.py --luma
"""

import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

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
# The frame's standing height fits this many events on as many days: more
# than the calendar listed at once in 2026 outside conference week (2).
SAMPLE = 3
EMPTY_PANEL = 200  # px of frame below the taller list worth a note


def serve(context, allow_luma=False, events=None):
    """Serve SITE from the repo; block every other request, except Luma's
    when allow_luma. Given events, Luma's embed lists those as upcoming."""
    def route(r):
        url = r.request.url
        split = urllib.parse.urlsplit(url)
        host = split.hostname or ''
        if url.startswith(SITE + '/'):
            path = urllib.parse.unquote(split.path).lstrip('/')
            file = (ROOT / path).resolve()
            if file.is_relative_to(ROOT) and file.is_file():
                r.fulfill(path=str(file))
            else:
                r.fulfill(status=404, body='')
        elif allow_luma and any(host == h or host.endswith('.' + h) for h in LUMA_HOSTS):
            if (events is not None and host == 'api.luma.com'
                    and split.path == '/calendar/get-items'
                    and ('period', 'future') in urllib.parse.parse_qsl(split.query)):
                # Playwright adds the CORS headers Luma's credentialed
                # fetch needs; setting them here would replace those.
                r.fulfill(status=200, content_type='application/json',
                          body=json.dumps({'entries': events, 'has_more': False}))
            else:
                r.continue_()
        else:
            r.abort()
    context.route('**/*', route)


def load(browser, device, allow_luma=False, javascript=True, zone=None, events=None):
    context = browser.new_context(java_script_enabled=javascript,
                                  **{**device, **({'timezone_id': zone} if zone else {})})
    serve(context, allow_luma, events)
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


def fetch(url):
    request = urllib.request.Request(url, headers={
        # Luma refuses Python's default User-Agent.
        'User-Agent': 'sass-events-check/1.0 (+https://sydneyaisafetyspace.org)'})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode('utf-8')
    except (OSError, UnicodeDecodeError):
        return ''  # Luma unreachable; a case says so


def luma_calendar_id():
    found = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                      fetch(LUMA_CALENDAR), re.S)
    try:
        return json.loads(found.group(1))['props']['pageProps']['initialData']['data']['calendar']['api_id']
    except (AttributeError, KeyError, TypeError, ValueError):
        return None  # Luma changed its page; the case below says so


def sample_events():
    """SAMPLE of the calendar's past events as Luma's API gives them,
    moved to SAMPLE days in a row three weeks from now: the tallest list
    SAMPLE of our events can make. So it takes the fullest rows (a
    Waitlist or Sold Out badge, on its own line on phones, and a place),
    gives each the longest name the calendar has used, and puts them a day
    apart, so each sits under its own day heading in every zone. None if
    Luma gives fewer."""
    def fullness(entry):
        return (entry.get('registration_availability') in ('waitlist', 'sold-out'),
                bool((entry['event'].get('geo_address_info') or {}).get('city')))
    def moved(when, by):
        t = datetime.fromisoformat(when) + by
        return t.isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    text = fetch(f'https://api.luma.com/calendar/get-items?calendar_api_id={CALENDAR_ID}'
                 '&pagination_limit=20&period=past')
    first = (datetime.now(timezone.utc) + timedelta(weeks=3)).replace(
        hour=7, minute=30, second=0, microsecond=0)
    try:
        entries = json.loads(text)['entries']
        longest = max((entry['event']['name'] for entry in entries), key=len)
        events = sorted(entries, key=fullness, reverse=True)[:SAMPLE]
        for day, entry in enumerate(events):
            entry['event']['name'] = longest
            by = first + timedelta(days=day) - datetime.fromisoformat(entry['event']['start_at'])
            for item, key in ((entry['event'], 'start_at'), (entry['event'], 'end_at'),
                              (entry, 'start_at')):
                if item.get(key):
                    item[key] = moved(item[key], by)
    except (KeyError, TypeError, ValueError):
        return None  # Luma changed its API; the case below says so
    return events if len(events) == SAMPLE else None


def measure(page):
    """The frame's height, the height of what Luma draws in it, and how
    many events it lists."""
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
    return height, content, shown


def check_luma(browser, case, notes):
    found = luma_calendar_id()
    case(f'{LUMA_CALENDAR} is still calendar {CALENDAR_ID} (Luma says {found!r})',
         found == CALENDAR_ID)
    sample = sample_events()
    case(f'Luma gives {SAMPLE} of our past events to measure a full list with',
         sample is not None)
    lists = [('today\'s list', None)] + ([(f'{SAMPLE} sample events', sample)] if sample else [])
    for (label, device), zone in ((d, z) for d in (('desktop', DESKTOP), ('641 px', NARROW),
                                                   ('390 px phone', PHONE)) for z in ZONES):
        label = f'{label}, {zone.split("/")[-1].replace("_", " ")} time'
        tallest = 0
        for name, events in lists:
            context, page, errors = load(browser, device, allow_luma=True, zone=zone, events=events)
            inner = page.frame_locator('#upcoming iframe')
            try:
                inner.locator('text=/ AM| PM|No Upcoming Events/').first.wait_for(timeout=30000)
                loaded = True
            except Exception:
                loaded = False
            case(f'{label}, {name}: Luma\'s embed loads and lists events (or says there are none)',
                 loaded)
            if loaded:
                height, content, shown = measure(page)
                if events is not None:
                    case(f'{label}, {name}: Luma lists all {SAMPLE} ({shown})', shown == SAMPLE)
                case(f'{label}, {name}: the {height} px frame fits Luma\'s {content} px of content '
                     f'({shown} events), so there is no scroll box inside the page',
                     content <= height)
                tallest = max(tallest, content)
            context.close()
        # Today's list alone can be empty, so only the sample says the
        # frame is too tall.
        if sample and tallest and height - tallest > EMPTY_PANEL:
            notes.append(f'{label}: the frame is {height - tallest} px taller than the taller '
                         'list (an empty panel); lower .calendar-embed\'s height in style.css '
                         'if that lasts')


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
