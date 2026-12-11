# Offline frei0r loops

frei0r-plugins 1.8.0 (Ubuntu package, GPL-2+/GPL-3+) through ffmpeg's `frei0r` filter, used as a tool to make clips;
nothing is linked into or distributed with CLUB66 software.

    sudo apt-get install frei0r-plugins
    ffmpeg -i clip.mp4 -vf "frei0r=vertigo,format=yuv420p" -t 15 out.mp4     # or baltan, glow, cartoon, ...

Then the usual seamless-loop crossfade and `load-loops.sh` (photosafe). Engine unchanged.
