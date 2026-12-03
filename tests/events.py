"""Checks for the upcoming events on events.html.

For every event (.event-item) it checks that:
- data-start and data-end are Sydney time with that date's UTC offset
  (+10:00, or +11:00 during daylight saving), and the end is after the start;
- the date and time printed on the page match them ("Mon 7th Dec
  10-11:30am", with an en dash and the time in its own span);
- the events are in date order;
- the title links to a Luma event, and the event either has a Register link
  to that same event, labelled for screen readers with the event's title, or
  says "Registration closed".
Then, in Chromium with its clock set from the page's own times, that the
page script removes events once they have ended and shows the "Nothing
scheduled" note when none are left. No events at all is fine: that is the
page between events. Every request except the page's own files is blocked.

With --luma it also reads the live calendar at LUMA_CALENDAR (one request,
no sign-in) and lists every difference: an event on Luma that is missing
from the page, or one whose title, times or registration state differ. That
is how to check the page is current; copy any change across by hand.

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
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = 'http://site.test'
SYDNEY = ZoneInfo('Australia/Sydney')
LUMA_CALENDAR = 'https://luma.com/sydney-ai-safety-space'
LUMA_EVENT = re.compile(r'^https://luma\.com/([A-Za-z0-9]+)$')


def day_label(dt):
    """Mon 7th Dec"""
    d = dt.day
    suffix = 'th' if 11 <= d <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d % 10, 'th')
    return f'{dt:%a} {d}{suffix} {dt:%b}'


def time_label(start, end):
    """10–11:30am, 10am–12pm, 6:30–9:30pm"""
    def clock(dt):
        h = dt.hour % 12 or 12
        return str(h) if dt.minute == 0 else f'{h}:{dt.minute:02d}'

    def half(dt):
        return 'am' if dt.hour < 12 else 'pm'

    first = clock(start) + ('' if half(start) == half(end) else half(start))
    return f'{first}–{clock(end)}{half(end)}'


def serve(context, edit_page=None):
    """Serve SITE from the repo and block every other request. edit_page,
    if given, rewrites events.html's text on its way to the browser."""
    def route(r):
        url = r.request.url
        if url.startswith(SITE + '/'):
            path = urllib.parse.unquote(urllib.parse.urlsplit(url).path).lstrip('/')
            file = (ROOT / path).resolve()
            if edit_page and path == 'events.html':
                r.fulfill(body=edit_page(file.read_text(encoding='utf-8')),
                          content_type='text/html; charset=utf-8')
            elif file.is_relative_to(ROOT) and file.is_file():
                r.fulfill(path=str(file))
            else:
                r.fulfill(status=404, body='')
        else:
            r.abort()
    context.route('**/*', route)


READ_EVENTS = '''els => els.map(el => {
    const date = el.querySelector('.work-date');
    const time = date && date.querySelector('.event-time');
    const title = el.querySelector('h4 a');
    const register = el.querySelector('a.event-register');
    const label = register && register.getAttribute('aria-label');
    const closed = el.querySelector('.event-closed');
    return {
        start: el.getAttribute('data-start'),
        end: el.getAttribute('data-end'),
        when: date ? date.textContent.replace(/\s+/g, ' ').trim() : null,
        time: time ? time.textContent.trim() : null,
        title: title ? title.textContent.trim().replace(/\\s+/g, ' ') : null,
        href: title ? title.getAttribute('href') : null,
        register: register ? register.getAttribute('href') : null,
        label: label,
        closed: closed ? closed.textContent.trim() : null,
    };
})'''


def sydney_time(value):
    """The datetime if value is an ISO time with Sydney's offset for that
    moment, else None."""
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None or dt.utcoffset() != dt.astimezone(SYDNEY).utcoffset():
        return None
    return dt


def check_markup(events, case):
    starts = []
    for e in events:
        name = e['title'] or '(no title link)'
        start, end = sydney_time(e['start']), sydney_time(e['end'])
        case(f'{name}: data-start and data-end are Sydney time, end after start',
             start is not None and end is not None and end > start)
        if start and end:
            starts.append(start)
            day, time = day_label(start), time_label(start, end)
            case(f'{name}: shows "{day} {time}"', (e['when'], e['time']) == (f'{day} {time}', time))
        case(f'{name}: title links to a Luma event', bool(e['href'] and LUMA_EVENT.match(e['href'])))
        case(f'{name}: has a Register link to the same event, or says "Registration closed"',
             (e['register'] == e['href']) != (e['closed'] == 'Registration closed'))
        if e['register']:
            case(f'{name}: its Register link is labelled "Register on Luma: <title>"',
                 e['label'] == f'Register on Luma: {e["title"]}')
    case('events are in date order', starts == sorted(starts))


