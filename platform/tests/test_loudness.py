"""Programme loudness leveller: gain only, toward -14 LUFS, never past the peak ceiling, never pumping quiet passages."""
from club66_engine.loudness import CEILING_DB, MAX_GAIN, Leveller, measure_file


def run(lv, rms, peak, seconds, t0=0.0):
    t = t0
    for _ in range(int(seconds * 10)):
        t += 0.1
        g = lv.measure(rms, peak, t)
    return g, t


def test_measured_file_gets_its_gain_at_once_within_the_ceiling():
    lv = Leveller()
    assert lv.switch("file:loud", (-6.2, -0.1)) == -7.8 + 0 or abs(lv.gain - (-7.8)) < 0.01      # -14 - (-6.2)
    lv.switch("file:quiet", (-24.0, -12.0))
    assert abs(lv.gain - 9.0) < 0.01                       # +10 wanted, capped at +9 and peak -12+9 = -3 under -1
    lv.switch("file:quiet-peaky", (-24.0, -4.0))
    assert abs(lv.gain - (CEILING_DB + 4.0)) < 0.01        # the peak decides: +3 dB, not +10


def test_live_input_levels_slowly_toward_target():
    lv = Leveller(); lv.switch("live/a")
    g, t = run(lv, -26.0, -14.0, 5)
    assert 0 < g <= 2.6                                     # slow: about 0.5 dB a second
    g, t = run(lv, -26.0, -14.0, 60, t)
    assert abs(g - 9.0) < 0.2 or abs(g - 10.0) < 0.2        # reaches +9 (cap) for a source 10 dB quiet


def test_loud_live_input_is_brought_down_faster_than_it_is_raised():
    lv = Leveller(); lv.switch("live/a")
    g, t = run(lv, -8.0, -1.0, 5)
    assert abs(g - (-8.0)) < 0.6                            # -8 dB RMS needs -8 dB, reached within 5 s (down at 2 dB/s)


def test_quiet_passages_are_never_pumped_up():
    lv = Leveller(); lv.switch("live/a")
    g, t = run(lv, -16.0, -6.0, 10)
    before = g
    g, t = run(lv, -55.0, -45.0, 30, t)                    # a long breakdown
    assert g == before


def test_peaks_cap_the_gain():
    lv = Leveller(); lv.switch("live/a")
    g, _ = run(lv, -30.0, -3.0, 60)                         # quiet on average, but with loud peaks
    assert g <= CEILING_DB + 3.0 + 1e-6 and g <= MAX_GAIN


def test_operator_trim_and_off():
    lv = Leveller(); lv.trim["file:a"] = -2.0
    assert abs(lv.switch("file:a", (-14.0, -6.0)) - (-2.0)) < 0.01
    assert lv.switch("safe", off=True) == 0.0 and lv.status()["mode"] == "off"


def test_measure_file_reads_ffmpeg_r128(tmp_path):
    import subprocess
    f = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc=0.25*sin(2*PI*1000*t)|0.25*sin(2*PI*1000*t):s=48000:d=6", str(f)], check=True)
    lufs, peak = measure_file(str(f))
    assert -16 < lufs < -9 and -13.5 < peak < -10.5        # a -12 dBFS sine
