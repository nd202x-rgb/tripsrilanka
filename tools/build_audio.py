#!/usr/bin/env python3
"""Procedural Sri Lankan Vehicle & Ambience Soundscape Generator.

Synthesizes all 11 clean 16-bit signed PCM 44100 Hz WAV audio assets in assets/audio/
using only commercially permissive Python libraries (numpy BSD-3, scipy BSD-3, wave stdlib):
    1. ashok_leyland_diesel.wav (loop, 3.0s, mono)
    2. sltb_diesel.wav          (loop, 3.0s, mono)
    3. tuktuk_engine.wav        (loop, 2.5s, mono)
    4. car_engine.wav           (loop, 2.5s, mono)
    5. air_brake.wav            (one-shot, 0.85s, mono)
    6. bus_air_horn.wav         (one-shot, 1.40s, mono)
    7. tuktuk_horn.wav          (one-shot, 0.55s, mono)
    8. door_open.wav            (one-shot, 0.95s, mono)
    9. bell_ding.wav            (one-shot, 0.65s, mono)
   10. street_ambience.wav      (loop, 6.0s, stereo)
   11. rain_loop.wav            (loop, 5.0s, stereo)
"""

from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np
from scipy import signal

REPO_ROOT = Path(__file__).resolve().parent.parent
AUDIO_DIR = REPO_ROOT / "assets" / "audio"
SR = 44100


def butter_filter(data: np.ndarray, low: float | None = None, high: float | None = None, order: int = 4) -> np.ndarray:
    nyq = 0.5 * SR
    if low is not None and high is not None:
        sos = signal.butter(order, [low / nyq, high / nyq], btype="band", output="sos")
    elif low is not None:
        sos = signal.butter(order, low / nyq, btype="high", output="sos")
    elif high is not None:
        sos = signal.butter(order, high / nyq, btype="low", output="sos")
    else:
        return data
    return signal.sosfilt(sos, data, axis=0)


def pink_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    white = rng.standard_normal(n)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    spec = np.fft.rfft(white)
    scale = np.ones_like(freqs)
    scale[1:] = 1.0 / np.sqrt(freqs[1:])
    scale[0] = 0.0
    pink = np.fft.irfft(spec * scale, n=n)
    std = np.std(pink)
    return pink / (std + 1e-8)


def seamless_loop_crossfade(sig: np.ndarray, target_samples: int, fade_sec: float = 0.25) -> np.ndarray:
    """Equal-power crossfade tail into head so loop boundaries have zero click."""
    fade_n = int(fade_sec * SR)
    assert len(sig) >= target_samples + fade_n
    body = sig[:target_samples].copy()
    tail = sig[target_samples : target_samples + fade_n]
    t = np.linspace(0.0, 0.5 * math.pi, fade_n, dtype=np.float64)
    if body.ndim == 2:
        t = t[:, None]
    fade_in = np.sin(t)
    fade_out = np.cos(t)
    body[:fade_n] = body[:fade_n] * fade_in + tail * fade_out
    return body


def normalize_and_save_wav(path: Path, data: np.ndarray, target_dbfs: float = -2.0) -> None:
    arr = np.asarray(data, dtype=np.float64)
    # Remove DC offset
    arr = arr - np.mean(arr, axis=0, keepdims=True)
    peak = float(np.max(np.abs(arr)))
    target_amp = 10.0 ** (target_dbfs / 20.0)
    if peak > 1e-9:
        arr = arr * (target_amp / peak)
    arr = np.clip(arr, -1.0, 1.0)
    pcm = (arr * 32767.0).astype(np.int16)

    channels = 1 if pcm.ndim == 1 else pcm.shape[1]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    rms = float(np.sqrt(np.mean(arr ** 2)))
    print(f"  [wav] {path.name:28s} | ch={channels} | dur={len(arr)/SR:.2f}s | rms={rms:.3f}")


# =============================================================================
# 1. LOOPING VEHICLE ENGINES
# =============================================================================


