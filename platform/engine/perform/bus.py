#!/usr/bin/env python3
"""MASTER BUS helper for the PERFORM console: receive-only.

It takes the station's speaker feed (F-13: Opus in MPEG-TS over SRT, encrypted; see
platform/engine/club66_engine/speaker.py) as an SRT caller, through VLC.app run headless, and serves it to the
console page as 16-bit mono PCM at 48 kHz over HTTP, with the page itself, from one origin. It sends the station
nothing but SRT's own handshake and acknowledgements, and it changes nothing on the engine or the server.

    python3 bus.py --page CLUB66_Analog_NN.html          this Mac only (127.0.0.1)
    python3 bus.py --page CLUB66_Analog_NN.html --lan    this Mac and the network (the iPad)
    python3 bus.py --check                               check the settings file; start nothing

It prints the address to open: an unguessable path, new each start. On the page, choose SOURCE: MASTER BUS.

Settings come from a file outside any repository (default ~/.club66/bus.conf), readable only by its owner (chmod
600), one setting a line:

    host = <the server's address>
    port = 9010
    passphrase = <the feed's passphrase>
    latency = 200            (optional, ms)

The address and the passphrase reach VLC only in files in a private temporary folder (an alternate VLC settings
file and a one-line playlist), never on a command line; they are never logged, printed or sent to the page, and
VLC's own messages are read only for the kind of failure. Standard library only; VLC 3 at /Applications/VLC.app
(or VLC=path).
"""
import argparse, json, os, queue, re, secrets, shutil, signal, socket, stat, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RATE = 48000
CHUNK = 8192            # bytes: 4096 samples, 85 ms
CLIENTS = 4
VLC = os.environ.get('VLC', '/Applications/VLC.app/Contents/MacOS/VLC')


def settings(path):
    """The settings file, refused unless it is a plain file this user owns that nobody else can read or write."""
    p = Path(path).expanduser()
    try:
        st = p.lstat()
    except FileNotFoundError:
        sys.exit('No settings file at %s. Make it (chmod 600) with host, port and passphrase.' % p)
    if not stat.S_ISREG(st.st_mode):
        sys.exit('%s is not a plain file.' % p)
    if st.st_uid != os.getuid():
        sys.exit('%s belongs to another user.' % p)
    if st.st_mode & 0o077:
        sys.exit('%s can be read by others: chmod 600 %s' % (p, p))
    for parent in [p.resolve().parent, *p.resolve().parents]:
        if (parent / '.git').exists():
            sys.exit('%s is inside a repository (%s): keep it outside.' % (p, parent))
    conf = {}
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, sep, value = line.partition('=')
        if not sep:
            sys.exit('%s: a line without "=".' % p)
        conf[key.strip().lower()] = value.strip()
    # test_url: a stand-in feed for tests (udp://@127.0.0.1:PORT, unencrypted), in place of host and port.
    if 'test_url' in conf:
        if not re.fullmatch(r'udp://@?127\.0\.0\.1:\d+', conf['test_url']):
            sys.exit('test_url must be udp://@127.0.0.1:PORT.')
        return conf
    for key in ('host', 'port', 'passphrase'):
        if not conf.get(key):
            sys.exit('%s has no %s.' % (p, key))
    if not re.fullmatch(r'[A-Za-z0-9.\-]+|\[[0-9A-Fa-f:]+\]', conf['host']):
        sys.exit('%s: host is not an address.' % p)
    if not conf['port'].isdigit() or not 0 < int(conf['port']) < 65536:
        sys.exit('%s: port is not a port.' % p)
    if not 10 <= len(conf['passphrase']) <= 79 or '\n' in conf['passphrase']:
        sys.exit('%s: an SRT passphrase is 10 to 79 characters.' % p)
    if conf.get('latency') and not conf['latency'].isdigit():
        sys.exit('%s: latency is in whole milliseconds.' % p)
    return conf


