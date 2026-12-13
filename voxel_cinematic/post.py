"""Cinematic post for raw.exr: bloom, filmic tonemap, split-tone grade,
chromatic aberration, vignette, grain. Needs only bpy + numpy, so it runs
inside Blender itself:

    blender -b -P post.py -- IN.exr OUT.png
    python post.py IN.exr OUT.png          (with the bpy module)
"""
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
src, dst = argv[0], argv[1]


def gaussian_filter(a, sigma):
    """Gaussian blur over the first two axes via FFT, reflect-padded."""
    sy, sx = sigma[0], sigma[1]
    h, w = a.shape[:2]
    py, px = min(int(3 * sy) + 1, h - 1), min(int(3 * sx) + 1, w - 1)
    pad = [(py, py), (px, px)] + [(0, 0)] * (a.ndim - 2)
    b = np.pad(a, pad, mode="reflect")
    H, W = b.shape[:2]
    fy = np.fft.fftfreq(H)[:, None]
    fx = np.fft.rfftfreq(W)[None, :]
    g = np.exp(-2 * np.pi ** 2 * ((sy * fy) ** 2 + (sx * fx) ** 2))
    if a.ndim == 3:
        g = g[..., None]
    out = np.fft.irfft2(np.fft.rfft2(b, axes=(0, 1)) * g, s=(H, W), axes=(0, 1))
    return out[py:py + h, px:px + w]


def map_coordinates(ch, coords, order=1, mode="nearest"):
    """Bilinear sample of a 2-D array at (y, x) coordinate arrays."""
    y, x = coords
    h, w = ch.shape
    y = np.clip(y, 0, h - 1)
    x = np.clip(x, 0, w - 1)
    y0, x0 = np.floor(y).astype(int), np.floor(x).astype(int)
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    fy, fx = y - y0, x - x0
    top = ch[y0, x0] * (1 - fx) + ch[y0, x1] * fx
    bot = ch[y1, x0] * (1 - fx) + ch[y1, x1] * fx
    return top * (1 - fy) + bot * fy

img = bpy.data.images.load(src)
w, h = img.size
px = np.empty(w * h * 4, np.float32)
img.pixels.foreach_get(px)
rgb = px.reshape(h, w, 4)[::-1, :, :3].astype(np.float64)  # top row first

scale = w / 1280.0

# --- bloom: threshold, then several blur radii summed (wide, soft, anamorphic-ish)
lum = rgb @ [0.2126, 0.7152, 0.0722]
bright = rgb * (np.clip(lum - 1.0, 0, None) / np.maximum(lum, 1e-6))[..., None]
bloom = np.zeros_like(rgb)
for sigma, weight in ((4, 0.5), (12, 0.45), (32, 0.4), (80, 0.3)):
    s = sigma * scale
    bloom += weight * gaussian_filter(bright, (s, s, 0))
# horizontal streak for the brightest sources
streak = gaussian_filter(bright * (lum > 20)[..., None], (1.5 * scale, 60 * scale, 0))
rgb = rgb + bloom * 0.25 + streak * np.array([0.4, 0.7, 1.0]) * 0.15

# --- exposure + ACES filmic tonemap
rgb *= 1.15
a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14
rgb = np.clip((rgb * (a * rgb + b)) / (rgb * (c * rgb + d) + e), 0, 1)

# --- grade: cool shadows, warm highlights, slight contrast curve
l = rgb @ [0.2126, 0.7152, 0.0722]
shadows = (1 - l)[..., None] ** 2
highs = l[..., None] ** 2
rgb = rgb + shadows * np.array([-0.02, 0.0, 0.05]) + highs * np.array([0.05, 0.015, -0.04])
rgb = np.clip(rgb, 0, 1)
rgb = rgb + 0.12 * (rgb - rgb ** 2) * (2 * rgb - 1) * -1  # soft S-curve
sat = 1.12
l = (rgb @ [0.2126, 0.7152, 0.0722])[..., None]
rgb = np.clip(l + (rgb - l) * sat, 0, 1)

# --- chromatic aberration (radial, stronger at edges)
yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
cx, cy = (w - 1) / 2, (h - 1) / 2
dx, dy = (xx - cx) / cx, (yy - cy) / cy
r2 = dx * dx + dy * dy
k = 0.0025
out = np.empty_like(rgb)
for ch, amt in ((0, k), (1, 0.0), (2, -k)):
    f = 1 + amt * r2
    out[..., ch] = map_coordinates(rgb[..., ch], [cy + (yy - cy) * f, cx + (xx - cx) * f], order=1, mode="nearest")
rgb = out

# --- vignette + grain
vig = 1 - 0.38 * np.clip(r2 * 0.55, 0, 1) ** 1.4
rgb *= vig[..., None]
# display gamma (sRGB approx), then grain in display space
rgb = np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * np.power(np.clip(rgb, 0, 1), 1 / 2.4) - 0.055)
grain = np.random.default_rng(1).normal(0, 0.018, (h, w, 1))
rgb = np.clip(rgb + grain * (0.6 + 0.4 * (1 - rgb)), 0, 1)

outimg = bpy.data.images.new("graded", w, h, alpha=False)
rgba = np.ones((h, w, 4), np.float32)
rgba[..., :3] = rgb[::-1]  # bpy stores the bottom row first
outimg.pixels.foreach_set(rgba.ravel())
outimg.filepath_raw = dst
outimg.file_format = "PNG"
outimg.save()
print("saved", dst)