def gen_ashok_leyland_diesel() -> np.ndarray:
    """Deep heavy 6-cyl turbocharged diesel rumble (~42 Hz fundamental + clatter + turbo whistle)."""
    dur = 3.0
    fade = 0.25
    n_tot = int((dur + fade) * SR)
    t = np.arange(n_tot, dtype=np.float64) / SR
    rng = np.random.default_rng(101)

    # Quantize fundamental to exact integer cycles over dur
    f0 = round(42.0 * dur) / dur
    # Subtle low-frequency combustion speed flutter
    wobble = 0.008 * np.sin(2.0 * math.pi * (2.0 / dur) * t)
    phase = 2.0 * math.pi * f0 * t + wobble

    # Rich 6-cylinder diesel harmonic stack
    harmonics = [
        (0.5, 0.22),
        (1.0, 1.00),
        (2.0, 0.68),
        (3.0, 0.44),
        (4.0, 0.28),
        (5.0, 0.16),
        (6.0, 0.11),
    ]
    sig = np.zeros(n_tot, dtype=np.float64)
    for mult, amp in harmonics:
        sig += amp * np.sin(mult * phase + 0.3 * mult)

    # Soft waveshaping for warm exhaust compression
    sig = np.tanh(sig * 1.15) * 0.78

    # Diesel injector mechanical clatter modulated at firing pulses
    clatter_env = 0.55 + 0.45 * np.maximum(0.0, np.sin(3.0 * phase)) ** 3
    clatter = butter_filter(rng.standard_normal(n_tot), low=750.0, high=2400.0, order=3) * clatter_env * 0.18

    # Subtle high-frequency turbocharger spool whistle
    f_turbo = round(2950.0 * dur) / dur
    turbo = 0.032 * np.sin(2.0 * math.pi * f_turbo * t)

    # Deep exhaust air rumble
    rumble = butter_filter(pink_noise(n_tot, rng), low=30.0, high=180.0, order=3) * 0.25

    mix = butter_filter(sig + clatter + turbo + rumble, low=24.0, high=5200.0, order=3)
    return seamless_loop_crossfade(mix, int(dur * SR), fade)


def gen_sltb_diesel() -> np.ndarray:
    """Classic raw naturally-aspirated older SLTB heavy diesel thrum (throatier, rougher rattle)."""
    dur = 3.0
    fade = 0.25
    n_tot = int((dur + fade) * SR)
    t = np.arange(n_tot, dtype=np.float64) / SR
    rng = np.random.default_rng(102)

    f0 = round(38.0 * dur) / dur
    wobble = 0.014 * np.sin(2.0 * math.pi * (3.0 / dur) * t)
    phase = 2.0 * math.pi * f0 * t + wobble

    harmonics = [
        (0.5, 0.32),
        (1.0, 1.00),
        (1.5, 0.24),
        (2.0, 0.78),
        (3.0, 0.54),
        (4.0, 0.34),
        (5.0, 0.22),
        (6.0, 0.15),
    ]
    sig = np.zeros(n_tot, dtype=np.float64)
    for mult, amp in harmonics:
        sig += amp * np.sin(mult * phase + 0.5 * mult)
    sig = np.tanh(sig * 1.35) * 0.75

    # Rougher classic SLTB valve-train & chassis rattle
    rattle_env = 0.45 + 0.55 * np.maximum(0.0, np.sin(2.0 * phase)) ** 4
    rattle = butter_filter(rng.standard_normal(n_tot), low=550.0, high=2200.0, order=3) * rattle_env * 0.26

    exhaust_boom = butter_filter(pink_noise(n_tot, rng), low=35.0, high=240.0, order=3) * 0.32

    mix = butter_filter(sig + rattle + exhaust_boom, low=24.0, high=4200.0, order=3)
    return seamless_loop_crossfade(mix, int(dur * SR), fade)


def gen_tuktuk_engine() -> np.ndarray:
    """Signature Bajaj RE three-wheeler putt-putt buzz (raspy 2-stroke/compact 4-stroke pulse train)."""
    dur = 2.5
    fade = 0.20
    n_tot = int((dur + fade) * SR)
    t = np.arange(n_tot, dtype=np.float64) / SR
    rng = np.random.default_rng(103)

    # Firing fundamental ~36 Hz (putt-putt cadence) + buzz carrier ~108 Hz
    f_putt = round(36.0 * dur) / dur
    f_buzz = f_putt * 3.0

    # Sharp asymmetric exhaust pulse train
    saw = signal.sawtooth(2.0 * math.pi * f_buzz * t, width=0.22)
    putt_gate = 0.35 + 0.65 * (0.5 + 0.5 * np.cos(2.0 * math.pi * f_putt * t)) ** 2.2
    core = np.tanh(saw * putt_gate * 2.2)

    # Metallic tinny small-muffler resonant peak around 450-1600 Hz
    muffler = butter_filter(core, low=140.0, high=2200.0, order=3) * 0.80
    low_pop = butter_filter(core, low=45.0, high=260.0, order=3) * 0.55

    # Raspy exhaust pop grit
    grit = butter_filter(rng.standard_normal(n_tot), low=650.0, high=3200.0, order=3) * putt_gate * 0.16

    mix = muffler + low_pop + grit
    return seamless_loop_crossfade(mix, int(dur * SR), fade)


