"""Browser test for Recent Activity on the home page.

The page's script fills it in from events.html and work.html. Here a server on
this machine gives those pages as they are, changed, and broken. However it goes
wrong, the section must stay as it is without JavaScript. The browser is given a
dead proxy, so it reaches nothing else. Run from the repo root (the first time,
`uv run --with playwright==1.65.3 playwright install chromium`):

    uv run --with playwright==1.65.3 python tests/recent_activity.py
"""

import mimetypes
import pathlib
import sys
import urllib.parse

from playwright.sync_api import sync_playwright

from form_server import Handler, serve

ROOT = pathlib.Path(__file__).resolve().parent.parent
EVENTS, WORK = ((ROOT / name).read_text() for name in ('events.html', 'work.html'))
READ = '''() => [...document.querySelectorAll('#recent .recent-columns > div')].map(column =>
    [...column.querySelectorAll('.discussion-item')].map(item => ({
        photo: item.querySelector('img')?.getAttribute('src') ?? null,
        date: item.querySelector('.discussion-date').textContent,
        title: item.querySelector('h4 a').firstChild.textContent,
        link: item.querySelector('h4 a').getAttribute('href'),
        tab: item.querySelector('h4 a').target,
        source: item.querySelector('.discussion-source').textContent})))'''
failures = []


def case(name, ok, detail=''):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {detail}'}")
    if not ok:
        failures.append(name)


class Site(Handler):
    """This repo, with the pages in `changed`, {name: (status, text)}, in place of its own."""
    changed = {}

    def do_GET(self):
        file = (ROOT / urllib.parse.urlsplit(self.path).path.lstrip('/')).resolve()
        if not (file.is_relative_to(ROOT) and file.is_file()):
            return self.send_error(404)
        status, text = Site.changed.get(file.name, (200, None))
        data = file.read_bytes() if text is None else text.encode()
        self.send_response(status)
        self.send_header('Content-Type', mimetypes.guess_type(file.name)[0])
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def swap(page, *pairs):
    """The page with the first of each pair, which must be there, changed to the second."""
    for old, new in pairs:
        assert old in page, f'not on the page: {old}'
        page = page.replace(old, new, 1)
    return page


def home(browser, width=1280, script=True, **changed):
    """What Recent Activity shows, [events, work], once the script is done."""
    Site.changed = {f'{name}.html': answer for name, answer in changed.items()}
    context = browser.new_context(viewport={'width': width, 'height': 844}, java_script_enabled=script)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.add_init_script('''if (window === top) addEventListener('DOMContentLoaded', () => { window.changes = 0;
        new MutationObserver(list => window.changes += list.length)
            .observe(document.querySelector('#recent'), {childList: true, subtree: true}); })''')
    page.goto(Site.address + '/index.html', wait_until='load')
    page.wait_for_timeout(500)  # for the script to deal with the pages
    seen = {'shows': page.evaluate(READ), 'errors': errors, 'changes': page.evaluate('window.changes') if script else 0,
            'sideways': page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')}
    context.close()
    return seen


def main():
    Site.address = serve(Site)[1]
    with sync_playwright() as p:
        browser = p.chromium.launch(proxy={'server': 'http://127.0.0.1:9', 'bypass': '127.0.0.1'})
        plain = home(browser, script=False)['shows']
        case('without JavaScript: one event with a photo, and three pieces', len(plain[0]) == 1 and plain[0][0]['photo']
             and len(plain[1]) == 3, plain)

        print('The pages as they are')
        now = home(browser)
        shows = now['shows']
        case('one event with a photo, and three pieces', len(shows[0]) == 1 and shows[0][0]['photo'] and len(shows[1]) == 3
             and not now['errors'], now)
        case('each has a date, title, link and source', all(all(i[k] for k in ('date', 'title', 'link', 'source'))
             for column in shows for i in column), shows)
        if shows == plain:
            case('nothing on the page moves when it is up to date', now['changes'] == 0, now)

        print('A newer event and a newer piece')
        event = '''<div class="discussion-item">
            <img class="recent-photo" src="static/photos/new-event.jpg" width="800" height="602" loading="lazy" alt="New">
            <p class="discussion-date">8&ndash;9 January 2027</p><h3><a href="https://luma.com/new">A New &amp; Better Event</a></h3>
            <p class="discussion-source">A talk</p></div>'''
        piece = '''<div class="work-item"><details class="about"><summary><h4>Fish &amp; <i>Chips</i></h4>
            <span class="work-source"><span class="work-date">9 January 2027</span> &middot; <b>Ann Other</b> &middot; Substack</span>
            <span class="subject">Policy</span></summary><p class="entry-desc">About fish.</p>
            <p class="entry-link"><a href="https://example.com/fish" target="_blank" rel="noopener">Read it in full</a></p></details></div>'''
        before = EVENTS.index('<div class="discussion-item">', EVENTS.index('id="past-events"'))
        events = EVENTS[:before] + event + EVENTS[before:]
        before = WORK.index('<div class="work-item"', WORK.index('class="latest"'))
        work = WORK[:before] + piece + WORK[before:]
        for width in (1280, 360):
            got = home(browser, width, events=(200, events), work=(200, work))
            case(f'{width}px: the new event takes the old one\'s place', got['shows'][0] == [{'photo': 'static/photos/new-event.jpg',
                 'date': '8–9 January 2027', 'title': 'A New & Better Event', 'link': 'https://luma.com/new', 'tab': '',
                 'source': 'A talk'}], got)
            case(f'{width}px: the new piece is first, and the oldest goes', got['shows'][1] == [{'photo': None,
                 'date': '9 January 2027', 'title': 'Fish & Chips', 'link': 'https://example.com/fish', 'tab': '_blank',
                 'source': 'Ann Other · Substack'}, *shows[1][:2]], got)
            case(f'{width}px: nothing scrolls sideways', got['sideways'] <= 0 and not got['errors'], got)

        print('Nothing to show: that column is as it is without JavaScript, and the other still fills')
        for name, answer in {'an error page': (500, None), 'a page with nothing on it': (200, '<h1>Hello</h1>'),
                             'a page with an entry half written': None}.items():
            got = home(browser, events=answer or (200, swap(events, ('class="discussion-source">A talk', 'class="other">'))),
                       work=(200, work))
            case(f'events.html: {name}', got['shows'][0] == plain[0] and got['shows'][1][0]['title'] == 'Fish & Chips'
                 and not got['errors'], got)
            got = home(browser, work=answer or (200, swap(work, ('class="entry-link"', 'class="other"'))), events=(200, events))
            case(f'work.html: {name}', got['shows'][1] == plain[1] and got['shows'][0][0]['link'] == 'https://luma.com/new'
                 and not got['errors'], got)
        browser.close()
    print(f"\n{len(failures)} failed: {', '.join(failures)}" if failures else '\nAll passed')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
