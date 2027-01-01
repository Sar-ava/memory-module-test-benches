"""SIMULATION of the burn-in rack screening DDR5-style modules.
Nothing here is measured: every parameter is an assumption stated below.
1) Chamber thermal model with PID heater control, plus a stuck-on heater fault and the
   independent over-temperature cutout.
2) Per-slot module case temperature from a simple airflow heat-pickup model (30 slots).
3) Early-life failure screening: weak subpopulation, Arrhenius + voltage acceleration,
   periodic in-chamber functional tests, escapes and first-year field failures vs duration.
"""
import numpy as np, json, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rng = np.random.default_rng(2027)
OUT = {}

# ---------------- 1. chamber thermal model ----------------
T_AMB, SET, CUTOUT = 22.0, 90.0, 110.0      # deg C: ambient, air setpoint, independent cutout
C_TH = 28e3                                  # J/K lumped air + racks + boards
UA = 6.5                                     # W/K insulated cabinet loss
P_HEAT = 1500.0                              # W heater rods
P_DUT = 30 * 7.5                             # W, 30 modules self-heating under burn-in pattern
KP, KI = 90.0, 0.12
C_ROD, H_ROD = 2200.0, 9.0                    # J/K heater rod mass, W/K rod-to-air transfer                          # PID (PI) gains, W/K and W/(K s)

def run_chamber(hours, fault_at=None, dut_on_at=900.0, dt=1.0):
    n = int(hours * 3600 / dt)
    T, Th, integ, tripped = T_AMB, T_AMB, 0.0, False
    Ts, Ps, trip_t = np.empty(n), np.empty(n), None
    for i in range(n):
        t = i * dt
        meas = T + rng.normal(0, 0.05)
        err = SET - meas
        integ = integ + err * dt if abs(err) < 4.0 else integ   # integrate only near setpoint (anti-windup)
        integ = float(np.clip(integ, -4000, P_HEAT / KI))
        u = np.clip(KP * err + KI * integ, 0, P_HEAT)
        if fault_at is not None and t >= fault_at:
            u = P_HEAT                                # SSR fails shorted: heater stuck on
        if T >= CUTOUT:
            tripped = True
            trip_t = trip_t or t
        if tripped:
            u = 0.0                                   # cutout opens the heater contactor
        pdut = P_DUT if (t >= dut_on_at and not tripped) else 0.0
        q_rod = H_ROD * (Th - T)                      # rods -> air
        Th += dt * (u - q_rod) / C_ROD
        T += dt * (q_rod + pdut - UA * (T - T_AMB)) / C_TH
        Ts[i], Ps[i] = T, u
    return np.arange(n) * dt / 3600, Ts, Ps, trip_t

th, Tn, Pn, _ = run_chamber(3.0)
reach = th[np.argmax(Tn >= SET - 0.5)]
settled = Tn[th > 2.0]
OUT["thermal"] = {"setpoint_C": SET, "minutes_to_within_0.5C": round(reach * 60, 1),
                  "overshoot_C": round(float(Tn.max() - SET), 2),
                  "steady_band_C": round(float(settled.max() - settled.min()), 2),
                  "steady_heater_W": round(float(Pn[th > 2.0].mean()), 0)}
tf, Tf, Pf, trip = run_chamber(3.0, fault_at=1.5 * 3600)
OUT["thermal"]["stuck_heater_fault"] = {"fault_at_h": 1.5,
    "cutout_trips_after_min": round((trip - 1.5 * 3600) / 60, 1) if trip else None,
    "peak_air_C": round(float(Tf.max()), 1), "cutout_C": CUTOUT}

# ---------------- 2. per-slot module temperature ----------------
TIERS, COLS, ROWS = 3, 2, 5
M_DOT_TOTAL = 0.075                 # kg/s recirculated air from the roof blower
CP = 1007.0
tier_share = np.array([0.36, 0.33, 0.31])          # lower tier nearest the plenum inlet gets more
R_CA = 1.4                                          # K/W module case-to-air at this airflow
Tcase = np.zeros((TIERS, COLS, ROWS))
for k in range(TIERS):
    mdot = M_DOT_TOTAL * tier_share[k] * rng.normal(1, 0.03)
    row_flow = np.full(ROWS, mdot / ROWS) * rng.normal(1, 0.06, ROWS)
    air = np.full(ROWS, SET - 0.8)                   # air leaving baffle is slightly under setpoint
    for c in range(COLS):                            # air flows left column -> right column
        p = rng.normal(7.5, 0.4, ROWS)
        Tcase[k, c] = air + p * R_CA * rng.normal(1, 0.08, ROWS)
        air = air + p / (row_flow * CP)
OUT["slots"] = {"case_temp_mean_C": round(float(Tcase.mean()), 1),
                "case_temp_min_C": round(float(Tcase.min()), 1),
                "case_temp_max_C": round(float(Tcase.max()), 1),
                "spread_C": round(float(Tcase.max() - Tcase.min()), 1)}

