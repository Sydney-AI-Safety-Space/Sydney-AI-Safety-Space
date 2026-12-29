"""Browser test for the newest headline under Integuide AI News on work.html.

The page's script asks news.integuide.com for it. Here a stand-in on this
machine answers, well and badly: a real server, so the browser's own rules about
reading another site's answers apply. The browser is given a dead proxy, so it
reaches nothing else. However it goes wrong, the page must look as it does
without JavaScript. Run from the repo root (the first time,
`uv run --with playwright==1.65.3 playwright install chromium`):

    uv run --with playwright==1.65.3 python tests/ai_news.py
    uv run --with playwright==1.65.3 python tests/ai_news.py --shots DIR
"""

import json
import mimetypes
import pathlib
import sys
import threading
import urllib.parse

from playwright.sync_api import sync_playwright

from form_server import Handler, serve

ROOT = pathlib.Path(__file__).resolve().parent.parent
NEWS = 'https://news.integuide.com/api/latest'
ALLOW = {'Access-Control-Allow-Origin': '*'}
HEADLINE = 'A lab pauses a model, and two others publish how they would'
failures = []


def case(name, ok, detail=''):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {detail}'}")
    if not ok:
        failures.append(name)


def issue(subject='Digest: ' + HEADLINE, run_date='2026-12-25'):
    return 200, json.dumps({'issue': {'subject': subject, 'run_date': run_date}}), ALLOW


class News(Handler):
    """Gives `reply`, (status, text, headers), once `ready` is set."""
    reply, ready = None, threading.Event()

    def do_GET(self):
        News.ready.wait(30)
        status, text, headers = News.reply
        self.answer(status, 'application/json', text, headers)


class Site(Handler):
    """This repo, with work.html asking the stand-in."""
    def do_GET(self):
        file = (ROOT / urllib.parse.urlsplit(self.path).path.lstrip('/')).resolve()
        if not (file.is_relative_to(ROOT) and file.is_file()):
            return self.send_error(404)
        data = file.read_bytes()
        if file.name == 'work.html':
            assert data.count(NEWS.encode()) == 1, 'work.html asks another address'
            data = data.replace(NEWS.encode(), Site.news.encode())
        self.send_response(200)
        self.send_header('Content-Type', mimetypes.guess_type(file.name)[0])
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def open_page(browser, reply, width=390, shot=None, late=False, **options):
    """work.html, once it has dealt with the reply, or let a late one go."""
    News.reply = reply
    News.ready.clear() if late else News.ready.set()
    context = browser.new_context(viewport={'width': width, 'height': 844}, **options)
    page = context.new_page()
    errors, ended = [], []
    page.on('pageerror', lambda e: errors.append(str(e)))
    for event in ('requestfinished', 'requestfailed'):
        page.on(event, lambda r: ended.append(r.url) if r.url == Site.news else None)
    page.goto(Site.address + '/work.html')
    if late:  # the script gives up after 5 seconds
        page.wait_for_timeout(5500)
        News.ready.set()
    for _ in range(100 if options.get('java_script_enabled', True) else 0):
        if ended:
            break
        page.wait_for_timeout(100)
    page.wait_for_timeout(200)  # for the script to deal with it
    if shot:
        page.screenshot(path=shot)
    line = page.locator('#latest-edition')
    seen = {'ended': len(ended), 'shown': line.evaluate('e => e.getClientRects().length > 0'), 'text': line.text_content(), 'errors': errors,
            'height': page.locator('.top-story').bounding_box()['height'],
            'inside': line.evaluate("e => [...e.children].map(c => c.outerHTML.split('>')[0] + '>')"),
            'sideways': page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')}
    context.close()
    return seen


def main():
    shots = pathlib.Path(sys.argv[sys.argv.index('--shots') + 1]) if '--shots' in sys.argv else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    Site.news = serve(News)[1] + '/api/latest'
    Site.address = serve(Site)[1]
    with sync_playwright() as p:
        browser = p.chromium.launch(proxy={'server': 'http://127.0.0.1:9', 'bypass': '127.0.0.1'})
        print('Without JavaScript')
        plain = open_page(browser, issue(), java_script_enabled=False)
        case('the entry is there, with no headline', not plain['shown'], plain)

        print('An edition')
        got = open_page(browser, issue())
        case('its date and headline', got['shown'] and got['text'] == f'Latest edition, 25 December 2026: {HEADLINE}', got)
        case('the headline links to AI News, and nothing else is added', got['inside'] == [
            '<a href="https://news.integuide.com/" target="_blank" rel="noopener" title="Opens in a new tab">'], got)
        got = open_page(browser, issue('Digest: <img src=x onerror=alert(1)> & <b>bold</b>'))
        case('HTML in it is shown as text', got['text'].endswith(': <img src=x onerror=alert(1)> & <b>bold</b>')
             and len(got['inside']) == 1, got)
        got = open_page(browser, issue('Digest: ' + 'seven ' * 60), width=360)
        case('a long one is cut after a whole word', got['text'].endswith('seven seven…') and len(got['text']) < 180, got)
        got = open_page(browser, issue('Digest: ' + 'x' * 400), width=360)
        case('one long word is cut, and stays on the page', got['text'].endswith('xx…') and len(got['text']) < 180
             and got['sideways'] <= 0, got)
        got = open_page(browser, issue('Digest:  Two\n lines\u202e and\u200b hidden\x00 marks'))
        case('odd spaces and invisible characters go', got['text'].endswith(': Two lines and hidden marks'), got)

        refused = (*issue()[:2], {})
        print('No headline to show: the page is as it is without JavaScript')
        for name, answer in {
            "the server doesn't allow this page to read it": refused,
            'an error page': (502, '<h1>Bad gateway</h1>', ALLOW),
            'an error, with an edition in it': (500, *issue()[1:]),
            'no edition': (200, '{"issue": null}', ALLOW),
            'a headline that is not text': issue({'a': 1}),
            'an empty headline': issue('Digest: \u200b '),
            'a date that is not one': issue(run_date='<b>today</b>'),
            'an edition that comes after more than 5 seconds': issue(),
        }.items():
            got = open_page(browser, answer, late='after' in name)
            case(name, got['ended'] == 1 and not got['shown'] and not got['text'] and got['height'] == plain['height'] and not got['errors'], got)

        if shots:
            for width in (390, 1280):
                open_page(browser, refused, width, shots / f'plain-{width}.png')
                open_page(browser, issue(), width, shots / f'headline-{width}.png')
        browser.close()
    print(f"\n{len(failures)} failed: {', '.join(failures)}" if failures else '\nAll passed')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