def gen_car_engine() -> np.ndarray:
    """Smooth 4-cylinder petrol commuter car engine purr."""
    dur = 2.5
    fade = 0.20
    n_tot = int((dur + fade) * SR)
    t = np.arange(n_tot, dtype=np.float64) / SR
    rng = np.random.default_rng(104)

    f0 = round(64.0 * dur) / dur
    phase = 2.0 * math.pi * f0 * t
    sig = (
        0.90 * np.sin(phase)
        + 0.55 * np.sin(2.0 * phase + 0.4)
        + 0.25 * np.sin(3.0 * phase + 0.8)
        + 0.12 * np.sin(4.0 * phase + 1.1)
    )
    sig = np.tanh(sig * 0.85) * 0.72
    intake = butter_filter(pink_noise(n_tot, rng), low=80.0, high=900.0, order=3) * 0.18
    whir = 0.04 * np.sin(2.0 * math.pi * (f0 * 9.0) * t)
    mix = butter_filter(sig + intake + whir, low=35.0, high=2800.0, order=3)
    return seamless_loop_crossfade(mix, int(dur * SR), fade)


# =============================================================================
# 2. ONE-SHOT VEHICLE SFX
# =============================================================================


def gen_air_brake() -> np.ndarray:
    """Sharp pneumatic air-brake release hiss ('PSSSSSHHT!')."""
    dur = 0.85
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(201)

    white = rng.standard_normal(n)
    # Fast pneumatic valve opening + exponential pressure bleed
    env = (1.0 - np.exp(-t / 0.008)) * np.exp(-t / 0.24)
    # Crisp valve shut-off tail
    env *= np.clip((dur - t) / 0.06, 0.0, 1.0)

    hiss_hi = butter_filter(white, low=2200.0, high=8200.0, order=3) * 0.85
    hiss_mid = butter_filter(white, low=650.0, high=2100.0, order=3) * 0.50
    valve_pop = np.exp(-t / 0.015) * np.sin(2.0 * math.pi * 190.0 * t) * 0.35

    return (hiss_hi + hiss_mid) * env + valve_pop


def gen_bus_air_horn() -> np.ndarray:
    """Iconic Sri Lankan dual/triple-trumpet musical bus air horn."""
    dur = 1.40
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(202)

    # Classic vibrant Sri Lankan brass air-horn triad (G#4, C5, D#5)
    freqs = [415.30, 523.25, 622.25]
    # Brief air-pressure pitch scoop on attack + subtle reed vibrato
    pitch_mod = 1.0 - 0.035 * np.exp(-t / 0.045) + 0.004 * np.sin(2.0 * math.pi * 14.0 * t)
    phase_scale = np.cumsum(pitch_mod) / SR

    horn = np.zeros(n, dtype=np.float64)
    for f in freqs:
        ph = 2.0 * math.pi * f * phase_scale
        # Rich brassy reed harmonic series
        voice = (
            1.00 * np.sin(ph)
            + 0.72 * np.sin(2.0 * ph + 0.2)
            + 0.54 * np.sin(3.0 * ph + 0.4)
            + 0.34 * np.sin(4.0 * ph + 0.6)
            + 0.20 * np.sin(5.0 * ph)
            + 0.12 * np.sin(6.0 * ph)
        )
        horn += voice

    horn = np.tanh(horn * 0.65)
    # Air rush noise in trumpet throat
    air = butter_filter(rng.standard_normal(n), low=1200.0, high=4200.0, order=3) * 0.06

    # Punchy attack & clean pneumatic release envelope
    env = (1.0 - np.exp(-t / 0.025)) * np.clip((dur - t) / 0.12, 0.0, 1.0)
    return butter_filter((horn + air) * env, low=280.0, high=5400.0, order=3)


