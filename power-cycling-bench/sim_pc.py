"""SIMULATION of the power-cycling stress bench. Nothing here is measured; all figures are assumptions.
1) Per-slot soft-start load switch: inrush into the module's input capacitance for several ramp times.
2) Module temperature swing per power cycle (first-order thermal model, fan-cooled).
3) Wear-out test: 16 modules, Weibull solder-joint fatigue, periodic electrical checks that catch
   degradation before a hard open, right-censored Weibull MLE with bootstrap confidence bounds,
   Coffin-Manson conversion to field life, and how much 16 units can tell you about the slope.
"""
import numpy as np, json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.optimize import minimize

rng = np.random.default_rng(16)
OUT = {}

# ---------------- 1. inrush ----------------
V_IN, C_IN, ESR, R_PATH, I_LOAD = 12.0, 470e-6, 0.02, 0.035, 0.9   # V, F, ohm, ohm (switch + wiring), A at power-up
I_LIMIT = 6.0                                                        # A, per-slot electronic current limit (trip)
def inrush(t_ramp, dt=1e-6, T=8e-3):
    n = int(T / dt); t = np.arange(n) * dt
    vg = np.minimum(t / t_ramp, 1.0) * V_IN if t_ramp > 0 else np.full(n, V_IN)   # switch output follows the ramp
    vc, i_out = 0.0, np.zeros(n)
    for k in range(n):
        i = max(vg[k] - vc, 0) / (R_PATH + ESR)        # switch output tracks its ramp through the path resistance
        i_load = I_LOAD if vc > 10.0 else 0.0
        vc += (i - i_load) * dt / C_IN
        i_out[k] = i
    return t, i_out
ramps = {"none (hard switch)": 0.0, "0.5 ms": 0.5e-3, "2 ms": 2e-3, "5 ms": 5e-3}
inr = {}
for k, r in ramps.items():
    t, i = inrush(r)
    inr[k] = (t, i)
OUT["inrush_peak_A"] = {k: round(float(v[1].max()), 1) for k, v in inr.items()}
OUT["inrush_limit_A"] = I_LIMIT
OUT["inrush_note"] = "ramp chosen: 2 ms, which should keep the peak under the per-slot current limit"

# ---------------- 2. temperature swing ----------------
P_MOD, R_TH, TAU, T_AIR = 12.0, 3.0, 40.0, 30.0     # W per module, K/W fan-cooled, s, deg C inlet air
T_ON, T_OFF = 60.0, 60.0
dt = 0.5; tt = np.arange(0, 10 * (T_ON + T_OFF), dt); Tm = np.empty_like(tt); T = T_AIR
for k, t in enumerate(tt):
    on = (t % (T_ON + T_OFF)) < T_ON
    T += dt * ((T_AIR + (P_MOD * R_TH if on else 0)) - T) / TAU
    Tm[k] = T
last = Tm[tt > 8 * (T_ON + T_OFF)]
dT = float(last.max() - last.min())
OUT["thermal_cycle"] = {"on_s": T_ON, "off_s": T_OFF, "module_swing_K": round(dT, 1),
                        "module_peak_C": round(float(last.max()), 1)}

# ---------------- 3. wear-out test ----------------
N_UNITS, N_CYC = 16, 20000
BETA_T, ETA_T = 2.5, 26000.0                 # assumed true Weibull at this test's swing (cycles)
DEGRADE_FRAC = 0.06                          # last 6 % of life shows rising resistance / current anomalies
P_CATCH = 0.5                                # chance each anomalous cycle trips the bench's check
CYC_PER_DAY = 86400 / (T_ON + T_OFF)

def run_test(n=N_UNITS, ncyc=N_CYC):
    life = ETA_T * rng.weibull(BETA_T, n)
    onset = life * (1 - DEGRADE_FRAC)
    caught = onset + rng.geometric(P_CATCH, n)              # first check that trips after onset
    seen = np.minimum(caught, life)                          # a hard open is always seen
    failed = seen <= ncyc
    t = np.where(failed, seen, ncyc)
    return life, t, failed

def weibull_mle(t, failed):
    def nll(p):
        b, e = np.exp(p)
        z = (t / e) ** b
        return -(np.sum(failed * (np.log(b / e) + (b - 1) * np.log(t / e))) - np.sum(z))
    r = minimize(nll, [np.log(2.0), np.log(t.max())], method="Nelder-Mead")
    return np.exp(r.x)

life, t_obs, failed = run_test()
beta, eta = weibull_mle(t_obs, failed)
b10 = eta * (-np.log(0.9)) ** (1 / beta)
boot = []
for _ in range(400):
    idx = rng.integers(0, N_UNITS, N_UNITS)
    if failed[idx].sum() >= 2:
        bb, ee = weibull_mle(t_obs[idx], failed[idx])
        boot.append((bb, ee, ee * (-np.log(0.9)) ** (1 / bb)))
