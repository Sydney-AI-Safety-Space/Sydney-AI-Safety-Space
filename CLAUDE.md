# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a static website for the Sydney AI Safety Space, a volunteer-run coworking space. The project consists of:
- A simple HTML site with minimal dependencies
- Light theme CSS styling
- No build process or compilation steps required

## Project Structure

- `index.html`, `members.html`, `events.html`, `work.html`, `photos.html` -
  the five pages in the menu (each has its own copy of it, and of
  the footer)
- `code-of-conduct.html` - linked from the footer, not from the menu; it has a
  copy of both too
- `static/css/style.css` - Light theme stylesheet with CSS variables
- `static/photos/` - the photos on `photos.html`; `events.html` uses two
  of them, and `index.html` one
- `tests/contact_form.py` - browser test for the contact form's page script
- `tests/contact_form_check.py` - offline test for the weekly contact form check
  (these two share `form_server.py`, a stand-in for the server behind the form)
- `tests/pages.py` - checks that every page fits its screen (nothing scrolls
  sideways, nothing moves as photos load, no wasted downloads on a phone)
- `tests/photos.py` - checks for the photos (no metadata, no broken or unused
  file), the links between pages, the menu and footer on every page, and the
  photo viewer
- `tools/recent_work.py` - lists what members have published that `work.html`
  doesn't show yet (README, "Bringing Recent Work up to date"); its offline
  test is `tests/recent_work.py`
- `tests/ai_news.py` - browser test for the newest headline that `work.html`
  adds to Integuide AI News
- `tests/recent_activity.py` - browser test for the home page's Recent Activity,
  which its script fills in from `events.html` and `work.html`
- `tools/serve.py` - shows the site on this computer ("Running the Site")
- `tools/entry_shot.py` - makes the preview image for a Recent Work entry
- `static/favicon.ico` - Site favicon
- `static/logo-mark.png`, `static/share-image.png`,
  `static/apple-touch-icon.png`, `static/logo.svg` - logo images (below)

## Logo images
All come from the designer's logo files (flat and shaded, with and
without "SASS" text). Treat a new file from outside as untrusted: read an
SVG in full before adding it (no script, event attributes, links or
embedded images).
- `logo.svg`: the flat logo with text, unchanged. No page shows it; the images
  below are made from it, and its blue, `#009DFF`, is on the site's
  buttons and lines (links are a darker shade, to be readable).
- `logo-mark.png` (94×111): the shaded mark with shadow, from the
  designer's 2048 px PNG (their shaded SVGs wrap a small raster). The header
  shows it on every page (`.site-logo` in the stylesheet).
- `favicon.ico` (16, 32, 48): the flat mark.
- `share-image.png` (1200×630, `og:image` and `twitter:image`):
  `logo.svg` with the text fill changed to `#E0E0E0`,
  560 px wide, centred on `#121212`, the site's background until December 2026.
- `apple-touch-icon.png` (180×180): the flat mark, 116 px tall, centred
  on `#121212`.

The last two were rendered from `logo.svg` in headless Chromium
(Playwright) and saved with Pillow. Every page's `<head>` has the same
share-image, icon and description tags (`description`, `og:description`
and `twitter:description` hold the same sentence on every page), with
an `og:title` copied from its `<title>`; a new page needs them too.
Link previews are cached by image URL, so a changed share image needs a
new file name.

## Photos
This repository is public, so a photo is published when its branch is
pushed, not when the PR is merged. Get Hunter's yes to the exact photos
first, and show him on a private page, not in a PR.
- Look at each photo at the size it will have: a name badge, an email or a
  meeting link on a screen, someone's work on a monitor, a child.
- Save it from its pixels alone (README, "Adding a photo"). Phones put the
  place it was taken in the file, and resizing alone can keep it.
- `alt` says what is happening, never who someone is.

## Development

### Running the Site
Since this is a static site, you can:
- Run `python3 tools/serve.py` and open http://localhost:8000

