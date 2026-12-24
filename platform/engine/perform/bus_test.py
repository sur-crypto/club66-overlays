#!/usr/bin/env python3
"""bus.py against a real SRT listener on this machine: a test, and the stand-in it runs.

    CLUB66_SRT_LIB=/path/to/libsrt.dylib python3 -m unittest bus_test        (from this folder)

It skips unless CLUB66_SRT_LIB names an SRT library (libsrt 1.4 or later, built with encryption; on a Mac with OBS,
the one in OBS.app/Contents/Frameworks, whose libmbed* neighbours are loaded first), and unless VLC and ffmpeg (with
libopus) are there. bus.py itself needs neither the library nor this file.

The stand-in has the speaker feed's shape (../club66_engine/speaker.py, F-13): stereo 48 kHz, Opus at 320 kb/s in
20 ms frames, MPEG-TS, sent in real time by an SRT listener with a passphrase (pbkeylen 16, latency 200 ms) whether or
not anyone is connected, to several callers. Its sound is made here (a 126 BPM kick and hat); muting it (a file
present) sends zeros, as the feed does while the station's output is stopped. Loopback only; every passphrase is made
up for the run, kept in owner-only files, and never printed.

Covered: the right passphrase (sound arrives; VLC's files owner-only in an owner-only folder); a wrong one (said
once, within seconds, VLC stopped rather than asking again and again, its files gone), and then the listener gone (said
as no feed, not as the refusal of before); no listener yet (said, and the sound follows once it is there); the listener
lost mid-play and back; a muted feed (silence, the stream open and on); the helper restarted under an open page's
stream (the same address); and that neither the passphrase nor the address shows in the helper's output or any
process's arguments. Every process it starts ends with it, even if the test itself is killed. Not covered: the real
server, its firewall and the internet.
"""
import array, ctypes, json, math, os, random, re, secrets, shutil, signal, socket, struct, subprocess, sys, tempfile, threading, time
import unittest, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.environ.get('CLUB66_SRT_LIB', '')
VLC = os.environ.get('VLC', '/Applications/VLC.app/Contents/MacOS/VLC')
RATE, BEAT = 48000, 22857          # samples: a beat at 126 BPM
# bus.py run so that it stops (SIGTERM: its own clean-up) when its stdin closes, as it does if the test is killed.
LIFELINE = ('import os, runpy, signal, sys, threading\n'
            'threading.Thread(target=lambda: (sys.stdin.buffer.read(), os.kill(os.getpid(), signal.SIGTERM)), daemon=True).start()\n'
            'sys.argv = sys.argv[1:]\n'
            'runpy.run_path(sys.argv[0], run_name="__main__")\n')


def sound_beat():
    """One beat of stereo 16-bit PCM: a kick falling from 120 to 50 Hz on the beat, a hat on the off-beat."""
    rnd, out, phase, prev = random.Random(7), array.array('h'), 0.0, 0.0
    for i in range(BEAT):
        t = i / RATE
        phase += 2 * math.pi * (50 + 70 * math.exp(-t / .03)) / RATE
        v = .7 * math.sin(phase) * math.exp(-t / .12)
        h = t - BEAT / 2 / RATE
        if h >= 0:
            n = rnd.uniform(-1, 1)
            v += .25 * (n - prev) * math.exp(-h / .02)
            prev = n
        s = int(max(-1, min(1, v)) * 30000)
        out.extend((s, s))
    return out.tobytes()


