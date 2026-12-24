#!/usr/bin/env python3
"""MASTER BUS helper for the PERFORM console: receive-only.

It takes the station's speaker feed (F-13: Opus in MPEG-TS over SRT, encrypted; see
platform/engine/club66_engine/speaker.py) as an SRT caller, through VLC.app run headless, and serves it to the
console page as 16-bit mono PCM at 48 kHz over HTTP, with the page itself, from one origin. It sends the station
nothing but SRT's own handshake and acknowledgements, and it changes nothing on the engine or the server.

    python3 bus.py --page CLUB66_Analog_NN.html          this Mac only (127.0.0.1)
    python3 bus.py --page CLUB66_Analog_NN.html --lan    this Mac and the network (the iPad)
    python3 bus.py --check                               check the settings file; start nothing
    python3 bus.py --page ... --new-path                 a new address for the page (the old one stops working)

It prints the address to open: an unguessable path, kept in bus.path beside the settings file (owner-only), so a
restarted helper has the same address and an open page reconnects by itself. On the page, choose SOURCE: MASTER
BUS. The settings are read when the helper starts: restart it after changing them.

Settings come from a file outside any repository (default ~/.club66/bus.conf), readable only by its owner (chmod
600), one setting a line:

    host = <the server's address>
    port = 9010
    passphrase = <the feed's passphrase>
    latency = 200            (optional, ms)

The address and the passphrase reach VLC only in files in a private temporary folder (an alternate VLC settings
file and a one-line playlist), each owner-only from the moment it exists, never on a command line; they are never
logged, printed or sent to the page. VLC never prints the passphrase, but its debug messages print the address, so it
is run quiet (which silences VLC's own messages altogether), with no log file and no system log; what still reaches
its error output is the SRT library's own warnings, which name no address, and those are read only for the kind of
refusal, never kept or passed on. Standard library only; VLC 3 at /Applications/VLC.app (or VLC=path).
"""
import argparse, json, os, queue, re, secrets, shutil, signal, socket, stat, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RATE = 48000
CHUNK = 8192            # bytes: 4096 samples, 85 ms
CLIENTS = 4
NO_FEED = 6             # s that a VLC trying to connect has had nothing: no feed (VLC itself retries every 3 s)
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
        self.spawning = threading.Lock()                        # a VLC is started, or the helper closes: not both at once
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
        """VLC's settings (the passphrase) and its playlist (the address), each made owner-only as it is created."""
        cfg, m3u = os.path.join(self.dir, 'vlcrc'), os.path.join(self.dir, 'feed.m3u')
        lines = ['[access_srt]', 'passphrase=' + self.conf['passphrase']]
        if self.conf.get('latency'):
            lines.append('latency=' + self.conf['latency'])
        url = 'srt://%s:%s' % (self.conf['host'], self.conf['port'])
        self.forget()
        for path, text in ((cfg, '\n'.join(lines) + '\n'), (m3u, url + '\n')):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, 'w') as f:
                f.write(text)
        return cfg, m3u

    def set(self, state, unless=None):
        """The feed's state, said once when it changes; unless(current), checked under the lock, keeps the current one."""
        with self.lock:
            if unless and unless(self.state):
                return
            changed, self.state = self.state != state, state
        if changed:
            print(time.strftime('%H:%M:%S'), 'feed:', state, flush=True)

    def run(self):
        wait = 1
        while not self.stop.is_set():
            try:
                had, failure = self.once()
            except Exception as e:      # VLC moved or updated, say: said by its kind only (no message, no values), tried again
                if self.stop.is_set():
                    break
                print(time.strftime('%H:%M:%S'), 'feed: error (%s); trying again in 10 s.' % type(e).__name__, flush=True)
                self.set('no-feed')
                self.stop.wait(10)
                continue
            # A refused passphrase is tried again every 30 s (it changes only with the settings, read at the start), a
            # refused connection every 10 s, no feed at 1 s and then up to 10 s apart.
            wait = 1 if had else 30 if failure == ['bad-passphrase'] else 10 if failure else min(10, wait * 2)
            self.stop.wait(wait)

    def once(self):
        """One VLC, from its start to its end: whether it played, and the refusal it met, if any."""
        with self.spawning:
            if self.stop.is_set():
                return False, []
            cfg, m3u = self.files()
            proc = self.proc = subprocess.Popen(
                [VLC, '-I', 'dummy', '--quiet', '--no-file-logging', '--no-syslog', '--no-media-library', '--no-video', '--no-metadata-network-access', '--play-and-exit',
                 '--config', cfg, m3u, '--sout',
                 '#transcode{acodec=s16l,channels=1,samplerate=%d}:std{access=file,mux=raw,dst=-}' % RATE],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        failure, playing = [], threading.Event()
        reader = threading.Thread(target=self.watch, args=(proc, failure, playing), daemon=True)
        reader.start()
        had = self.pump(proc, failure, playing)
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        self.forget()
        reader.join(2)
        # The state first, then the pages let go: a page that asks again meanwhile hears why, not 'on'.
        if not self.stop.is_set():
            self.set('dropped' if had else failure[0] if failure else 'no-feed')
        for client in list(self.clients):
            self.let_go(client)
        return had, failure

    def end(self, proc):
        """Stops a VLC; one still there 5 s on is killed."""
        proc.terminate()

        def later():
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
        threading.Thread(target=later, daemon=True).start()

    def watch(self, proc, failure, playing):
        """VLC's error output (with VLC quiet, the SRT library's own warnings), read only for the kind of refusal before
        any sound; never kept, printed or passed on. Read to the end all the same, so VLC never waits on a full pipe."""
        # A refusal is said at once and VLC stopped: left alone it asks again about 50 times a second.
        for raw in proc.stderr:
            if failure or playing.is_set():
                continue
            line = raw.decode('utf-8', 'replace').lower()
            kind = 'bad-passphrase' if 'passphrase' in line or 'badsecret' in line or 'bad secret' in line else \
                'rejected' if 'reject' in line else None
            if kind:
                failure.append(kind)
                self.set(kind)
                self.end(proc)

    def pump(self, proc, failure, playing):
        """PCM from VLC to every page. VLC silent for 5 s once playing (a dropped feed): it is stopped and started again."""
        last = [time.monotonic()]
        threading.Thread(target=self.idle, args=(proc, last, failure, playing), daemon=True).start()
        while True:
            data = proc.stdout.read1(CHUNK) if hasattr(proc.stdout, 'read1') else proc.stdout.read(CHUNK)
            if not data:
                return playing.is_set()
            last[0] = time.monotonic()
            if not playing.is_set():
                playing.set()
                self.set('on')
            for client in list(self.clients):
                try:
                    client.put_nowait(data)
                except queue.Full:          # a page that cannot keep up is let go; it reconnects
                    self.let_go(client)

    def idle(self, proc, last, failure, playing):
        start, ended = time.monotonic(), False
        while proc.poll() is None:
            time.sleep(.5)
            if playing.is_set():
                if time.monotonic() - last[0] > 5 and not ended:
                    ended = True
                    self.end(proc)
            elif time.monotonic() - start > NO_FEED:
                # Nothing yet and no refusal heard: no feed, whatever was said before (a refusal, a drop), unless the
                # sound began meanwhile (checked under the lock, so 'on' is never overwritten).
                self.set('no-feed', unless=lambda now: playing.is_set() or bool(failure) or now == 'on')

    def close(self):
        self.stop.set()
        with self.spawning:             # a VLC being started is started, and seen here; none starts after
            proc = self.proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(3)
            except subprocess.TimeoutExpired:
                proc.kill()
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


def page_path(conf_path, new=False):
    """The page's path: the one kept in bus.path beside the settings file, or a new one, and how to keep a new one
    (done once the port is bound, so a copy that cannot start changes nothing)."""
    p = Path(conf_path).expanduser().resolve().parent / 'bus.path'
    if not new:
        try:
            st = p.lstat()
        except FileNotFoundError:
            st = None
        if st:
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                sys.exit('%s is not a plain file only you can read: remove it, or start with --new-path.' % p)
            token = p.read_bytes().decode('ascii', 'replace').strip()
            if re.fullmatch(r'[A-Za-z0-9_-]{24,}', token):
                return '/' + token, None
    token = secrets.token_urlsafe(18)

    def keep():
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix='.bus.path.')     # owner-only from the start
        with os.fdopen(fd, 'w') as f:
            f.write(token + '\n')
        os.replace(tmp, p)
    return '/' + token, keep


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
    a.add_argument('--new-path', action='store_true', help='a new address for the page (the old one stops working)')
    o = a.parse_args()
    conf = settings(o.conf)
    if o.check:
        print('Settings file is in order.')
        return
    if not o.page or not Path(o.page).is_file():
        sys.exit('Give the built console page with --page.')
    if not Path(VLC).is_file():
        sys.exit('VLC not found at %s.' % VLC)
    path, keep = page_path(o.conf, o.new_path)
    feed = Feed(conf)

    def stop(*_):
        feed.close()
        os._exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGHUP, stop)          # the Terminal closed: VLC and the private folder go too
    try:
        # The port first: VLC starts only once the helper can serve (a second copy on the port starts no VLC).
        try:
            server = ThreadingHTTPServer(('0.0.0.0' if o.lan else '127.0.0.1', o.port), handler(feed, Path(o.page), path))
        except OSError as e:
            sys.exit('Port %d: %s.' % (o.port, e.strerror or e))
        server.daemon_threads = True
        if keep:
            keep()
        feed.start()
        host = lan_address() if o.lan else '127.0.0.1'
        print('Open http://%s:%d%s/ and choose SOURCE: MASTER BUS. Ctrl-C stops.' % (host, o.port, path), flush=True)
        server.serve_forever()
    finally:
        feed.close()


if __name__ == '__main__':
    main()
