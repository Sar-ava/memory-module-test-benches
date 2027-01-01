"""Signal-integrity fixture: characterization board with a DDR5 DIMM socket, 12 edge-launch SMA ports routed to DQ/DQS test points, TRL calibration coupons, FPGA pattern generator, and a
micropositioner holding an active probe at the module. Units mm, Z up, front -Y."""
from cadlib import box, cyl, union_all, save

P, C = {}, {}
# --- base plate on rubber feet
P["base_plate"] = box(-200, -130, 0, 200, 130, 8, fillet=6)
C["base_plate"] = (0.72, 0.74, 0.77)
P["feet"] = union_all([cyl(x, y, -8, 18, 8) for x in (-185, 185) for y in (-115, 115)])
C["feet"] = (0.2, 0.2, 0.22)
# --- standoffs and characterization board (10-layer, low-loss laminate)
P["standoffs"] = union_all([cyl(x, y, 8, 7, 10) for x in (-155, 75) for y in (-75, 75)])
C["standoffs"] = (0.78, 0.7, 0.4)
BZ = 20.4
P["si_board"] = box(-160, -80, 18, 80, 80, BZ)
C["si_board"] = (0.12, 0.3, 0.55)
# --- DDR5 DIMM socket (288-pin) and the module under test
SX, SY = -40, 15
sock = box(SX - 71, SY - 4.5, BZ, SX + 71, SY + 4.5, BZ + 8)
sock = sock.cut(box(SX - 67.5, SY - 2.25, BZ + 2, SX + 67.5, SY + 2.25, BZ + 8.1))
sock = sock.union(box(SX - 75, SY - 3, BZ, SX - 71, SY + 3, BZ + 14)).union(box(SX + 71, SY - 3, BZ, SX + 75, SY + 3, BZ + 14))
P["dimm_socket"] = sock
C["dimm_socket"] = (0.18, 0.18, 0.2)
mod = box(SX - 66.7, SY - 0.64, BZ + 2, SX + 66.7, SY + 0.64, BZ + 2 + 31.25)
chips = union_all([box(SX - 60 + i * 14.5, SY - 1.6, BZ + 10, SX - 49 + i * 14.5, SY - 0.64, BZ + 24) for i in range(5)]
                  + [box(SX + 12 + i * 14.5, SY - 1.6, BZ + 10, SX + 23 + i * 14.5, SY - 0.64, BZ + 24) for i in range(4)])
P["dut_module"] = mod.union(chips)
C["dut_module"] = (0.1, 0.36, 0.2)
# --- 12 edge-launch SMA ports along the front edge, 11 mm pitch, one per probed DQ/DQS net
smas, traces = [], []
for i in range(12):
    x = -100.5 + i * 11
    smas += [box(x - 4.75, -80, BZ, x + 4.75, -74, BZ + 9.5),          # body clamped on the board edge
             cyl(x, -92, BZ + 4.75, 6.4, 12, "Y")]                       # threaded barrel
    # 50-ohm microstrip, length-matched, straight to the socket pin field (drawn as copper strips)
    traces.append(box(x - 0.55, -74, BZ, x + 0.55, SY - 4.5, BZ + 0.1))
P["sma_ports"] = union_all(smas)
C["sma_ports"] = (0.86, 0.72, 0.32)
P["traces"] = union_all(traces)
C["traces"] = (0.8, 0.5, 0.25)
# --- TRL calibration coupons (thru, line, reflect) with their own SMA pairs, on the right
cou = []
for k, L in enumerate((20, 35, 50)):
    y = 45 + k * 12
    cou += [box(70 - L, y - 0.5, BZ, 70, y + 0.5, BZ + 0.1)]
P["cal_coupons"] = union_all(cou)
C["cal_coupons"] = (0.8, 0.5, 0.25)
P["cal_smas"] = union_all([box(70, 45 + k * 12 - 4.75, BZ, 76, 45 + k * 12 + 4.75, BZ + 9.5) for k in range(3)]
                          + [cyl(76, 45 + k * 12, BZ + 4.75, 6.4, 12, "X") for k in range(3)])
C["cal_smas"] = (0.86, 0.72, 0.32)
# --- pattern generator FPGA, clock, and DUT power stage at the back
P["fpga"] = box(-150, 35, BZ, -115, 70, BZ + 3)
C["fpga"] = (0.22, 0.22, 0.25)
P["vrm_and_power_in"] = union_all([box(-100, 40, BZ, -70, 70, BZ + 8), box(-60, 60, BZ, -30, 78, BZ + 12)])
C["vrm_and_power_in"] = (0.45, 0.45, 0.48)
# --- XYZ micropositioner holding an active probe at the module's DQ test pads
P["positioner_base"] = box(110, -40, 8, 170, 20, 30)
C["positioner_base"] = (0.3, 0.3, 0.33)
P["y_stage"] = box(115, -35, 30, 165, 15, 42)
C["y_stage"] = (0.55, 0.57, 0.6)
P["x_stage"] = box(115, -35, 42, 165, 15, 54)
C["x_stage"] = (0.55, 0.57, 0.6)
P["z_column"] = box(150, -30, 54, 165, -15, 96)
C["z_column"] = (0.3, 0.3, 0.33)
P["probe_arm"] = box(30, -26, 58, 150, -19, 64)
C["probe_arm"] = (0.3, 0.3, 0.33)
P["active_probe"] = union_all([box(12, -30, 40, 30, -15, 64), box(18, -15, 46, 24, SY - 5, 52)])
C["active_probe"] = (0.35, 0.4, 0.46)
P["probe_tip"] = cyl(21, SY - 5, 49, 1.2, 4.0, "Y")
C["probe_tip"] = (0.85, 0.72, 0.32)
# micrometer knobs on the stages
P["micrometers"] = union_all([cyl(165, -10, 36, 12, 18, "X"), cyl(115 - 18, -10, 48, 12, 18, "X"), cyl(157.5, -30 - 18, 78, 12, 18, "Y")])
C["micrometers"] = (0.75, 0.76, 0.78)

save("SIFixture", P, C, "si")
