#!/usr/bin/env python3
"""Answers one question for the office tool on this server: which rules does this draft break?

POST /check with {"story": {...}, "banner": {...}} on 127.0.0.1 returns {"problems": [...]}. It never
publishes and changes nothing. Each request runs in a fresh process, so it always uses the current rules.
"""
import json, os, subprocess, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIMIT = 120_000


class Handler(BaseHTTPRequestHandler):
    def answer(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.answer(200, {'ok': True}) if self.path == '/health' else self.answer(404, {'error': 'unknown'})

    def do_POST(self):
        size = int(self.headers.get('content-length') or 0)
        # A browser page cannot send this content type here without asking first.
        if self.path != '/check' or not 0 < size <= LIMIT or self.headers.get('content-type') != 'application/json':
            return self.answer(400, {'error': 'bad request'})
        try:
            done = subprocess.run([sys.executable, str(HERE / 'checkd.py'), '--once'], input=self.rfile.read(size),
                                  capture_output=True, timeout=40, cwd=HERE)
            self.answer(200, json.loads(done.stdout)) if done.returncode == 0 else self.answer(500, {'error': 'check failed'})
            if done.returncode:
                print(done.stderr.decode()[-600:], file=sys.stderr, flush=True)
        except (subprocess.TimeoutExpired, ValueError):
            self.answer(500, {'error': 'check failed'})

    def log_message(self, *args):
        pass


def once():
    import desk
    draft = json.load(sys.stdin)
    try:
        problems = desk.check_draft(draft, desk.now().strftime('%Y-%m-%d'), desk.secret_values())
    except desk.Stop as error:
        problems = [str(error)]
    json.dump({'problems': problems[:40]}, sys.stdout, ensure_ascii=False)


if __name__ == '__main__':
    if '--once' in sys.argv:
        once()
    else:
        ThreadingHTTPServer(('127.0.0.1', int(os.environ.get('NEWS_CHECK_PORT', '8791'))), Handler).serve_forever()
