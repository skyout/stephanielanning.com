"""
Draws the image textures used by build_house.py (brick, snow, sky, window glow and so on) as PNG files.

  python scene/make_textures.py [output folder]     (default: scene/textures)

The random seed is fixed, so every run draws the same textures.
"""
import numpy as np, cv2, sys, os
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")
os.makedirs(out, exist_ok=True)
rng = np.random.default_rng(7)

def soft_noise(h, w, scale, amp):
    n = rng.normal(0, 1, (max(2, h // scale), max(2, w // scale))).astype(np.float32)
    n = cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC)
    return n / (np.abs(n).max() + 1e-6) * amp

def brush(h, w, amp):   # streaky horizontal brush texture
    n = rng.normal(0, 1, (h, w // 8)).astype(np.float32)
    n = cv2.resize(n, (w, h), interpolation=cv2.INTER_LINEAR)
    n = cv2.GaussianBlur(n, (0, 0), 1.2, 0.6)
    return n / (np.abs(n).max() + 1e-6) * amp

def save(name, img):
    cv2.imwrite(os.path.join(out, name), np.clip(img[..., ::-1] * 255, 0, 255).astype(np.uint8))

soft_noise(512, 512, 64, 1.0); brush(512, 512, 1.0)   # unused draws: they keep the random sequence, and so the textures, the same as in the published model

# brick chimney
S = 256; img = np.zeros((S, S, 3), np.float32)
for r in range(8):
    off = 16 if r % 2 else 0
    for c in range(-1, 5):
        x0 = c * 64 + off; y0 = r * 32
        col = np.array([0.62, 0.17, 0.10]) * rng.uniform(0.8, 1.15)   # rich warm red brick
        cv2.rectangle(img, (x0 + 2, y0 + 2), (x0 + 61, y0 + 29), col.tolist(), -1)
mortar = (img.sum(2) == 0)
img[mortar] = [0.66, 0.56, 0.44]
img += soft_noise(S, S, 16, 0.04)[..., None]
save("brick.png", img)

# window glow: warm amber, brighter in the centre
S = 256; yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / (S - 1)
r = np.sqrt(((xx - 0.5) / 0.6) ** 2 + ((yy - 0.55) / 0.7) ** 2)
c_in = np.array([1.0, 0.702, 0.278]); c_out = np.array([0.96, 0.58, 0.18])   # amber glass #FFB347, a touch deeper at the edges
t = np.clip(r, 0, 1)[..., None]
img = c_in * (1 - t) + c_out * t
img += soft_noise(S, S, 32, 0.04)[..., None]
save("window_glow.png", img)

soft_noise(512, 1024, 48, 1.0)   # unused draw, as above

# snow: soft cool white with gentle blue shading and sparkle
S = 512
n = soft_noise(S, S, 32, 1.0)
img = np.array([0.957, 0.965, 1.0])[None, None] * (0.96 + 0.04 * n[..., None])   # soft matte white #F4F6FF
img[..., 0] -= 0.03 * np.clip(n, 0, 1); img[..., 1] -= 0.015 * np.clip(n, 0, 1)
sp = rng.random((S, S)) > 0.9985
img[sp] = [1, 1, 1]
save("snow.png", img)

# --- pavers (shovelled walk, light dusting of snow)
S = 512; img = np.zeros((S, S, 3))
yy, xx = np.mgrid[0:S, 0:S]
bw, bh = 64, 32
row = yy // bh; xo = (xx + (row % 2) * bw // 2) % bw; yo = yy % bh
joint = (xo < 3) | (yo < 3)
tone = rng.uniform(0.85, 1.1, (S // bh + 2, S // bw + 2))
t = tone[row, ((xx + (row % 2) * bw // 2) // bw) % tone.shape[1]]
base = np.array([0.58, 0.42, 0.28]) * t[..., None]   # warm ochre-brown pavers
img = np.where(joint[..., None], np.array([0.30, 0.28, 0.27]), base)
dust = soft_noise(S, S, 24, 1.0)
img = img + (np.array([0.88, 0.91, 0.98]) - img) * np.clip(0.35 + (dust[..., None] + 0.1) * 1.4, 0, 0.9)
save("pavers.png", img)
# --- packed snow on the plowed drive
n = soft_noise(S, S, 48, 1.0); st = soft_noise(S, 8, 4, 1.0); st = cv2.resize(st, (S, S))
img = np.array([0.80, 0.84, 0.93])[None, None] * (0.93 + 0.05 * n[..., None] + 0.03 * st[..., None])
save("packed.png", img)
# --- curb stone
n = soft_noise(S, S, 16, 1.0)
img = np.array([0.62, 0.52, 0.38])[None, None] * (0.85 + 0.15 * n[..., None])   # warm stone
save("stone.png", img)

soft_noise(512, 1024, 40, 1.0); brush(512, 1024, 1.0); brush(512, 1024, 1.0)   # unused draws, as above

# --- porch lattice, diagonal slats over darker gaps: green under the upper porches, white under the low deck
S = 256; yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
a = ((xx + yy) % 64) < 18; b = ((xx - yy) % 64) < 18
for name, slat, gap in (("lattice.png", [0.03, 0.17, 0.10], [0.008, 0.035, 0.022]),
                        ("lattice_white.png", [0.93, 0.94, 0.96], [0.42, 0.44, 0.50])):
    img = np.where((a | b)[..., None], np.array(slat) * (0.9 + 0.1 * (a & b)[..., None]), np.array(gap))
    save(name, img)

# --- winter twilight sky (u = around, v = up): deep indigo above, rich twilight blue #1a2b4c through the middle, a faint lighter band at the horizon
H, W = 512, 1024
v = np.linspace(1, 0, H)[:, None] * np.ones((1, W))
stops = [(0.00, (0.24, 0.30, 0.48)), (0.12, (0.16, 0.23, 0.40)), (0.35, (0.102, 0.169, 0.298)), (0.70, (0.07, 0.11, 0.21)), (1.00, (0.04, 0.06, 0.13))]
img = np.zeros((H, W, 3))
for (a0, c0), (a1, c1) in zip(stops[:-1], stops[1:]):
    m = (v >= a0) & (v <= a1); t = ((v - a0) / (a1 - a0))[..., None]
    img = np.where(m[..., None], np.array(c0) * (1 - t) + np.array(c1) * t, img)
cl = cv2.GaussianBlur(soft_noise(H, W, 40, 1.0).astype(np.float32), (0, 0), 18, 4)
img = img * (1 + 0.12 * np.clip(cl, -1, 1)[..., None] * np.exp(-((v - 0.3) / 0.2) ** 2)[..., None])
st = (rng.random((H, W)) > 0.9993) & (v > 0.45)                      # a few faint stars
img[st] = img[st] * 0.3 + 0.7 * np.array([0.85, 0.9, 1.0])
img = img + brush(H, W, 0.012)[..., None]
save("sky.png", np.clip(img, 0, 1) / 3.0)   # emission strength 3 in the scene restores these colours
print("textures written to", out)
