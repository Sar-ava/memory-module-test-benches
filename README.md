# Memory module test benches (concept designs and simulations)

Five concept test benches for DDR5-style memory modules, each with a CAD model (STEP, opens in SolidWorks, FreeCAD or any CAD tool) and a Python simulation of how the bench would perform.

> **These are concept designs. Nothing here has been built, tested or measured.** Every result comes from a simulation whose inputs are assumptions written at the top of each script. Pass/fail limits, such as the signal-integrity eye mask, are example values chosen for the study, not JEDEC or other standard limits. Have someone qualified review any design before building or using it.

| Bench | What it does | Headline simulated result |
|---|---|---|
| [HILBench](hilbench/) | Hardware-in-the-loop functional test: rails, I2C, SPD CRC, thermal sensors, UVLO, fault injection | 98.9 % of out-of-spec modules flagged (500 units), about 87 s per module; adding a VIN readback let the self-test catch a sagging input |
| [Burn-in rack](burn-in-rack/) | Forced-air chamber, 3 boards × 10 slots, screens early-life failures | About 72 h burn-in cuts first-year field failures from about 2,670 to about 450 ppm |
| [Signal-integrity fixture](signal-integrity-fixture/) | Socketed test board, 12 SMA ports, TRL coupons, probe positioner | Eye height about 132 mV at 6400 MT/s; example mask passes up to 7200, fails at 8000 MT/s |
| [Power-cycling bench](power-cycling-bench/) | 16 slots with per-slot soft-start switches, Weibull wear-out testing | 2 ms soft start holds inrush to about 3.7 A (about 218 A switched hard); B10 about 8,100 cycles |
| [Optical inspection station](optical-inspection-station/) | Gantry camera over a 3-module tray, golden-template defect detection | 85 % of defective modules caught at 1 % false calls; missing 0402 parts only 35 % (open issue) |

## Known open issues

- **Burn-in rack:** a design review flagged issues that are not yet fixed in the model:
  - no independent manual-reset over-temperature cutout or thermal fuse drawn, although the simulation assumes one
  - the roof blower and vent have no openings into the chamber
  - modules are hot at unload, so it needs a cool-down door lock
  - mains current is about 16 A at 120 V
  - each board's 1.25 V feed needs its own fuse
- **Optical inspection:** detection of missing 0402 passives is weak at the binned 0.1 mm/px resolution. A first try at 0.05 mm/px made results worse and needs retuning.
- **Power-cycling bench and optical inspection station:** these have not had a design safety review.

## Layout

Each folder holds:
- `cad_*.py`: the CadQuery model that writes the STEP file
- `*.step`: the assembly
- `sim_*.py`: the simulation
- `*_results.json`: the simulated figures
- `*.png`: the plots

## Running

```bash
pip install cadquery numpy scipy matplotlib
cd burn-in-rack
PYTHONPATH=../common python cad_burnin.py   # writes burnin.step
python sim_burnin.py                         # writes plots and burnin_results.json
```

The HILBench scripts need no `PYTHONPATH`.
