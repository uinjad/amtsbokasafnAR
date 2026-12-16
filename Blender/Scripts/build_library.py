"""Build the city library at Brekkugata 17 from its specification.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P build_library.py \
        -- --spec <spec.json> --out <library.blend> [--force]

An existing file is never overwritten by default. --force rebuilds it, including any
manual edits made in it, and only if it carries this generator's marker.

The specification uses plan coordinates (x north, y east, z = levels on the drawings).
In the file the east facade faces -Y, north is +X and the ground is just above z = 0.
Parts of 1968, of the 2004 extension and of the site are separate collections. REC_
objects have positions, sizes or divisions that the drawings do not show.

Two collections can be exported: `Export` is the whole building (brekkugata-17-2004),
`Export_1968` the building before the extension (brekkugata-17). Both have the same origin
and contain the same objects of Old_1968, so that the site can switch between them. Parts
of 1968 only are in State_1968, which is hidden in the viewport.
"""

import argparse
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

MARKER, MARKER_VALUE = "liblib_generated", "build_library.py"
GROUPS = ("Old_1968", "Extension_2004", "Site", "State_1968")
OLD, NEW, SITE, STATE = range(4)
EXPORT, EXPORT_1968 = "Export", "Export_1968"
SHARED_SITE = ("Site_Lawn", "REC_Site_Bollards", "REC_Site_Flagpole")  # in both states
REPLACED_1968 = ("Roof_Old",)  # the state of 1968 has its own version
ATTRIBUTE = "Finish"
GRID, SITE_GRID = 0.9, 3.0  # longest distance between two shading samples, metres
RAYS, REACH = 32, 2.2
TOLERANCE = 0.02

# name: (linear colour, roughness, metallic). Estimated by eye from photos of 1969-2020s.
MATERIALS = {
    "Lib_White": ((0.78, 0.78, 0.77), 0.75, 0.0),
    "Lib_Concrete": ((0.36, 0.35, 0.33), 0.85, 0.0),
    "Lib_Glass": ((0.050, 0.088, 0.112), 0.06, 0.0),  # opaque: there is no interior
    "Lib_Frame": ((0.055, 0.058, 0.062), 0.45, 0.3),
    "Lib_Roof": ((0.17, 0.17, 0.165), 0.95, 0.0),
    "Lib_Paving": ((0.27, 0.255, 0.235), 0.92, 0.0),
    "Lib_Grass": ((0.115, 0.165, 0.050), 0.97, 0.0),
    "Lib_Wood": ((0.125, 0.052, 0.025), 0.55, 0.0),  # extension only
    "Lib_Gravel": ((0.25, 0.135, 0.085), 0.95, 0.0),  # roof of the old building only
}
WHITE, CONCRETE, GLASS, FRAME, ROOF, PAVING, GRASS, WOOD, GRAVEL = MATERIALS


def noise(low, high, *key):
    """Random value that depends only on its key, so it is the same in both states."""
    return random.Random(" ".join(f"{k:.2f}" for k in key)).uniform(low, high)


class Part:
    """One object: closed solids in plan coordinates."""

    def __init__(self, group, name):
        self.group, self.name = group, name
        self.vertices, self.faces, self.materials = [], [], []
        self.slots, self.tints = [], []
        self.cuts = None  # (positions on x, on y, on z, filter of the faces by their centre)
        self.tone = None  # extra tint: (material, point, centre of the face) -> factor

    def solid(self, points, faces, mat, tint=1.0):
        if mat not in self.materials:
            self.materials.append(mat)
        base = len(self.vertices)
        self.vertices += points
        self.faces += [tuple(base + i for i in f) for f in faces]
        self.slots += [self.materials.index(mat)] * len(faces)
        self.tints += [tint] * len(faces)

    def rings(self, stations, mat, tint=1.0):
        """Closed solid through outlines with the same number of points."""
        n, last = len(stations[0]), len(stations[0]) * (len(stations) - 1)
        points = [p for ring in stations for p in ring]
        faces = [tuple(range(n)), tuple(range(last, last + n))]
        for s in range(0, last, n):
            faces += [(s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i) for i in range(n)]
        self.solid(points, faces, mat, tint)

    def prism(self, polygon, z0, z1, mat, tint=1.0):
        self.rings([[(x, y, z) for x, y in polygon] for z in (z0, z1)], mat, tint)

    def box(self, x0, x1, y0, y1, z0, z1, mat, tint=1.0):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mat, tint)


