"""Burn-in / thermal rack: benchtop forced-air chamber with 3 burn-in boards x 10 DIMM slots.
Units mm, Z up, front -Y. Door shown open 95 deg."""
import cadquery as cq
from cadlib import box, cyl, union_all, save

P, C = {}, {}
Z0 = 25  # cabinet sits on leveling feet

# --- feet
P["leveling_feet"] = union_all([cyl(x, y, 0, 40, Z0) for x in (-280, 280) for y in (-210, 210)]
                               + [cyl(x, y, 0, 40, Z0) for x in (340, 410) for y in (-210, 210)])
C["leveling_feet"] = (0.25, 0.25, 0.27)

# --- insulated cabinet: 40 mm double wall, open front
cab = box(-310, -240, Z0, 310, 240, 585).cut(box(-270, -241, 65, 270, 200, 545))
# cable gland through the right wall into the control tower
cab = cab.cut(cyl(268, 0, 480, 30, 44, "X"))
P["cabinet"] = cab
C["cabinet"] = (0.86, 0.87, 0.88)

# --- control tower with controller, SSR heater drive and PSU behind the panel
tower = box(310, -240, Z0, 440, 240, 585)
P["control_tower"] = tower
C["control_tower"] = (0.32, 0.34, 0.38)
P["touch_display"] = box(332, -244, 430, 418, -240, 500)
C["touch_display"] = (0.08, 0.12, 0.22)
# E-stop: red mushroom head on yellow collar, cuts heater and DUT power
P["estop_collar"] = cyl(375, -244, 360, 64, 4, "Y")
C["estop_collar"] = (0.95, 0.8, 0.1)
P["estop_button"] = cyl(375, -266, 360, 40, 22, "Y")
C["estop_button"] = (0.8, 0.08, 0.08)
P["main_switch"] = box(350, -250, 270, 400, -240, 300)
C["main_switch"] = (0.25, 0.25, 0.28)

# door interlock switch: opening the door is meant to cut heater and blower power
P["door_interlock"] = box(280, -252, 300, 300, -240, 330)
C["door_interlock"] = (0.95, 0.8, 0.1)

# --- door (built closed, then swung open about the left hinge line)
door = box(-310, -290, Z0, 310, -240, 585).cut(box(-150, -291, 200, 150, -239, 450))
glass = box(-149, -270, 201, 149, -260, 449)
handle = union_all([box(268, -320, 250, 292, -290, 270), box(268, -320, 380, 292, -290, 400),
                    box(272, -325, 250, 288, -315, 400)])
hinge = union_all([cyl(-314, -244, z, 16, 60) for z in (60, 470)])
for n, s, col in (("door", door, (0.86, 0.87, 0.88)), ("door_window", glass, (0.55, 0.75, 0.88)),
                  ("door_handle", handle, (0.3, 0.3, 0.32))):
    P[n] = s.rotate((-310, -240, 0), (-310, -240, 1), -95)
    C[n] = col

# --- left air plenum: heater rods behind a perforated stainless baffle
baffle = box(-250, -200, 85, -245, 180, 525)
for y in range(-170, 180, 40):
    for z in range(110, 520, 40):
        baffle = baffle.cut(cyl(-251, y, z, 14, 7, "X"))
P["plenum_baffle"] = baffle
C["plenum_baffle"] = (0.72, 0.74, 0.76)
P["heater_rods"] = union_all([cyl(-260, -180, z, 12, 360, "Y") for z in (150, 300, 450)])
C["heater_rods"] = (0.75, 0.38, 0.18)

# --- recirculating blower and exhaust on the roof
P["blower"] = union_all([cyl(-150, 60, 585, 150, 70), cyl(-150, 60, 655, 90, 60)])
C["blower"] = (0.55, 0.57, 0.6)
P["exhaust_vent"] = cyl(200, 150, 585, 50, 40).cut(cyl(200, 150, 585, 38, 40))
C["exhaust_vent"] = (0.55, 0.57, 0.6)

# --- rear backplane that the burn-in boards plug into
P["backplane"] = box(-240, 190, 85, 262, 200, 525)
C["backplane"] = (0.1, 0.4, 0.22)

guides, boards, conns, sockets, dimms = [], [], [], [], []
TIERS = (140, 270, 400)
COLS = (-100, 125)
ROWS = (-165, -100, -35, 30, 95)
for gz in TIERS:
    guides += [box(-245, -200, gz, -230, 180, gz + 6), box(255, -200, gz, 270, 180, gz + 6)]
    bz = gz + 6
    boards.append(box(-240, -200, bz, 262, 170, bz + 2.4))
    conns.append(box(-120, 170, bz - 4, 120, 190, bz + 16))
    for cx in COLS:
        for ry in ROWS:
            s = box(cx - 71, ry - 4.5, bz + 2.4, cx + 71, ry + 4.5, bz + 10.4)
            s = s.cut(box(cx - 67.5, ry - 2.25, bz + 4.4, cx + 67.5, ry + 2.25, bz + 10.5))
            sockets.append(s)
            if gz == TIERS[-1] and cx == COLS[0] and ry == ROWS[0]:
                continue          # one empty slot, for loading in Try it
            dimms.append(box(cx - 66.7, ry - 1.9, bz + 4.4, cx + 66.7, ry + 1.9, bz + 4.4 + 31.25))
P["card_guides"] = union_all(guides); C["card_guides"] = (0.62, 0.63, 0.65)
for i in range(3):
    P[f"burnin_board_{i+1}"] = boards[i]; C[f"burnin_board_{i+1}"] = (0.12, 0.42, 0.24)
    P[f"sockets_{i+1}"] = union_all(sockets[i * 10:(i + 1) * 10]); C[f"sockets_{i+1}"] = (0.16, 0.16, 0.18)
    P[f"modules_{i+1}"] = union_all(dimms[i * 10:min((i + 1) * 10, len(dimms))]); C[f"modules_{i+1}"] = (0.1, 0.33, 0.2)
P["edge_connectors"] = union_all(conns); C["edge_connectors"] = (0.9, 0.88, 0.8)

# --- chamber air thermocouple on the right wall (controller sensor) + independent over-temp sensor
P["air_sensors"] = union_all([cyl(245, -100, 480, 6, 25, "X"),
                              cyl(245, 60, 480, 6, 25, "X")])
C["air_sensors"] = (0.75, 0.75, 0.75)

save("BurnInRack", P, C, "burnin")
