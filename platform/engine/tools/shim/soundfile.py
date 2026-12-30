"""Just enough of the soundfile package for station/voice/make_bed.py where it is not installed: write() to a 32-bit
float WAV (WAVE_FORMAT_IEEE_FLOAT), the only call the bed script makes."""
import struct

import numpy as np


def write(path, data, samplerate, subtype="FLOAT"):
    a = np.asarray(data, dtype="<f4")
    ch = 1 if a.ndim == 1 else a.shape[1]
    raw = a.tobytes()
    fmt = struct.pack("<HHIIHH", 3, ch, samplerate, samplerate * ch * 4, ch * 4, 32)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(raw)) + b"WAVE")
        f.write(b"fmt " + struct.pack("<I", len(fmt)) + fmt)
        f.write(b"data" + struct.pack("<I", len(raw)) + raw)