class Facade:
    """A wall plane: u runs along it, d > 0 points outwards."""

    def __init__(self, side, at):
        self.along_x = side in "EW"
        self.sign = 1 if side in "EN" else -1
        self.at = at

    def box(self, part, u0, u1, d0, d1, z0, z1, mat, tint=1.0):
        a, b = self.at + self.sign * d0, self.at + self.sign * d1
        if self.along_x:
            part.box(u0, u1, a, b, z0, z1, mat, tint)
        else:
            part.box(a, b, u0, u1, z0, z1, mat, tint)

    def wall(self, part, u0, u1, z0, z1, openings, mat, thick=0.35):
        """Wall with rectangular openings (u0, u1, z0, z1)."""
        us = sorted({u0, u1, *(min(max(o[i], u0), u1) for o in openings for i in (0, 1))})
        zs = sorted({z0, z1, *(min(max(o[i], z0), z1) for o in openings for i in (2, 3))})
        for a, b in zip(us, us[1:]):
            start = None
            for c, d in zip(zs, zs[1:]):
                hole = any(o[0] < (a + b) / 2 < o[1] and o[2] < (c + d) / 2 < o[3]
                           for o in openings)
                if not hole and start is None:
                    start = c
                if hole and start is not None:
                    self.box(part, a, b, -thick, 0, start, c, mat)
                    start = None
            if start is not None:
                self.box(part, a, b, -thick, 0, start, z1, mat)

    def glazing(self, part, u0, u1, z0, z1, mullions=(), transoms=(), depth=0.0, bar=0.06,
                edge=True, frame=FRAME):
        """Panes and bars; `depth` is the glass plane behind the facade."""
        us = [u0, *[m for m in mullions if u0 < m < u1], u1]
        zs = [z0, *[t for t in transoms if z0 < t < z1], z1]
        tones = random.Random(f"{part.name}{u0:.2f}{z0:.2f}")
        for a, b in zip(us, us[1:]):
            for c, d in zip(zs, zs[1:]):
                self.box(part, a, b, -depth - 0.05, -depth, c, d, GLASS, tones.uniform(0.65, 1.0))
        for u in us if edge else us[1:-1]:
            a = min(max(u - bar / 2, u0), u1 - bar)
            self.box(part, a, a + bar, -depth - 0.04, -depth + 0.05, z0, z1, frame)
        for z in zs if edge else zs[1:-1]:
            c = min(max(z - bar / 2, z0), z1 - bar)
            self.box(part, u0, u1, -depth - 0.04, -depth + 0.04, c, c + bar, frame)


def offset(polygon, d):
    """Grow an axis-parallel polygon by d."""
    out, n = [], len(polygon)
    edges = [(polygon[i], polygon[(i + 1) % n]) for i in range(n)]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges)
    side = d if area > 0 else -d
    for i, (x, y) in enumerate(polygon):
        for a, b in (edges[i - 1], edges[i]):
            length = math.dist(a, b)
            x += side * (b[1] - a[1]) / length
            y -= side * (b[0] - a[0]) / length
        out.append((x, y))
    return out


