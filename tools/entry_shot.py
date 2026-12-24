"""Makes the faint preview image an entry on work.html shows when hovered: a
picture of the title on the page it links to. Look at each one before pushing
it: no reader's name or comment.

    uv run --with playwright==1.65.3 python tools/entry_shot.py NAME URL [NAME URL ...]

saves static/NAME.jpg. (The first time: `uv run --with playwright==1.65.3
playwright install chromium`.) A site that refuses it is left alone: the
entry goes without a preview.
"""

import pathlib
import sys

from playwright.sync_api import sync_playwright

STATIC = pathlib.Path(__file__).resolve().parent.parent / 'static'
WIDTH = 800  # px of the page; 1200 in the image
# Where the words of the page's title are (its box can be far wider).
TITLE = """() => {
  const title = document.querySelector('h1.post-title, h1.title')
    || [...document.querySelectorAll('h1')].sort((a, b) => b.innerText.length - a.innerText.length)[0];
  const range = document.createRange();
  range.selectNodeContents(title);
  const box = range.getBoundingClientRect();
  return {text: title.innerText, right: box.right, top: box.top + scrollY, bottom: box.bottom + scrollY};
}"""


def main(args):
    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, url in zip(args[::2], args[1::2]):
            page = browser.new_page(viewport={'width': 1200, 'height': 900}, device_scale_factor=1.5)
            try:
                response = page.goto(url, wait_until='domcontentloaded', timeout=20000)
                if not response.ok:
                    raise RuntimeError(f'the site answered {response.status}')
                page.wait_for_timeout(1500)  # fonts
                title = page.evaluate(TITLE)
                left = max(0, min(title['right'] + 40, 1200) - WIDTH)
                top = max(0, title['top'] - 40)
                height = title['bottom'] + 12 - top
                if height < 100:  # an entry is a wide strip, but not that wide: show some of the page too
                    height = 150
                page.screenshot(path=STATIC / f'{name}.jpg', type='jpeg', quality=60, full_page=True, clip={
                    'x': left, 'y': top, 'width': WIDTH, 'height': height})
                print(f"static/{name}.jpg  {title['text']!r}")
            except Exception as error:
                failed = 1
                print(f'{name}: no image: {str(error).splitlines()[0]}')
            page.close()
        browser.close()
    return failed


if __name__ == '__main__':
    if len(sys.argv) < 3 or len(sys.argv) % 2 == 0:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
