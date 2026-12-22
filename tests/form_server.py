"""A stand-in for the server behind the contact form, for the tests.

It takes what the real one takes (see "Contact Form" in CLAUDE.md) and gives
the same kinds of answer, and it is a real server on this machine, so the
browser's own rules about reading another site's answers apply. It is a
model: only the weekly check and a real message show what the live one does.
"""

import http.server
import json
import queue
import socket
import threading
import urllib.parse

THANKS = 'Thanks - we will be in touch soon.'
ERROR_PAGE = (502, 'text/html', '<title>502 Bad Gateway</title>')  # as when the server is down
DROP = 'drop'  # the connection is lost
HOLD = 'hold'  # no answer until release()


def serve(handler):
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f'http://127.0.0.1:{server.server_port}'


class Handler(http.server.BaseHTTPRequestHandler):
    def answer(self, status, kind, text, headers=()):
        body = text.encode()
        try:
            self.send_response(status)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            for name, value in dict(headers).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)
        except OSError:  # whoever asked has stopped waiting
            pass

    def log_message(self, *args):
        pass


class FormServer:
    """`reply` is what the next requests meet: None (a yes), a dict (that
    answer, as JSON), one of the words above, or a (status, type, text) that
    the browser may not read. A function of the number of requests so far can
    choose. `readable_by` is the site whose pages may read the answers."""

    def __init__(self):
        self.reply, self.readable_by = None, '*'
        self.posts, self.gets, self.others = [], [], []
        self._held = queue.Queue()
        this = self

        class Answers(Handler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length'])).decode()
                form = self.headers['Content-Type'].startswith('application/x-www-form-urlencoded')
                this.posts.append(urllib.parse.parse_qsl(body, True, True) if form else body)
                this._answer(self, len(this.posts), {'success': True})

            def do_GET(self):
                this.gets.append(self.headers['Origin'])
                this._answer(self, len(this.gets), {'ready': True})

            def do_OPTIONS(self):  # a browser's "preflight"
                this.others.append('OPTIONS')
                self.answer(405, 'text/plain', '')

        self._server, origin = serve(Answers)
        self.url = origin + '/api/form'

    def _answer(self, handler, count, yes):
        reply = self.reply(count) if callable(self.reply) else self.reply
        if reply == HOLD:
            reply = self._held.get()
        if reply == DROP:
            handler.close_connection = True
            handler.connection.shutdown(socket.SHUT_RDWR)
        elif isinstance(reply, tuple):
            handler.answer(*reply)
        elif 'text/html' in handler.headers.get('Accept', ''):  # no JavaScript
            handler.answer(200, 'text/html', f'<p>{THANKS}</p>')
        else:
            handler.answer(200, 'application/json', json.dumps(yes if reply is None else reply),
                           {'Access-Control-Allow-Origin': self.readable_by} if self.readable_by else {})

    def release(self, reply=None):
        """Answer the request that is on HOLD."""
        self._held.put(reply)

    def close(self):
        self._server.shutdown()
