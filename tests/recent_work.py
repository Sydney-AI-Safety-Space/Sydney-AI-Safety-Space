"""Offline test for tools/recent_work.py, which lists what members have
published since work.html was last brought up to date. The feeds and pages
here are made up, and nothing leaves this machine.

    python3 tests/recent_work.py
"""

import contextlib
import io
import pathlib
import sys
import tempfile
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'tools'))
import recent_work as tool  # noqa: E402

failures = []


def case(name, ok, detail=''):
    print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else f': {detail}'}")
    if not ok:
        failures.append(name)


def rss(*posts):
    return ('<rss><channel><title>A blog</title>' + ''.join(
        f'<item><title><![CDATA[{title}]]></title><link>{link}</link><pubDate>{when}</pubDate></item>'
        for title, link, when in posts) + '</channel></rss>').encode()


def atom(*posts):
    return ('<feed xmlns="http://www.w3.org/2005/Atom">' + ''.join(
        f'<entry><title>{title}</title><link href="{link}"/><published>{when}</published>'
        + ''.join(f'<author><name>{a}</name><affiliation>A university</affiliation></author>' for a in authors) + '</entry>'
        for title, link, when, authors in posts) + '</feed>').encode()


def entry(when, link, title, source):
    return (f'<div class="work-item"><details class="about"><summary><h4>{title}</h4>'
            f'<span class="work-source"><span class="work-date">{when}</span> &middot; {source}</span></summary>'
            f'<p class="entry-desc">About it</p><p class="entry-link"><a href="{link}">Read it in full</a></p></details></div>')


OLD_PAPER = [('An old paper', 'http://arxiv.org/abs/2501.00001v1', '2025-01-02T01:00:00Z', ['Cy Fox'])]


def run(web, entries, members=('Ann Lee', 'Bo Ray', 'Cy Fox', 'Flo Day'), papers=OLD_PAPER,
        empty=('https://forum.test/feed',)):
    """The exit code and output, with `web` standing in for the internet."""
    def fetch(url):
        if url.startswith('https://export.arxiv.org/'):
            return atom(*papers)
        return web[url]
    tool.fetch = fetch
    tool.time.sleep = lambda seconds: None
    tool.MEMBERS = {'Ann Lee': ['https://ann.test/feed', 'https://forum.test/feed'], 'Bo Ray': [], 'Cy Fox': [],
                    'Flo Day': []}
    tool.WORKPLACES = {'https://lab.test/feed': ['Bo Ray']}
    tool.ARXIV, tool.ALSO_KNOWN_AS = ['Cy Fox'], {'Cyrus Fox': 'Cy Fox'}
    tool.BY_HAND = {}
    tool.LEFT_OFF = {'https://ann.test/holiday'}
    tool.EMPTY = empty
    with tempfile.TemporaryDirectory() as folder:
        tool.ROOT = pathlib.Path(folder)
        (tool.ROOT / 'work.html').write_text(''.join(entries))
        (tool.ROOT / 'members.html').write_text(''.join(f'<span class="member-name"><a href="#">{m}</a></span>' for m in members))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = tool.main(today=date(2026, 12, 24))
    return code, out.getvalue()


ON_PAGE = entry('9 November 2026', 'https://ann.test/on-page', 'What&rsquo;s on the page', 'Ann Lee &middot; Blog')
QUIET = {
    'https://ann.test/feed': rss(('What’s on the page', 'https://ann.test/on-page', 'Mon, 09 Nov 2026 01:00:00 GMT'),
                                 ('Older', 'https://ann.test/older', 'Thu, 08 Oct 2026 01:00:00 GMT')),
    'https://forum.test/feed': rss(),
    'https://lab.test/feed': rss(('Long ago', 'https://lab.test/gone', 'Mon, 01 Dec 2025 01:00:00 GMT')),
}

print('Nothing new')
code, out = run(QUIET, [ON_PAGE])
case('says so, and exits 0', code == 0 and 'yet (0)' in out and 'Problems' not in out, out)
case('no workplace feed to open by hand', 'only goes back' not in out, out)
case('names a member with nowhere to look, and no others', 'look for: Flo Day\n' in out, out)
case('names those whose papers it does not search for', '(common names): Ann Lee, Bo Ray, Flo Day\n' in out, out)

