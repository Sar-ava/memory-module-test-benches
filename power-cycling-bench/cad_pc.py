"""Power-cycling stress bench: 16 DIMM slots, each behind its own soft-start load switch and
current/voltage sense, fed from a 12 V supply through a VRM bus; controller + DAQ; fan wall;
aluminium extrusion frame with an E-stop. One slot is left empty for loading. Units mm."""
from cadlib import box, cyl, union_all, save

P, C = {}, {}
P["base_plate"] = box(-250, -175, 0, 250, 175, 6, fillet=6); C["base_plate"] = (0.72, 0.74, 0.77)
P["feet"] = union_all([cyl(x, y, -10, 24, 10) for x in (-230, 230) for y in (-155, 155)]); C["feet"] = (0.2, 0.2, 0.22)
# extrusion frame: corner posts + top rails
posts = [box(x, y, 6, x + 20, y + 20, 300) for x in (-250, 230) for y in (-175, 155)]
rails = [box(-230, y, 280, 230, y + 20, 300) for y in (-175, 155)] + [box(x, -155, 280, x + 20, 155, 300) for x in (-250, 230)]
P["frame"] = union_all(posts + rails); C["frame"] = (0.78, 0.8, 0.82)
# DUT mainboard on standoffs
P["standoffs"] = union_all([cyl(x, y, 6, 7, 10) for x in (-195, 145) for y in (-135, 55)]); C["standoffs"] = (0.78, 0.7, 0.4)
BZ = 18.4
P["dut_mainboard"] = box(-205, -145, 16, 155, 65, BZ); C["dut_mainboard"] = (0.1, 0.38, 0.24)
socks, mods, sw = [], [], []
for i in range(16):
    x = -190 + i * 20
    s = box(x - 4.5, -121, BZ, x + 4.5, 21, BZ + 8).cut(box(x - 2.25, -117.5, BZ + 2, x + 2.25, 17.5, BZ + 8.1))
    socks.append(s)
    if i != 0:   # slot 1 left empty for loading
        mods.append(box(x - 1.5, -116.7, BZ + 2, x + 1.5, 16.7, BZ + 2 + 31.25))
    # soft-start MOSFET load switch + shunt amplifier per slot
    sw += [box(x - 4, -138, BZ, x + 4, -130, BZ + 2), box(x - 3, -128, BZ, x + 3, -124, BZ + 1.2)]
P["dimm_sockets"] = union_all(socks); C["dimm_sockets"] = (0.18, 0.18, 0.2)
P["modules"] = union_all(mods); C["modules"] = (0.1, 0.33, 0.2)
P["load_switches"] = union_all(sw); C["load_switches"] = (0.25, 0.25, 0.28)
# 12 V copper bus bar feeding the per-slot switches, with a fuse holder per group of 4
P["bus_bar"] = box(-200, 36, BZ, 150, 44, BZ + 5); C["bus_bar"] = (0.8, 0.5, 0.25)
P["fuses"] = union_all([box(-200 + k * 90, 48, BZ, -180 + k * 90, 58, BZ + 10) for k in range(4)]); C["fuses"] = (0.9, 0.85, 0.2)
# bought 12 V / 600 W enclosed supply, controller and DAQ at the back
P["psu_12v"] = box(-200, 80, 6, 0, 150, 70); C["psu_12v"] = (0.75, 0.76, 0.78)
P["ctrl_standoffs"] = union_all([cyl(x, y, 6, 6, 8) for x in (35, 125) for y in (90, 150)]); C["ctrl_standoffs"] = (0.78, 0.7, 0.4)
P["controller_daq"] = box(25, 80, 14, 135, 160, 15.6); C["controller_daq"] = (0.12, 0.45, 0.22)
P["daq_chips"] = union_all([box(40, 95, 15.6, 70, 125, 18), box(85, 100, 15.6, 100, 115, 17.5), box(105, 130, 15.6, 130, 150, 28)])
C["daq_chips"] = (0.22, 0.22, 0.25)
# fan wall on the right: three 80 mm fans pulling air across the modules
fw = box(196, -150, 6, 200, 150, 110)
fans = []
for y in (-100, 0, 100):
    fw = fw.cut(cyl(195, y, 56, 76, 6, "X"))
    fans.append(box(200, y - 40, 16, 225, y + 40, 96).cut(cyl(199, y, 56, 76, 27, "X")).union(cyl(200, y, 56, 30, 25, "X")))
P["fan_bracket"] = fw; C["fan_bracket"] = (0.6, 0.62, 0.65)
P["fans"] = union_all(fans); C["fans"] = (0.3, 0.3, 0.33)
# front operator panel on the frame rail: E-stop and status lights
P["panel"] = box(-120, -183, 240, 120, -175, 300); C["panel"] = (0.3, 0.32, 0.36)
P["estop_collar"] = cyl(80, -187, 270, 50, 4, "Y"); C["estop_collar"] = (0.95, 0.8, 0.1)
P["estop_button"] = cyl(80, -207, 270, 32, 20, "Y"); C["estop_button"] = (0.8, 0.08, 0.08)
P["status_leds"] = union_all([cyl(-90 + k * 18, -186, 270, 9, 3, "Y") for k in range(6)]); C["status_leds"] = (0.2, 0.8, 0.3)
save("PowerCyclingBench", P, C, "pc")
