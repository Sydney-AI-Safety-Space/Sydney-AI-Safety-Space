The Sydney AI Safety Space is a volunteer run coworking space based at Broad Church in Chippendale. We provide free office space for people working on AI Safety. 

More at sydneyaisafetyspace.com

## Adding an event

Every event on `events.html` comes from our Luma calendar,
https://luma.com/sydney-ai-safety-space: copy its title, times, venue, a
sentence or two of its description, and its link (`https://luma.com/<id>`).
Add a `<div class="work-item event-item">` under Upcoming Events, in date
order; the ones already there are the pattern:

    <div class="work-item event-item" data-start="2026-12-08T14:00:00+11:00" data-end="2026-12-08T16:00:00+11:00">
        <p class="work-date">Tue 8th Dec <span class="event-time">2–4pm</span></p>
        <h4><a href="https://luma.com/7m9ra89t" ...>Title as on Luma</a></h4>
        <p class="work-source">Venue</p>
        <p class="entry-desc">A sentence or two from Luma.</p>
        <p><a class="event-register" aria-label="Register on Luma: Title as on Luma" href="https://luma.com/7m9ra89t" ...>Register on Luma</a></p>
    </div>

`data-start` and `data-end` are Sydney time with the UTC offset (+10:00
normally, +11:00 during daylight saving). When Luma says registration is
closed, put `<p class="event-closed">Registration closed</p>` in place of
the Register link.

A script on the page removes each event once its `data-end` has passed, and
shows a "Nothing scheduled" note when none are left. Without JavaScript
every event stays listed, so move finished ones to Past Events, or delete
them, whenever convenient.

Then run the check. It confirms each event's printed date and time match
its data, the order, and the links; with `--luma` it also lists anything
on the page that differs from Luma (a new event, a moved time, a changed
title, registration opening or closing). The first time, install its
browser with `uv run --with playwright==1.58.0 playwright install chromium`.

    uv run --with playwright==1.58.0 python tests/events.py --luma

## Adding a preview image to a Recent Work entry

Entries on `work.html` can show a faint screenshot of the work when hovered.
It is optional - entries without one just get the plain hover tint.

1. Screenshot the page (macOS: Cmd+Shift+4, then space, then click the window).
2. Resize and compress it into `static/`:

   sips -Z 1200 ~/Desktop/shot.png -s format jpeg -s formatOptions 60 --out static/work-NAME.jpg

3. Add the image to that entry's `<div class="work-item">` in `work.html`:

   <div class="work-item" style="--entry-shot: url('../work-NAME.jpg')">

The path is relative to `static/css/`, not to the page. That is because
`url()` inside a CSS custom property resolves against the stylesheet's
location. `../work-NAME.jpg` therefore points at `static/work-NAME.jpg`,
and works whether the site is served over HTTP or opened as a local file.

Aim for roughly 150KB per image. The screenshot is shown at 28% opacity and
masked to the right-hand third of the entry, so quality barely matters. Dark
pages will be very subtle; light pages will show more. Only the right side is
visible, so choose a crop with something worth seeing there - a figure or a
chart rather than empty margin.

If a screenshot reads too faint or too bright, override the opacity on that
entry alongside the image:

    style="--entry-shot: url('../work-NAME.jpg'); --entry-shot-opacity: 0.5"

Dark screenshots generally need a higher value than light ones. The default
is 0.28.