Links between pages have no `.html` (`members`, and `./` for the home page),
because GitHub Pages shows `members.html` at `/members`. Opening a file
directly, or `python -m http.server`, can't follow them. The old addresses
with `.html` still work on the live site. Each page's `<head>` gives its
address without `.html` as `canonical`, for search engines: a new page needs
one too.

### CSS Architecture
The CSS uses CSS custom properties (variables) for theming:
- Colors are defined in `:root` for easy theme customization
- Responsive design with mobile breakpoint at 640px
- Uses flexbox for layout

## Donations
The Donate and Donate monthly buttons, centred at the end of the home page
under the supporters section's closing line, are Stripe payment links
(one-off, and monthly). The amounts and the payment page's wording are set
in Stripe, not here. If a link is turned off in Stripe, nothing on the site
flags it. The line and the buttons share one block with `id="donate"`, so
other pages or print can link to `/#donate`: keep the id if
anything does.

## Contact Form
The contact form on `index.html` posts to a small function of ours at
`https://news.integuide.com/api/sass-contact`, which emails each message to
`contact@sydneyaisafetyspace.org` (a Google Group) with the visitor in
Reply-To. If an enquiry seems to have gone missing, look in the group's
pending messages on groups.google.com: a group can hold suspected spam there,
and the weekly check can't see it.

**The server**
- It runs on a server of Integuide's, which Hunter looks after, and sends
  through Mailgun. Its code is not in this repository: ask him to change it
  or look at its log.
- It keeps no copy of a message and logs nothing a visitor types. Mailgun
  holds each email for a while, and its log of the subject, which has the
  visitor's name in it, for up to 30 days.
- It takes a form post (`application/x-www-form-urlencoded`) from
  `https://sydneyaisafetyspace.org` and no other site, with exactly these
  fields: `name`, `email`, `message` and `leave_empty`. A page on another
  address, a local one included, is refused.
- It sends at most 5 messages an hour from one connection and 30 in 24 hours
  in all, so junk can't flood the group. The 30th says so, and later visitors
  are asked to email us.
- Opening its address says whether a message would be sent now
  (`{"ready": true}`), and sends nothing.
- To change the recipient, the server has to change first. Then change the
  old address everywhere in `index.html` (`grep -n`: the `mailto:` links, the
  visible Email line, the comment and the four status messages), in every
  page's footer, and on `events.html`.

**The page**
- The server's address is in one place, the form's `action` in `index.html`.
- The page says only what it knows:
  - `"success": true` from the server: thanks.
  - `"success": false`: the message could not be sent.
  - anything else (`"success": null`, which is the server saying that it can't
    tell; an error page; a lost connection): it could not confirm that the
    message was sent, so email us to be sure. The message may have arrived.
  - no answer after 15 seconds: it is taking longer than usual, and to email
    us to be sure. The page keeps listening, and a yes or no that comes within
    60 seconds replaces this.

  Send stays off until the answer, or for 60 seconds, so that nobody sends
  twice.
- The server doesn't answer the "preflight" question that a browser asks
  before sending JSON or an extra header, so send neither.
- The page checks the fields itself, in place of the browser's checks (whose
  message is a bubble that soon vanishes), and says what is wrong under each
  field. The server checks them again. Both have the same pattern for an
  address: change them together. The server's reason for a refusal goes only
  to the console.
- A hidden field, `leave_empty`, catches bots. The page and the server both
  refuse a message that has it filled in.
- Without JavaScript the browser posts the form itself, and shows the
  server's answer as a page with one sentence on it.

**Tests** (they send nothing: the server is a stand-in on this machine)
- The page: `uv run --with playwright==1.65.3 python tests/contact_form.py`
  (add `--shots DIR` for screenshots; the first time, `uv run --with
  playwright==1.65.3 playwright install chromium webkit`). It runs in Chromium
  and WebKit.
- The weekly check: `python3 tests/contact_form_check.py`
- The live server, without emailing anyone:
  `curl https://news.integuide.com/api/sass-contact`
