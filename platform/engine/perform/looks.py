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
DEFAULTS = dict(amount=0, freq=42, feedback=0, speed=50, resonance=65,
                clipLevel=58, zoom=40, spin=0, tint=0, flow=0)
PATCHES = {
    "CIRCUIT": dict(amount=88, freq=32, resonance=84, clipLevel=39, feedback=34, zoom=9, tint=8),
    "TUNNEL": dict(feedback=94, zoom=-75, tint=22, density=0),
    "LIQUID": dict(feedback=93, zoom=12, spin=-17, flow=82, tint=-30, density=0),
    "SPIRAL": dict(feedback=96, zoom=-46, spin=65, tint=43, density=0),
}
