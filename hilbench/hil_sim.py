"""HILBench software-in-the-loop test run.
Simulates the bench (programmable supply, INA226 current sense, 12-bit rail ADC,
8-channel fault-injection relays, heater pad + reference thermistor, I2C master)
driving a simulated DDR5-style memory module DUT (PMIC, SPD hub with NVM + temp
sensor, two thermal sensors). Runs the production test plan on a lot of DUTs with
seeded defects, plus bench self-checks (fault-injection coverage, repeatability).
Everything here is a SIMULATION; no physical hardware was built or measured.
"""
import numpy as np, json, time, random
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

rng = np.random.default_rng(2027); random.seed(2027)

# ---------------- DUT model ----------------
def crc16_ccitt(data):                       # JEDEC SPD CRC: CRC-16/XMODEM, poly 0x1021
    crc = 0
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc

DEFECTS = ["none", "vdd_trim_high", "vpp_low", "high_leakage", "spd_crc_bad",
           "ts_offset", "ts1_missing", "pmic_no_uvlo_flag"]
DEFECT_P = [0.80, 0.03, 0.03, 0.04, 0.03, 0.03, 0.02, 0.02]

class DUT:
    def __init__(self, sn, defect):
        self.sn, self.defect = sn, defect
        self.vdd_nom = 1.100 + rng.normal(0, 0.006)          # PMIC output, good spread
        self.vpp_nom = 1.800 + rng.normal(0, 0.010)
        self.idle_ma = 310 + rng.normal(0, 12)
        self.ts_off = [rng.normal(0, 0.25), rng.normal(0, 0.25)]
        nvm = bytearray(rng.integers(0, 256, 512, dtype=np.uint8).tobytes())
        c = crc16_ccitt(nvm[:510]); nvm[510], nvm[511] = c & 0xFF, c >> 8
        self.nvm = nvm
        if defect == "vdd_trim_high": self.vdd_nom = 1.100 * (1 + rng.uniform(0.025, 0.07))
        if defect == "vpp_low": self.vpp_nom = 1.800 * (1 - rng.uniform(0.025, 0.09))
        if defect == "high_leakage": self.idle_ma += rng.uniform(40, 180)
        if defect == "spd_crc_bad": self.nvm[rng.integers(0, 510)] ^= 0x10
        if defect == "ts_offset": self.ts_off[rng.integers(0, 2)] += rng.choice([-1, 1]) * rng.uniform(0.6, 3.5)
        self.powered, self.uvlo_flag = False, False
        self.temp = 25.0

    def i2c_devices(self, sda_stuck=False):
        if sda_stuck or not self.powered: return []
        devs = [0x48, 0x50, 0x18]
        if self.defect != "ts1_missing": devs.append(0x1A)
        return devs

    def read_temp(self, addr):
        idx = 0 if addr == 0x18 else 1
        return round((self.temp + self.ts_off[idx]) * 4) / 4      # 0.25 C resolution

    def apply_vin(self, vin):
        self.powered = vin > 4.25
        if vin < 4.6 and self.defect != "pmic_no_uvlo_flag": self.uvlo_flag = True

# ---------------- Bench model ----------------
class Bench:
    ADC_LSB = 3.3 / 4096
    def __init__(self):
        self.vin, self.relays = 0.0, set()
        self.supply_offset = 0.0                             # fault: supply sags below set point
        self.t_sim = 0.0                                     # simulated test time, s
    def wait(self, s): self.t_sim += s
    def set_supply(self, v, dut):
        self.vin = max(v + self.supply_offset, 0.0) if v > 0 else 0.0
        dut.apply_vin(self.vin); self.wait(0.05)
    def adc(self, v, n=16):                                  # 16-sample averaged 12-bit ADC
        s = v + rng.normal(0, 0.0015, n)
        self.wait(0.002 * n)
        return float(np.mean(np.round(s / self.ADC_LSB) * self.ADC_LSB))
    def rail(self, dut, name):
        if not dut.powered: return self.adc(0.0)
        v = dut.vdd_nom if name == "VDD" else dut.vpp_nom
        if "SHORT_VDD" in self.relays and name == "VDD": v *= 0.08
        if "OPEN_VPP" in self.relays and name == "VPP": v = 0.0
        return self.adc(v)
    def current_ma(self, dut):
        i = dut.idle_ma if dut.powered else 0.0
        if "SHORT_VDD" in self.relays: i += 1100.0
        self.wait(0.01)
        return i + rng.normal(0, 1.5)                        # INA226 noise
    def heat(self, dut, target, seconds):                    # first-order thermal model, tau 18 s
        tau = 18.0
        dut.temp = target + (dut.temp - target) * np.exp(-seconds / tau)
        self.wait(seconds)
        return dut.temp + rng.normal(0, 0.1)                 # reference thermistor reading

