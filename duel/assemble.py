"""Sound and final cut: frames -> duel mp4.

    python assemble.py FRAMES_DIR OUT.mp4 [--wav out.wav]
All sound is synthesised here from the frame numbers used in build.py.
"""
import glob
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
from scipy.io import wavfile
from scipy.ndimage import map_coordinates
from scipy.signal import butter, sosfilt, fftconvolve

FPS, END, SR = 24, 612, 48000
N = int(END / FPS * SR)
rng = np.random.default_rng(3)
mix, wet = np.zeros((N, 2)), np.zeros((N, 2))
at = lambda f: (f - 1) / FPS
# frames that burn out to white for one frame, and how strongly
FLASH = {112: .7, 286: .35, 380: .8, 511: 1., 512: .5}
# comic impact frames: the picture turns into two flat colours for one frame
INK = {235: ((14, 6, 30), (255, 236, 205)), 304: ((255, 238, 214), (30, 6, 10)), 381: ((20, 4, 8), (255, 214, 150))}
HERE = os.path.dirname(os.path.abspath(__file__))
HITS = {int(k): v for k, v in json.load(open(os.path.join(HERE, "impacts.json"))).items()}


def filt(x, lo=None, hi=None, order=2):
    if lo and hi:
        return sosfilt(butter(order, [lo, hi], "band", fs=SR, output="sos"), x)
    return sosfilt(butter(order, lo or hi, "high" if lo else "low", fs=SR, output="sos"), x)


def T(sec):
    return np.arange(int(sec * SR)) / SR


def noise(sec):
    return rng.standard_normal(int(sec * SR))


def add(sig, t, gain=1., pan=0., send=.25):
    i = int(t * SR)
    if i < 0:
        sig, i = sig[-i:], 0
    sig = sig[:max(0, N - i)]
    st = np.column_stack([sig * np.sqrt((1 - pan) / 2), sig * np.sqrt((1 + pan) / 2)]) * gain
    mix[i:i + len(sig)] += st
    wet[i:i + len(sig)] += st * send


def boom(sec=1.6, f0=95, f1=34):
    t = T(sec)
    ph = 2 * np.pi * np.cumsum(f1 + (f0 - f1) * np.exp(-t * 14)) / SR
    return np.tanh(1.8 * np.sin(ph) * np.exp(-t * 3.2)) + filt(noise(sec), hi=900) * np.exp(-t * 9) * .9


def crack(sec=.35):
    t = T(sec)
    return filt(noise(sec), 1200, 9000) * np.exp(-t * 26)


def metal(sec=1.4, base=520, d=4.5):
    t = T(sec)
    s = sum(np.sin(2 * np.pi * base * r * t + rng.uniform(0, 6)) * np.exp(-t * d * (1 + k * .5)) / (1 + k * .4)
            for k, r in enumerate((1, 1.52, 2.41, 3.17, 4.33, 5.71)))
    return s * .35 + crack(sec) * .8


def whoosh(sec=.35, lo=300, hi=3200):
    t = T(sec)
    env = np.sin(np.pi * np.clip(t / sec, 0, 1) ** 1.6) ** 2
    a, b = filt(noise(sec), lo * .6, lo * 2.5), filt(noise(sec), hi * .5, hi)
    return (a * (1 - env * .5) + b * env) * env


def shatter(sec=1.3, n=70):
    out = crack(sec) * 1.1
    for _ in range(n):
        s = rng.exponential(.22)
        if s > sec - .1:
            continue
        t = T(rng.uniform(.03, .12))
        g = np.sin(2 * np.pi * rng.uniform(1800, 7500) * t) * np.exp(-t * 55) * rng.uniform(.1, .45)
        i = int(s * SR)
        out[i:i + len(g)] += g[:len(out) - i]
    return out


def fire(sec, attack=.05):
    t = T(sec)
    crackle = (rng.random(len(t)) > .9994) * rng.uniform(.5, 3, len(t))
    x = filt(noise(sec), 80, 900) + filt(crackle, 900, 6000) * 2
    return x * np.clip(t / attack, 0, 1) * np.clip((sec - t) / .3, 0, 1)


def saw(freq, sec, cut, det=.004):
    t = T(sec)
    x = sum(2 * ((freq * (1 + d) * t + rng.random()) % 1) - 1 for d in (-det, 0, det, det * 1.7))
    return filt(x / 4, hi=cut)


