"""Automated optical inspection station: gantry camera with telecentric lens and ring light over a
3-module tray, linear rails, stepper drives, controller box. Units mm, Z up, front -Y."""
import math
from cadlib import box, cyl, union_all, save

P, C = {}, {}
P["base_plate"] = box(-300, -240, 0, 300, 240, 15, fillet=8); C["base_plate"] = (0.35, 0.36, 0.38)
P["feet"] = union_all([cyl(x, y, -10, 30, 10) for x in (-275, 275) for y in (-215, 215)]); C["feet"] = (0.2, 0.2, 0.22)
# Y linear rails on risers
P["y_rails"] = union_all([box(x, -190, 15, x + 20, 190, 35) for x in (-270, 250)]); C["y_rails"] = (0.75, 0.77, 0.8)
# gantry: two uprights on rail carriages and a bridge beam
P["gantry_uprights"] = union_all([box(x, 20, 35, x + 30, 60, 260) for x in (-275, 245)]); C["gantry_uprights"] = (0.82, 0.84, 0.86)
P["bridge_beam"] = box(-245, 20, 220, 245, 60, 260); C["bridge_beam"] = (0.82, 0.84, 0.86)
# X carriage with camera, telecentric lens and ring light
P["x_carriage"] = box(0, 0, 200, 80, 20, 280); C["x_carriage"] = (0.3, 0.32, 0.36)
P["camera"] = box(15, -50, 200, 65, 0, 260); C["camera"] = (0.15, 0.25, 0.45)
P["lens"] = cyl(40, -25, 160, 32, 40); C["lens"] = (0.2, 0.2, 0.22)
ring = cyl(40, -25, 148, 100, 10).cut(cyl(40, -25, 148, 36, 10))
posts = [cyl(40 + 22 * math.cos(a), -25 + 22 * math.sin(a), 158, 4, 42) for a in (0.5, 0.5 + 2.094, 0.5 + 4.189)]
P["ring_light"] = ring; C["ring_light"] = (0.92, 0.92, 0.88)
P["ring_posts"] = union_all(posts); C["ring_posts"] = (0.6, 0.6, 0.62)
# stepper drives
P["y_motors"] = union_all([box(x - 11, 190, 15, x + 31, 232, 57) for x in (-270, 250)]); C["y_motors"] = (0.25, 0.25, 0.28)
P["x_motor"] = box(200, 20, 260, 242, 62, 302); C["x_motor"] = (0.25, 0.25, 0.28)
# inspection tray: three pockets for modules, with datum pins
tray = box(-90, -80, 15, 90, 40, 27)
pins = []
for yc in (-60, -20, 20):
    tray = tray.cut(box(-67.75, yc - 16.5, 25, 67.75, yc + 16.5, 27.1))
    pins += [cyl(-80, yc, 27, 3, 5), cyl(80, yc, 27, 3, 5)]
P["tray"] = tray; C["tray"] = (0.15, 0.15, 0.17)
P["datum_pins"] = union_all(pins); C["datum_pins"] = (0.75, 0.76, 0.78)
mods = []
for yc in (-20, 20):   # front pocket left empty for loading
    mods.append(box(-66.7, yc - 15.6, 25, 66.7, yc + 15.6, 26.3))
    mods += [box(-60 + i * 14.5, yc - 6, 26.3, -49 + i * 14.5, yc + 8, 27.3) for i in range(9)]
P["modules"] = union_all(mods); C["modules"] = (0.1, 0.36, 0.2)
# controller box: vision PC, motion and lighting drivers
P["controller"] = box(-200, 120, 15, -60, 220, 95); C["controller"] = (0.55, 0.57, 0.6)
# E-stop at the operator's front-right corner: stops the gantry drives
P["estop_box"] = box(235, -235, 15, 285, -195, 60); C["estop_box"] = (0.95, 0.8, 0.1)
P["estop_button"] = cyl(260, -215, 60, 34, 16); C["estop_button"] = (0.8, 0.08, 0.08)
save("AOIStation", P, C, "aoi")
