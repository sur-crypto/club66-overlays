// Offline projectM (libprojectM 2.1, LGPL-2.1) host: one fixed preset, audio from a raw PCM file, frames to stdout.
// pmrender <preset.milk> <audio.f32le stereo 44100> <seconds> <w> <h> > frames.rgb
// Real-time paced (projectM animates on the wall clock): exactly 30 frames per second, 1470 stereo samples per frame.
#include <EGL/egl.h>
#include <GL/gl.h>
#include <libprojectM/projectM.hpp>
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include <thread>
#include <vector>
#include <string>

int main(int argc, char** argv) {
  if (argc < 7) { fprintf(stderr, "usage\n"); return 2; }
  std::string preset = argv[1]; FILE* au = fopen(argv[2], "rb");
  int secs = atoi(argv[3]), W = atoi(argv[4]), H = atoi(argv[5]); FILE* out = fopen(argv[6], "wb");
  if (!au) { fprintf(stderr, "no audio\n"); return 2; }
  EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY); eglInitialize(d, nullptr, nullptr);
  EGLint ca[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
                 EGL_DEPTH_SIZE, 24, EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT, EGL_NONE};
  EGLConfig cfg; EGLint n; eglChooseConfig(d, ca, &cfg, 1, &n);
  if (n < 1) { fprintf(stderr, "no egl config\n"); return 3; }
  EGLint pa[] = {EGL_WIDTH, W, EGL_HEIGHT, H, EGL_NONE};
  EGLSurface s = eglCreatePbufferSurface(d, cfg, pa);
  eglBindAPI(EGL_OPENGL_API);
  EGLContext c = eglCreateContext(d, cfg, EGL_NO_CONTEXT, nullptr);
  if (!eglMakeCurrent(d, s, s, c)) { fprintf(stderr, "no egl context\n"); return 3; }
  fprintf(stderr, "GL: %s\n", glGetString(GL_RENDERER));

  projectM::Settings st;
  st.meshX = 32; st.meshY = 24; st.fps = 30; st.textureSize = 1024; st.windowWidth = W; st.windowHeight = H;
  st.presetURL = "/nonexistent-empty-dir"; st.titleFontURL = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"; st.menuFontURL = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf";
  st.smoothPresetDuration = 0; st.presetDuration = 100000; st.beatSensitivity = 1.0f; st.aspectCorrection = true;
  st.easterEgg = 0; st.shuffleEnabled = false; st.softCutRatingsEnabled = false;
  projectM pm(st, projectM::FLAG_DISABLE_PLAYLIST_LOAD);
  RatingList r; r.push_back(3); r.push_back(3);
  pm.addPresetURL(preset, "p", r);
  pm.selectPreset(0, true); pm.setPresetLock(true);
  pm.projectM_resetGL(W, H);

  std::vector<float> pcm(1470 * 2); std::vector<unsigned char> px(W * H * 3), row(W * 3);
  auto t0 = std::chrono::steady_clock::now();
  for (int f = 0; f < secs * 30; f++) {
    size_t got = fread(pcm.data(), sizeof(float), pcm.size(), au);
    if (got < pcm.size()) std::fill(pcm.begin() + got, pcm.end(), 0.f);
    std::vector<float> mono(1470); for (int i = 0; i < 1470; i++) mono[i] = 0.5f * (pcm[2*i] + pcm[2*i+1]);
    pm.pcm()->addPCMfloat(mono.data(), 1470);
    pm.renderFrame(); glFinish();
    glReadPixels(0, 0, W, H, GL_RGB, GL_UNSIGNED_BYTE, px.data());
    for (int y = H - 1; y >= 0; y--) fwrite(&px[y * W * 3], 1, W * 3, out);   // flip to top-down
    auto due = t0 + std::chrono::microseconds((long long)(f + 1) * 1000000 / 30);
    if (std::chrono::steady_clock::now() > due + std::chrono::milliseconds(200)) fprintf(stderr, "behind at frame %d\n", f);
    std::this_thread::sleep_until(due);
  }
  fclose(out); return 0;
}