def gen_tuktuk_horn() -> np.ndarray:
    """Snappy twin-beep high-pitched Bajaj RE disc/piezo horn ('PEEP-PEEP!')."""
    dur = 0.55
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR

    # Two crisp beeps: [0.02..0.19] and [0.27..0.48]
    env = np.zeros(n, dtype=np.float64)
    for t0, t1 in [(0.02, 0.19), (0.27, 0.48)]:
        mask = (t >= t0) & (t <= t1)
        lt = t[mask] - t0
        ld = t1 - t0
        e = np.minimum(lt / 0.008, 1.0) * np.minimum((ld - lt) / 0.015, 1.0)
        env[mask] = e

    # Piercing metallic disc-horn twin frequencies (680 Hz + 860 Hz)
    tone = (
        0.85 * np.sign(np.sin(2.0 * math.pi * 680.0 * t))
        + 0.65 * np.sign(np.sin(2.0 * math.pi * 860.0 * t))
        + 0.35 * np.sin(2.0 * math.pi * 2040.0 * t)
    )
    tone = butter_filter(tone, low=480.0, high=4200.0, order=3)
    return tone * env


def gen_door_open() -> np.ndarray:
    """Pneumatic/mechanical bus door slide & latch clunk."""
    dur = 0.95
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    rng = np.random.default_rng(204)

    # 1. Brief pneumatic air actuator puff (0.00..0.22s)
    puff_env = (1.0 - np.exp(-t / 0.01)) * np.exp(-t / 0.08)
    puff = butter_filter(rng.standard_normal(n), low=1400.0, high=5200.0, order=3) * puff_env * 0.65

    # 2. Metallic sliding rail friction (0.12..0.78s)
    slide_mask = (t >= 0.10) & (t <= 0.80)
    slide_env = np.zeros(n, dtype=np.float64)
    lt = t[slide_mask] - 0.10
    slide_env[slide_mask] = np.sin(math.pi * lt / 0.70) ** 0.7
    slide_noise = butter_filter(rng.standard_normal(n), low=350.0, high=1850.0, order=3) * slide_env * 0.42
    slide_whir = np.sin(2.0 * math.pi * (240.0 + 45.0 * t) * t) * slide_env * 0.12

    # 3. Solid rubber/steel end-stop latch thud at t = 0.78s
    thud = np.zeros(n, dtype=np.float64)
    idx_thud = int(0.78 * SR)
    tt = np.arange(n - idx_thud, dtype=np.float64) / SR
    thud[idx_thud:] = (
        0.95 * np.exp(-tt / 0.035) * np.sin(2.0 * math.pi * 105.0 * tt)
        + 0.45 * np.exp(-tt / 0.015) * np.sin(2.0 * math.pi * 420.0 * tt)
    )

    return puff + slide_noise + slide_whir + thud


def gen_bell_ding() -> np.ndarray:
    """Classic Sri Lankan bus conductor stop bell ('DING-DING!')."""
    dur = 0.65
    n = int(dur * SR)
    t = np.arange(n, dtype=np.float64) / SR
    sig = np.zeros(n, dtype=np.float64)

    # Authentic metallic bell inharmonic partials
    partials = [
        (1850.0, 1.00, 0.22),
        (3420.0, 0.62, 0.15),
        (5180.0, 0.36, 0.10),
        (6940.0, 0.18, 0.06),
    ]
    for strike_t in (0.02, 0.22):
        idx = int(strike_t * SR)
        lt = np.arange(n - idx, dtype=np.float64) / SR
        chime = np.zeros_like(lt)
        for freq, amp, decay in partials:
            chime += amp * np.sin(2.0 * math.pi * freq * lt) * np.exp(-lt / decay)
        # Crisp striker transient
        chime += 0.25 * np.exp(-lt / 0.003) * np.sin(2.0 * math.pi * 4200.0 * lt)
        sig[idx:] += chime

    return sig


# =============================================================================
# 3. LOOPING STEREO AMBIENCE
# =============================================================================


