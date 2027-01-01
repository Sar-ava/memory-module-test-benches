"""SIMULATION of the signal-integrity fixture measuring a DDR5-style DQ write lane.
Nothing here is measured. The channel, noise and jitter figures are assumptions, and the pass
mask is an EXAMPLE mask chosen for this study, not a JEDEC limit.
Pipeline: PRBS15 NRZ -> lossy channel (skin + dielectric loss, socket stub echo, package RC)
-> probe loading -> noise + jitter -> eye, BER-extrapolated eye height/width, bathtub, Vref/phase shmoo.
The fixture's own trace + SMA are then added and removed again (de-embedding) to show how
much a calibration error moves the reported margin.
"""
import numpy as np, json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.special import erfc, erfcinv

rng = np.random.default_rng(64)
OSR = 64                         # samples per unit interval
NBITS = 2 ** 15 - 1
SWING = 0.70                     # V, transmitter peak-to-peak at the DQ driver (PODL, centred on Vref)
NOISE_RMS = 4.0e-3               # V receiver-referred random noise
RJ_RMS = 0.9e-12                 # s random jitter
PJ_PK = 2.5e-12                  # s periodic jitter amplitude
BER_T = 1e-16
Q = np.sqrt(2) * erfcinv(2 * BER_T)
MASK_H, MASK_W = 0.080, 0.25     # EXAMPLE mask: eye height V, eye width UI at BER_T


def prbs15(n):
    reg, out = 0x7FFF, np.empty(n, np.int8)
    for i in range(n):
        b = ((reg >> 14) ^ (reg >> 13)) & 1
        reg = ((reg << 1) | b) & 0x7FFF
        out[i] = b
    return out


BITS = prbs15(NBITS)


def channel_H(f, fixture_mm=0.0, probe=True, cal_err_db=0.0):
    """Frequency response of module trace + socket + package, plus optional fixture trace."""
    fg = f / 1e9
    L_mod = 150.0                                              # mm of module + motherboard-equivalent route
    loss_db = (0.012 * np.sqrt(fg) + 0.006 * fg) * L_mod     # dB/mm skin + dielectric
    H = 10 ** (-loss_db / 20) * np.exp(-2j * np.pi * f * L_mod * 6.6e-12)
    H = H * (1 + 0.18 * np.exp(-2j * np.pi * f * 120e-12))      # socket / via stub echo
    H = H / (1 + 1j * f / 9e9)                                 # DRAM package + die capacitance
    if probe:
        H = H / (1 + 1j * f / 14e9)                            # active probe tip loading
    if fixture_mm:
        fl_db = (0.008 * np.sqrt(fg) + 0.0030 * fg) * fixture_mm + 0.05 * fg  # low-loss trace + SMA
        H = H * 10 ** (-(fl_db + cal_err_db * fg / 8) / 20)
    return H


