# Offline projectM (Milkdrop-compatible) renders

`pmrender.cpp` hosts libprojectM 2.1 (Ubuntu `libprojectm-dev`, LGPL-2.1) headless (Mesa EGL surfaceless): one fixed
preset, audio from a raw PCM file, frames to a file. projectM animates on the wall clock, so the host paces itself at
exactly 30 frames per second (1470 samples per frame) and reports any frame it falls behind on.

    sudo apt-get install libprojectm-dev projectm-data libegl-dev libgl-dev
    g++ -O2 -o pmrender pmrender.cpp $(pkg-config --cflags --libs libprojectM) -lEGL -lGL
    ffmpeg -i set.mp3 -ac 2 -ar 44100 -f f32le audio.f32
    EGL_PLATFORM=surfaceless ./pmrender "/usr/share/projectM/presets/<preset>.milk" audio.f32 15 960 540 frames.rgb </dev/null
    ffmpeg -f rawvideo -pix_fmt rgb24 -s 960x540 -r 30 -i frames.rgb -vf scale=1280:720 -pix_fmt yuv420p out.mp4

RIGHTS HOLD: the presets are named artists' works (Rovastar, Geiss, Aderrasi, ...). Debian ships them under the
package's LGPL, but on-air use needs Sophia's per-preset rights review first. Renders are evaluation only until then.
Milkdrop presets can strobe: photosafe decides. Engine unchanged.
