"""Offline test for the weekly contact form check (.github/scripts).

Runs the real scripts against a stand-in site and server on this machine
(form_server.py), and a stand-in `gh` that writes down what it is asked to do,
so no issue is opened. It checks that each kind of answer gets its own result
and issue text, that a check never posts a message, and that it waits as long
as the page does.

Run from the repo root of a git checkout (needs bash, curl, jq, Python):

    python3 tests/contact_form_check.py
"""

import concurrent.futures
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

from form_server import DROP, ERROR_PAGE, FormServer, Handler, serve

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / '.github' / 'scripts'
SLOW, SILENT = 3, 9  # seconds; the runs below call 2 slow and give up at 6
OUR_SITE = 'https://sydneyaisafetyspace.org'
# An answer that tries to pass as a good result and to break out of the
# issue's code block.
HOSTILE = (200, 'text/html', '{"ready":false}\n```\nOK: @everyone')


def late(seconds, tries=(1, 2, 3), others=None):
    def reply(count):
        if count not in tries:
            return others
        time.sleep(seconds)
    return reply


# name: (what the server does; the form's address, if not the server's;
# expected result; tries; words in the issue)
CASES = {
    'working': ({}, None, 'OK', 1, None),
    'slow once': ({'reply': late(SLOW, tries=[1])}, None, 'OK', 2, None),
    'an error page once': ({'reply': lambda n: ERROR_PAGE if n == 1 else None}, None, 'OK', 2, None),
    'slow every time': ({'reply': late(SLOW)}, None, 'SLOW', 3, 'works, but slowly'),
    'slow at the end': ({'reply': late(SLOW, [3], ERROR_PAGE)}, None, 'SLOW', 3, 'works, but slowly'),
    'slow once, then error pages': ({'reply': late(SLOW, [1], ERROR_PAGE)}, None, 'NOT WORKING', 3, 'was not working'),
    'no answer': ({'reply': late(SILENT)}, None, 'NOT WORKING', 3, 'was not working'),
    'not ready': ({'reply': {'ready': False, 'error': 'daily limit reached'}}, None, 'NOT WORKING', 3, 'was not working'),
    'ready as text': ({'reply': {'ready': 'true'}}, None, 'NOT WORKING', 3, 'was not working'),
    'ready, but as an error': ({'reply': (503, 'application/json', '{"ready":true}')}, None, 'NOT WORKING', 3, 'was not working'),
    'an error page': ({'reply': ERROR_PAGE}, None, 'NOT WORKING', 3, 'was not working'),
    'a hostile page': ({'reply': HOSTILE}, None, 'NOT WORKING', 3, 'was not working'),
    'a lost connection': ({'reply': DROP}, None, 'NOT WORKING', 3, 'was not working'),
    'nothing at the address': ({}, 'http://127.0.0.1:1/', 'NOT WORKING', 0, 'was not working'),
    'readable by our page alone': ({'readable_by': OUR_SITE}, None, 'OK', 1, None),
    'readable by another site': ({'readable_by': OUR_SITE + '.example'}, None, 'UNREADABLE', 3, 'still be arriving'),
    'readable by none': ({'readable_by': None}, None, 'UNREADABLE', 3, 'still be arriving'),
    'no form on the page': ({}, '', 'NOT TESTED', 0, 'could not test'),
}


def run(server_does, address):
    """Run both scripts; return the check's exit code, its log, the stand-in
    server, and what `gh` was asked to do."""
    behind = FormServer()
    vars(behind).update(server_does)
    form = f'<form action="{behind.url if address is None else address}" class="contact-form">'

    class Site(Handler):
        def do_GET(self):
            self.answer(200, 'text/html', '<p>' if address == '' else form)

    site, site_url = serve(Site)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        gh = tmp / 'gh'
        gh.write_text(f'#!/bin/bash\nprintf "%s\\n" "$@" >>"{tmp}/gh.log"\n')
        gh.chmod(0o755)
        env = {'PATH': f'{tmp}:{os.environ["PATH"]}', 'HOME': str(tmp), 'NO_PROXY': '*',
               'SITE_URL': site_url, 'SLOW_AFTER': '2', 'GIVE_UP_AFTER': '6', 'RETRY_DELAY': '0'}
        check = subprocess.run([SCRIPTS / 'check-contact-form.sh'], env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (tmp / 'check.log').write_text(check.stdout)
        env |= {'PROBE': 'failure' if check.returncode else 'success', 'ASSIGNEES': '',
                'CHECK_LOG': str(tmp / 'check.log'), 'RUN_URL': 'https://run.example'}
        subprocess.run([SCRIPTS / 'report-check.sh'], env=env, cwd=ROOT, check=True)
        site.shutdown()
        behind.close()
        return check.returncode, check.stdout, behind, (tmp / 'gh.log').read_text()


def limits(file, pattern):
    return [int(re.search(name + pattern, (ROOT / file).read_text())[1])
            for name in ('SLOW_AFTER', 'GIVE_UP_AFTER')]


def main():
    failures = []
    same = (limits('index.html', r' = (\d+) \* 1000') ==
            limits('.github/scripts/check-contact-form.sh', r':-(\d+)'))
    print(f'  {"ok  " if same else "FAIL"} the check has the same time limits as the page')
    if not same:
        failures.append('time limits')
    # The workflow gives a pull request's own page as a file. (The address in
    # it is the live one: a dead proxy keeps this from asking it.)
    page = (ROOT / 'index.html').read_text()
    address = re.search(r'<form class="contact-form" action="(https://[^"]+)"', page)[1]
    file = subprocess.run([SCRIPTS / 'check-contact-form.sh'], text=True, capture_output=True, env={
        'PATH': os.environ['PATH'], 'SITE_URL': f'file://{ROOT}/index.html', 'ATTEMPTS': '1',
        'https_proxy': 'http://127.0.0.1:1'})
    reads = file.stdout.startswith(f'Form posts to {address}\nAttempt 1 of 1, NOT WORKING')
    print(f'  {"ok  " if reads else "FAIL"} it reads the form\'s address from a file too')
    if not reads:
        failures.append('file')
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        runs = {name: pool.submit(run, *case[:2]) for name, case in CASES.items()}
    for name, (_, _, result, tries, words) in CASES.items():
        code, log, behind, gh = runs[name].result()
        ok = (log.splitlines()[-1].startswith(result + ': ')
              and code == (1 if words else 0)
              and behind.gets == [OUR_SITE] * tries and not behind.posts
              and (('issue\ncreate' in gh and words in gh) if words
                   else 'Contact form check failed\n--body' not in gh)
              # Outside text stays inside the issue's one code block.
              and gh.count('\n```\n') == (2 if words else 0))
        print(f'  {"ok  " if ok else "FAIL"} {name}: {result}')
        if not ok:
            failures.append(name)
            print(code, behind.gets, log, gh, sep='\n')
    print('\nall passed' if not failures else '\nFAILED: ' + ', '.join(failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