class Library:
    def __init__(self, spec):
        self.s, self.parts = spec, []
        self.low = spec["ground"] - 0.10
        self.block, self.z = spec["block"], spec["levels"]
        self.east = Facade("E", self.block["width"])
        self.west = Facade("W", 0.0)

    def part(self, group, name):
        self.parts.append(Part(GROUPS[group], name))
        return self.parts[-1]

    def build(self):
        self.roofs()
        self.old_block()
        self.old_hall()
        self.new_block()
        self.new_hall()
        self.vestibule()
        self.tower()
        self.passage()
        self.annexes()
        self.site()
        self.front()
        self.state_1968()
        return self.parts

    def roofs(self):
        b, o, n, z = self.block, self.s["old_hall"], self.s["new_hall"], self.z
        left, right = o["x0"] - 0.22, o["x0"] + (o["fins"] - 1) * o["pitch"] + 0.22
        front = o["glass_y"] + o["fin_depth"] + 0.03
        end, w = b["old_end"], b["width"]
        x0, x1, y1 = n["x0"], n["x0"] + n["width"], w + n["depth"]
        outlines = {
            OLD: [(0, 0), (end, 0), (end, w), (right, w), (right, front), (left, front),
                  (left, w), (0, w)],
            NEW: [(end, 0), (b["length"], 0), (b["length"], w), (x1, w), (x1, y1), (x0, y1),
                  (x0, w), (end, w)]}
        outlines[STATE] = outlines[OLD]
        for group, outline in outlines.items():
            part = self.part(group, {OLD: "Roof_Old", NEW: "Roof_New", STATE: "Roof_1968"}[group])
            for grow, z0, z1, mat in ((0.04, z["beam_bottom"], z["beam_top"], WHITE),
                                      (-0.02, z["beam_top"], z["ledge"], WHITE),
                                      (-0.27, z["ledge"], z["top"] - 0.01, WHITE),
                                      (-0.42, z["top"] - 0.2, z["top"],
                                       GRAVEL if group == STATE else ROOF)):
                # The two roofs meet at the joint: no step there.
                ring = [(end if p[0] == end and group != STATE else x, y)
                        for (x, y), p in zip(offset(outline, grow), outline)]
                part.prism(ring, z0, z1, mat)
        part, top = self.part(OLD, "Skylights"), z["top"]
        for x, y in o["skylights"]:
            part.box(x - 0.6, x + 0.6, y - 0.6, y + 0.6, top - 0.05, top + 0.20, WHITE)
            stations = []
            for angle in (0, 20, 40, 60, 78):
                r, h = (0.52 * math.cos(math.radians(angle)), 0.28 * math.sin(math.radians(angle)))
                stations.append([(x + sx * r, y + sy * r, top + 0.19 + h)
                                 for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
            part.rings(stations, GLASS)

    def old_block(self):
        b, w, top = self.block, self.s["west_windows"], self.z["beam_bottom"]
        end, leave, door = b["old_end"], w["exit"], self.s["south_door"]
        holes = [(*u, *z) for u in w["old_bays"] for z in w["rec_old_z"]]
        exit_hole = (*leave["x"], *leave["rec_z"])
        walls = self.part(OLD, "Walls_Old_Block")
        south = Facade("S", 0.0)
        self.west.wall(walls, 0, end, self.low, top, [*holes, exit_hole], WHITE)
        south.wall(walls, 0.35, b["width"], self.low, top, [(*door, 12.85, 14.95)], WHITE)
        self.east.wall(walls, 0.35, end, self.low, top, [], WHITE, 0.3)
        glass = self.part(OLD, "REC_Windows_West_Old")  # heights are assumptions
        for hole in holes:
            self.west.glazing(glass, *hole, [(hole[0] + hole[1]) / 2], depth=0.16)
        middle, half = sum(leave["x"]) / 2, leave["door"] / 2
        self.west.glazing(glass, *exit_hole, [middle - half, middle, middle + half], depth=0.16)
        south.box(self.part(OLD, "Door_South"), *door, -0.2, -0.14, 12.85, 14.95, FRAME)

    def old_hall(self):
        o, width = self.s["old_hall"], self.block["width"]
        top, floor, batter = self.z["beam_bottom"], self.z["floor_1"], o["batter"]
        fins = [o["x0"] + i * o["pitch"] for i in range(o["fins"])]
        x0, x1, y1, half = fins[0], fins[-1], o["glass_y"], o["fin_width"] / 2
        east = Facade("E", y1)
        sides = ((east, x0, x1, fins), (Facade("S", x0), width, y1, [*o["side_fins"], y1]),
                 (Facade("N", x1), width, y1, [*o["side_fins"], y1]))
        glass = self.part(OLD, "Glazing_Old_Hall")
        ribs = self.part(OLD, "Fins_Old_Hall")
        bands = self.part(OLD, "Bands_Old_Hall")
        vents = self.part(OLD, "Vents_Old_Hall")
        (a, b), door_top, vent = o["opening"], o["door_top"], o["vent"]
        for facade, u0, u1, spots in sides:
            edges = sorted({u0, *spots, u1})
            for c, d in zip(edges, edges[1:]):
                middle = (c + d) / 2
                low = floor if facade is east and a < middle < b else batter["z_glass"] - 0.02
                levels = [low, *o["slab"], *o["band"], top]
                if low == floor and abs(middle - (a + b) / 2) < 0.2:  # the bay of the door
                    levels[1:1] = [door_top, door_top + 0.10]
                for z0, z1 in zip(levels[::2], levels[1::2]):
                    facade.box(glass, c, d, -0.07, -0.02, z0, z1, GLASS,
                               noise(0.65, 1.0, u0, middle, z0))
                for z0, z1 in zip(levels[1::2], levels[2::2]):
                    facade.box(bands, c, d, -0.10, 0.05, z0, z1, WHITE)
                if d - c > 0.8:
                    facade.box(vents, c + 0.28, d - 0.28, 0.0, 0.062, *vent, FRAME)
                if low == floor:
                    facade.box(bands, c, d, -0.10, 0.05, self.low, floor + 0.06, WHITE)
            for u in spots:
                u = min(max(u, u0 + half), u1 - half)
                facade.box(ribs, u - half, u + half, -0.03, o["fin_depth"], floor, top, WHITE)

        text, bay = self.part(NEW, "Lettering"), o["pitch"]
        for i, letter in enumerate(o["lettering"]["text"]):
            self.letter(text, letter, x0 + (i + 0.5) * bay, y1 - 0.025, o["lettering"])

        # Sloping wall around the ground floor, open at the main entrance of 1968.
        profile = [(0.0, self.low), (batter["bottom"], self.low),
                   (batter["top"], batter["z_top"]), (0.0, batter["z_glass"])]

        def ring(x, y, nx, ny):
            return [(x + d * nx, y + d * ny, h) for d, h in profile]

        wall, (a, b) = self.part(OLD, "Sloping_Wall_Old_Hall"), o["opening"]
        wall.rings([ring(x0, width, -1, 0), ring(x0, y1, -1, 1), ring(a, y1, 0, 1)], CONCRETE)
        wall.rings([ring(b, y1, 0, 1), ring(x1, y1, 1, 1), ring(x1, width, 1, 0)], CONCRETE)
        self.exposed_pebbles(wall, x0, x1, width, y1, batter)

        doors = self.part(OLD, "Door_Old_Hall")
        middle, half, head = (a + b) / 2, o["door_width"] / 2, door_top
        for u0, u1 in ((middle - half, middle), (middle, middle + half)):
            for bar in ((u0, u0 + 0.09, floor, head), (u1 - 0.09, u1, floor, head),
                        (u0, u1, floor, floor + 0.2), (u0, u1, head - 0.10, head)):
                east.box(doors, *bar[:2], -0.02, 0.06, *bar[2:], FRAME)

    def exposed_pebbles(self, wall, x0, x1, width, y1, batter):
        """Dark pebble concrete cast in square fields: only colours, the surface is flat."""
        o, ground = self.s["old_hall"], self.s["ground"]
        field, rows, groove, fine = o["pitch"] / 3, o["plinth_rows"], 0.013, 4
        high = (batter["z_top"] - ground) / rows
        spots = []
        for start, step, count in ((x0, field, 50), (width, field, 16), (ground, high, rows)):
            lines = [start + i * step for i in range(-1, count + 1)]
            spots.append(sorted([x + s * groove for x in lines for s in (-1, 1)]
                                + [x + k * step / fine for x in lines for k in range(1, fine)]))

        def outside(p):
            return p[1] > y1 + 0.3 or p[0] < x0 - 0.3 or p[0] > x1 + 0.3

        def tone(_, point, centre):
            along = (centre[1] - width) if centre[1] < y1 + 0.3 else (centre[0] - x0)
            for value, step in ((along, field), (centre[2] - ground, high)):
                if abs(value - step * round(value / step)) < groove:
                    return 0.06
            return noise(0.12, 0.25, *point)

        wall.cuts, wall.tone = (*spots, outside), tone

    def letter_b(self, part, x, y, size):
        high, z, pen = size["height"], size["base"], 0.165
        left = x - 0.31

        def plate(outline):
            part.rings([[(left + u, y + d, z + v) for u, v in outline] for d in (-0.008, 0.008)],
                       WHITE)

        plate([(0, 0), (pen, 0), (pen, high), (0, high)])
        for low, top, reach in ((0, 0.565 * high, 0.60), (0.565 * high - pen * 0.85, high, 0.56)):
            outer, inner = [], []
            middle, half = (low + top) / 2, (top - low) / 2
            for k in range(13):
                c, s = math.cos(math.pi * (k / 12 - 0.5)), math.sin(math.pi * (k / 12 - 0.5))
                outer.append((reach - half + half * c, middle + half * s))
                inner.append((reach - half + (half - pen) * c, middle + (half - 0.85 * pen) * s))
            plate([(0.1, low), *outer, (0.1, top), (0.1, top - 0.85 * pen), *inner[::-1],
                   (0.1, low + 0.85 * pen)])

    def letter(self, part, letter, x, y, size):
        """White letter on the glass, from the font that is built in Blender."""
        if letter == "B":  # its thicker font outline crosses itself
            self.letter_b(part, x, y, size)
            return
        curve = bpy.data.curves.new("letter", "FONT")
        curve.body, curve.align_x, curve.resolution_u = letter, "CENTER", 4
        curve.size, curve.offset = size["height"] / 0.74, 0.018
        curve.extrude = 0.008
        obj = bpy.data.objects.new("letter", curve)
        mesh = obj.to_mesh()
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.verts.index_update()
        points = [(x + v.co.x, y + v.co.z, size["base"] + v.co.y) for v in bm.verts]
        part.solid(points, [tuple(v.index for v in f.verts) for f in bm.faces], WHITE)
        bm.free()
        obj.to_mesh_clear()
        bpy.data.objects.remove(obj)
        bpy.data.curves.remove(curve)

    def new_block(self):
        b, top, floor = self.block, self.z["beam_bottom"], self.z["floor_1"]
        c, w, n = self.s["connector_west"], self.s["west_windows"], self.s["north_windows"]
        v, end, length = self.s["vestibule"], b["old_end"], b["length"]
        walls = self.part(NEW, "Walls_New_Block")
        main = (*c["glass_x"], floor, c["glass_top"])
        strip = (c["glass_x"][0] + 0.1, c["glass_x"][1], *c["strip"])
        windows = [(*u, *z) for u in w["new"] for z in w["rec_new_z"]]
        self.west.wall(walls, end, length, self.low, top, [main, strip, *windows], WHITE)
        north = Facade("N", length)
        north_windows = [(*u, *z) for u in n["y"] for z in n["rec_z"]]
        north.wall(walls, 0.35, b["width"] - 0.35, self.low, top, north_windows, WHITE)
        half, x = v["width"] / 2, v["centre_x"]
        entrance = (x - half, x + half, self.low, v["top"])
        door = (*self.s["kitchen_door"], 12.85, 14.95)
        self.east.wall(walls, end, length, self.low, top,
                       [entrance, door, *self.s["east_windows"]], WHITE)

        glass = self.part(NEW, "Glazing_West_Connector")
        self.west.glazing(glass, *main, c["mullions"], c["transoms"], depth=0.12)
        self.west.glazing(glass, *strip, [strip[0] + 1.22 * i for i in range(1, 6)], depth=0.15)
        for pier in c["piers"]:
            half = c["pier_width"] / 2
            self.west.box(walls, pier - half, pier + half, -0.35, 0.0, self.low, c["glass_top"],
                          WHITE)
        glass = self.part(NEW, "REC_Windows_New_Block")  # heights are assumptions
        for hole in windows:
            self.west.glazing(glass, *hole, [(hole[0] + hole[1]) / 2], depth=0.15)
        for hole in north_windows:
            north.glazing(glass, *hole, depth=0.15)
        glass = self.part(NEW, "Glazing_East_New_Block")
        for hole in self.s["east_windows"]:
            self.east.glazing(glass, *hole, depth=0.15, bar=0.045)
        self.east.box(glass, *door[:2], -0.2, -0.14, *door[2:], FRAME)

    def new_hall(self):
        n, width, top = self.s["new_hall"], self.block["width"], self.z["beam_bottom"]
        floor, half, y1 = self.z["floor_1"], n["column"] / 2, width + n["depth"]
        columns = self.part(NEW, "Columns_New_Hall")
        spots = [(x, y1 - half) for x in n["column_x"]]
        spots += [(x, y) for x in (n["column_x"][0], n["column_x"][-1]) for y in n["column_y"]]
        for x, y in spots:
            columns.box(x - half, x + half, y - half, y + half, self.low, top, WHITE)
        glass, (a, b), end = self.part(NEW, "Glazing_New_Hall"), n["glass_x"], n["glass_y"]
        front, south, north = Facade("E", end), Facade("S", a), Facade("N", b)
        front.glazing(glass, a, b, floor, top, n["mullions_x"], n["transoms"],
                      frame=WOOD)
        corners = [(front, a, n["mullions_x"][0]), (front, n["mullions_x"][-1], b)]
        for facade in (south, north):
            facade.glazing(glass, width, end, floor, top, n["mullions_y"], n["transoms"],
                           frame=WOOD)
            corners.append((facade, n["mullions_y"][-1], end))
        for facade, u0, u1 in corners:
            for z in n["corner_transoms"]:
                facade.box(glass, u0, u1, -0.04, 0.04, z - 0.03, z + 0.03, WOOD)
        base = self.part(NEW, "Base_New_Hall")
        base.box(a - 0.07, b + 0.07, width, end + 0.07, self.low, floor + 0.01, CONCRETE)
        door, (u0, u1) = self.part(NEW, "REC_Door_New_Hall"), n["door_y"]
        for u in (u0, (u0 + u1) / 2 - 0.04, u1 - 0.08):
            north.box(door, u, u + 0.08, -0.03, 0.065, floor, 14.95, FRAME)
        north.box(door, u0, u1, -0.03, 0.065, 14.87, 14.95, FRAME)

    def vestibule(self):
        v, width, floor = self.s["vestibule"], self.block["width"], self.z["floor_1"]
        back, front = width - 0.6, width + v["projection"]
        x, half, top, step = v["centre_x"], v["width"] / 2, v["top"], v["step"]
        part = self.part(NEW, "Vestibule")
        for k in range(v["steps"]):  # stepped portal, every frame one step further back
            side, end, low = half - k * step, front - k * step, top - (k + 1) * step
            part.box(x - side, x - side + step, back, end, self.low, low, WHITE)
            part.box(x + side - step, x + side, back, end, self.low, low, WHITE)
            part.box(x - side, x + side, back, end, low, low + step, WHITE)
        recess = v["steps"] * step
        inner = half - recess
        part.box(x - half - 0.05, x + half + 0.05, front - 0.10, front + 0.05, top - 0.05,
                 top + 0.03, WHITE)
        glass, door = self.part(NEW, "Entrance_Glazing"), Facade("E", front - recess)
        door.glazing(glass, x - inner, x + inner, v["door_top"], top - recess, frame=WHITE)
        door.glazing(glass, x - inner, x + inner, floor, v["door_top"], [x], frame=WHITE)
        self.part(NEW, "Entrance_Floor").box(x - inner, x + inner, back, front - 0.02, self.low,
                                             floor, PAVING)

    def tower(self):
        t = self.s["tower"]
        x0, x1, y1 = t["x0"], t["x0"] + t["length"], t["front_y"]
        y0, gap, top = y1 - t["depth"], 0.012, t["top"]
        part = self.part(NEW, "Stair_Tower")
        part.box(x0 + 0.14, x1 - 0.14, y0 + 0.14, y1 - 0.14, self.low, top - 0.15, CONCRETE, 0.45)
        levels = [self.low, *t["joints"], t["coping"], top]
        a, b = t["louvre_y"]
        slit_x = (x0 + 0.40 * t["length"], x0 + 0.40 * t["length"] + t["west_slit"])
        slit_y, slit_z = (a, a + t["north_slit"]), t["rec_slit_z"]
        south, north, west, east = (Facade("S", x0), Facade("N", x1), Facade("W", y0),
                                    Facade("E", y1))
        for z0, z1 in zip(levels, levels[1:]):  # cast sections with open joints
            z0, z1 = z0 + (gap if z0 > self.low else 0), z1 - (gap if z1 < top else 0)
            south.wall(part, y0, y1, z0, z1, [(a, b, *t["louvre_z"])], CONCRETE, 0.2)
            north.wall(part, y0, y1, z0, z1, [(*slit_y, *slit_z)], CONCRETE, 0.2)
            west.wall(part, x0 + 0.2, x1 - 0.2, z0, z1, [(*slit_x, *slit_z)], CONCRETE, 0.2)
            east.wall(part, x0 + 0.2, x1 - 0.2, z0, z1, [], CONCRETE, 0.2)
        part.box(x0 + 0.2, x1 - 0.2, y0 + 0.2, y1 - 0.2, top - 0.3, top - 0.12, ROOF)
        part.box(42.3, 43.3, -5.0, -4.0, top - 0.13, top - 0.01, FRAME)  # fire hatch
        louvre, (c, d), count = self.part(NEW, "Louvres_Tower"), t["louvre_z"], 56
        for i in range(count):
            z = c + (d - c) * (i + 0.5) / count
            south.box(louvre, a, b, -0.12, -0.02, z - 0.035, z + 0.035, FRAME)
        glass = self.part(NEW, "REC_Windows_Tower")  # heights are assumptions
        north.glazing(glass, *slit_y, *slit_z, (), (18.05, 18.38), depth=0.08)
        west.glazing(glass, *slit_x, *slit_z, (), (18.05, 18.38), depth=0.08)

    def passage(self):
        p, y1, floor = self.s["passage"], self.s["tower"]["front_y"], self.z["floor_1"]
        (a, b), top = p["x"], p["top"]
        glass, frame = self.part(NEW, "Glazing_Passage"), self.part(NEW, "Roof_Passage")
        transoms = [z for band in p["bands"] for z in band]
        for side, x in (("S", a), ("N", b)):
            Facade(side, x).glazing(glass, y1, 0.0, floor, top - 0.3, p["mullions_y"], transoms,
                                    depth=0.05)
        frame.box(a, b, y1 - 0.05, 0.05, top - 0.3, top, WHITE)
        frame.box(a + 0.04, b - 0.04, y1 - 0.05, 0.05, self.low, floor, CONCRETE)
        for z0, z1 in p["bands"]:
            frame.box(a + 0.02, b - 0.02, y1 - 0.05, 0.05, z0, z1, WHITE)

    def annexes(self):
        n, width = self.s["north_annex"], self.block["width"]
        part, doors = self.part(NEW, "North_Annex"), self.part(NEW, "Doors_North_Annex")
        top, (x0, x1), (a, b), (c, d) = n["top"], n["x"], n["store_x"], n["store_y"]
        part.box(x0 - 0.02, x1, n["y"], width - 0.01, self.low, top, WHITE)
        part.box(a, b, c, d, self.low, top - 0.004, WHITE)
        part.box(x0 + 0.1, x1 - 0.25, n["y"] + 0.25, width - 0.26, top - 0.05, top + 0.02, ROOF)
        part.box(a + 0.25, b - 0.25, c + 0.25, d - 0.25, top - 0.05, top + 0.016, ROOF)
        for u in n["doors"]:
            self.east.box(doors, *u, -0.05, 0.02, 12.85, 14.95, FRAME)
        for u in n["side_doors"]:
            Facade("S", a).box(doors, *u, -0.05, 0.03, 12.85, 14.95, FRAME)

        s = self.s["south_annex"]
        (x0, x1), (y0, y1), top = s["x"], s["y"], s["rec_top"]
        part = self.part(OLD, "REC_South_Annex")  # its height is an assumption
        part.box(x0, x1, y0, y1, self.low, top, WHITE)
        part.box(x1 - 0.02, 0.02, y0 + 0.002, y0 + 0.2, self.low, top - 0.004, WHITE)
        part.box(x0 + 0.2, x1 - 0.2, y0 + 0.2, y1 - 0.2, top - 0.05, top + 0.02, ROOF)
        Facade("N", x1).box(part, *s["door_y"], -0.05, 0.03, 12.85, 14.95, FRAME)

    def site(self):
        self.paving(self.part(SITE, "Site_Paving"))
        t, n, length = self.s["tower"], self.s["north_annex"], self.block["length"]
        inside = t["front_y"] - 0.02  # this edge is hidden in the tower
        passage = self.s["passage"]["x"][1] - 0.1
        annex, store, side = n["y"] + 0.1, n["store_y"][0] + 0.1, n["x"][1] - 0.1
        x1, cx = self.s["site"]["x"][1], self.s["site"]["arc_x"]

        def around_extension(rx):
            right = min(cx + rx, t["x0"] + t["length"] - 0.1)
            return [(x1, store), (side, store), (side, annex), (length - 0.1, annex),
                    (length - 0.1, 0.1), (passage, 0.1), (passage, inside), (right, inside)]

        self.terraces(self.part(SITE, "Site_Amphitheatre"), around_extension)

    def paving(self, part):
        s, ground = self.s["site"], self.s["ground"]
        part.box(*s["x"], *s["y"], ground - s["slab"], ground, PAVING)
        size = s["paver"]
        cuts = [[low + i * size for i in range(1, int((high - low) / size) + 1)]
                for low, high in (s["x"], s["y"])]
        part.cuts = (*cuts, [], lambda p: p[2] > ground - 0.01)
        part.tone = lambda _, point, centre: noise(0.84, 1.0, *centre)

    def lawn(self, part, spans, y0, y1, step):
        ground = self.s["ground"]
        for a, b in spans:
            part.box(a + 0.06, b - 0.06, y0, y1 - 0.06, ground - 0.05, ground + 0.03, GRASS)
        low, high = spans[0][0], spans[-1][1]
        part.cuts = ([low + step * i for i in range(1, int((high - low) / step) + 1)],
                     [y0 + step * i for i in range(1, int((y1 - y0) / step) + 1)], [],
                     lambda p: p[2] > ground)
        part.tone = lambda _, point, centre: noise(0.6, 1.0, *point)

    def front(self):
        """Lawn, bollards and flagpole between the building and the street."""
        s, ground = self.s["site"], self.s["ground"]
        lawn, (y0, y1) = self.part(SITE, "Site_Lawn"), s["lawn_y"]
        edges = [s["x"][0], *[x for path in s["paths"] for x in path], s["x"][1]]
        self.lawn(lawn, list(zip(edges[::2], edges[1::2])), y0, y1, 0.45)

        def post(part, x, y, r, z0, z1, mat):
            part.prism([(x + r * math.cos(k * math.pi / 5), y + r * math.sin(k * math.pi / 5))
                        for k in range(10)], z0, z1, mat)

        bollards = self.part(SITE, "REC_Site_Bollards")  # exact places are estimates
        for x in s["bollards_x"]:
            y = y0 - 0.15
            post(bollards, x, y, 0.10, ground - 0.05, ground + 0.62, CONCRETE)
            post(bollards, x, y, 0.075, ground + 0.6, ground + 0.78, FRAME)
            for z in (0.65, 0.70, 0.75):
                post(bollards, x, y, 0.10, ground + z, ground + z + 0.025, CONCRETE)
            post(bollards, x, y, 0.10, ground + 0.78, ground + 0.86, CONCRETE)
        x, y, high = s["flagpole"]
        pole = self.part(SITE, "REC_Site_Flagpole")
        post(pole, x, y, 0.055, ground - 0.05, ground + high, WHITE)

    def terraces(self, part, north):
        """Raised ground in the west; north(rx) is its edge from the site border to the arc."""
        s, low = self.s["site"], self.s["ground"] - 0.05
        (x0, x1), y0, cx, cy = s["x"], s["y"][0], s["arc_x"], s["arc_y"]
        south = self.s["south_annex"]["y"][0] + 0.1
        part.tone = lambda mat, point, _: noise(0.7, 1.0, *point) if mat == GRASS else 1.0
        for z, rx, ry in s["steps"]:
            edge = north(rx)
            right, bottom = edge[-1]
            arc = [(cx + rx * math.cos(math.pi * k / 48), cy - ry * math.sin(math.pi * k / 48))
                   for k in range(49)]
            shape = [(x0, y0), (x1, y0), *edge,
                     *[p for p in arc if p[0] < right - 0.02 and p[1] < bottom - 0.01],
                     (cx - rx, cy), (cx - rx, 0.1), (0.1, 0.1), (0.1, south), (x0, south)]
            part.prism(shape, low, z - 0.015, CONCRETE)  # riser
            part.prism(shape, z - 0.015, z, GRASS)
            low = z

    def state_1968(self):
        """What the extension hides or replaced. No drawing shows it."""
        end, s = self.block["old_end"], self.s["site"]
        part = self.part(STATE, "REC_North_End_1968")
        Facade("N", end).wall(part, 0.35, self.block["width"] - 0.3, self.low,
                              self.z["beam_bottom"], [], WHITE)
        # The same site, without the footprint of the extension. The paving is a copy only
        # because its shading differs.
        self.paving(self.part(STATE, "Site_Paving_1968"))
        x1, cx, cy = s["x"][1], s["arc_x"], s["arc_y"]
        # Photos before the extension show open grass here.
        self.lawn(self.part(STATE, "REC_Site_Lawn_1968"), [(s["paths"][1][0], x1)], 0.4,
                  s["lawn_y"][0] - 0.5, 0.9)
        self.terraces(self.part(STATE, "REC_Site_Amphitheatre_1968"),
                      lambda rx: [(x1, 0.1), (cx + rx, 0.1), (cx + rx, cy)])


# File ------------------------------------------------------------------------


def make_materials():
    for name, (color, roughness, metallic) in MATERIALS.items():
        mat, rgba = bpy.data.materials.new(name), (*color, 1.0)
        mat.diffuse_color, mat.roughness = rgba, roughness
        tree = mat.node_tree
        shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
        shader.inputs["Roughness"].default_value = roughness
        shader.inputs["Metallic"].default_value = metallic
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.label = "Base colour (A) x shade (B)"
        mix.inputs[0].default_value = 1.0
        mix.inputs[6].default_value = rgba
        shade_node = tree.nodes.new("ShaderNodeVertexColor")
        shade_node.layer_name = ATTRIBUTE
        tree.links.new(shade_node.outputs["Color"], mix.inputs[7])
        tree.links.new(mix.outputs[2], shader.inputs["Base Color"])


def make_object(part, spec, collection):
    cx, cy = spec["site_centre"]
    up = spec["site"]["slab"] - spec["ground"]
    mesh = bpy.data.meshes.new(part.name)
    mesh.from_pydata([(x - cx, cy - y, z + up) for x, y, z in part.vertices], [], part.faces)
    for name in part.materials:
        mesh.materials.append(bpy.data.materials[name])
    bm = bmesh.new()
    bm.from_mesh(mesh)
    tint = bm.faces.layers.float.new("tint")
    bm.faces.ensure_lookup_table()
    for face, slot, value in zip(bm.faces, part.slots, part.tints):
        face.material_index = slot
        face[tint] = value
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    # Cut the large plain surfaces, so that shading can change along them.
    plain = {i for i, m in enumerate(part.materials) if m not in (GLASS, FRAME)}
    for axis in range(3) if plain else ():
        spots = [v.co[axis] for f in bm.faces if f.material_index in plain for v in f.verts]
        low, high = min(spots), max(spots)
        count = 0 if part.cuts else int(
            (high - low) / (SITE_GRID if "Site" in part.name else GRID))
        for i in range(1, count + 1):
            at, normal = Vector((0, 0, 0)), Vector((0, 0, 0))
            at[axis], normal[axis] = low + (high - low) * i / (count + 1), 1.0
            faces = [f for f in bm.faces if f.material_index in plain]
            geom = [*faces, *{e for f in faces for e in f.edges},
                    *{v for f in faces for v in f.verts}]
            bmesh.ops.bisect_plane(bm, geom=geom, plane_co=at, plane_no=normal)
    if part.cuts:
        *spots, wanted = part.cuts
        for axis, values in enumerate(spots):
            for value in values:
                at, normal = Vector((0, 0, 0)), Vector((0, 0, 0))
                at[axis], normal[axis] = (value - cx, cy - value, value + up)[axis], 1.0
                faces = []
                for f in bm.faces:
                    if min(v.co[axis] for v in f.verts) < at[axis] < max(
                            v.co[axis] for v in f.verts):
                        c = f.calc_center_median()
                        if wanted((c.x + cx, cy - c.y, c.z - up)):
                            faces.append(f)
                if faces:
                    geom = [*faces, *{e for f in faces for e in f.edges},
                            *{v for f in faces for v in f.verts}]
                    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=at, plane_no=normal)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(part.name, mesh)
    collection.objects.link(obj)
    return obj


def shade(objects, around, tones, spec):
    """Ambient occlusion and the tone of each pane, stored as a colour attribute."""
    (cx, cy), up = spec["site_centre"], spec["site"]["slab"] - spec["ground"]
    vertices, faces = [], []
    for obj in [*objects, *around]:
        base = len(vertices)
        vertices += [v.co.copy() for v in obj.data.vertices]
        faces += [[base + i for i in p.vertices] for p in obj.data.polygons]
    tree = BVHTree.FromPolygons(vertices, faces)
    rays = []
    for i in range(RAYS):
        r, a = math.sqrt((i + 0.5) / RAYS), i * math.pi * (3 - math.sqrt(5))
        rays.append(Vector((r * math.cos(a), r * math.sin(a), math.sqrt(1 - r * r))))
    for obj in objects:
        mesh, cache = obj.data, {}
        tint = [d.value for d in mesh.attributes["tint"].data]
        layer = mesh.color_attributes.new(ATTRIBUTE, "BYTE_COLOR", "CORNER")
        tone = tones.get(obj.name)
        for polygon in mesh.polygons:
            normal, middle = polygon.normal, polygon.center
            material = mesh.materials[polygon.material_index].name
            turn = normal.to_track_quat("Z", "Y")
            for loop in polygon.loop_indices:
                point = mesh.vertices[mesh.loops[loop].vertex_index].co
                key = (*(round(c, 3) for c in point), *(round(c, 2) for c in normal))
                if key not in cache:
                    start = point.lerp(polygon.center, 0.06) + normal * 0.01
                    blocked = 0.0
                    for ray in rays:
                        distance = tree.ray_cast(start, turn @ ray, REACH)[3]
                        if distance is not None:
                            blocked += 1 - distance / REACH
                    cache[key] = 1 - 0.7 * blocked / RAYS
                value = cache[key] * tint[polygon.index]
                if tone:
                    value *= tone(material, (point.x + cx, cy - point.y, point.z - up),
                                  (middle.x + cx, cy - middle.y, middle.z - up))
                layer.data[loop].color = (value, value, value, 1.0)
        mesh.color_attributes.active_color = layer
        mesh.attributes.remove(mesh.attributes["tint"])


def make_state_1968(groups, scene):
    """Second export collection: the same old objects and the parts of 1968."""
    target = bpy.data.collections.new(EXPORT_1968)
    scene.collection.children.link(target)
    shared = [o for o in groups[GROUPS[SITE]].objects if o.name in SHARED_SITE]
    for obj in [*groups[GROUPS[OLD]].objects, *shared]:
        if obj.name not in REPLACED_1968:
            target.objects.link(obj)
    state = groups.pop(GROUPS[STATE])
    target.children.link(state)
    state.hide_render = True
    layer = bpy.context.view_layer.layer_collection.children[EXPORT_1968]
    layer.children[state.name].hide_viewport = True
    return target


def report_1968(spec, target, export):
    """The second model must have the place, the size and the base of the first one."""
    errors, triangles = [], 0
    for obj in target.all_objects:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
    print(f"LIB {EXPORT_1968:<16}{len(target.all_objects):>3} objects {triangles:>7} triangles")

    def box(objects):
        return [(min(a), max(a)) for a in zip(*[v.co for o in objects for v in o.data.vertices])]

    walls = [o for o in target.all_objects if o.name in ("Walls_Old_Block", "REC_North_End_1968")]
    (low, high), measured = box(walls)[0], spec["block"]["old_end"]
    error = (high - low) / measured - 1
    print(f"LIB block length 1968   {high - low:.3f} m, drawings {measured:.3f}, {error:+.2%}")
    if abs(error) > TOLERANCE:
        errors.append(f"block length of 1968 is off by {error:+.2%}")
    first, second = box(export.all_objects), box(target.all_objects)
    same = all(abs(a - b) < 1e-4 for i in (0, 1) for a, b in zip(first[i], second[i]))
    print(f"LIB base of both states is {'the same' if same else 'DIFFERENT'}")
    if not same or abs(first[2][0] - second[2][0]) > 1e-4:
        errors.append("the two states have different bases")
    return errors


def report(spec, groups, others):
    """Print the L2 numbers; return the list of broken rules."""
    errors, objects = [], [o for g in groups.values() for o in g.objects]
    for name, group in groups.items():
        count = 0
        for obj in group.objects:
            obj.data.calc_loop_triangles()
            count += len(obj.data.loop_triangles)
        print(f"LIB {name:<16}{len(group.objects):>3} objects {count:>7} triangles")
    for obj in [*objects, *others]:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bad = sum(not e.is_manifold for e in bm.edges)
        if bad:
            errors.append(f"{obj.name}: {bad} open edges")
        bm.free()

    def span(axis, *names):
        values = [v.co[axis] for n in names for v in bpy.data.objects[n].data.vertices]
        return min(values), max(values)

    expected, up = spec["expected"], spec["site"]["slab"] - spec["ground"]
    walls = ("Walls_Old_Block", "Walls_New_Block")
    sizes = (("block length", span(0, *walls), expected["length"]),
             ("depth over columns", span(1, *walls, "Columns_New_Hall"), expected["depth"]),
             ("tower top level", (up, span(2, "Stair_Tower")[1]), expected["top"]),
             ("roof top level", (up, span(2, "Roof_New")[1]), spec["levels"]["top"]))
    for label, (low, high), target in sizes:
        error = (high - low) / target - 1
        print(f"LIB {label:<20}{high - low:>8.3f} m, drawings {target:.3f}, {error:+.2%}")
        if abs(error) > TOLERANCE:
            errors.append(f"{label} is off by {error:+.2%}")
    box = [(min(a), max(a)) for a in zip(*[v.co for o in objects for v in o.data.vertices])]
    print("LIB model box " + " x ".join(f"{b - a:.2f}" for a, b in box)
          + f" m, lowest point {box[2][0]:+.3f}")
    if abs(box[2][0]) > 1e-4:
        errors.append("the model does not stand on z = 0")
    print("LIB reconstructed: "
          + ", ".join(o.name for o in objects if o.name.startswith("REC_")))
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    out = args.out.resolve()

    if out.exists():
        if not args.force:
            print(f"SKIP {out}: already exists")
            return
        bpy.ops.wm.open_mainfile(filepath=str(out))
        if bpy.context.scene.get(MARKER) != MARKER_VALUE:
            print(f"ERROR {out}: not created by this generator, will not overwrite")
            sys.exit(1)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene[MARKER] = MARKER_VALUE
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    make_materials()
    export = bpy.data.collections.new(EXPORT)
    scene.collection.children.link(export)
    groups = {}
    for name in GROUPS:
        groups[name] = bpy.data.collections.new(name)
        if name != GROUPS[STATE]:
            export.children.link(groups[name])
    tones = {}
    for part in Library(spec).build():
        tones[make_object(part, spec, groups[part.group]).name] = part.tone
    old, new, site, state = (list(groups[name].objects) for name in GROUPS)
    shade([*old, *new, *site], [], tones, spec)
    shade(state, [o for o in old if o.name not in REPLACED_1968], tones, spec)
    target = make_state_1968(groups, scene)

    errors = report(spec, groups, state) + report_1968(spec, target, export)
    if errors:
        print("ERROR library not saved: " + "; ".join(errors))
        sys.exit(1)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), check_existing=False)
    print(f"WROTE {out}")


if __name__ == "__main__":
    main()
