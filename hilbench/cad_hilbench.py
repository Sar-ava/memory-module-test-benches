"""HILBench mechanical model (CadQuery). Units: mm.
Base plate with DUT nest (alignment pins), hinged pogo clamp bar, controller bay
(Raspberry Pi 4 + RP2040 I/O board), fault-injection relay board, power/sense board,
fan + heater pad mount, cable pass-throughs and rubber feet.
Exports STEP (full assembly) and STL, plus a parts list with dimensions.
"""
import cadquery as cq, json

PLATE = (320, 220, 6)          # 6 mm aluminium base plate
parts = {}

def box(l, w, h, x, y, z=0, fillet=0):
    b = cq.Workplane("XY").box(l, w, h, centered=(True, True, False))
    if fillet:
        b = b.edges("|Z").fillet(fillet)
    return b.translate((x, y, z))

# --- base plate with cable pass-throughs and M3 mounting holes
base = (cq.Workplane("XY").box(*PLATE, centered=(True, True, False))
        .edges("|Z").fillet(8)
        .faces(">Z").workplane()
        .pushPoints([(-150, -100), (150, -100), (-150, 100), (150, 100)]).hole(4)
        .faces(">Z").workplane().center(0, 95).slot2D(60, 10).cutThruAll())
parts["base_plate"] = base

T = PLATE[2]
# --- DUT nest: raised pocket that holds a 133.35 x 31.25 mm DIMM-form-factor DUT
nest = box(150, 48, 10, -60, -40, T, fillet=3)
nest = nest.cut(box(134.5, 32.4, 6, -60, -40, T + 4))          # DUT pocket
nest = nest.cut(box(100, 8, 10, -60, -40, T))                   # finger access slot
for px in (-60 - 70, -60 + 70):                                 # alignment pins
    nest = nest.union(cq.Workplane("XY").circle(1.5).extrude(8).translate((px, -40, T + 10)))
parts["dut_nest"] = nest

# --- pogo clamp bar on two hinge blocks
hinge_l = box(12, 14, 24, -140, -8, T); hinge_r = box(12, 14, 24, 20, -8, T)
bar = box(150, 16, 8, -60, -40, T + 18, fillet=2)
for i in range(12):                                             # 12 pogo pins (Ø1.0)
    bar = bar.cut(cq.Workplane("XY").circle(0.6).extrude(8).translate((-60 - 55 + i * 10, -40, T + 18)))
arm_l = box(12, 19, 8, -140, -23.5, T + 18); arm_r = box(12, 19, 8, 20, -23.5, T + 18)   # arms join bar to hinges
parts["clamp_bar"] = bar.union(arm_l).union(arm_r).union(hinge_l).union(hinge_r)

# --- controller bay: Raspberry Pi 4 (85x56) on 5 mm standoffs + RP2040 I/O board (51x21)
def pcb_on_standoffs(l, w, x, y, holes, color_z=5):
    pcb = box(l, w, 1.6, x, y, T + color_z)
    so = cq.Workplane("XY")
    for hx, hy in holes:
        so = so.union(cq.Workplane("XY").circle(2.5).extrude(color_z).translate((x + hx, y + hy, T)))
    return pcb, so
rpi, rpi_so = pcb_on_standoffs(85, 56, 95, 55, [(-39, -24.5), (19, -24.5), (-39, 24.5), (19, 24.5)])
pico, pico_so = pcb_on_standoffs(51, 21, 95, 0, [(-23.5, -5.7), (23.5, -5.7), (-23.5, 5.7), (23.5, 5.7)])
parts["raspberry_pi4"] = rpi.union(rpi_so)
parts["rp2040_io"] = pico.union(pico_so)

# --- fault-injection board: 8-channel relay/MOSFET matrix (100x60)
fib, fib_so = pcb_on_standoffs(100, 60, 95, -70, [(-45, -25), (45, -25), (-45, 25), (45, 25)])
relays = cq.Workplane("XY")
for i in range(8):
    relays = relays.union(box(10, 15, 12, 95 - 42 + i * 12, -70, T + 6.6))
parts["fault_injection_board"] = fib.union(fib_so).union(relays)

# --- power & sense board: INA226 x4 on rails, programmable buck (70x50)
psb, psb_so = pcb_on_standoffs(70, 50, -60, 50, [(-30, -20), (30, -20), (-30, 20), (30, 20)])
parts["power_sense_board"] = psb.union(psb_so)

# --- thermal module: 40 mm fan on bracket + 30x30 heater pad under DUT nest end
fan_bracket = box(4, 44, 48, -142, 50, T)
fan = box(10, 40, 40, -134, 50, T + 4).cut(
    cq.Workplane("YZ").circle(18).extrude(10).translate((-139, 50, T + 24)))
parts["fan_40mm"] = fan.union(fan_bracket)
parts["heater_pad"] = box(30, 30, 1.5, -10, -40, T + 4)

# --- rubber feet
feet = cq.Workplane("XY")
for fx, fy in [(-145, -95), (145, -95), (-145, 95), (145, 95)]:
    feet = feet.union(cq.Workplane("XY").circle(7).extrude(-8).translate((fx, fy, 0)))
parts["feet"] = feet

colors = {"base_plate": (0.75, 0.77, 0.8), "dut_nest": (0.15, 0.15, 0.17), "clamp_bar": (0.85, 0.45, 0.1),
          "raspberry_pi4": (0.1, 0.55, 0.2), "rp2040_io": (0.1, 0.45, 0.2), "fault_injection_board": (0.1, 0.3, 0.6),
          "power_sense_board": (0.55, 0.1, 0.15), "fan_40mm": (0.2, 0.2, 0.2), "heater_pad": (0.9, 0.3, 0.1),
          "feet": (0.05, 0.05, 0.05)}
asm = cq.Assembly(name="HILBench")
for n, p in parts.items():
    asm.add(p, name=n, color=cq.Color(*colors[n]))
asm.save("HILBench_assembly.step")

compound = cq.Workplane("XY")
for p in parts.values():
    compound = compound.union(p)
cq.exporters.export(compound, "HILBench_assembly.stl", tolerance=0.2)
for n, p in parts.items():
    cq.exporters.export(p, f"part_{n}.stl", tolerance=0.2)

bom = {}
for n, p in parts.items():
    bb = p.val().BoundingBox()
    bom[n] = {"size_mm": [round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
              "volume_cm3": round(p.val().Volume() / 1000, 1)}
bb = compound.val().BoundingBox()
bom["_overall"] = {"size_mm": [round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)]}
json.dump(bom, open("cad_parts.json", "w"), indent=1)
print(json.dumps(bom["_overall"]), len(parts), "parts")
