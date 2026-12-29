"""Browser test for the contact form's page script on index.html.

Nothing leaves this machine: the page and a stand-in for the server behind the
form (form_server.py) are served from it, and the browser is given a dead
proxy for every other address. It checks the messages under each field, where
focus goes, what the page sends, what each kind of answer and a slow or missing
one leave on the page (on a clock the test moves, so nothing really waits), and
that without JavaScript the browser's own checks are still on and the form
still works.

Run from the repo root (needs uv, or Python with playwright):

    uv run --with playwright==1.65.3 python tests/contact_form.py
    uv run --with playwright==1.65.3 python tests/contact_form.py --shots DIR

The first time, `uv run --with playwright==1.65.3 playwright install
chromium webkit`. WebKit (the engine of every iPhone browser) is skipped
if it can't run. --shots saves a 390 px screenshot of the form for
each case, and a desktop one of the slow answer.
"""

import pathlib
import re
import sys
import urllib.parse

from form_server import DROP, ERROR_PAGE, HOLD, THANKS, FormServer, Handler, serve
from playwright.sync_api import expect, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
REFUSED = {'success': False, 'error': 'daily limit reached'}
CANT_TELL = {'success': None, 'error': 'no clear answer'}
GENERAL = 'Sorry, your message could not be sent. Please email us directly instead.'
UNSURE = 'We could not confirm that your message was sent. To be sure, please email us directly.'
SLOW = ('This is taking longer than usual. Your message may still reach us, '
        'but to be sure, please email us directly.')
SENDING = 'Sending...'
ERROR_RED = 'rgb(179, 38, 30)'
FIELDS = ('name', 'email', 'message')
BAD_EMAIL = 'Enter a valid email, like name@example.com'
# The line under the Message label, read out with the field.
HINT = ('Planning a visit? Tell us roughly when you would like to come and we will '
        'look out for you on the day.')


def form_address():
    """The contact form's action in index.html, the one place it is set."""
    return re.search(r'<form class="contact-form" action="([^"]*)" method="POST">',
                     (ROOT / 'index.html').read_text())[1]


def site(server):
    """The site's own files, with the form's address changed to the stand-in's."""
    class Site(Handler):
        def do_GET(self):
            file = (ROOT / urllib.parse.urlsplit(self.path).path.lstrip('/')).resolve()
            if not (file.is_relative_to(ROOT) and file.is_file()):
                self.answer(404, 'text/plain', '')
            elif file.name == 'index.html':
                self.answer(200, 'text/html', file.read_text().replace(form_address(), server.url))
            elif file.suffix == '.css':
                self.answer(200, 'text/css', file.read_text())
            else:
                self.answer(404, 'text/plain', '')  # no picture matters here
    return serve(Site)


class Form:
    def __init__(self, context, site_url, server):
        self.server, self.url = server, site_url + '/index.html'
        self.dialogs, self.console_errors = [], []
        self.page = context.new_page()
        self.page.on('dialog', lambda d: (self.dialogs.append(d.message), d.dismiss()))
        self.page.on('console', lambda m: m.type == 'error' and self.console_errors.append(m.text))

    @property
    def sent(self):
        """What the page has posted to the server."""
        return self.server.posts

    def stop_clock(self):
        """From here on, only pass_time() moves the page's clock."""
        self.page.clock.install(time=0)
        self.page.clock.pause_at(1)

    def pass_time(self, seconds):
        self.page.clock.run_for(round(seconds * 1000))

    def button(self):
        return self.page.locator('.contact-form button[type=submit]')

    def load(self):
        self.page.goto(self.url)
        self.server.posts.clear()
        self.server.reply = None
        self.console_errors.clear()

    def fill(self, name='Sam', email='sam@example.com', message='Hello'):
        self.page.fill('#cf-name', name)
        self.page.fill('#cf-email', email)
        self.page.fill('#cf-message', message)

    def submit(self, reply=None, **fields):
        self.server.reply = reply
        self.fill(**fields)
        self.page.click('.contact-form button[type=submit]')

    def errors(self):
        """Each field's message, '' when its element is hidden."""
        return {f: '' if self.page.get_attribute(f'#cf-{f}-error', 'hidden') is not None
                else self.page.inner_text(f'#cf-{f}-error') or '(shown but empty)'
                for f in FIELDS}

    def status(self):
        s = self.page.locator('.form-status')
        expect(s).not_to_have_text('Sending...')
        return s.inner_text().strip() if s.is_visible() else ''

    def focused(self):
        return self.page.evaluate('document.activeElement.id')

    def border(self, field):
        return self.page.locator(f'#cf-{field}').evaluate('e => getComputedStyle(e).borderColor')

    def shot(self, shots, name):
        if shots:
            self.page.locator('#contact').screenshot(path=str(shots / f'{name}.png'))


