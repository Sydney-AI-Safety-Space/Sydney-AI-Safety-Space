The Sydney AI Safety Space is a volunteer run coworking space based at Broad Church in Chippendale. We provide free office space for people working on AI Safety. 

More at https://sydneyaisafetyspace.org

## Events

Upcoming events on `events.html` are Luma's own embed of our calendar,
https://luma.com/sydney-ai-safety-space: add, change or cancel an event on
Luma and the page follows by itself. The embed uses Luma's dark theme and
its compact list (`?lt=dark&compact=true`); Luma's card layout would also
show guests' profile photos.

Luma never tells the page how tall its list is, so the frame has a fixed
height, set in `static/css/style.css` under `.calendar-embed` (one for
desktop, one for phones). Too short, and visitors scroll inside the frame;
too tall, and the rest is an empty panel. Luma groups events by the
visitor's own day, so a time zone can add day headings, and which zone is
tallest depends on the events' times. The check below measures Luma's list
at desktop, 641 px and phone widths, in four time zones round the world,
twice: today's list, and three of our past events moved into the future,
one a day, with the fullest rows and longest name we have used. The
heights fit those three (the most listed at once in 2026, conference week
aside, was two) and Luma's "No Upcoming Events". When
more are listed, the check fails: for a busy stretch, set each height a
little above the tallest it prints, and set them back afterwards (it
notes when a frame is far taller than both lists).

Past Events are written by hand. Once an event has happened, add it as a
`<div class="work-item">` like the ones there: the date, its title linked
to its Luma page or to a recap, the venue or the recap's author, and a
line on what happened.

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