def gen_street_ambience() -> np.ndarray:
    """Tropical Colombo coastal & urban soundscape (6.0s seamless stereo loop)."""
    dur = 6.0
    fade = 0.50
    n_tot = int((dur + fade) * SR)
    t = np.arange(n_tot, dtype=np.float64) / SR
    rng = np.random.default_rng(301)

    stereo = np.zeros((n_tot, 2), dtype=np.float64)
    for ch in range(2):
        # Gentle Indian Ocean surf wash with slow wave swell
        surf_lfo = 0.65 + 0.35 * np.sin(2.0 * math.pi * (1.0 / dur) * t + ch * 0.9)
        surf = butter_filter(pink_noise(n_tot, rng), low=60.0, high=650.0, order=3) * surf_lfo * 0.45

        # Distant Colombo A3 highway traffic murmur
        traffic = butter_filter(pink_noise(n_tot, rng), low=80.0, high=420.0, order=3) * 0.35

        # Warm humid tropical palm breeze
        breeze = butter_filter(pink_noise(n_tot, rng), low=500.0, high=2400.0, order=2) * 0.14

        stereo[:, ch] = surf + traffic + breeze

    # Subtle distant tropical bird / Colombo crow chirps in stereo
    bird_events = [(1.1, 0.28, 1950.0, 0), (2.7, 0.22, 2380.0, 1), (4.4, 0.26, 1780.0, 0)]
    for t0, bdur, f_base, ch in bird_events:
        i0 = int(t0 * SR)
        bn = int(bdur * SR)
        if i0 + bn < n_tot:
            bt = np.arange(bn, dtype=np.float64) / SR
            f_sweep = f_base * (1.0 - 0.18 * (bt / bdur) + 0.08 * np.sin(2.0 * math.pi * 18.0 * bt))
            ph = 2.0 * math.pi * np.cumsum(f_sweep) / SR
            env = np.sin(math.pi * bt / bdur) ** 1.5
            chirp = (0.7 * np.sin(ph) + 0.3 * np.sin(2.0 * ph)) * env * 0.08
            stereo[i0 : i0 + bn, ch] += chirp
            stereo[i0 : i0 + bn, 1 - ch] += chirp * 0.35

    return seamless_loop_crossfade(stereo, int(dur * SR), fade)


def gen_rain_loop() -> np.ndarray:
    """Tropical Sri Lankan monsoon rain patter (5.0s seamless stereo loop)."""
    dur = 5.0
    fade = 0.40
    n_tot = int((dur + fade) * SR)
    rng = np.random.default_rng(302)

    stereo = np.zeros((n_tot, 2), dtype=np.float64)
    for ch in range(2):
        # Continuous tropical monsoon rain wash
        wash_lo = butter_filter(pink_noise(n_tot, rng), low=220.0, high=1800.0, order=3) * 0.42
        wash_hi = butter_filter(rng.standard_normal(n_tot), low=2400.0, high=9500.0, order=3) * 0.34

        # Randomized raindrop patter impulses on asphalt & tin roof
        drops = np.zeros(n_tot, dtype=np.float64)
        n_drops = 380
        drop_idx = rng.integers(0, n_tot - 400, size=n_drops)
        drop_amps = rng.uniform(0.15, 0.55, size=n_drops)
        for idx, amp in zip(drop_idx, drop_amps):
            drops[idx] += amp
        drops_filt = butter_filter(drops, low=900.0, high=6500.0, order=2) * 1.6

        stereo[:, ch] = wash_lo + wash_hi + drops_filt

    return seamless_loop_crossfade(stereo, int(dur * SR), fade)


def main() -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[build_audio] Synthesizing 11 authentic Sri Lankan WAV assets into {AUDIO_DIR} ...")

    generators = [
        ("ashok_leyland_diesel.wav", gen_ashok_leyland_diesel, -2.5),
        ("sltb_diesel.wav",          gen_sltb_diesel,          -2.5),
        ("tuktuk_engine.wav",        gen_tuktuk_engine,        -2.5),
        ("car_engine.wav",           gen_car_engine,           -3.0),
        ("air_brake.wav",            gen_air_brake,            -1.8),
        ("bus_air_horn.wav",         gen_bus_air_horn,         -1.5),
        ("tuktuk_horn.wav",          gen_tuktuk_horn,          -1.8),
        ("door_open.wav",            gen_door_open,            -2.0),
        ("bell_ding.wav",            gen_bell_ding,            -1.8),
        ("street_ambience.wav",      gen_street_ambience,      -3.0),
        ("rain_loop.wav",            gen_rain_loop,            -3.0),
    ]

    for fname, fn, target_db in generators:
        sig = fn()
        normalize_and_save_wav(AUDIO_DIR / fname, sig, target_dbfs=target_db)

    print("[build_audio] Done! All 11 WAV files generated cleanly.")


if __name__ == "__main__":
    main()
