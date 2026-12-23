"""Small 2D fluid solver that makes the fire, dust and frost flipbooks.

    python sims.py [name]      # writes sims/NAME.png: 8x4 tiles, R heat, G density
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

HERE = os.path.dirname(os.path.abspath(__file__))
N, TILES = 256, 32
Y, X = np.mgrid[0:N, 0:N].astype(np.float32)        # row 0 is the bottom
KX, KY = np.meshgrid(np.fft.rfftfreq(N) * 2 * np.pi, np.fft.fftfreq(N) * 2 * np.pi)
K2 = KX ** 2 + KY ** 2
K2[0, 0] = 1


def noise(rng, s):
    n = gaussian_filter(rng.standard_normal((N, N)), s, mode="wrap")
    return (n / n.std()).astype(np.float32)


class Fluid:
    def __init__(self):
        self.u, self.v, self.heat, self.dens = (np.zeros((N, N), np.float32) for _ in range(4))

    def step(self, dt=1., source=None, lift=.0, curl=.25, cool=.97, fade=.985, drag=.995):
        u, v = self.u, self.v
        v += lift * self.heat * dt
        w = np.gradient(v, axis=1) - np.gradient(u, axis=0)       # keep small eddies alive
        gy, gx = np.gradient(np.abs(w))
        m = np.hypot(gx, gy) + 1e-4
        u += curl * gy / m * w
        v -= curl * gx / m * w
        U, V = np.fft.rfft2(u), np.fft.rfft2(v)
        d = 1j * (KX * U + KY * V)
        if source is not None:
            d = d - np.fft.rfft2(source)
        P = -d / K2
        P[0, 0] = 0
        u, v = np.fft.irfft2(U - 1j * KX * P, (N, N)), np.fft.irfft2(V - 1j * KY * P, (N, N))
        at = [Y - v * dt, X - u * dt]
        adv = lambda a, o=1: map_coordinates(a, at, order=o, mode="wrap").astype(np.float32)
        self.u, self.v = adv(u) * drag, adv(v) * drag
        self.heat, self.dens = adv(self.heat) * cool, adv(self.dens) * fade


def stir(f, rng, amount, sym=False):
    """Divergence-free random push where there is gas."""
    p = noise(rng, 7) + .5 * noise(rng, 3.5)
    if sym:
        p = (p - np.roll(p[::-1], 1, 0)) / 2
    gy, gx = np.gradient(p)
    m = np.clip(f.dens, 0, 1) * amount
    f.u += gy * 7 * m
    f.v -= gx * 7 * m


def explosion(rng):
    f, out = Fluid(), []
    r = np.hypot(X - N / 2, Y - N / 2)
    a = np.arctan2(Y - N / 2, X - N / 2)
    lobes = sum(np.sin(a * k + rng.uniform(0, 6)) / k ** .5 for k in (3, 5, 8, 13, 21)) * .35
    blob = np.clip((17 * (1 + lobes) - r) / 4, 0, 1) * (1 + .3 * noise(rng, 3))
    f.heat, f.dens = blob * 1.3, blob * 1.2
    for i in range(TILES):
        for k in range(3):
            t = i * 3 + k
            s = np.clip(f.heat, 0, 1.4) * .26 * np.exp(-t / 13) * (1 + 1.1 * noise(rng, 6))
            stir(f, rng, 1.0 * np.exp(-t / 40))
            f.step(1, s, .02, .5, .962 if t > 10 else .995, .982)
        out.append((f.heat, f.dens))
    return out


def ground(rng):
    """Blast rolling over a floor; the floor is the mirror line at half height."""
    f, out = Fluid(), []
    sym = lambda n: (n + np.roll(n[::-1], 1, 0)) / 2
    H = N // 2
    r = np.hypot((X - H) / 1.7, Y - H)
    f.dens = np.clip((17 - r) / 5, 0, 1) * 1.3
    f.heat = f.dens * 1.1
    for i in range(TILES):
        for k in range(3):
            t = i * 3 + k
            s = np.clip(f.heat, 0, 1) * .22 * np.exp(-t / 13) * (1 + 1.1 * sym(noise(rng, 6)))
            stir(f, rng, .8 * np.exp(-t / 40), True)
            f.step(1, s, 0, .45, .965, .981)
            f.u += np.sign(X - H) * f.heat * .22 * np.exp(-t / 18)
        out.append((f.heat[H:], f.dens[H:]))
    return out


def flame(rng):
    f, out = Fluid(), []
    base = np.clip((26 - np.hypot(X - N / 2, (Y - 24) * 1.6)) / 9, 0, 1)
    damp = np.clip((N - 14 - Y) / 30, 0, 1)
    for i in range(20 + TILES + 8):
        for _ in range(3):
            n = noise(rng, 7)
            f.heat = np.maximum(f.heat, base * (1 + .5 * n).clip(.2, 1.3))
            f.dens = np.maximum(f.dens, base)
            f.u += base * noise(rng, 12) * .5
            f.step(1, base * .02, .15, .35, .972, .955, .985)
            for q in ("u", "v", "heat", "dens"):
                setattr(f, q, getattr(f, q) * damp)
        out.append((f.heat, f.dens))
    out = out[20:]
    for i in range(8):                                  # the tail melts into the start
        t = i / 8
        out[i] = tuple(b * (1 - t) + a * t for a, b in zip(out[i], out[TILES + i]))
    return out[:TILES]


def main():
    os.makedirs(os.path.join(HERE, "sims"), exist_ok=True)
    kinds = dict(explosion=(explosion, 4), explosion2=(explosion, 9), ground=(ground, 2), flame=(flame, 7))
    for name in sys.argv[1:] or kinds:
        fn, seed = kinds[name]
        tiles = fn(np.random.default_rng(seed))
        h, w = tiles[0][0].shape
        sheet = np.zeros((4 * h, 8 * w, 3), np.uint8)
        yy, xx = np.mgrid[0:h, 0:w]
        edge = np.clip(np.minimum(xx, w - 1 - xx) / 14, 0, 1) * np.clip((h - 1 - yy) / 14, 0, 1)
        if name != "ground":
            edge = edge * np.clip(yy / 10, 0, 1)
        for i, (heat, dens) in enumerate(tiles):
            y, x = (i // 8) * h, (i % 8) * w
            for c, ch in enumerate((heat, dens)):
                sheet[y:y + h, x:x + w, c] = (np.clip(ch * edge, 0, 1)[::-1] * 255).astype(np.uint8)
        Image.fromarray(sheet).save(os.path.join(HERE, "sims", name + ".png"))


if __name__ == "__main__":
    main()