def waveform(rate, H_fn, jitter=True, noise=True):
    ui = 1 / rate
    fs = rate * OSR
    n = NBITS * OSR
    x = np.repeat(BITS * 2.0 - 1.0, OSR) * SWING / 2
    # finite rise time at the driver (20-80 % about 0.3 UI)
    k = np.ones(int(OSR * 0.35)) / int(OSR * 0.35)
    x = np.convolve(np.r_[x[-len(k):], x], k, "same")[len(k):]
    f = np.fft.rfftfreq(n, 1 / fs)
    Hf = H_fn(f)
    y = np.fft.irfft(np.fft.rfft(x) * Hf, n)
    # far-end crosstalk from two neighbouring DQ lanes (independent data), derivative coupled
    for shift, kx in ((4321, 0.035), (9876, 0.025)):
        xa = np.roll(x, shift * OSR + OSR // 3)
        ya = np.fft.irfft(np.fft.rfft(xa) * Hf, n)
        y = y + kx * np.gradient(ya) * OSR * 0.35
    t = np.arange(n) / fs
    if jitter:   # apply timing jitter by resampling
        tj = rng.normal(0, RJ_RMS, n) + PJ_PK * np.sin(2 * np.pi * 43e6 * t)
        y = np.interp(t + tj, t, y, period=n / fs)
    if noise:
        y = y + rng.normal(0, NOISE_RMS, n)
    return t, y, ui


def eye_metrics(rate, H_fn):
    t, y, ui = waveform(rate, H_fn)
    _, y0, _ = waveform(rate, H_fn, jitter=False, noise=False)
    # align: delay = peak of correlation with ideal bits
    ideal = np.repeat(BITS * 2.0 - 1.0, OSR)
    d = int(np.argmax(np.fft.irfft(np.fft.rfft(y0) * np.conj(np.fft.rfft(ideal)), len(y0))))  # full delay in samples
    ph = (np.arange(len(y)) - d) % OSR
    bits_at = np.repeat(BITS, OSR)
    bits_at = np.roll(bits_at, d)
    # per-phase statistics of the ones and zeros (noise-free ISI spread + Gaussian noise)
    hs = []
    for p in range(OSR):
        m = ph == p
        v1, v0 = y0[m][bits_at[m] == 1], y0[m][bits_at[m] == 0]
        s = NOISE_RMS
        hs.append((v1.min() - Q * s) - (v0.max() + Q * s))   # worst-case ISI + noise at BER
    hs = np.array(hs)
    best = int(np.argmax(hs))
    eye_h = float(hs[best])
    # eye width: crossing-time spread (DJ from noise-free ISI) + RJ at BER (dual-Dirac)
    s0 = np.sign(y0)
    idx = np.where(np.diff(s0) != 0)[0]
    frac = y0[idx] / (y0[idx] - y0[idx + 1])
    tc = ((idx - d + frac) % OSR) / OSR
    tc = np.where(tc > 0.5, tc - 1, tc)
    dj_pp = float(tc.max() - tc.min()) * ui
    rj = np.sqrt(RJ_RMS ** 2 + (NOISE_RMS / (SWING / (0.35 * ui))) ** 2)   # noise-to-jitter on the edge slope
    eye_w = (ui - dj_pp - 2 * PJ_PK - 2 * Q * rj) / ui
    return {"rate": rate, "t": t, "y": y, "ui": ui, "d": d, "phase_curve": hs, "best": best,
            "eye_h_V": eye_h, "eye_w_UI": float(eye_w), "dj_pp_ps": dj_pp * 1e12, "rj_ps": rj * 1e12,
            "ones_mid": y0[(ph == best) & (bits_at == 1)], "zeros_mid": y0[(ph == best) & (bits_at == 0)]}


OUT, res = {"assumptions": {"tx_swing_V": SWING, "noise_rms_mV": NOISE_RMS * 1e3, "rj_rms_ps": RJ_RMS * 1e12,
                            "pj_pk_ps": PJ_PK * 1e12, "ber_target": BER_T,
                            "example_mask": {"eye_height_mV": MASK_H * 1e3, "eye_width_UI": MASK_W}},
            "rates": []}, {}
for rate in (4800e6, 5600e6, 6400e6, 7200e6, 8000e6):
    m = eye_metrics(rate, lambda f: channel_H(f))
    res[rate] = m
    OUT["rates"].append({"MT_s": int(rate / 1e6), "eye_height_mV": round(m["eye_h_V"] * 1e3, 1),
                         "eye_width_UI": round(m["eye_w_UI"], 3), "eye_width_ps": round(m["eye_w_UI"] * m["ui"] * 1e12, 1),
                         "dj_pp_ps": round(m["dj_pp_ps"], 1), "rj_eff_ps": round(m["rj_ps"], 2),
                         "passes_example_mask": bool(m["eye_h_V"] >= MASK_H and m["eye_w_UI"] >= MASK_W)})

# ---- de-embedding: measure through 60 mm of fixture trace + SMA, then divide it out
fx = {}
true64 = res[6400e6]
def fixture_only(f):
    fg = f / 1e9
    return 10 ** (-((0.008 * np.sqrt(fg) + 0.003 * fg) * 60 + 0.05 * fg) / 20)
for err in (0.0, 0.3, -0.3):
    # measured through the fixture (whose true loss differs from the calibration by err), then divided by the calibrated fixture
    meas = eye_metrics(6400e6, lambda f, e=err: channel_H(f, fixture_mm=60, cal_err_db=e) / fixture_only(f))
    fx[err] = round(meas["eye_h_V"] * 1e3, 1)
raw = eye_metrics(6400e6, lambda f: channel_H(f, fixture_mm=60))
OUT["deembedding_6400"] = {"true_eye_height_mV": round(true64["eye_h_V"] * 1e3, 1),
                           "raw_through_fixture_mV": round(raw["eye_h_V"] * 1e3, 1),
                           "deembedded_mV": fx[0.0],
                           "deembedded_if_cal_off_+0.3dB_at_8GHz_mV": fx[0.3],
                           "deembedded_if_cal_off_-0.3dB_at_8GHz_mV": fx[-0.3]}

# ---- Vref / sampling-phase shmoo at 6400 MT/s
m = true64
vrefs = np.linspace(-0.12, 0.12, 49)
phases = np.arange(OSR)
ph_all = (np.arange(len(m["y"])) - m["d"]) % OSR
bits_at = np.roll(np.repeat(BITS, OSR), m["d"])
_, y0, _ = waveform(6400e6, lambda f: channel_H(f), jitter=False, noise=False)
shm = np.zeros((len(vrefs), OSR))
for p in phases:
    sel = ph_all == p
    v1, v0 = y0[sel][bits_at[sel] == 1], y0[sel][bits_at[sel] == 0]
    for i, vr in enumerate(vrefs):
        # BER from Gaussian noise around every ISI level (exact for this noise model)
        ber = 0.5 * (np.mean(0.5 * erfc((v1 - vr) / (NOISE_RMS * np.sqrt(2)))) +
                     np.mean(0.5 * erfc((vr - v0) / (NOISE_RMS * np.sqrt(2)))))
        shm[i, p] = np.log10(max(ber, 1e-30))
passing = shm <= np.log10(BER_T)
OUT["shmoo_6400"] = {"vref_window_mV_at_best_phase": round(float(passing[:, m["best"]].sum() * (vrefs[1] - vrefs[0]) * 1e3), 1),
                     "phase_window_UI_at_vref0": round(float(passing[len(vrefs) // 2].sum() / OSR), 3)}

# ---------------- plots ----------------
fig, axs = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
for ax, rate in zip(axs, (4800e6, 6400e6, 8000e6)):
    r = res[rate]
    ph = ((np.arange(len(r["y"])) - r["d"] + OSR // 2) % (2 * OSR)) / OSR - 1.0
    ax.hist2d(ph[: 400000], r["y"][: 400000], bins=[128, 160], cmap="magma", cmin=1)
    ax.set_title(f"{int(rate/1e6)} MT/s: {r['eye_h_V']*1e3:.0f} mV, {r['eye_w_UI']:.2f} UI")
    ax.set_xlabel("UI")
axs[0].set_ylabel("V at DRAM pin (centred on Vref)")
fig.suptitle("Simulated DQ eye diagrams (example channel)"); fig.tight_layout(); fig.savefig("si_eyes.png", dpi=130)

fig, ax = plt.subplots(figsize=(6, 4.2))
im = ax.imshow(shm, origin="lower", aspect="auto", cmap="RdYlGn_r", vmin=-30, vmax=0,
               extent=[0, 1, vrefs[0] * 1e3, vrefs[-1] * 1e3])
ax.contour(np.linspace(0, 1, OSR), vrefs * 1e3, shm, levels=[np.log10(BER_T)], colors="k")
ax.set_xlabel("Sampling phase (UI)"); ax.set_ylabel("Vref offset (mV)")
ax.set_title("Simulated Vref / phase shmoo, 6400 MT/s (log10 BER)"); fig.colorbar(im)
fig.tight_layout(); fig.savefig("si_shmoo.png", dpi=130)

fig, ax = plt.subplots(figsize=(6.5, 4))
xs = [r["MT_s"] for r in OUT["rates"]]
ax.bar([str(x) for x in xs], [r["eye_height_mV"] for r in OUT["rates"]], color="#2b6cb0")
ax.axhline(MASK_H * 1e3, ls="--", c="#c53030"); ax.text(-0.4, MASK_H * 1e3 + 2, "example mask", color="#c53030", fontsize=8)
ax.set_ylabel("Eye height at BER 1e-16 (mV)"); ax.set_title("Simulated eye height vs data rate")
fig.tight_layout(); fig.savefig("si_margin.png", dpi=130)

json.dump(OUT, open("si_results.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
