The Sydney AI Safety Space is a volunteer run coworking space based at Broad Church in Chippendale. We provide free office space for people working on AI Safety. 

More at https://sydneyaisafetyspace.org

## Events

Upcoming events on `events.html` are Luma's own embed of our calendar,
https://luma.com/sydney-ai-safety-space: add, change or cancel an event on
Luma and the page follows by itself. The embed uses Luma's light theme and
its compact list (`?lt=light&compact=true`); Luma's card layout would also
show guests' profile photos.

Luma never tells the page how tall its list is, so the frame has a fixed
height, set in `static/css/style.css` under `.calendar-embed` (one for
desktop, one for phones). Too short, and visitors scroll inside the frame;
too tall, and the rest is an empty panel. Luma groups events by the
visitor's own day, so a time zone can add day headings, and which zone is
tallest depends on the events' times. The check below measures Luma's list
at desktop, 641 px and phone widths, in four time zones round the world,
twice: today's list, and two of our past events moved into the future,
one a day, with the fullest rows and longest name we have used. The
heights fit those two (the most listed at once in 2026, conference week
aside) and Luma's "No Upcoming Events". When
more are listed, the check fails: for a busy stretch, set each height a
little above the tallest it prints, and set them back afterwards (it
notes when a frame is far taller than both lists).

Past Events are written by hand. Once an event has happened, add it as a
`<div class="work-item">` like the ones there: the date, its title linked
to its Luma page or to a recap, the venue if it wasn't the space (or the
speaker, or the recap's author), and a line on what happened. Every event
gets its own entry, even when a recap covers it.

To check the page (the first time, install its browser with
`uv run --with playwright==1.65.3 playwright install chromium`):

    uv run --with playwright==1.65.3 python tests/events.py --luma

## Adding a photo

`photos.html` shows each photo cropped to 4:3 (16:9 with `class="photo-wide"`,
which takes a whole row) and opens the full one on a tap. This repository is
public: pushing a branch publishes its photos, so first ask the people in them.

1. Make the two sizes, with the location and other camera data left behind
   (change `NAME` and the path; a `.heic` needs `--with pillow-heif` and
   `import pillow_heif; pillow_heif.register_heif_opener()` as well):

       uv run --no-project --with pillow python - ~/Desktop/photo.jpg NAME <<'EOF'
       import io, sys
       from PIL import Image, ImageCms, ImageOps
       photo = Image.open(sys.argv[1])
       profile = photo.info.get('icc_profile')
       photo = ImageOps.exif_transpose(photo).convert('RGB')
       if profile:
           photo = ImageCms.profileToProfile(photo, io.BytesIO(profile), ImageCms.createProfile('sRGB'))
       for end, side, quality in ('', 1400, 80), ('-small', 800, 74):
           copy = photo.copy()
           copy.thumbnail((side, side))
           pixels = Image.frombytes('RGB', copy.size, copy.tobytes())
           pixels.save(f'static/photos/{sys.argv[2]}{end}.jpg', quality=quality, optimize=True, progressive=True)
       EOF

2. Copy one of the `<a>` lines in `photos.html` and change its two file names
   and its `alt`. An even number of photos between the wide ones leaves no gap.
3. Check it (no camera data, no missing or unused file, the viewer works):

       uv run --with playwright==1.65.3 python tests/photos.py

## Bringing Recent Work up to date

`work.html` is one list, newest first. It shows each member's latest post,
and their latest paper or project, if it came out in the last year. Above
them, Integuide AI News stays first, dated "Every day" (below). To see what is
missing (it reads the feeds members have, takes about 20 seconds and changes
nothing):

    python3 tools/recent_work.py

1. For each member it prints, take their newest post, and their newest paper
   or project, that has to do with the space. If their newest is personal, or
   only mentions them, add its link to `LEFT_OFF` in the script and take the
   next. Open the few pages it names below that too. It ends with whom it
   can't look for: ask them.
2. Add the entry to `work.html` in its place by date, and take out that
   member's older one of the same kind (a post, or a paper or project),
   unless it is still the latest of another member it names. Put the link you
   took out, and any other piece you decide against, in `LEFT_OFF`: the script
   lists everything from the 30 days before a member's newest entry, whichever
   kind it is, until it is in one place or the other. Copy the title from the
   page it links to; the date is the day it was posted in Sydney, or the one
   the page prints. Describe it in one plain sentence that says what the piece
   says: no praise, and nothing about the author that they didn't write.
3. Make its preview image (below), and delete one that nothing uses any more.
4. Run the script again until it lists nothing, then `python3 tests/recent_work.py`
   if you changed the script.

When somebody joins, the script says so until they are added to `MEMBERS`
with their feeds (a Substack's is its address and `/feed`). When somebody
leaves, take them out of every list in the script. Only list or link
an account whose owner ties it to their own name in public: it carries their
name, or their own site or our members page links to it. Several members have
common names, so check that it is the same person, and leave it out if you
can't tell.

The newest headline under Integuide AI News needs no upkeep. The page asks
`https://news.integuide.com/api/latest` for it each time somebody opens it, and
shows it with its date. If that server is slow, down, or doesn't allow our site
to read the answer (its `Access-Control-Allow-Origin` header), the entry simply
has no headline. To check the page:

    uv run --with playwright==1.65.3 python tests/ai_news.py

## The home page's recent activity

"Recent Activity" on `index.html` shows three recent events (or runs of them)
from `events.html` beside the latest three pieces from `work.html`, copied by
hand. When you add something newer to either page, change it here too: the
date, title, link and the line under it.

## Adding a preview image to a Recent Work entry

Entries on `work.html` can show a faint screenshot of the work when hovered.
It is optional - entries without one just get the plain hover tint.

To make one from the title of the page an entry links to (it saves
`static/blog-NAME.jpg`; look at it before you push it):

    uv run --with playwright==1.65.3 python tools/entry_shot.py blog-NAME https://...

Or by hand:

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

    style="--entry-shot: url('../work-NAME.jpg'); --entry-shot-opacity: 0.2"

Dark screenshots generally need a lower value than light ones. The default
is 0.12: the words over the image are dark, so it has to be faint.
