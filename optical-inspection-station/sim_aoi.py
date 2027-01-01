"""SIMULATION of the optical inspection station on DDR5-style modules.
Nothing here is measured. Synthetic images are rendered from a simple module layout with random
process variation, lighting drift, noise and tray registration error; six defect types are seeded.
The inspection algorithm is a real one run on those images: phase-correlation registration,
illumination normalisation, golden-template comparison against a variability map, blob analysis.
Outputs: ROC, per-defect detection at a fixed false-call rate, example images, and gantry throughput.
"""
import numpy as np, json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import ndimage as ndi

rng = np.random.default_rng(77)
import os
PX = float(os.environ.get("AOI_PX", "0.1"))                                  # mm per pixel after binning (camera 0.02 mm/px, 5x5 binned)
W, H = int(133.35 / PX), int(31.25 / PX)  # 1333 x 312
DEFECTS = ["missing_passive", "shifted_dram", "solder_bridge", "tombstone", "finger_scratch", "debris"]

# ---- nominal layout (mm) ----
DRAMS = [(6 + i * 14.5, 8.0, 11.0, 14.0) for i in range(9)]                       # x, y, w, h
PASSIVES = [(5 + i * 4.3, 24.0) for i in range(30)] + [(8 + i * 14.5, 4.0) for i in range(9)]
FINGERS = [(1.5 + i * 0.85, 0.0) for i in range(154)]

def render(defect=None, ideal=False):
    img = np.full((H, W), 0.32)                                          # solder-mask green (grey level)
    if not ideal:
        img += rng.normal(0, 0.015) + ndi.gaussian_filter(rng.normal(0, 0.03, (H, W)), 0.6 / PX)   # mask texture
    def rect(x, y, w, h, v, a=None):
        x0, y0 = int(round(x / PX)), int(round(y / PX)); x1, y1 = int(round((x + w) / PX)), int(round((y + h) / PX))
        (a if a is not None else img)[max(y0, 0):min(y1, H), max(x0, 0):min(x1, W)] = v
    jit = (lambda s: 0.0) if ideal else (lambda s: rng.normal(0, s))
    # gold fingers along the bottom edge
    for k, (x, y) in enumerate(FINGERS):
        rect(x + jit(0.01), y, 0.6, 4.0, 0.85)
    # DRAM packages
    for k, (x, y, w, h) in enumerate(DRAMS):
        dx = dy = 0.0
        if defect == ("shifted_dram", k):
            ang = rng.uniform(0, 2 * np.pi); m = rng.uniform(0.35, 0.8)
            dx, dy = m * np.cos(ang), m * np.sin(ang)
        rect(x + jit(0.04) + dx, y + jit(0.04) + dy, w, h, 0.10)
        rect(x + 0.8 + dx, y + h - 2.0 + dy, 1.2, 1.2, 0.16)             # pin-1 dot
    # 0402 passives: two bright pads and a dark body
    for k, (x, y) in enumerate(PASSIVES):
        if defect == ("missing_passive", k):
            rect(x - 0.1, y - 0.05, 0.4, 0.6, 0.70); rect(x + 0.7, y - 0.05, 0.4, 0.6, 0.70)  # bare pads
            continue
        ox, oy = jit(0.03), jit(0.03)
        if defect == ("tombstone", k):
            rect(x + ox, y + oy, 0.5, 0.5, 0.15); rect(x + 0.5 + ox, y + oy, 0.5, 0.5, 0.95)  # end standing up reflects
            continue
        rect(x + ox, y + oy, 0.25, 0.5, 0.78); rect(x + 0.25 + ox, y + oy, 0.5, 0.5, 0.58); rect(x + 0.75 + ox, y + oy, 0.25, 0.5, 0.78)
        if defect == ("solder_bridge", k):
            rect(x + 1.0 + ox, y + 0.1 + oy, 0.9, 0.3, 0.80)             # bridge to the neighbouring pad
    if defect and defect[0] == "finger_scratch":
        x = FINGERS[defect[1]][0]; y0 = rng.uniform(0.5, 2.5)
        rect(x, y0, 0.6, rng.uniform(0.4, 1.2), 0.45)
    if defect and defect[0] == "debris":
        cx, cy = rng.uniform(3, 130), rng.uniform(5, 30)
        yy, xx = np.ogrid[:H, :W]
        r = rng.uniform(0.25, 0.6) / PX
        img[(xx - cx / PX) ** 2 + ((yy - cy / PX) * 1.3) ** 2 < r * r] = rng.choice([0.05, 0.9])
    if not ideal:
        img = ndi.gaussian_filter(img, 0.7)                              # lens blur
        yy, xx = np.mgrid[:H, :W]
        gain = 1 + rng.normal(0, 0.05) + rng.normal(0, 0.04) * (xx / W - 0.5) + rng.normal(0, 0.03) * (yy / H - 0.5)
        img = img * gain + rng.normal(0, 0.012, (H, W))                  # lighting drift + sensor noise
        img = ndi.shift(img, (rng.normal(0, 0.2 / PX), rng.normal(0, 0.2 / PX)), order=1, mode="nearest")  # tray registration
    return img