midi = lambda n: 440 * 2 ** ((n - 69) / 12)


def music():
    beat = 60 / 144                      # 10 frames per beat: hits land on the grid
    # drone and choir-like pads: d minor, one chord per section
    for f0, f1, chord, g in ((1, 112, (38, 45, 50, 53), .10), (112, 201, (34, 41, 46, 50), .12),
                             (201, 303, (38, 45, 50, 57), .12), (303, 347, (36, 43, 48, 51), .10),
                             (347, 380, (34, 41, 46, 53), .13), (380, 442, (38, 50, 57, 62), .13),
                             (442, 511, (33, 45, 52, 61), .15), (512, 612, (38, 45, 50, 57, 62), .11)):
        sec = (f1 - f0) / FPS + .5
        t = T(sec)
        env = np.clip(t / .35, 0, 1) * np.clip((sec - t) / .5, 0, 1)
        swell = .55 + .45 * t / sec
        for k, n in enumerate(chord):
            add(saw(midi(n), sec, 700 if n < 48 else 1500) * env * swell, at(f0), g, (k % 3 - 1) * .5, .5)
    # string ostinato and drums while they fight
    seq = (50, 50, 53, 50, 57, 50, 53, 55)
    t0, t1, k = at(201), at(511), 0
    while t0 + k * beat / 2 < t1:
        now = t0 + k * beat / 2
        f = now * FPS + 1
        if not 347 <= f < 380 and not 234 <= f < 244:       # air for slow motion and the first hit
            t = T(.16)
            shift = -4 if 303 <= f < 380 else 0
            add(saw(midi(seq[k % 8] + shift), .16, 2600) * np.exp(-t * 16), now, .22, .35, .35)
            if k % 4 == 0 or k % 8 == 3:
                add(boom(.5, 120, 48), now, .34, 0, .3)
            if k % 8 == 4:
                add(filt(noise(.25), 250, 3500) * np.exp(-T(.25) * 20), now, .28, -.2, .5)
        k += 1
    # opening heartbeat
    for f in (1, 25, 49, 73, 97):
        add(boom(.9, 70, 40), at(f), .4, 0, .5)
    # brass stabs on the turning points
    for f, ch, L in ((86, (50, 57, 62), 1.0), (146, (38, 46, 53), 1.0), (234, (38, 50, 57), 1.1),
                     (303, (36, 48, 51), .9), (380, (38, 50, 53, 57), 1.6), (511, (38, 50, 57, 62, 65), 3.2)):
        t = T(L)
        for n in ch:
            add(saw(midi(n), L, 2100) * np.clip(t / .02, 0, 1) * np.exp(-t * 2.4 / L), at(f), .16, 0, .5)
    # risers
    for f0, f1 in ((90, 112), (187, 201), (357, 380), (484, 511)):
        sec = (f1 - f0) / FPS
        add(filt(noise(sec), 700, 7000) * (T(sec) / sec) ** 3, at(f0), .35, 0, .4)
    # quiet bells over the exit
    for i, n in enumerate((74, 69, 77, 76, 69, 74)):
        t = T(2.)
        add((np.sin(2 * np.pi * midi(n) * t) + .3 * np.sin(4.01 * np.pi * midi(n) * t)) * np.exp(-t * 2.6),
            at(540 + i * 11), .1, (-1) ** i * .4, .9)


