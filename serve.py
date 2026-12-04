"""Twinleaf Town server: serves the game and runs real Claude Code sessions.

    python serve.py                # http://127.0.0.1:8000/
    python serve.py --port 8123

The server only listens on 127.0.0.1. For remote access use Tailscale
(`tailscale serve --bg 8000`), which forwards your private tailnet to it.

API (JSON; every /api request must send the header `X-Twinleaf: 1`):
    GET  /api/status                              orchestrator info + project list
    GET  /api/sessions                            all sessions, newest first
    POST /api/sessions             {project, prompt}  start a session
    POST /api/sessions/<id>/reply  {prompt}           continue a finished session
    POST /api/sessions/<id>/stop                      stop a running session
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GAME = ROOT / 'game'
HOME = Path(os.environ.get('TWINLEAF_HOME', Path.home() / '.twinleaf'))
CODE_DIR = Path(os.environ.get('TWINLEAF_CODE_DIR', Path.home() / 'code'))
MODEL = os.environ.get('TWINLEAF_MODEL', 'claude-opus-5-5')
MODEL_LABEL = os.environ.get('TWINLEAF_MODEL_LABEL', 'Opus 5.5')
# acceptEdits: Claude may read and edit files inside the project. Shell
# commands need an approval that headless sessions cannot give, so they are
# refused. Set TWINLEAF_PERMISSION_MODE=auto to let it run tests etc.
PERMISSION_MODE = os.environ.get('TWINLEAF_PERMISSION_MODE', 'acceptEdits')
MAX_RUNNING = int(os.environ.get('TWINLEAF_MAX_RUNNING', '5'))
MAX_PROMPT = 20000
RESIDENTS = ['Pikachu', 'Psyduck', 'Pachirisu', 'Starly', 'Bidoof', 'Shinx', 'Kricketot', 'Budew']


def claude_binary():
    found = shutil.which('claude')
    if found:
        return found
    for candidate in (Path.home() / '.local' / 'bin' / 'claude.exe', Path.home() / '.local' / 'bin' / 'claude'):
        if candidate.exists():
            return str(candidate)
    return None


def projects():
    if not CODE_DIR.is_dir():
        return []
    return sorted(p.name for p in CODE_DIR.iterdir() if (p / '.git').exists())


class Sessions:
    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}
        self.procs = {}
        (HOME / 'logs').mkdir(parents=True, exist_ok=True)
        self.path = HOME / 'sessions.json'
        if self.path.exists():
            try:
                for s in json.loads(self.path.read_text(encoding='utf-8')):
                    if s.get('state') == 'running':
                        s['state'], s['update'] = 'interrupted', 'The town server restarted while this was running.'
                        s['endedAt'] = s.get('endedAt') or int(time.time() * 1000)
                    self.items[s['id']] = s
            except (ValueError, KeyError):
                pass

    def save(self):
        data = sorted(self.items.values(), key=lambda s: s['createdAt'])[-200:]
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, indent=1), encoding='utf-8')
        os.replace(tmp, self.path)

    def public(self):
        with self.lock:
            out = sorted(self.items.values(), key=lambda s: s['createdAt'], reverse=True)
            return [dict(s) for s in out]

    def start(self, project, prompt, parent=None):
        if project not in projects():
            raise ValueError('Unknown project. Pick a git repo folder inside ' + str(CODE_DIR))
        prompt = (prompt or '').strip()
        if not prompt or len(prompt) > MAX_PROMPT:
            raise ValueError('Prompt must be 1 to %d characters.' % MAX_PROMPT)
        binary = claude_binary()
        if not binary:
            raise RuntimeError('Claude Code (claude) is not installed or not on PATH.')
        with self.lock:
            if len(self.procs) >= MAX_RUNNING:
                raise RuntimeError('Already running %d sessions. Stop one first.' % MAX_RUNNING)
            used = {self.items[k]['name'] for k in self.procs}
            name = parent['name'] if parent else next((r for r in RESIDENTS if r not in used), 'Resident %d' % (len(self.items) + 1))
            sid = uuid.uuid4().hex[:10]
            now = int(time.time() * 1000)
            s = {'id': sid, 'name': name, 'project': project, 'prompt': prompt, 'model': MODEL_LABEL,
                 'state': 'running', 'update': 'Starting Claude Code…', 'result': '', 'createdAt': now,
                 'startedAt': now, 'endedAt': None, 'costUsd': None, 'claudeSessionId': None,
                 'parent': parent['id'] if parent else None, 'turns': 0}
            self.items[sid] = s
            cmd = [binary, '-p', '--model', MODEL, '--output-format', 'stream-json', '--verbose',
                   '--permission-mode', PERMISSION_MODE]
            if parent and parent.get('claudeSessionId'):
                cmd += ['--resume', parent['claudeSessionId']]
            flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            proc = subprocess.Popen(cmd, cwd=str(CODE_DIR / project), stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=flags)
            self.procs[sid] = proc
            self.save()
        threading.Thread(target=self._run, args=(sid, proc, prompt), daemon=True).start()
        return dict(s)

    def _set(self, sid, **fields):
        with self.lock:
            self.items[sid].update(fields)

    def _run(self, sid, proc, prompt):
        try:
            proc.stdin.write(prompt.encode('utf-8'))
            proc.stdin.close()
        except OSError:
            pass
        log = open(HOME / 'logs' / (sid + '.jsonl'), 'ab')
        result_seen = False
        last_save = 0
        for raw in proc.stdout:
            log.write(raw)
            log.flush()
            try:
                event = json.loads(raw)
            except ValueError:
                text = raw.decode('utf-8', 'replace').strip()
                if text:
                    self._set(sid, update=text[:300])
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get('type')
            if kind == 'system' and event.get('session_id'):
                self._set(sid, claudeSessionId=event['session_id'], update='Reading the project…')
            elif kind == 'assistant':
                for block in (event.get('message') or {}).get('content') or []:
                    if block.get('type') == 'text' and block.get('text', '').strip():
                        self._set(sid, update=block['text'].strip().splitlines()[0][:300])
                    elif block.get('type') == 'tool_use':
                        args = block.get('input') or {}
                        if args.get('file_path'):
                            detail = Path(args['file_path']).name
                        else:
                            detail = str(args.get('pattern') or args.get('description') or args.get('command') or '')[:80]
                        self._set(sid, update=('%s %s' % (block.get('name', 'Tool'), detail)).strip()[:300])
            elif kind == 'result':
                result_seen = True
                ok = not event.get('is_error')
                text = str(event.get('result') or '').strip()
                self._set(sid, state='done' if ok else 'failed', result=text[:20000],
                          update=(text.splitlines()[0][:300] if text else ('Finished.' if ok else 'Failed.')),
                          costUsd=event.get('total_cost_usd'), turns=event.get('num_turns') or 0,
                          claudeSessionId=event.get('session_id') or self.items[sid]['claudeSessionId'])
            if time.time() - last_save > 2:
                last_save = time.time()
                with self.lock:
                    self.save()
        code = proc.wait()
        log.close()
        with self.lock:
            s = self.items[sid]
            self.procs.pop(sid, None)
            if s['state'] == 'running':
                s['state'] = 'stopped' if s.get('stopRequested') else 'failed'
                if s['state'] == 'failed' and not result_seen:
                    s['update'] = 'Claude Code exited with code %s. %s' % (code, s['update'])
                elif s['state'] == 'stopped':
                    s['update'] = 'Stopped.'
            s['endedAt'] = int(time.time() * 1000)
            self.save()

    def stop(self, sid):
        with self.lock:
            proc = self.procs.get(sid)
            if not proc:
                raise ValueError('That session is not running.')
            self.items[sid]['stopRequested'] = True
            self.items[sid]['update'] = 'Stopping…'
        if sys.platform == 'win32':
            subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
        else:
            proc.terminate()

    def reply(self, sid, prompt):
        with self.lock:
            parent = self.items.get(sid)
            if not parent:
                raise ValueError('Unknown session.')
            if sid in self.procs:
                raise ValueError('Wait for this session to finish, or stop it first.')
            parent = dict(parent)
        if not parent.get('claudeSessionId'):
            raise ValueError('This session never started, so there is nothing to continue.')
        return self.start(parent['project'], prompt, parent=parent)


SESSIONS = None
ALLOWED_HOST = re.compile(r'^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$|^[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net(:\d+)?$', re.I)


class Server(ThreadingHTTPServer):
    request_queue_size = 512
    daemon_threads = True


class Handler(SimpleHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.webmanifest': 'application/manifest+json',
                      '.js': 'text/javascript', '.ico': 'image/x-icon'}

    def log_message(self, *args):
        pass

    def handle(self):
        # Browsers drop keep-alive connections all the time; that is not an error.
        try:
            super().handle()
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, TimeoutError):
            pass

    def end_headers(self):
        if self.path.startswith('/api/') or self.path.split('?')[0] in ('/', '/index.html', '/live-agents.js', '/sw.js', '/manifest.webmanifest'):
            self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def _json(self, code, body):
        data = json.dumps(body).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _api_allowed(self):
        # The Host allowlist blocks DNS rebinding. Browsers cannot send the custom
        # header cross-origin without a CORS preflight, which this server never
        # grants, so other websites you visit cannot start agents.
        return bool(ALLOWED_HOST.match(self.headers.get('Host', ''))) and self.headers.get('X-Twinleaf') == '1'

    def _body(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length > MAX_PROMPT * 4 + 1000:
            raise ValueError('Request too large.')
        body = json.loads(self.rfile.read(length) or b'{}')
        if not isinstance(body, dict):
            raise ValueError('Expected a JSON object.')
        return body

    def do_GET(self):
        if self.path.startswith('/api/'):
            if not self._api_allowed():
                return self._json(403, {'error': 'forbidden'})
            if self.path == '/api/sessions':
                return self._json(200, {'sessions': SESSIONS.public()})
            if self.path == '/api/status':
                return self._json(200, {'model': MODEL_LABEL, 'modelId': MODEL, 'projects': projects(),
                                        'claude': bool(claude_binary()), 'maxRunning': MAX_RUNNING,
                                        'permissionMode': PERMISSION_MODE})
            return self._json(404, {'error': 'not found'})
        return super().do_GET()

    def do_POST(self):
        if not self.path.startswith('/api/') or not self._api_allowed():
            return self._json(403, {'error': 'forbidden'})
        try:
            body = self._body()
            if self.path == '/api/sessions':
                return self._json(201, SESSIONS.start(body.get('project'), body.get('prompt')))
            m = re.fullmatch(r'/api/sessions/([0-9a-f]{10})/(stop|reply)', self.path)
            if m and m.group(2) == 'stop':
                SESSIONS.stop(m.group(1))
                return self._json(200, {'ok': True})
            if m:
                return self._json(201, SESSIONS.reply(m.group(1), body.get('prompt')))
            return self._json(404, {'error': 'not found'})
        except (ValueError, RuntimeError) as e:
            return self._json(400, {'error': str(e)})

    def do_OPTIONS(self):
        self._json(403, {'error': 'cross-origin requests are not allowed'})


def main():
    global SESSIONS
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=int(os.environ.get('TWINLEAF_PORT', '8000')))
    args = parser.parse_args()
    SESSIONS = Sessions()
    print(f'Twinleaf Town: http://127.0.0.1:{args.port}/  ({MODEL_LABEL}, projects in {CODE_DIR})', flush=True)
    Server(('127.0.0.1', args.port), partial(Handler, directory=str(GAME))).serve_forever()


if __name__ == '__main__':
    main()
