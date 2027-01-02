"""CLUB66 New Year stream (1 Jan 2027): weather and space loops from public-domain sources (NOAA GOES, NASA SDO,
NASA EPIC), built as 1920x1080 30 fps H.264 clips. Downloads only the agencies' own image files; makes no other
contact. Run: python3 build_space.py (Python 3.9+, ffmpeg on PATH). Output: ./clips/*.mp4
"""
import json, os, re, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW, CLIPS = HERE / "raw", HERE / "clips"
RAW.mkdir(exist_ok=True); CLIPS.mkdir(exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (compatible; club66-build)"}
TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def get(url, dest=None, tries=3):
    for k in range(tries):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
            if dest:
                Path(dest).write_bytes(data)
            return data
        except Exception as e:
            err = e
    raise err


def ff(args):
    r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-400:])


def goes(name, base, pattern, keep, step, vf, fps):
    """A time-lapse from the last `keep` frames of a GOES product, one in `step`."""
    d = RAW / name; d.mkdir(exist_ok=True)
    names = sorted(set(re.findall(pattern, get(base).decode("utf-8", "ignore"))))[-keep:][::step]
    def one(n):
        f = d / n
        if not f.exists() or f.stat().st_size < 10000:
            get(base + n, f)
        return f
    with ThreadPoolExecutor(6) as ex:
        files = list(ex.map(one, names))
    lst = d / "list.txt"
    lst.write_text("".join(f"file '{f}'\nduration {1 / fps:.5f}\n" for f in files))
    ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-vf", vf + f",fps=30,format=yuv420p", "-c:v", "libx264",
        "-preset", "medium", "-crf", "18", *TAGS, "-an", str(CLIPS / f"{name}.mp4")])
    print(name, len(files), "frames", flush=True)


SQUARE = "scale=1080:1080:flags=lanczos,pad=1920:1080:420:0:black"
NOAA_FD = "drawbox=x=0:y=ih*0.86:w=iw*0.14:h=ih*0.14:color=black:t=fill,drawbox=x=0:y=ih*0.975:w=iw:h=ih*0.025:color=black:t=fill"

jobs = [
    ("goes-west-socal", "https://cdn.star.nesdis.noaa.gov/GOES18/ABI/SECTOR/psw/GEOCOLOR/",
     r"\d{11}_GOES18-ABI-psw-GEOCOLOR-1200x1200\.jpg", 577, 2,
     "crop=iw:trunc(ih*0.5625/2)*2:0:trunc(ih*0.34),scale=1920:1080:flags=lanczos", 15),
    ("goes-west-earth", "https://cdn.star.nesdis.noaa.gov/GOES18/ABI/FD/GEOCOLOR/",
     r"\d{11}_GOES18-ABI-FD-GEOCOLOR-1808x1808\.jpg", 288, 2, NOAA_FD + "," + SQUARE, 12),
    ("goes-east-earth", "https://cdn.star.nesdis.noaa.gov/GOES19/ABI/FD/GEOCOLOR/",
     r"\d{11}_GOES19-ABI-FD-GEOCOLOR-1808x1808\.jpg", 288, 2, NOAA_FD + "," + SQUARE, 12),
]
for j in jobs:
    try:
        goes(*j)
    except Exception as e:
        print("FAILED", j[0], e, flush=True)

# The Sun: SDO's own movies of the last days, several wavelengths
for w in ("0171", "0193", "0304", "0131"):
    try:
        src = RAW / f"sdo-{w}.mp4"
        if not src.exists():
            get(f"https://sdo.gsfc.nasa.gov/assets/img/latest/mpeg/latest_1024_{w}.mp4", src)
        ff(["-i", str(src), "-vf", "setpts=1.5*PTS," + SQUARE + ",fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
            "-crf", "18", *TAGS, "-an", str(CLIPS / f"sun-{w}.mp4")])
        print("sun", w, flush=True)
    except Exception as e:
        print("FAILED sun", w, e, flush=True)

# The whole Earth turning: NASA EPIC, the last three days, cross-faded
try:
    d = RAW / "epic"; d.mkdir(exist_ok=True)
    dates = json.loads(get("https://epic.gsfc.nasa.gov/api/natural/all"))[:3]
    files = []
    for day in reversed(dates):
        ds = day["date"]
        for x in json.loads(get(f"https://epic.gsfc.nasa.gov/api/natural/date/{ds}")):
            y, m, dd = ds.split("-")
            f = d / f"{x['image']}.jpg"
            if not f.exists():
                get(f"https://epic.gsfc.nasa.gov/archive/natural/{y}/{m}/{dd}/jpg/{x['image']}.jpg", f)
            files.append(f)
    lst = d / "list.txt"
    lst.write_text("".join(f"file '{f}'\nduration 1.0\n" for f in files))
    ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-vf", "scale=1080:1080:flags=lanczos,fps=30,tmix=frames=30,pad=1920:1080:420:0:black,format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", *TAGS, "-an", str(CLIPS / "earth-epic.mp4")])
    print("epic", len(files), "images", flush=True)
except Exception as e:
    print("FAILED epic", e, flush=True)
print("DONE", flush=True)