# ---------------- 3. early-life failure screening ----------------
K_B = 8.617e-5
EA, T_USE = 0.6, 55.0 + 273.15        # eV, field case temperature
GAMMA, V_USE, V_BI = 10.0, 1.10, 1.25 # 1/V voltage acceleration, VDD in field and during burn-in
AF_V = np.exp(GAMMA * (V_BI - V_USE))
N = 60000
P_WEAK, BETA_W, ETA_W = 0.003, 0.5, 2000.0           # weak subpopulation: Weibull in field hours
BETA_M, ETA_M = 2.5, 1.0e6                          # main population wear-out (negligible here)
TEST_EVERY, COV_IN, COV_FINAL = 4.0, 0.97, 0.99     # in-chamber test coverage, final room-temp test

weak = rng.random(N) < P_WEAK
life = np.where(weak, ETA_W * rng.weibull(BETA_W, N), ETA_M * rng.weibull(BETA_M, N))   # field hours
slot_T = rng.choice(Tcase.ravel(), N) + 273.15
AF = np.exp(EA / K_B * (1 / T_USE - 1 / slot_T)) * AF_V
t_fail_bi = life / AF                                # burn-in hours to failure
detectable = rng.random(N) < COV_IN

durations = np.array([0, 4, 8, 12, 24, 36, 48, 72, 96])
rows = []
for D in durations:
    failed_in = t_fail_bi <= D
    caught_in = failed_in & detectable               # seen at a periodic test point
    caught_final = failed_in & ~detectable & (rng.random(N) < COV_FINAL)
    shipped = ~(caught_in | caught_final)
    used = np.where(failed_in, 0, D * AF)            # field-equivalent life consumed
    remaining = life - used
    field_fail = shipped & ((remaining <= 8760) | failed_in)
    rows.append({"hours": int(D), "fallout_pct": round(100 * (caught_in | caught_final).mean(), 2),
                 "weak_units_shipped": int((shipped & weak).sum()),
                 "first_year_field_ppm": round(1e6 * field_fail.sum() / shipped.sum(), 0)})
OUT["screening"] = {"units": N, "weak_fraction_assumed": P_WEAK,
                    "accel_factor_mean": round(float(AF.mean()), 1), "accel_factor_min": round(float(AF.min()), 1),
                    "accel_factor_max": round(float(AF.max()), 1), "by_duration": rows}
# first duration at which field ppm is within 10 % of the 96 h value
ppm = np.array([r["first_year_field_ppm"] for r in rows])
# stop where one more hour of burn-in removes fewer than 5 ppm of first-year failures
gain = -np.diff(ppm) / np.diff(durations)
knee = int(durations[:-1][np.argmax(gain < 5.0)]) if (gain < 5.0).any() else int(durations[-1])
OUT["screening"]["rule"] = "stop when 1 more hour removes < 5 ppm of first-year failures"
OUT["screening"]["suggested_duration_h"] = knee
cyc = knee + 2.5                                     # ramp up/down + load
OUT["throughput"] = {"slots": 30, "cycle_h": cyc, "modules_per_week": int(30 * 168 // cyc)}

# ---------------- plots ----------------
fig, ax = plt.subplots(figsize=(8, 4.2))
ax.plot(th, Tn, label="Normal run", color="#2b6cb0")
ax.plot(tf, Tf, label="Heater stuck on at 1.5 h", color="#c53030")
ax.axhline(SET, ls="--", c="gray", lw=0.8); ax.axhline(CUTOUT, ls=":", c="#c53030", lw=0.8)
ax.text(0.05, CUTOUT + 1, "Independent cutout 110 °C", color="#c53030", fontsize=8)
ax.set_xlabel("Hours"); ax.set_ylabel("Chamber air °C"); ax.set_title("Simulated chamber warm-up and heater fault")
ax.legend(); fig.tight_layout(); fig.savefig("burnin_thermal.png", dpi=130)

fig, axs = plt.subplots(1, 3, figsize=(10, 3.2))
for k in range(TIERS):
    im = axs[k].imshow(Tcase[2 - k].T, cmap="inferno", vmin=Tcase.min(), vmax=Tcase.max(), aspect="auto")
    axs[k].set_title(f"Tier {3 - k}"); axs[k].set_xticks([0, 1], ["Left", "Right"]); axs[k].set_yticks(range(5), [f"Row {r+1}" for r in range(5)])
    for c in range(2):
        for r in range(5):
            axs[k].text(c, r, f"{Tcase[2-k, c, r]:.1f}", ha="center", va="center", fontsize=7, color="w")
fig.suptitle("Simulated module case temperature per slot (°C)"); fig.tight_layout(); fig.savefig("burnin_slots.png", dpi=130)

fig, ax1 = plt.subplots(figsize=(8, 4.2))
ax1.plot(durations, [r["fallout_pct"] for r in rows], "o-", color="#2b6cb0", label="Fallout in burn-in (%)")
ax1.set_xlabel("Burn-in hours"); ax1.set_ylabel("Fallout %", color="#2b6cb0")
ax2 = ax1.twinx(); ax2.plot(durations, ppm, "s-", color="#c05621", label="First-year field failures (ppm)")
ax2.set_ylabel("Field ppm", color="#c05621"); ax1.axvline(knee, ls="--", c="gray")
ax1.set_title(f"Simulated screening trade-off (suggested {knee} h)"); fig.tight_layout(); fig.savefig("burnin_screening.png", dpi=130)

json.dump(OUT, open("burnin_results.json", "w"), indent=1)
print(json.dumps(OUT, indent=1))