def standin(lib, port, passfile, mute_file):
    """The listener: PCM paced in real time -> ffmpeg (Opus in MPEG-TS) -> every SRT caller, 1316 bytes a packet."""
    # Neighbours it links by @rpath (mbedTLS beside OBS's copy) are loaded first, each once what it needs is there.
    folder = os.path.dirname(lib)
    waiting = [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.startswith('libmbed')]
    while waiting:
        left = []
        for path in waiting:
            try:
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                left.append(path)
        if len(left) == len(waiting):
            break
        waiting = left
    srt = ctypes.CDLL(lib)
    srt.srt_getlasterror_str.restype = ctypes.c_char_p
    srt.srt_startup()

    def option(sock, name, value):
        b = value if isinstance(value, bytes) else struct.pack('i', value)
        if srt.srt_setsockflag(sock, name, b, len(b)) < 0:
            sys.exit('SRT option %d: %s' % (name, srt.srt_getlasterror_str().decode()))

    family = struct.pack('BB', 16, socket.AF_INET) if sys.platform == 'darwin' else struct.pack('=H', socket.AF_INET)
    address = family + struct.pack('!H', port) + socket.inet_aton('127.0.0.1') + b'\0' * 8
    listener = srt.srt_create_socket()
    with open(passfile, 'rb') as f:
        option(listener, 26, f.read().strip())     # SRTO_PASSPHRASE
    option(listener, 27, 16)                       # SRTO_PBKEYLEN
    option(listener, 23, 200)                      # SRTO_LATENCY
    if srt.srt_bind(listener, address, len(address)) < 0 or srt.srt_listen(listener, 4) < 0:
        sys.exit('SRT listen: ' + srt.srt_getlasterror_str().decode())
    callers, lock = [], threading.Lock()

    def accept():
        while True:
            c = srt.srt_accept(listener, None, None)
            if c < 0:
                return
            with lock:
                callers.append(c)

    ffmpeg = subprocess.Popen(
        ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', 'pipe:0',
         '-c:a', 'libopus', '-b:a', '320k', '-frame_duration', '20', '-application', 'audio',
         '-f', 'mpegts', '-muxdelay', '0', '-muxpreload', '0', '-flush_packets', '1', 'pipe:1'],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def feed():
        beat, block, zeros, n, t0 = sound_beat(), 960, bytes(4 * 960), 0, time.monotonic()
        while True:
            if os.path.exists(mute_file):
                chunk = zeros
            else:
                i = n % BEAT
                chunk = beat[4 * i:4 * (i + block)]
                chunk += beat[:4 * block - len(chunk)]
            try:
                ffmpeg.stdin.write(chunk)
                ffmpeg.stdin.flush()
            except BrokenPipeError:
                return
            n += block
            time.sleep(max(0, t0 + n / RATE - time.monotonic()))

    def end(*_):
        ffmpeg.kill()
        os._exit(0)

    signal.signal(signal.SIGTERM, end)
    # Its stdin closed (the test gone, however it went): it goes too.
    threading.Thread(target=lambda: (sys.stdin.buffer.read(), end()), daemon=True).start()
    threading.Thread(target=accept, daemon=True).start()
    threading.Thread(target=feed, daemon=True).start()
    print('listening', flush=True)
    pending = b''
    while True:
        data = ffmpeg.stdout.read1(65536)
        if not data:
            end()
        pending += data
        while len(pending) >= 1316:
            packet, pending = pending[:1316], pending[1316:]
            with lock:
                for c in list(callers):
                    if srt.srt_sendmsg(c, packet, 1316, -1, 1) < 0:
                        callers.remove(c)
                        srt.srt_close(c)


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def private(path, text):
    """A file only its owner can read, from the moment it exists."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(text)


def rms_db(pcm):
    a = array.array('h', pcm[:len(pcm) // 2 * 2])
    return 20 * math.log10(math.sqrt(sum(x * x for x in a) / max(1, len(a))) / 32768 + 1e-12)


missing = 'CLUB66_SRT_LIB is not set' if not LIB else 'no SRT library at %s' % LIB if not os.path.isfile(LIB) else \
    'no VLC at %s' % VLC if not os.path.isfile(VLC) else 'no ffmpeg' if not shutil.which('ffmpeg') else None


@unittest.skipIf(missing, missing or '')
class BusAgainstSRT(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix='club66-bus-test-')
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.tmp = os.path.join(self.dir, 'tmp')         # the helper's private folder is made in here
        os.mkdir(self.tmp, 0o700)
        self.passphrase = secrets.token_urlsafe(24)
        self.srt_port, self.http_port = free_port(socket.SOCK_DGRAM), free_port()
        while self.http_port == self.srt_port:
            self.http_port = free_port()
        self.mute = os.path.join(self.dir, 'mute')
        private(os.path.join(self.dir, 'srt.pass'), self.passphrase + '\n')
        self.conf = self.settings('bus.conf', self.passphrase)
        self.page = os.path.join(self.dir, 'page.html')
        with open(self.page, 'w') as f:
            f.write('<!DOCTYPE html><title>bus test</title>')
        self.listener = self.helper = None
        self.said = []

    def run_process(self, args, **kw):
        """A process that ends with the test: stopped in clean-up, and, through its stdin, if the test itself is killed."""
        p = subprocess.Popen(args, stdin=subprocess.PIPE, **kw)

        def stop():
            p.stdin.close()
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
            for f in (p.stdout, p.stderr):
                if f:
                    f.close()
        self.addCleanup(stop)
        return p

    def settings(self, name, passphrase):
        folder = os.path.join(self.dir, name + '.d')
        os.mkdir(folder, 0o700)
        path = os.path.join(folder, 'bus.conf')
        private(path, 'host = 127.0.0.1\nport = %d\npassphrase = %s\nlatency = 200\n' % (self.srt_port, passphrase))
        return path

    def start_listener(self):
        errors = open(os.path.join(self.dir, 'standin.err'), 'wb')
        self.addCleanup(errors.close)
        self.listener = self.run_process([sys.executable, '-I', __file__, '--standin', LIB, str(self.srt_port),
                                          os.path.join(self.dir, 'srt.pass'), self.mute],
                                         stdout=subprocess.PIPE, stderr=errors)
        line = self.listener.stdout.readline().strip()
        if line != b'listening':
            with open(errors.name, 'rb') as f:
                self.fail('the stand-in did not start: ' + f.read().decode('utf-8', 'replace')[-400:])

    def stop_listener(self):
        self.listener.terminate()
        self.listener.wait(10)

    def start_helper(self, conf=None):
        self.helper = self.run_process([sys.executable, '-c', LIFELINE, os.path.join(HERE, 'bus.py'), '--conf', conf or self.conf,
                                        '--port', str(self.http_port), '--page', self.page],
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, 'TMPDIR': self.tmp})
        first = self.helper.stdout.readline().decode()
        self.said.append(first)
        threading.Thread(target=lambda h=self.helper: self.said.extend(l.decode() for l in h.stdout), daemon=True).start()
        m = re.search(r'http://127\.0\.0\.1:\d+(/[A-Za-z0-9_-]{20,})/', first)
        self.assertTrue(m, 'the helper says where to open the page')
        self.base = 'http://127.0.0.1:%d%s/' % (self.http_port, m.group(1))
        return m.group(1)

    def stop_helper(self):
        self.helper.terminate()
        self.helper.wait(10)

    def state(self):
        try:
            with urllib.request.urlopen(self.base + 'bus', timeout=10) as r:
                return 'on', r.read(9600)
        except urllib.error.HTTPError as e:
            return json.loads(e.read() or b'{}').get('state'), None
        except OSError:
            return 'no helper', None

    def until(self, want, seconds):
        end, seen = time.monotonic() + seconds, None
        while time.monotonic() < end:
            seen, _ = self.state()
            if seen == want:
                return time.monotonic() - (end - seconds)
            time.sleep(.5)
        self.fail('%s, not %s, after %d s' % (seen, want, seconds))

    def read(self, r, seconds):
        """Exactly this much of the sound (mono, 16-bit), or the test fails: an ended stream is not silence."""
        want = int(RATE * 2 * seconds)
        data = r.read(want)
        self.assertEqual(len(data), want, 'the stream ended')
        return data

    def vlc(self):
        """The helper's VLC, if one is running: its pid."""
        out = subprocess.run(['pgrep', '-P', str(self.helper.pid)], capture_output=True, text=True).stdout.split()
        return out[0] if out else None

    def private_files(self):
        """The helper's private folder, its mode and its files' modes."""
        folders = [os.path.join(self.tmp, n) for n in os.listdir(self.tmp) if n.startswith('club66-bus-')]
        self.assertEqual(len(folders), 1)
        folder = folders[0]
        return os.stat(folder).st_mode & 0o777, {n: os.stat(os.path.join(folder, n)).st_mode & 0o777 for n in os.listdir(folder)}

    def secret_kept(self):
        # Failures name what showed where, never the value.
        out = ''.join(self.said)
        ps = subprocess.run(['ps', '-axww', '-o', 'command'], capture_output=True, text=True).stdout
        self.assertFalse(self.passphrase in out, "the passphrase shows in the helper's output")
        self.assertFalse(':%d' % self.srt_port in out, "the feed's address shows in the helper's output")
        self.assertFalse(self.passphrase in ps, "the passphrase shows in a process's arguments")
        self.assertFalse('127.0.0.1:%d' % self.srt_port in ps, "the feed's address shows in a process's arguments")

    def test_right_passphrase_then_muted_then_sound(self):
        self.start_listener()
        self.start_helper()
        self.until('on', 15)
        self.assertTrue(self.vlc())
        self.assertEqual(self.private_files(), (0o700, {'vlcrc': 0o600, 'feed.m3u': 0o600}), 'owner-only, while VLC has them')
        with urllib.request.urlopen(self.base + 'bus', timeout=10) as r:
            self.assertGreater(rms_db(self.read(r, 2)), -30, 'the sound arrives')
            open(self.mute, 'w').close()
            self.read(r, 2)                              # what was on its way
            self.assertLess(rms_db(self.read(r, 1)), -90, 'muted: silence, and the stream stays open')
            self.assertEqual(self.state()[0], 'on')
            os.remove(self.mute)
            self.read(r, 2)
            self.assertGreater(rms_db(self.read(r, 2)), -30, 'the sound again')
        self.secret_kept()

    def test_wrong_passphrase_said_once_vlc_stopped_then_no_listener_is_no_feed(self):
        self.start_listener()
        self.start_helper(self.settings('wrong', secrets.token_urlsafe(24)))
        self.assertLess(self.until('bad-passphrase', 10), 5)
        time.sleep(1)
        for _ in range(10):
            self.assertIsNone(self.vlc(), 'VLC stopped, not asking again and again')
            self.assertEqual(self.private_files(), (0o700, {}), "VLC's files gone while it waits")
            time.sleep(1)
        self.assertEqual(sum('feed: bad-passphrase' in l for l in self.said), 1, 'said once')
        self.secret_kept()
        # The station gone meanwhile: once the helper asks again, it says so, not the refusal of before.
        self.stop_listener()
        self.until('no-feed', 45)

    def test_no_listener_yet_then_there(self):
        self.start_helper()
        self.until('no-feed', 15)
        self.start_listener()
        self.until('on', 20)
        self.secret_kept()

    def test_listener_lost_mid_play_and_back(self):
        self.start_listener()
        self.start_helper()
        self.until('on', 15)
        with urllib.request.urlopen(self.base + 'bus', timeout=15) as r:
            self.read(r, 1)
            self.stop_listener()
            t = time.monotonic()
            while r.read(8192):
                self.assertLess(time.monotonic() - t, 12, 'the stream ends once the feed has stopped')
        self.assertIn(self.state()[0], ('dropped', 'no-feed'))
        self.start_listener()
        self.until('on', 20)
        self.secret_kept()

    def test_helper_restarted_under_an_open_page_keeps_the_address(self):
        self.start_listener()
        path = self.start_helper()
        self.until('on', 15)
        with urllib.request.urlopen(self.base + 'bus', timeout=15) as r:
            self.read(r, 1)
            self.stop_helper()
            try:
                while r.read(8192):
                    pass
            except OSError:
                pass
        self.assertEqual(self.state()[0], 'no helper')
        self.assertTrue(self.start_helper() == path, 'the open page finds the helper where it was')   # the path unprinted
        self.until('on', 15)
        mode = os.stat(os.path.join(os.path.dirname(self.conf), 'bus.path')).st_mode & 0o777
        self.assertEqual(mode, 0o600)
        self.secret_kept()

if __name__ == '__main__' and sys.argv[1:2] == ['--standin']:
    standin(sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5])
elif __name__ == '__main__':
    unittest.main()