def register(img, ref):
    F = np.fft.fft2(img - img.mean()) * np.conj(np.fft.fft2(ref - ref.mean()))
    r = np.abs(np.fft.ifft2(F / (np.abs(F) + 1e-9)))
    py, px = np.unravel_index(np.argmax(r), r.shape)
    def sub(a, i, n):
        l, c, rr = a[(i - 1) % n], a[i], a[(i + 1) % n]
        return i + 0.5 * (l - rr) / (l - 2 * c + rr + 1e-12)
    dy, dx = sub(r[:, px], py, H), sub(r[py, :], px, W)
    dy = dy - H if dy > H / 2 else dy; dx = dx - W if dx > W / 2 else dx
    return ndi.shift(img, (-dy, -dx), order=1, mode="nearest"), (dy, dx)

def normalise(img):
    return img / ndi.gaussian_filter(img, 4.0 / PX) * 0.4

# ---- golden template and variability map from good boards ----
train = []
ref0 = normalise(render(ideal=True))
for _ in range(40):
    im, _ = register(normalise(render()), ref0)
    train.append(im)
train = np.array(train)
golden = np.median(train, axis=0)
# tolerance band: anything within the golden's +-1 px neighbourhood is accepted (absorbs placement jitter)
g_hi, g_lo = ndi.maximum_filter(golden, 3), ndi.minimum_filter(golden, 3)
sigma = 0.02 + 0.3 * ndi.gaussian_filter(train.std(axis=0), 1)

def inspect(img):
    im, shift = register(normalise(img), golden)
    z = np.maximum(0, np.maximum(im - g_hi, g_lo - im)) / sigma
    z[:3, :] = z[-3:, :] = 0; z[:, :3] = z[:, -3:] = 0                  # ignore the border after shifting
    mask = ndi.binary_opening(z > 4.0, iterations=1)
    lab, n = ndi.label(mask)
    if n == 0:
        return 0.0, None, z
    sums = ndi.sum(z, lab, range(1, n + 1))
    k = int(np.argmax(sums))
    return float(sums[k]), ndi.find_objects(lab)[k], z

# ---- test set ----
N_GOOD, N_PER_DEF = int(os.environ.get("AOI_NG", "400")), int(os.environ.get("AOI_ND", "40"))
cases = [(None, None)] * N_GOOD
for d in DEFECTS:
    nmax = {"missing_passive": len(PASSIVES), "tombstone": len(PASSIVES), "solder_bridge": len(PASSIVES) - 1,
            "shifted_dram": len(DRAMS), "finger_scratch": len(FINGERS), "debris": 1}[d]
    cases += [(d, int(rng.integers(0, nmax))) for _ in range(N_PER_DEF)]
scores, labels, kinds, examples, idx = [], [], [], {}, []
for d, k in cases:
    img = render((d, k) if d else None)
    s, bb, z = inspect(img)
    scores.append(s); labels.append(d is not None); kinds.append(d or "good"); idx.append(k if k is not None else -1)
    if d and d not in examples and bb is not None:
        examples[d] = (img, z, bb)
scores, labels, kinds = np.array(scores), np.array(labels), np.array(kinds)

