"""Ordered shader IDs for the private preview only."""
from club66_engine.analog import Controls, PRESETS as ENGINE

PRESETS = {
    **ENGINE,
    "VHS": Controls(18, 59, 6, 54, 23, 34, 96),
    "GLITCH": Controls(37, 79, 9, 75, 13, 17, 97),
    "PRISM": Controls(22, 62, 8, 12, 18, 5, 100),
    "GREEN": Controls(41, 71, 14, 67, 45, 45, 100),
    "FOLD": Controls(57, 95, 26, 67, 21, 19, 100),
}

PRESETS.update({
    "CIRCUIT": Controls(69, 95, 5, 12, 6, 9, 100),
    "TUNNEL": Controls(10, 52, 0, 0, 0, 0, 100),
    "LIQUID": Controls(18, 64, 3, 6, 0, 1, 100),
    "SPIRAL": Controls(12, 53, 0, 0, 0, 0, 100),
})

# Shared by the browser and EGL proof. Signed zoom, spin and tint are per return.
# TIMEBASE and the other signal faults run in the browser's composite signal chain (signal.js), not in this shader.
DEFAULTS = dict(amount=0, freq=42, feedback=0, speed=50, resonance=65,
                clipLevel=58, zoom=40, spin=0, tint=0, flow=0)
PATCHES = {
    "CIRCUIT": dict(amount=88, freq=32, resonance=84, clipLevel=39, feedback=34, zoom=9, tint=8),
    "TUNNEL": dict(feedback=94, zoom=-75, tint=22, density=0),
    "LIQUID": dict(feedback=93, zoom=12, spin=-17, flow=82, tint=-30, density=0),
    "SPIRAL": dict(feedback=96, zoom=-46, spin=65, tint=43, density=0),
}

# Signal faults (signal.js) are off by default. These looks bring their own amounts; SYNC (the presets above) adds
# each look's own break (app.js). GREEN CRT and SIGNAL sit on a faster AFC, so interference tears them more.
# Starting values for the Director's review.
TIMEBASE = {
    "VHS": dict(timebase=45, wow=50, jitter=65, tracking=12, snow=6),
    "TAPE": dict(timebase=35, wow=65, jitter=40, tracking=6),
    "RECEIVER": dict(timebase=30, ghost=25, snow=10),
    "FOLD": dict(timebase=25, hum=25, snow=6, afc=60),
    "GREEN": dict(timebase=20, snow=20, afc=70),
    "ACID": dict(timebase=20),
    "CIRCUIT": dict(timebase=15),
    "MONITOR": dict(timebase=10, jitter=25),
}

PRESETS['RECEIVER'] = Controls(58, 96, 12, 55, 22, 19, 100)
PATCHES['RECEIVER'] = dict(amount=70, freq=48, resonance=79, clipLevel=44,
                           glass=64, bands=39, waves=100, react=68, loopGain=38, loopDelay=32,
                           density=27, curvature=14)
for _name, _values in TIMEBASE.items():
    PATCHES.setdefault(_name, {}).update(_values)
