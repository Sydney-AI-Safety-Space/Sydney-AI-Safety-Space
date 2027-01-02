"""Shows the site on this computer as GitHub Pages does, where an address has no
.html: /members is members.html. Plain `python -m http.server` can't find those.
Run from anywhere, open http://localhost:8000, and stop it with Ctrl+C:

    python3 tools/serve.py
    python3 tools/serve.py 8080    (another port)
"""

import functools
import http.server
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Pages(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        found = super().translate_path(path)
        page = pathlib.Path(found + '.html')
        return str(page) if not pathlib.Path(found).exists() and page.is_file() else found

    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')  # so a refresh shows the latest edit
        super().end_headers()


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    print(f'http://localhost:{port}', flush=True)
    try:
        http.server.ThreadingHTTPServer(('', port), functools.partial(Pages, directory=str(ROOT))).serve_forever()
    except KeyboardInterrupt:
        pass