def slow_cases(form, case, shots, label):
    """The server takes its time. The page says so after 15 seconds, sends
    nothing twice, and ends on something true whatever comes, or doesn't."""
    form.stop_clock()
    status = form.page.locator('.form-status')
    release = form.server.release

    def send_and_wait(seconds):
        form.load()
        form.submit(HOLD)
        expect(status).to_have_text(SENDING)
        form.pass_time(seconds)

    def ends(name, text, **checks):
        """The wait is over: Send works again, and the page says `text`.
        Each check is a function, so that it looks only after the wait."""
        expect(form.button()).to_be_enabled()
        case(name, status.inner_text().strip().startswith(text) and len(form.sent) == 1
             and all(check() for check in checks.values()))

    send_and_wait(14.9)
    case('no answer for 14.9 s: still "Sending..."', status.inner_text() == SENDING)
    form.pass_time(0.1)
    case('no answer for 15 s: says it is slow, with the address as a link',
         status.inner_text() == SLOW and
         status.locator('a').get_attribute('href').startswith('mailto:contact@'))
    form.shot(shots, f'{label}-4-slow')
    size = form.page.viewport_size
    form.page.set_viewport_size({'width': 1280, 'height': 900})
    form.shot(shots, f'{label}-4-slow-desktop')
    form.page.set_viewport_size(size)
    form.button().click(force=True)
    form.page.press('#cf-email', 'Enter')
    case('while it waits, Send and Enter send nothing more, and the text stays',
         form.button().is_disabled() and len(form.sent) == 1 and status.inner_text() == SLOW
         and form.page.input_value('#cf-message') == 'Hello')
    release()
    ends('late success: thanks, form cleared', THANKS,
         cleared=lambda: form.page.input_value('#cf-message') == '')

    for field, value in {'message': 'Hello again', 'email': 'sam@example.org', 'name': 'Alex'}.items():
        send_and_wait(50)
        form.page.fill(f'#cf-{field}', value)
        release()
        ends(f'late success after the {field} was changed: thanks, the change is kept', THANKS,
             kept=lambda: form.page.input_value(f'#cf-{field}') == value)

    send_and_wait(50)
    release(REFUSED)
    ends('late refusal: could not be sent, the text is kept', GENERAL,
         kept=lambda: form.page.input_value('#cf-message') == 'Hello')

    # No verdict: the "taking longer" message is still true. It stays, and is
    # not written again (that would take focus off its link).
    for name, reply in {'error page': ERROR_PAGE, 'lost connection': DROP, '"can\'t tell"': CANT_TELL}.items():
        send_and_wait(50)
        status.locator('a').focus()
        release(reply)
        ends(f'late {name}: still says it may arrive, link keeps focus', SLOW,
             focus=lambda: form.page.evaluate("document.activeElement.matches('.form-status a')"),
             kept=lambda: form.page.input_value('#cf-message') == 'Hello')

    send_and_wait(5)
    release(DROP)
    ends('connection lost early: could not confirm that it was sent', UNSURE,
         kept=lambda: form.page.input_value('#cf-message') == 'Hello')
    form.pass_time(20)
    case('... and the slow message does not come up later', status.inner_text() == UNSURE)

    send_and_wait(59)
    case('no answer for 59 s: Send is still off', form.button().is_disabled())
    form.pass_time(1)
    ends('no answer for 60 s: Send works again, still says it may arrive', SLOW)
    release()  # too late for the page
    form.submit()
    expect(form.button()).to_be_enabled()
    case('sending again then works', len(form.sent) == 2 and form.status().startswith(THANKS))
    form.pass_time(200)
    case('... and no old timer changes it', form.status().startswith(THANKS))