class Feed:
    """VLC as the SRT caller, restarted quietly when the feed is missing or drops; its PCM fanned out to the pages."""

    def __init__(self, conf):
        self.conf, self.state, self.lock = conf, 'connecting', threading.Lock()
        self.clients, self.proc, self.stop = set(), None, threading.Event()
        self.dir = tempfile.mkdtemp(prefix='club66-bus-')     # 0700

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def let_go(self, client):
        """Ends a page's stream without ever waiting: its queue is emptied first, so the end always fits."""
        self.clients.discard(client)
        try:
            while True:
                client.get_nowait()
        except queue.Empty:
            pass
        try:
            client.put_nowait(None)
        except queue.Full:
            pass

    def forget(self):
        """The settings VLC was given are kept only while a VLC runs."""
        for name in ('vlcrc', 'feed.m3u'):
            try:
                os.remove(os.path.join(self.dir, name))
            except FileNotFoundError:
                pass

    def files(self):
        cfg, m3u = os.path.join(self.dir, 'vlcrc'), os.path.join(self.dir, 'feed.m3u')
        lines = ['[access_srt]']
        if 'test_url' not in self.conf:
            lines.append('passphrase=' + self.conf['passphrase'])
            if self.conf.get('latency'):
                lines.append('latency=' + self.conf['latency'])
        url = self.conf.get('test_url') or 'srt://%s:%s' % (self.conf['host'], self.conf['port'])
        for path, text in ((cfg, '\n'.join(lines) + '\n'), (m3u, url + '\n')):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(text)
        return cfg, m3u

    def set(self, state):
        with self.lock:
            changed, self.state = self.state != state, state
        if changed:
            print(time.strftime('%H:%M:%S'), 'feed:', state, flush=True)

    def run(self):
        wait = 1
        while not self.stop.is_set():
            cfg, m3u = self.files()
            self.proc = subprocess.Popen(
                [VLC, '-I', 'dummy', '--no-media-library', '--no-video', '--no-metadata-network-access', '--play-and-exit',
                 '--config', cfg, m3u, '--sout',
                 '#transcode{acodec=s16l,channels=1,samplerate=%d}:std{access=file,mux=raw,dst=-}' % RATE],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            failure = []
            reader = threading.Thread(target=self.watch, args=(self.proc, failure), daemon=True)
            reader.start()
            had = self.pump(self.proc)
            self.proc.wait()
            self.forget()
            reader.join(2)
            for client in list(self.clients):
                self.let_go(client)
            if self.stop.is_set():
                break
            self.set('dropped' if had else failure[0] if failure else 'no-feed')
            wait = 1 if had else min(10, wait * 2)
            self.stop.wait(wait)

    def watch(self, proc, failure):
        """VLC's messages, read only for the kind of failure; never kept, printed or passed on."""
        for raw in proc.stderr:
            line = raw.decode('utf-8', 'replace').lower()
            if not failure and ('passphrase' in line and 'set socket option' not in line or 'badsecret' in line or 'bad secret' in line):
                failure.append('bad-passphrase')
            elif not failure and 'reject' in line:
                failure.append('rejected')

    def pump(self, proc):
        """PCM from VLC to every page. VLC silent for 5 s once playing (a dropped feed): it is stopped and started again."""
        had, last = False, time.monotonic()
        stopper = threading.Thread(target=self.idle, args=(proc, lambda: last, lambda: had), daemon=True)
        stopper.start()
        while True:
            data = proc.stdout.read1(CHUNK) if hasattr(proc.stdout, 'read1') else proc.stdout.read(CHUNK)
            if not data:
                return had
            last = time.monotonic()
            if not had:
                had = True
                self.set('on')
            for client in list(self.clients):
                try:
                    client.put_nowait(data)
                except queue.Full:          # a page that cannot keep up is let go; it reconnects
                    self.let_go(client)

    def idle(self, proc, last, had):
        while proc.poll() is None:
            time.sleep(.5)
            if had() and time.monotonic() - last() > 5:
                proc.terminate()

    def close(self):
        self.stop.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.dir, ignore_errors=True)


def handler(feed, page, path):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'club66-bus'
        sys_version = ''

        def log_message(self, *a):          # no request log (the path is the key)
            pass

        def head(self, code, kind, length=None):
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            if length is not None:
                self.send_header('Content-Length', str(length))
            self.end_headers()

        def do_GET(self):
            if self.path == path:
                self.send_response(301)
                self.send_header('Location', path + '/')
                self.end_headers()
                return
            if self.path == path + '/':
                body = page.read_bytes()
                self.head(200, 'text/html; charset=utf-8', len(body))
                self.wfile.write(body)
                return
            if self.path != path + '/bus':
                self.head(404, 'text/plain', 0)
                return
            with feed.lock:
                state = feed.state
            if state != 'on' or len(feed.clients) >= CLIENTS:
                body = json.dumps({'state': state if state != 'on' else 'busy'}).encode()
                self.head(503, 'application/json', len(body))
                self.wfile.write(body)
                return
            client = queue.Queue(64)
            feed.clients.add(client)
            try:
                # A page gone without closing (its network dropped, the iPad asleep) fails a write within 10 s.
                self.connection.settimeout(10)
                self.head(200, 'application/octet-stream')
                while True:
                    data = client.get(timeout=10)
                    if data is None:
                        break
                    self.wfile.write(data)
            except (OSError, queue.Empty):
                pass
            finally:
                feed.let_go(client)
                self.close_connection = True
    return Handler


def lan_address():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('10.255.255.255', 1))       # no packet is sent: this only picks the interface
        return s.getsockname()[0]
    except OSError:
        return '127.0.0.1'
    finally:
        s.close()


def main():
    a = argparse.ArgumentParser(description='MASTER BUS helper for the PERFORM console (receive-only).')
    a.add_argument('--page', help='the built console page to serve')
    a.add_argument('--conf', default='~/.club66/bus.conf', help='settings file (default ~/.club66/bus.conf)')
    a.add_argument('--port', type=int, default=8792)
    a.add_argument('--lan', action='store_true', help='serve the network too (the iPad), not only this Mac')
    a.add_argument('--check', action='store_true', help='check the settings file and stop')
    o = a.parse_args()
    conf = settings(o.conf)
    if o.check:
        print('Settings file is in order.')
        return
    if not o.page or not Path(o.page).is_file():
        sys.exit('Give the built console page with --page.')
    if not Path(VLC).is_file():
        sys.exit('VLC not found at %s.' % VLC)
    path = '/' + secrets.token_urlsafe(18)
    feed = Feed(conf)

    def stop(*_):
        feed.close()
        os._exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        # The port first: VLC starts only once the helper can serve (a second copy on the port starts no VLC).
        try:
            server = ThreadingHTTPServer(('0.0.0.0' if o.lan else '127.0.0.1', o.port), handler(feed, Path(o.page), path))
        except OSError as e:
            sys.exit('Port %d: %s.' % (o.port, e.strerror or e))
        server.daemon_threads = True
        feed.start()
        host = lan_address() if o.lan else '127.0.0.1'
        print('Open http://%s:%d%s/ and choose SOURCE: MASTER BUS. Ctrl-C stops.' % (host, o.port, path), flush=True)
        server.serve_forever()
    finally:
        feed.close()


if __name__ == '__main__':
    main()