def check_script(browser, events, case):
    """Load the page at times taken from its own events: before any has
    ended, just after the first ends, and after the last ends. With no
    events, load it now."""
    def load(now, edit_page=None):
        context = browser.new_context()
        serve(context, edit_page)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        page.clock.set_fixed_time(now)
        page.goto(SITE + '/events.html')
        shown = [e['title'] for e in page.eval_on_selector_all('.event-item', READ_EVENTS)]
        note = page.locator('.no-events').is_visible()
        context.close()
        return shown, note, errors

    ends = sorted(sydney_time(e['end']) for e in events)
    moments = ([ends[0] - timedelta(days=1), ends[0] + timedelta(minutes=1),
                ends[-1] + timedelta(minutes=1)] if ends else [datetime.now(SYDNEY)])
    for now in moments:
        shown, note, errors = load(now)
        left = [e['title'] for e in events if sydney_time(e['end']) >= now]
        case(f'at {now:%a %d %b %H:%M}: {len(left)} of {len(events)} listed, '
             f'"Nothing scheduled" {"shown" if not left else "hidden"}, no script errors',
             shown == left and note == (not left) and not errors)
    if ends:
        shown, note, errors = load(moments[-1], lambda html: re.sub(r' data-end="[^"]*"', '', html))
        case('an event missing its data-end stays listed', shown == [e['title'] for e in events]
             and not note and not errors)


def printable(text):
    """Luma's text with control characters dropped, so printing it can't
    send escape sequences to the terminal."""
    return ''.join(c for c in str(text) if c.isprintable())


def luma_differences(events):
    """Compare the page with Luma's upcoming events; return what differs."""
    request = urllib.request.Request(LUMA_CALENDAR, headers={
        # Luma refuses Python's default User-Agent.
        'User-Agent': 'sass-events-check/1.0 (+https://sydneyaisafetyspace.org)'})
    with urllib.request.urlopen(request, timeout=30) as response:
        html = response.read().decode('utf-8')
    found = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                      html, re.S)
    if not found:
        return [f'could not find the event data on {LUMA_CALENDAR}: Luma may have changed the page']
    data = json.loads(found.group(1))['props']['pageProps']['initialData']['data']
    entries = data['upcoming']['entries']
    differences = []
    if data['upcoming'].get('has_more'):
        differences.append('Luma lists more events than its first page shows: check the rest by hand')

    def when(value):
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(SYDNEY)

    page = {LUMA_EVENT.match(e['href']).group(1): e
            for e in events if e['href'] and LUMA_EVENT.match(e['href'])}
    now = datetime.now(timezone.utc)
    on_luma = set()
    for entry in entries:
        ev = entry['event']
        url, start, end = printable(ev['url']), when(ev['start_at']), when(ev['end_at'])
        on_luma.add(url)
        label = f'{day_label(start)} {time_label(start, end)} "{printable(ev["name"])}" https://luma.com/{url}'
        if ev.get('visibility') != 'public':
            differences.append(f'{label}: visibility is {printable(ev.get("visibility"))!r}, so leave it off the site')
            continue
        mine = page.get(url)
        if mine is None:
            differences.append(f'missing from the page: {label}')
            continue
        if mine['title'] != ev['name']:
            differences.append(f'{label}: the page calls it "{mine["title"]}"')
        if sydney_time(mine['start']) != start or sydney_time(mine['end']) != end:
            differences.append(f'{label}: the page has {mine["start"]} to {mine["end"]}, '
                               f'Luma has {start.isoformat()} to {end.isoformat()}')
        state = printable(entry.get('registration_availability'))
        if (state == 'open') != bool(mine['register']):
            shown = 'a Register link' if mine['register'] else '"Registration closed"'
            differences.append(f'{label}: Luma says registration is {state!r}, the page shows {shown}')
    for url, e in page.items():
        if url not in on_luma and sydney_time(e['end']) and sydney_time(e['end']) > now:
            differences.append(f'on the page but not on Luma\'s upcoming list (cancelled? moved?): '
                               f'"{e["title"]}" https://luma.com/{url}')
    return differences


def main():
    failures = []

    def case(name, ok):
        print(f'  {"ok  " if ok else "FAIL"} {name}')
        if not ok:
            failures.append(name)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            context = browser.new_context(java_script_enabled=False)
            serve(context)
            page = context.new_page()
            page.goto(SITE + '/events.html')
            events = page.eval_on_selector_all('.event-item', READ_EVENTS)
            rows = page.eval_on_selector_all('#upcoming .work-list > *', 'els => els.length')
            context.close()
            print(f'{len(events)} events on the page')
            # Guards against a mistyped class, which would hide a row from
            # every check here and from the page script.
            case('every row under Upcoming Events is an .event-item', rows == len(events))
            check_markup(events, case)
            if not failures:
                check_script(browser, events, case)
        finally:
            browser.close()

    if '--luma' in sys.argv:
        print(f'\ncompared with {LUMA_CALENDAR}')
        differences = luma_differences(events)
        for d in differences:
            print(f'  DIFF {d}')
        if not differences:
            print('  the page matches Luma')
        failures += differences

    print('\nall passed' if not failures else f'\nFAILED: {len(failures)}')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