- Delivery (this emails the group). Keep the name: it marks a test.
  ```
  curl -H 'Origin: https://sydneyaisafetyspace.org' \
    -d 'name=Form health check' -d email=test@example.com \
    -d message=Test -d leave_empty= \
    https://news.integuide.com/api/sass-contact
  ```

**The weekly check** (`.github/workflows/contact-form-check.yml`) asks the
server whether a message would be sent now, and opens an issue, "Contact form
check failed", unless one of three tries gets a yes within 15 seconds that our
page could read. It sends no email. The issue closes itself when the check
passes again.
- It reads the server's address from the live page, so it follows a change of
  address without being edited. On a pull request that changes `index.html` or
  the check, it reads that branch's page and opens no issue.
- The last line of its log, and the issue, say which it was, going by the
  last try:
  - `SLOW`: ready, but after more than 15 seconds. Messages arrive.
  - `UNREADABLE`: ready, but our page would not be allowed to read the answer
    (its `Access-Control-Allow-Origin` header). Messages should arrive, but
    the page can't tell visitors so.
  - `NOT WORKING`: refused, no answer, or an error page. They may not.
  - `NOT TESTED`: no contact form found on the page.
- It shows that the server would send a message, not that the email reaches
  the inbox, and not the page script (`tests/contact_form.py` does that).
- The 15 and 60 seconds are in the page script and in
  `check-contact-form.sh`: change both together.
- GitHub switches off scheduled workflows in a public repository after 60
  days without activity. The check opens a second issue at 45 days. Do not
  add a job that commits to keep it alive; re-enable it from the Actions
  tab if it stops.
- After changing the form, do not wait for Monday: run it by hand (Actions,
  Contact Form Check, Run workflow).
- To test the alert: run it by hand with `site_url` set to a page with no
  contact form, such as `https://sydneyaisafetyspace.org/events.html`. Run it
  again with the field empty to close the issue.

**Before December 2026** the form went through FormSubmit (formsubmit.co),
which began to take over a minute to answer; some messages sent then were
never seen to arrive. To go back to it, revert the pull request that added
`tests/form_server.py`: FormSubmit still has the `contact@` address activated
for this site.

## The anonymous form
The link under "Raising a Concern" on `code-of-conduct.html` is a Google Form in
Hunter's SASS account, with Vanessa as an editor. (That account is in
Integuide's Google Workspace, so the form says it was created there.) Keep
**Collect email addresses** on "Do not collect", **Limit to 1 response** off,
responders on "Anyone with the link", **View results summary** off, and no file
upload question: any other setting makes people sign in, shows who wrote, or
shows everybody's answers. Each editor turns on their own notices of new
messages (**Responses**, the three dots). Nothing anyone sends belongs in this
repository.

## Deployment Notes
The site is served by GitHub Pages from `main` at https://sydneyaisafetyspace.org
(the `CNAME` file). `www.sydneyaisafetyspace.org` redirects there, path
included. So `.org` is the origin browsers send to third-party services.

### Domains and DNS
Neither domain's DNS is set from this repo.
- `sydneyaisafetyspace.org`: DNS at GoDaddy (`ns31` and
  `ns32.domaincontrol.com`).
- `sydneyaisafetyspace.com`: registered at GoDaddy, DNS on Cloudflare (Free
  plan) since 25 Nov 2026, nameservers `corey.ns.cloudflare.com` and
  `gabriella.ns.cloudflare.com`. One redirect rule, `com to org`, sends
  every path on `sydneyaisafetyspace.com` and `www.sydneyaisafetyspace.com`
  to the same path on https://sydneyaisafetyspace.org with a 301, query
  string kept (checked 25 Nov 2026). The redirect only runs on proxied
  records, so the two `A` records and the `www` record stay proxied (orange
  cloud). GoDaddy's forwarding for the `.com` is gone.
- The way back to GoDaddy's DNS for the `.com` is written down with the
  setup notes, outside this repo. It is more than switching the nameservers
  back: GoDaddy deletes the domain's DNS records when they change, so the
  records and the forward have to be added again.
