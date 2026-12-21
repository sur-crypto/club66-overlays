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