thr = np.unique(np.r_[0, scores, scores.max() + 1])
tpr = np.array([(scores[labels] > t).mean() for t in thr])
fpr = np.array([(scores[~labels] > t).mean() for t in thr])
order = np.argsort(fpr)
sd, sg = scores[labels], scores[~labels]
auc = float(((sd[:, None] > sg[None, :]).mean() + 0.5 * (sd[:, None] == sg[None, :]).mean()))   # Mann-Whitney
# operating point: lowest threshold with false calls <= 1 %
ok = thr[fpr <= 0.01]
T_OP = float(ok.min())
OUT = {"image": {"mm_per_px_binned": PX, "size_px": [W, H]},
       "test_set": {"good": N_GOOD, "per_defect": N_PER_DEF, "defect_types": DEFECTS},
       "roc_auc": round(auc, 4),
       "operating_point": {"false_call_pct": round(100 * float((scores[~labels] > T_OP).mean()), 2),
                           "detection_pct": round(100 * float((scores[labels] > T_OP).mean()), 1)},
       "detection_by_defect_pct": {d: round(100 * float((scores[kinds == d] > T_OP).mean()), 1) for d in DEFECTS}}

idx = np.array(idx)
mp = kinds == "missing_passive"
OUT["missing_passive_by_row_pct"] = {
    "top_row_(away_from_fingers)": round(100 * float((scores[mp & (idx < 30)] > T_OP).mean()), 1),
    "bottom_row_(next_to_gold_fingers)": round(100 * float((scores[mp & (idx >= 30)] > T_OP).mean()), 1)}
good_s = np.sort(scores[~labels])[::-1]
OUT["good_board_score_p99"] = round(float(np.percentile(scores[~labels], 99)), 1)

# ---- throughput: 3 fields of view per module, 3 modules per tray ----
FOV_STEP, VMAX, ACC, SETTLE, EXPO, TRAY_SWAP = 45.0, 300.0, 3000.0, 0.08, 0.005, 8.0   # mm, mm/s, mm/s2, s, s, s
def move_t(d):
    da = VMAX ** 2 / ACC
    return 2 * np.sqrt(d / ACC) if d < da else d / VMAX + VMAX / ACC
t_tray = 9 * (SETTLE + EXPO) + 6 * move_t(FOV_STEP) + 2 * move_t(40.0) + move_t(150.0) + TRAY_SWAP
OUT["throughput"] = {"seconds_per_tray": round(float(t_tray), 1), "modules_per_hour": int(3 * 3600 // t_tray)}

# ---- plots ----
fig, ax = plt.subplots(figsize=(5, 4.5))
ax.plot(fpr[order] * 100, tpr[order] * 100, color="#2b6cb0")
ax.axvline(1, ls="--", c="gray"); ax.set_xlim(0, 10); ax.set_xlabel("false calls on good modules (%)"); ax.set_ylabel("defective modules caught (%)")
ax.set_title(f"Simulated ROC (AUC {auc:.3f})"); fig.tight_layout(); fig.savefig("aoi_roc.png", dpi=130)

fig, ax = plt.subplots(figsize=(6.5, 3.6))
vals = [OUT["detection_by_defect_pct"][d] for d in DEFECTS]
ax.barh([d.replace("_", " ") for d in DEFECTS], vals, color="#2f855a"); ax.set_xlim(0, 100)
for i, v in enumerate(vals):
    ax.text(v + 1, i, f"{v:.0f}%", va="center", fontsize=8)
ax.set_xlabel("caught at 1 % false calls (%)"); ax.set_title("Simulated detection by defect type")
fig.tight_layout(); fig.savefig("aoi_by_defect.png", dpi=130)

fig, axs = plt.subplots(len(examples), 2, figsize=(10, 1.5 * len(examples)))
for row, (d, (img, z, bb)) in zip(axs, examples.items()):
    ys, xs = bb
    cy, cx = (ys.start + ys.stop) // 2, (xs.start + xs.stop) // 2
    sl = (slice(max(cy - 40, 0), min(cy + 40, H)), slice(max(cx - 120, 0), min(cx + 120, W)))
    row[0].imshow(img[sl], cmap="gray", vmin=0, vmax=1); row[0].set_title(d.replace("_", " "), fontsize=8)
    row[1].imshow(z[sl], cmap="magma", vmin=0, vmax=12); row[1].set_title("difference from golden (z)", fontsize=8)
    for a in row: a.axis("off")
fig.suptitle("Simulated images: seeded defects and what the algorithm sees"); fig.tight_layout(); fig.savefig("aoi_examples.png", dpi=110)

json.dump(OUT, open("aoi_results.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