def run(browser_type, device, shots, label):
    server = FormServer()
    _, site_url = site(server)
    # Every address but this machine's goes to a proxy that isn't there. (Not
    # page.route: it would answer a "preflight" that our server does not.)
    browser = browser_type.launch(proxy={'server': 'http://127.0.0.1:1', 'bypass': '127.0.0.1'})
    try:
        form = Form(browser.new_context(**device), site_url, server)
        form.load()
        failures = []

        def case(name, ok):
            print(f'  {"ok  " if ok else "FAIL"} {name}')
            if not ok:
                failures.append(name)

        # Field checks: nothing is sent, the message sits under the field,
        # focus goes to the first bad field, and screen readers get both.
        form.fill(email='test')
        form.page.press('#cf-email', 'Tab')
        case('before Send, typing a bad email shows nothing',
             form.errors() == {f: '' for f in FIELDS})

        form.load()
        form.submit(name='', email='', message='')
        case('empty form: three messages, focus on Name, nothing sent',
             form.errors() == {'name': 'Enter your name', 'email': 'Enter your email',
                               'message': 'Enter a message'}
             and form.focused() == 'cf-name' and not form.sent and form.status() == '')
        for f in FIELDS:
            expect(form.page.locator(f'#cf-{f}')).to_have_accessible_description(
                (HINT + ' ' if f == 'message' else '') + form.errors()[f])
            expect(form.page.locator(f'#cf-{f}')).to_have_attribute('aria-invalid', 'true')
            expect(form.page.locator(f'#cf-{f}-error')).to_have_role('alert')
        case('the focused bad field shows focus, not the error red',
             form.border('name') != ERROR_RED and form.border('email') == ERROR_RED)
        form.shot(shots, f'{label}-1-empty')

        form.load()
        form.submit(message='')
        case('empty message: focus on Message, which shows focus, not red',
             form.focused() == 'cf-message' and form.border('message') != ERROR_RED)

        # What Hunter typed on his phone on 27 Nov: "test" in every box.
        form.load()
        form.submit(name='test', email='test', message='test')
        case('"test" in every box: "Enter a valid email" under Email, nothing sent',
             form.errors() == {'name': '', 'email': BAD_EMAIL, 'message': ''}
             and form.focused() == 'cf-email' and not form.sent)
        form.shot(shots, f'{label}-0-test-everywhere')

        for email in ('test', 'a@b', 'a@b.', 'sam@example .com', 'a%b@example.com', 'a?b@example.com'):
            form.load()
            form.submit(email=email)
            case(f'email {email!r}: "Enter a valid email", focus on Email, nothing sent',
                 form.errors() == {'name': '', 'email': BAD_EMAIL, 'message': ''}
                 and form.focused() == 'cf-email' and not form.sent)
            if email == 'test':
                form.shot(shots, f'{label}-2-bad-email')

        # Typing in a field that is still wrong must not touch its message:
        # each rewrite of an alert is read out again.
        form.page.evaluate("""() => { window.rewrites = 0;
            new MutationObserver(m => window.rewrites += m.length).observe(
                document.querySelector('#cf-email-error'),
                {childList: true, characterData: true, subtree: true, attributes: true}); }""")
        form.page.type('#cf-email', 'xy')
        form.page.press('#cf-email', 'Tab')
        case('typing in a still-bad field leaves its message untouched',
             form.page.evaluate('window.rewrites') == 0 and
             form.errors()['email'] == BAD_EMAIL)

        # A phone's Go key, or Enter, in the bad field itself: focus does
        # not move, so the message must be an alert to be announced.
        form.load()
        form.fill(email='test')
        form.page.press('#cf-email', 'Enter')
        case('Enter in a bad email field: message shown, nothing sent',
             form.errors()['email'] == BAD_EMAIL and
             form.focused() == 'cf-email' and not form.sent)

        form.page.evaluate("""() => { const e = document.querySelector('#cf-email');
            e.value = 'sam@example.com'; e.dispatchEvent(new Event('change')); }""")
        case('autofill with only a change event clears the message',
             form.errors()['email'] == '' and
             form.page.get_attribute('#cf-email', 'aria-invalid') is None)
        expect(form.page.locator('#cf-email')).to_have_accessible_description('')

        form.load()
        form.submit(name='   ', message=' \n ')
        case('spaces only in Name and Message: both flagged, focus on Name',
             form.errors() == {'name': 'Enter your name', 'email': '', 'message': 'Enter a message'}
             and form.focused() == 'cf-name' and not form.sent)

        form.page.fill('#cf-name', 'Sam')
        case('typing a name clears and hides its message, leaves the other',
             form.errors() == {'name': '', 'email': '', 'message': 'Enter a message'}
             and form.page.get_attribute('#cf-name', 'aria-invalid') is None)
        # A hidden message still counts in aria-describedby, so its text must go too.
        expect(form.page.locator('#cf-name')).to_have_accessible_description('')

        # Sending.
        form.load()
        form.submit()
        case('good form: sent once, thanks shown, form cleared, no field messages',
             len(form.sent) == 1 and form.status().startswith(THANKS) and
             form.errors() == {f: '' for f in FIELDS} and
             form.page.input_value('#cf-email') == '')

        # Everything typed arrives as typed, and the hidden field stays empty.
        form.load()
        form.submit(name="Zoë O'Neil & co", email='zoe+sass@example.co.uk', message='Line 1\nLine 2 = 50% 😀')
        case('accents, emoji and symbols are sent whole, in the four fields the server takes',
             form.status().startswith(THANKS) and form.sent == [[
                 ('name', "Zoë O'Neil & co"), ('email', 'zoe+sass@example.co.uk'),
                 ('message', 'Line 1\nLine 2 = 50% 😀'), ('leave_empty', '')]])

        form.load()
        form.submit(REFUSED)
        case('the server refuses: general message, the reason only in the console',
             form.status() == GENERAL and form.page.input_value('#cf-message') == 'Hello'
             and any('daily limit reached' in e for e in form.console_errors))
        form.shot(shots, f'{label}-3-refused')

        form.load()
        form.submit({'success': False, 'error': '<img src=x onerror="document.title=1">'})
        case('... and nothing in an answer reaches the page',
             form.status() == GENERAL and form.page.title() != '1' and not form.dialogs
             and form.page.locator('.form-status *').count() == 1)

        form.fill(email='test')
        form.page.click('.contact-form button[type=submit]')
        case('a field problem after a failure hides the old failure line',
             form.status() == '' and form.errors()['email'] == BAD_EMAIL)

        # None of these says yes or no, so the page says neither "thanks" nor
        # "could not be sent": the message may have gone.
        for name, reply in {
            '"can\'t tell"': CANT_TELL,
            'an error page': ERROR_PAGE,
            'a lost connection': DROP,
            'the answer to a check': {'ready': True},
            'yes as text': {'success': 'true'},
        }.items():
            form.load()
            form.submit(reply)
            case(f'{name}: could not confirm it was sent',
                 form.status() == UNSURE and form.page.input_value('#cf-message') == 'Hello')
        form.shot(shots, f'{label}-5-unsure')
        form.load()
        form.server.readable_by = None
        form.submit()
        case('a yes the browser may not read: could not confirm it was sent',
             form.status() == UNSURE and len(form.sent) == 1)
        form.server.readable_by = '*'

        form.load()
        form.page.evaluate("document.querySelector('[name=leave_empty]').value = 'bot'")
        form.submit()
        case('honeypot filled: general message, nothing sent',
             form.status() == GENERAL and not form.sent)
        case('the browser never had to ask the server first (a "preflight")', not server.others)

        slow_cases(Form(browser.new_context(**device), site_url, server), case, shots, label)

        # Without JavaScript the browser's own required/type=email checks
        # must still be on (the script is what switches them off).
        nojs = Form(browser.new_context(java_script_enabled=False, **device), site_url, server)
        nojs.load()
        case('no JavaScript: browser checks still on',
             nojs.page.locator('.contact-form').get_attribute('novalidate') is None and
             nojs.page.locator('#cf-name:invalid, #cf-email:invalid, #cf-message:invalid').count() == 3)
        nojs.submit(name='Zoë')
        expect(nojs.page.locator('body')).to_contain_text(THANKS)
        case('no JavaScript: the message is sent, and the answer is a sentence',
             [dict(fields)['name'] for fields in server.posts] == ['Zoë'])
        return failures
    finally:
        browser.close()


def main():
    shots = None
    if '--shots' in sys.argv:
        shots = pathlib.Path(sys.argv[sys.argv.index('--shots') + 1])
        shots.mkdir(parents=True, exist_ok=True)
    failures = []
    with sync_playwright() as p:
        engines = [('chromium', p.chromium, {'viewport': {'width': 390, 'height': 844}})]
        engines.append(('webkit-iphone', p.webkit, p.devices['iPhone 15 Pro Max']))
        for label, browser_type, device in engines:
            print(label)
            try:
                failures += [f'{label}: {f}' for f in run(browser_type, device, shots, label)]
            except Exception as e:
                if label == 'webkit-iphone' and ("Executable doesn't exist" in str(e) or
                                                 'missing dependencies' in str(e)):
                    print('  skipped: WebKit is not installed, or not all of it')
                else:
                    raise
    print('\nall passed' if not failures else '\nFAILED:\n  ' + '\n  '.join(failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