# ---------------- Test plan ----------------
LIM = {"VDD": (1.067, 1.133), "VPP": (1.746, 1.854), "IDLE_MA": (250, 380), "TS_ERR_C": 1.0}

def run_dut(dut, bench):
    res, t0 = {}, bench.t_sim
    bench.set_supply(5.0, dut)
    if VIN_READBACK:
        vin = bench.adc(bench.vin / 2) * 2                   # VIN through 2:1 divider
        res["vin_readback"] = (vin, 4.85 <= vin <= 5.15)
    i = bench.current_ma(dut); res["idle_current"] = (i, LIM["IDLE_MA"][0] <= i <= LIM["IDLE_MA"][1])
    for r in ("VDD", "VPP"):
        v = bench.rail(dut, r); lo, hi = LIM[r]; res[f"rail_{r}"] = (v, lo <= v <= hi)
    found = dut.i2c_devices(); bench.wait(0.02)
    res["i2c_scan"] = (found, set(found) == {0x48, 0x50, 0x18, 0x1A})
    if 0x50 in found:
        nvm = dut.nvm; bench.wait(0.06)
        ok = crc16_ccitt(nvm[:510]) == (nvm[510] | nvm[511] << 8)
    else: ok = False
    res["spd_crc"] = (None, ok)
    ts_ok = True
    for tgt, dwell in ((None, 0), (55.0, 75)):
        ref = bench.heat(dut, tgt, dwell) if tgt else dut.temp + rng.normal(0, 0.1)
        for a in (0x18, 0x1A):
            if a in found and abs(dut.read_temp(a) - ref) > LIM["TS_ERR_C"]: ts_ok = False
    bench.heat(dut, 25.0, 0)                                 # fan-assisted cool-down handled off-line
    dut.temp = 25.0
    res["temp_sensors"] = (None, ts_ok)
    dut.uvlo_flag = False
    bench.set_supply(4.5, dut); flag = dut.uvlo_flag; bench.set_supply(5.0, dut)
    res["pmic_uvlo_flag"] = (None, flag)
    bench.set_supply(0.0, dut)
    bench.wait(rng.uniform(8, 15))                           # operator load/unload + clamp
    passed = all(v[1] for v in res.values())
    return passed, res, bench.t_sim - t0

def bench_self_test(bench):
    """Inject each bench fault on a known-good unit; the test plan must catch it."""
    out = {}
    for fault in ["SHORT_VDD", "OPEN_VPP", "SDA_STUCK_LOW", "VIN_DROOP_4V4"]:
        g = DUT("GOLDEN", "none"); g.ts_off = [0.0, 0.0]
        bench.relays = {fault} if fault in ("SHORT_VDD", "OPEN_VPP") else set()
        if fault == "SDA_STUCK_LOW":
            g.i2c_devices = lambda sda_stuck=False, _g=g: []
        if fault == "VIN_DROOP_4V4":
            bench.supply_offset = -0.6
        p, r, _ = run_dut(g, bench)
        failed = [k for k, v in r.items() if not v[1]]
        out[fault] = {"detected": not p, "failing_tests": failed}
        bench.relays = set(); bench.supply_offset = 0.0
    return out

def repeatability(bench, n=30):
    g = DUT("GOLDEN", "none"); g.vdd_nom = 1.1000
    bench.set_supply(5.0, g)
    vals = np.array([bench.rail(g, "VDD") for _ in range(n)])
    bench.set_supply(0.0, g)
    tol = LIM["VDD"][1] - LIM["VDD"][0]
    return {"n": n, "mean_V": float(vals.mean()), "sigma_mV": float(vals.std(ddof=1) * 1000),
            "pct_of_tolerance_6sigma": float(6 * vals.std(ddof=1) / tol * 100)}

VIN_READBACK = False
self_test_v1 = bench_self_test(Bench())
VIN_READBACK = True
# ---------------- Run a lot ----------------
N = 500
bench = Bench()
lot = [DUT(f"SN{i:04d}", rng.choice(DEFECTS, p=DEFECT_P)) for i in range(N)]
rows, times, vdd = [], [], []
t_wall = time.time()
for d in lot:
    p, r, t = run_dut(d, bench)
    rows.append((d.sn, d.defect, p, [k for k, v in r.items() if not v[1]]))
    times.append(t); vdd.append(r["rail_VDD"][0])
wall = time.time() - t_wall

def truly_bad(d):
    return (not (LIM["VDD"][0] <= d.vdd_nom <= LIM["VDD"][1]) or not (LIM["VPP"][0] <= d.vpp_nom <= LIM["VPP"][1])
            or not (LIM["IDLE_MA"][0] <= d.idle_ma <= LIM["IDLE_MA"][1]) or d.defect in ("spd_crc_bad", "ts1_missing", "pmic_no_uvlo_flag")
            or max(abs(o) for o in d.ts_off) > LIM["TS_ERR_C"])