print('New posts')
code, out = run({
    **QUIET,
    'https://ann.test/feed': rss(
        ('New &amp; good', 'https://ann.test/new', 'Wed, 23 Dec 2026 23:24:54 GMT'),
        ('Same day', 'https://ann.test/same-day', 'Mon, 09 Nov 2026 05:00:00 GMT'),
        ('Holiday', 'https://ann.test/holiday', 'Tue, 01 Dec 2026 01:00:00 GMT'),
        ("Ann Lee's Shortform", 'https://ann.test/short', 'Tue, 01 Dec 2026 01:00:00 GMT'),
        ('Older', 'https://ann.test/older', 'Thu, 08 Oct 2026 01:00:00 GMT')),
    'https://forum.test/feed': rss(
        ('New & good', 'https://forum.test/new', 'Thu, 24 Dec 2026 01:00:00 GMT'),
        ("What's on the page", 'https://forum.test/on-page', 'Tue, 10 Nov 2026 01:00:00 GMT')),
    'https://lab.test/feed': rss(
        ('By Bo', 'https://lab.test/by-bo', 'Tue, 01 Dec 2026 01:00:00 GMT'),
        ('By another', 'https://lab.test/other', 'Tue, 01 Dec 2026 01:00:00 GMT'),
        ('Long ago', 'https://lab.test/gone', 'Mon, 01 Dec 2025 01:00:00 GMT')),
    'https://lab.test/by-bo': b'<p>By <b>Bo\n Ray</b></p>',
    'https://lab.test/other': b'<p>By Di Orr</p>',
}, [ON_PAGE], empty=(), papers=[('A paper', 'http://arxiv.org/abs/2612.00001v2', '2026-12-02T01:00:00Z', ['Di Orr', 'Cyrus Fox']),
                                ('Not ours', 'http://arxiv.org/abs/2612.00002v1', '2026-12-02T01:00:00Z', ['Di Orr'])])
case('exits 1', code == 1)
case("a new post, dated by Sydney's clock", '2026-12-24  Ann Lee: New & good' in out, out)
case('a cross-post is listed once', out.count('New & good') == 1, out)
case('a second post on the day of the entry on the page', 'Same day' in out, out)
case('not a post that is on the page, or its cross-post', 'on the page' not in out, out)
case('nothing older, left off, or a shortform', not any(x in out for x in ('Older', 'Holiday', 'Shortform')), out)
case("a workplace post that names a member, and no others", 'Bo Ray: By Bo  (names them' in out
     and 'By another' not in out and 'Long ago' not in out, out)
case('gives the links', ' https://ann.test/new\n' in out and ' https://lab.test/by-bo\n' in out, out)
case('a feed that goes back far enough is not on the list to open', 'only goes back' not in out, out)
case('a paper, under the name on members.html and with an affiliation', 'Cy Fox: A paper' in out and 'Not ours' not in out, out)
case('no problems', 'Problems' not in out, out)

print('From before the newest entry on the page')
code, out = run({
    **QUIET,
    'https://ann.test/feed': rss(('Unseen while the feed was down', 'https://ann.test/unseen', 'Fri, 13 Nov 2026 01:00:00 GMT'),
                                 ('Too old', 'https://ann.test/old', 'Tue, 10 Nov 2026 01:00:00 GMT')),
}, [entry('12 December 2026', 'https://x.test/paper', 'Paper', 'Ann Lee and Cy Fox'), ON_PAGE], papers=[
    ('Shown late', 'http://arxiv.org/abs/2612.00003v1', '2026-12-08T01:00:00Z', ['Cy Fox']),
    ('Too old as well', 'http://arxiv.org/abs/2611.00004v1', '2026-11-10T01:00:00Z', ['Cy Fox'])])
case('a post and a paper from the 30 days before it', 'Ann Lee: Unseen' in out and 'Cy Fox: Shown late' in out, out)
case('nothing from longer before', 'Too old' not in out and 'yet (2)' in out, out)