def effects():
    # portcullis
    for f in range(1, 46, 4):
        add(metal(.3, 190, 14), at(f), .16, .1, .5)
    add(filt(noise(1.9), 60, 420) * np.clip((1.9 - T(1.9)) / .2, 0, 1), at(1), .4, 0, .4)
    for f in list(range(12, 65, 11)) + [70, 81, 92] + list(range(568, 612, 11)):
        add(filt(noise(.12), 90, 1100) * np.exp(-T(.12) * 40), at(f), .5, 0, .4)
        add(metal(.2, 900, 22), at(f), .04, .2, .4)
    add(shatter(1.2, 30)[::-1][-SR // 2:] * .5, at(78), .3)      # eyes ignite
    add(metal(1.6, 1240, 3), at(86), .18, 0, .8)
    # meteor
    add(fire(.75) * np.linspace(.2, 1.4, len(T(.75))), at(95), .9)
    add(boom(2.6, 120, 28), at(112), 1.5, 0, .5)
    add(fire(1.8), at(112), .7)
    add(fire(1.0), at(146), .6)
    # weapons through the air
    for f, p in ((160, -.2), (204, -.4), (212, .4), (231, .2), (244, -.2), (253, .3), (270, -.3), (278, .2), (283, .3), (350, -.2), (362, .2), (299, .1), (333, .2),
                 (373, 0), (402, .3), (415, -.3), (522, 0)):
        add(whoosh(), at(f) - .06, .75, p)
    # hits
    for f, g, m in ((234, 1.3, 430), (247, 1., 560), (256, .7, 760), (286, 1.1, 610)):
        add(boom(1.2), at(f), g, 0, .4)
        add(metal(1.6, m), at(f), g * .55, 0, .5)
        add(crack(), at(f), g)
    for f in range(236, 242, 2):
        add(metal(.25, rng.uniform(700, 1500), 16), at(f), .16, rng.uniform(-.5, .5))
    add(boom(1.0, 140, 45), at(303), 1.4, 0, .4)
    add(crack(.2), at(303), .8)
    add(filt(noise(.55), 150, 1800) * np.linspace(1, 0, len(T(.55))), at(317), .6)
    for f in (256, 286):
        add(shatter(.8, 40), at(f), .6, .2)
    add(fire(1.4, .3), at(346), .45)
    # spikes
    add(boom(1.0), at(336), .8)
    for i in range(12):
        add(crack(.15), at(337 + i * .7), .5, .4 - i * .06)
        add(metal(.2, 2100 + 90 * i, 18), at(337 + i * .7), .07)
    # wall
    for f in (367, 368, 369, 370):
        add(boom(.35, 150, 70), at(f), .35)
    add(boom(2.4, 130, 28), at(380), 1.6, 0, .5)
    add(shatter(1.6, 130), at(380), 1.1, 0, .5)
    add(fire(1.0), at(380), .6)
    # wave
    s = 46 / FPS
    add(filt(noise(s), 200, 2600) * np.clip(T(s) / .2, 0, 1) * np.clip((s - T(s)) / .2, 0, 1), at(395), .5)
    for i in range(34):
        add(crack(.1), at(396 + i * 1.3), .22, rng.uniform(-.7, .7))
    for f in (405, 418):
        add(fire(.5), at(f), .7, .4)
        add(boom(.8), at(f + 9), .8, .3)
        add(shatter(.7, 30), at(f + 9), .5, .3)
    # beams
    add(whoosh(.6, 200, 5000), at(445), .5)
    s = 53 / FPS
    t = T(s)
    rise = np.linspace(.7, 1.25, len(t))
    trem = 1 + .3 * np.sin(2 * np.pi * 19 * t)
    add(saw(70, s, 1300, .02) * rise * trem, at(458), .55, 0, .3)
    add(np.sin(2 * np.pi * np.cumsum(420 + 330 * t / s) / SR) * trem * rise, at(458), .07, -.4, .5)
    add(fire(s) * rise, at(458), .6, .4)
    add(boom(1.0), at(458), 1.0)
    add(boom(3.6, 140, 25), at(511), 1.8, 0, .6)
    add(shatter(2.2, 170), at(512), 1.1, 0, .6)
    add(boom(.5), at(536), .5)
    wind = filt(noise(3.6), 180, 700) * (.6 + .4 * np.sin(2 * np.pi * .5 * T(3.6)))
    add(wind * np.clip(T(3.6) / .6, 0, 1), at(526), .22)


def soundtrack(path):
    global mix
    music()
    effects()
    t = T(2.6)
    rev = np.column_stack([filt(noise(2.6), 200, 5000) * np.exp(-t * 2.4) for _ in range(2)])
    rev /= np.sqrt((rev ** 2).sum(0))
    out = mix + .8 * np.column_stack([fftconvolve(wet[:, c], rev[:, c])[:N] for c in (0, 1)])
    fade = np.clip((N - np.arange(N)) / (1.1 * SR), 0, 1)[:, None]
    out = np.tanh(out * .75) * fade
    out *= .89 / np.abs(out).max()
    wavfile.write(path, SR, (out * 32767).astype(np.int16))


def warp(im, x, y):
    h, w = im.shape[:2]
    at = [y.clip(0, h - 1), x.clip(0, w - 1)]
    return np.stack([map_coordinates(im[..., c], at, order=1) for c in range(3)], -1)


def lens(im, f):
    """Shock ring, radial blur and colour split around a fresh hit."""
    h, w = im.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for hit, (cx, cy, power) in HITS.items():
        k = f - hit
        if not 0 <= k < 8:
            continue
        dx, dy = xx - cx * w, yy - cy * h
        r = np.hypot(dx, dy) + 1e-3
        ring = (k + .6) / 8 * w * .62
        push = np.exp(-((r - ring) / (w * .045)) ** 2) * w * .016 * power * (1 - k / 8)
        im = warp(im, xx - dx / r * push, yy - dy / r * push)
        if k < 5:
            a = .035 * power * (1 - k / 5)
            im = sum(warp(im, xx - dx * a * i / 4, yy - dy * a * i / 4) for i in range(5)) / 5
            s = .007 * power * (1 - k / 5)
            red, blue = warp(im, xx - dx * s, yy - dy * s), warp(im, xx + dx * s, yy + dy * s)
            im = np.stack([red[..., 0], im[..., 1], blue[..., 2]], -1)
    return im


def speed_lines(im, f):
    """Streaks along the frame during the dash."""
    if not 203 <= f <= 222:
        return im
    h, w = im.shape[:2]
    g = np.random.default_rng(f // 2)
    out = im.copy()
    for _ in range(26):
        y = int(h / 2 + (1 if g.random() < .5 else -1) * h * g.uniform(.16, .42))
        x, L, t = int(g.uniform(-.2, .9) * w), int(g.uniform(.15, .5) * w), max(1, round(h / 360 * g.uniform(.5, 1.6)))
        a = np.sin(np.linspace(0, np.pi, L))[None, :, None] * g.uniform(.12, .4)
        x0, x1 = max(x, 0), min(x + L, w)
        if x1 > x0:
            a = a[:, x0 - x:x1 - x]
            out[y:y + t, x0:x1] = out[y:y + t, x0:x1] * (1 - a) + np.array([255, 225, 215]) * a
    return out


def grade(path, f):
    """Lens effects, colour, impact frames, letterbox and the closing fade."""
    im = np.asarray(Image.open(path).convert("RGB")).astype(np.float32)
    h, w = im.shape[:2]
    im = speed_lines(lens(im, f), f)
    x = im / 255
    luma = (x @ np.array([.3, .59, .11], np.float32))[..., None]
    x = luma + (x - luma) * 1.12
    x = x * .55 + (x * x * (3 - 2 * x)) * .45                    # contrast
    dark = (1 - luma).clip(0, 1) ** 2
    x = x * (1 - dark * np.array([.20, .16, .02], np.float32))    # shadows lean to blue
    yy, xx = np.mgrid[-1:1:h * 1j, -1:1:w * 1j]
    x = x * (1 - .42 * (np.hypot(xx * .8, yy * .75) ** 2.4))[..., None]
    im = x.clip(0, 1) * 255
    if f in INK:
        lo, hi = (np.array(c, np.float32) for c in INK[f])
        m = 1 / (1 + np.exp(-(luma - np.quantile(luma, .72)) * 26))
        im = lo + (hi - lo) * m
    k = FLASH.get(f, 0)
    im = im + (255 - im) * k * .8
    im = im * min(1, f / 8, max(0, (END - f) / 18))
    b = round((h - w / 2.2) / 2)
    if b > 0:
        im[:b], im[-b:] = 0, 0
    return im.clip(0, 255).astype(np.uint8)


def main():
    src, dst = sys.argv[1:3]
    wav = sys.argv[sys.argv.index("--wav") + 1] if "--wav" in sys.argv else \
        os.path.join(tempfile.mkdtemp(), "duel.wav")
    soundtrack(wav)
    if src == "-":
        return
    files = {int(os.path.basename(p)[:4]): p for p in glob.glob(os.path.join(src, "*.png"))}
    missing = [f for f in range(1, END + 1) if f not in files]
    if missing:
        sys.exit(f"missing {len(missing)} frames, first: {missing[:5]}")
    h, w = grade(files[1], 1).shape[:2]
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264",
                          "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                          "-shortest", "-movflags", "+faststart", dst], stdin=subprocess.PIPE)
    for f in range(1, END + 1):
        p.stdin.write(grade(files[f], f).tobytes())
    p.stdin.close()
    sys.exit(p.wait())


if __name__ == "__main__":
    main()