truth_bad = np.array([truly_bad(d) for d in lot]); called_bad = np.array([not r[2] for r in rows])
escapes = int(np.sum(truth_bad & ~called_bad)); false_calls = int(np.sum(~truth_bad & called_bad))
by_defect = {}
for sn, dfc, p, fails in rows:
    e = by_defect.setdefault(dfc, {"units": 0, "flagged": 0, "tests": {}})
    e["units"] += 1; e["flagged"] += (not p)
    for f in fails: e["tests"][f] = e["tests"].get(f, 0) + 1
good_vdd = np.array([v for v, d in zip(vdd, lot) if d.defect == "none"])
lo, hi = LIM["VDD"]; mu, sd = good_vdd.mean(), good_vdd.std(ddof=1)
cpk = min(hi - mu, mu - lo) / (3 * sd)
summary = {
    "units": N, "true_defective": int(truth_bad.sum()), "flagged": int(called_bad.sum()),
    "escapes": escapes, "false_calls": false_calls,
    "detection_rate_pct": round(100 * (1 - escapes / max(truth_bad.sum(), 1)), 2),
    "first_pass_yield_pct": round(100 * (1 - called_bad.mean()), 2),
    "sim_test_time_s": {"mean": round(float(np.mean(times)), 2), "p95": round(float(np.percentile(times, 95)), 2)},
    "vdd_cpk_good_units": round(float(cpk), 2),
    "by_defect": by_defect,
    "bench_self_test_v1_no_vin_readback": self_test_v1,
    "bench_self_test_v2": bench_self_test(Bench()),
    "escape_units": [(sn, dfc) for (sn, dfc, p, f), tb in zip(rows, truth_bad) if tb and p],
    "false_call_units": [(sn, dfc, f) for (sn, dfc, p, f), tb in zip(rows, truth_bad) if (not tb) and not p],
    "repeatability": repeatability(Bench()),
    "wall_clock_s": round(wall, 2),
}
json.dump(summary, open("sim_results.json", "w"), indent=1, default=str)
with open("sim_unit_log.csv", "w") as f:
    f.write("serial,seeded_defect,result,failing_tests\n")
    for sn, dfc, p, fails in rows: f.write(f"{sn},{dfc},{'PASS' if p else 'FAIL'},{'|'.join(fails)}\n")

# ---------------- Plots ----------------
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=150)
ax.hist([v for v, d in zip(vdd, lot) if d.defect == "none"], bins=40, color="#2a6fdb", alpha=.85, label="good units")
ax.hist([v for v, d in zip(vdd, lot) if d.defect == "vdd_trim_high"], bins=10, color="#d9480f", alpha=.9, label="seeded VDD defect")
for x in LIM["VDD"]: ax.axvline(x, color="#333", ls="--", lw=1)
ax.set_xlabel("Measured VDD (V)"); ax.set_ylabel("Units"); ax.set_title(f"VDD rail, {N} simulated DUTs (Cpk {cpk:.2f})"); ax.legend(frameon=False)
plt.tight_layout(); plt.savefig("plot_vdd.png"); plt.close()

names = [k for k in DEFECTS if k != "none"]
# detection % here = flagged / seeded units (some seeded units are marginal but still in spec)
fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=150)
det = [100 * by_defect.get(k, {"flagged": 0, "units": 1})["flagged"] / max(by_defect.get(k, {"units": 1})["units"], 1) for k in names]
ax.barh(names, det, color="#2f9e44"); ax.set_xlim(0, 105); ax.set_xlabel("Detected (%)")
for i, k in enumerate(names): ax.text(det[i] + 1, i, f"{by_defect.get(k, {}).get('flagged', 0)}/{by_defect.get(k, {}).get('units', 0)}", va="center", fontsize=9)
ax.set_title("Detection by seeded defect type"); plt.tight_layout(); plt.savefig("plot_detection.png"); plt.close()

b2, g = Bench(), DUT("T", "none"); tt, temps = [0], [25.0]
for _ in range(60): temps.append(b2.heat(g, 55.0, 2)); tt.append(tt[-1] + 2)
fig, ax = plt.subplots(figsize=(6.4, 3.2), dpi=150)
ax.plot(tt, temps, color="#e8590c"); ax.axhline(55, ls="--", color="#333", lw=1)
ax.set_xlabel("Time (s)"); ax.set_ylabel("DUT temp (C)"); ax.set_title("Heater-pad thermal step (tau 18 s model), 75 s dwell used")
plt.tight_layout(); plt.savefig("plot_thermal.png"); plt.close()
print(json.dumps({k: v for k, v in summary.items() if k not in ("by_defect",)}, indent=1, default=str))