print('A second version')
code, out = run({**QUIET, 'https://ann.test/feed': rss(
    ('What’s on the page v2', 'https://ann.test/second', 'Tue, 01 Dec 2026 01:00:00 GMT'))},
    [entry('1 December 2026', 'https://arxiv.org/abs/2612.00005', 'Its first title', 'Cy Fox'), ON_PAGE],
    papers=[('Its second title', 'http://arxiv.org/abs/2612.00005v2', '2026-12-01T01:00:00Z', ['Cy Fox'])])
case('of a post is listed', 'on the page v2' in out, out)
case('of a paper that is on the page is not', 'yet (1)' in out and 'Its second title' not in out, out)

print('Things that need a look')
code, out = run({**QUIET, 'https://lab.test/feed': rss(
    ('By another', 'https://lab.test/other', 'Tue, 01 Dec 2026 01:00:00 GMT')),
    'https://lab.test/other': b'<p>By Di Orr</p>'}, [ON_PAGE, entry('May 2026', 'https://x.test/1', 'May', 'Bo Ray')])
case("a workplace feed that starts after the member's entry", 'Bo Ray: this feed only goes back to 2026-12-01, '
     'so look on the site from 2026-04-01' in out, out)
for name, web, papers in (("a member's", {'https://ann.test/feed': rss()}, OLD_PAPER),
                          ("a workplace's", {'https://lab.test/feed': rss()}, OLD_PAPER), ("arXiv's", {}, [])):
    code, out = run({**QUIET, **web}, [ON_PAGE], papers=papers)
    case(f'{name} feed with nothing in it', code == 1 and 'Problems (1)' in out and 'nothing at all in' in out, out)
code, out = run(QUIET, [ON_PAGE], papers=[('Error', 'http://arxiv.org/api/errors', '2026-12-24T01:00:00Z', ['arXiv'])])
case('an answer from arXiv that is an error', code == 1 and 'arXiv gave no paper by any member' in out, out)
code, out = run({**QUIET, 'https://forum.test/feed': rss(('A first', 'https://forum.test/1', 'Mon, 01 Dec 2025 01:00:00 GMT'))},
                [ON_PAGE])
case('a first post in a feed that had none', code == 1 and 'take it out of EMPTY: https://forum.test/feed' in out, out)
code, out = run({k: v for k, v in QUIET.items() if 'forum' not in k}, [ON_PAGE])
case('a feed that will not load', code == 1 and 'could not read https://forum.test/feed' in out, out)
code, out = run({**QUIET, 'https://forum.test/feed': b'<html><body>Checking your browser</body></html>'}, [ON_PAGE])
case('a feed that is now a web page', code == 1 and 'could not read https://forum.test/feed: not a feed' in out, out)
code, out = run(QUIET, [ON_PAGE], members=('Ann Lee', 'Bo Ray', 'Flo Day', 'Di Orr'))
case('a new member, and one who has left', code == 1 and 'Di Orr is on members.html but not' in out
     and 'Cy Fox is in tools/recent_work.py but not' in out, out)
code, out = run(QUIET, [ON_PAGE, entry('May 2026', 'https://x.test/1', 'May', 'Bo Ray'),
                        entry('1 June 2026', 'https://x.test/2', 'June', 'Cy Fox')])
case('entries out of order', code == 1 and 'work.html is not newest first' in out, out)
GROUP = '<div class="entry-group">'
code, out = run(QUIET, [GROUP, entry('May 2026', 'https://x.test/1', 'May', 'Bo Ray'), GROUP, ON_PAGE])
case('a newer entry in a later group is not out of order', code == 0 and 'is not newest first' not in out, out)
code, out = run(QUIET, [entry('Every day', 'https://x.test/2', 'A newsletter', 'Cy Fox'), ON_PAGE,
                        entry('1 December 2025', 'https://x.test/1', 'Last year', 'Bo Ray')])
case('an entry over a year old, but not the daily one at the top', code == 1 and 'taking it off: Last year' in out
     and 'is not newest first' not in out and 'A newsletter' not in out, out)

print(f"\n{len(failures)} failed: {', '.join(failures)}" if failures else '\nAll passed')
sys.exit(1 if failures else 0)