boot = np.array(boot)
lo, hi = np.percentile(boot, [5, 95], axis=0)
lead = (life - t_obs)[failed & (life <= N_CYC + 1e9)]
OUT["test"] = {"units": N_UNITS, "cycles": N_CYC, "days": round(N_CYC / CYC_PER_DAY, 1),
               "failures": int(failed.sum()),
               "weibull_beta": round(float(beta), 2), "beta_90pct": [round(float(lo[0]), 2), round(float(hi[0]), 2)],
               "weibull_eta_cycles": int(eta), "eta_90pct": [int(lo[1]), int(hi[1])],
               "B10_cycles": int(b10), "B10_90pct": [int(lo[2]), int(hi[2])],
               "median_warning_before_hard_open_cycles": int(np.median(lead)) if len(lead) else None,
               "assumed_true": {"beta": BETA_T, "eta_cycles": ETA_T}}
# field conversion: Coffin-Manson with exponent 2 on the temperature swing
DT_FIELD, CYC_FIELD_PER_DAY, CM_N = 15.0, 3.0, 2.0
AF = (dT / DT_FIELD) ** CM_N
OUT["field"] = {"field_swing_K": DT_FIELD, "cycles_per_day": CYC_FIELD_PER_DAY, "accel_factor": round(AF, 2),
                "B10_years": round(b10 * AF / CYC_FIELD_PER_DAY / 365, 1),
                "B10_years_90pct": [round(lo[2] * AF / CYC_FIELD_PER_DAY / 365, 1), round(hi[2] * AF / CYC_FIELD_PER_DAY / 365, 1)]}
# how well does a 16-unit test pin down beta? repeat the whole test many times
reps = {}
for n in (8, 16, 32):
    bs = []
    for _ in range(300):
        _, t_r, f_r = run_test(n)
        if f_r.sum() >= 2:
            bs.append(weibull_mle(t_r, f_r)[0])
    bs = np.array(bs)
    reps[n] = bs
    OUT.setdefault("sample_size", {})[str(n)] = {"beta_5_95pct": [round(float(np.percentile(bs, 5)), 2), round(float(np.percentile(bs, 95)), 2)]}

# ---------------- plots ----------------
fig, ax = plt.subplots(figsize=(7.5, 4))
for (k, (t, i)), c in zip(inr.items(), ["#c53030", "#dd6b20", "#2b6cb0", "#2f855a"]):
    ax.plot(t * 1e3, i, label=f"{k}: peak {i.max():.1f} A", color=c)
ax.axhline(I_LIMIT, ls="--", c="gray"); ax.text(6, I_LIMIT + 1, "per-slot limit", fontsize=8, color="gray")
ax.set_ylim(0, 40); ax.set_xlabel("ms after switch-on"); ax.set_ylabel("A into one module")
ax.set_title("Simulated inrush vs soft-start ramp"); ax.legend(fontsize=8); fig.tight_layout(); fig.savefig("pc_inrush.png", dpi=130)

fig, ax = plt.subplots(figsize=(7.5, 3.2))
ax.plot(tt / 60, Tm, color="#c05621"); ax.set_xlabel("minutes"); ax.set_ylabel("module °C")
ax.set_title(f"Simulated module temperature, {int(T_ON)} s on / {int(T_OFF)} s off (swing {dT:.1f} K)")
fig.tight_layout(); fig.savefig("pc_thermal.png", dpi=130)

fig, ax = plt.subplots(figsize=(6.5, 5))
tf = np.sort(t_obs[failed]); n = N_UNITS
ranks = (np.arange(1, len(tf) + 1) - 0.3) / (n + 0.4)              # Bernard median ranks
ax.plot(np.log(tf), np.log(-np.log(1 - ranks)), "o", color="#2b6cb0", label="simulated failures")
xs = np.linspace(np.log(3000), np.log(80000), 50)
ax.plot(xs, beta * (xs - np.log(eta)), color="#2b6cb0", label=f"MLE fit: β={beta:.2f}, η={eta:,.0f}")
ax.plot(xs, BETA_T * (xs - np.log(ETA_T)), "--", color="gray", label="assumed true")
ticks = [5000, 10000, 20000, 50000]; ax.set_xticks(np.log(ticks), [f"{x:,}" for x in ticks])
pt = [0.01, 0.1, 0.5, 0.9]; ax.set_yticks(np.log(-np.log(1 - np.array(pt))), [f"{int(p*100)}%" for p in pt])
ax.axvline(np.log(N_CYC), ls=":", c="k"); ax.text(np.log(N_CYC) + 0.03, -4, "test stops", fontsize=8)
ax.set_xlabel("cycles to failure"); ax.set_ylabel("unreliability"); ax.set_title("Simulated Weibull plot (16 modules)")
ax.legend(fontsize=8); fig.tight_layout(); fig.savefig("pc_weibull.png", dpi=130)

fig, ax = plt.subplots(figsize=(6.5, 3.6))
ax.boxplot([reps[n] for n in (8, 16, 32)], tick_labels=["8", "16", "32"], showfliers=False)
ax.axhline(BETA_T, ls="--", c="gray"); ax.set_xlabel("modules on test"); ax.set_ylabel("fitted β")
ax.set_title("How well the slope is pinned down (300 simulated repeats)"); fig.tight_layout(); fig.savefig("pc_samplesize.png", dpi=130)

json.dump(OUT, open("pc_results.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
