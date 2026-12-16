"""Draw the label of a house as an architect's sheet: Web/public/models/plaques/<id>.glb.

Usage:
    blender -b --factory-startup --python-exit-code 1 -P make_plaque.py -- <id> [<id> ...]
        [--preview <folder>]

Elevations are drawn from the exported model (Web/public/models/<id>.glb), names and years
come from Web/src/data/buildings.json, views and dimensions from specs/plaques.json. Run it
again after any of them changes. The result is a flat sheet that lies on the label of the
stand, in the coordinates of the stand. Lettering and paper are generated here: no fonts,
no scans.
"""

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_stand  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "Web/public/models"
SURROUNDINGS = ("ENV_", "Site_", "REC_Site_")

WIDTH_PX = 2048
OVERSAMPLE = 2
LIFT = 0.0007  # above the blank sheet of the stand, below the top of the frame
JPEG_QUALITY = 88

INK = np.array((0.185, 0.115, 0.125))  # sRGB, faded brown-violet ink
PAPER = np.array((0.890, 0.820, 0.655))
BURN = np.array((0.820, 0.560, 0.270))  # yellowed edges and fold

# Sheet layout. Unit: height of the sheet; origin: lower left corner.
MARGIN = 0.075
GROUND = 0.285
DRAWING_HEIGHT = 0.555
DRAWING_WIDTH = 1.72
GAP = 0.17
TEXT_GAP = 0.20
HAIR, THIN, PEN = 0.0048, 0.0062, 0.0105  # line widths

SIDES = {  # direction of the view; horizontal model axis and its sign on the sheet
    "east": ((0, 1, 0), 0, 1),
    "north": ((-1, 0, 0), 1, 1),
    "west": ((0, -1, 0), 0, -1),
    "south": ((1, 0, 0), 1, -1),
}


# Lettering ------------------------------------------------------------------
# Wide single-stroke capitals, as draughtsmen write them. Cell: height 1, width WIDE.

WIDE = 0.94


def arc(cx, cy, rx, ry, start, end, steps=14):
    return [(cx + rx * math.cos(math.radians(start + (end - start) * i / steps)),
             cy + ry * math.sin(math.radians(start + (end - start) * i / steps)))
            for i in range(steps + 1)]


def glyphs():
    w, m = WIDE, WIDE / 2
    bowl = [(0, 1), (w * 0.62, 1)] + arc(w * 0.62, 0.74, w * 0.36, 0.26, 90, -90)
    base = {
        "A": [[(0, 0), (m, 1), (w, 0)], [(w * 0.13, 0.28), (w * 0.87, 0.28)]],
        "B": [[(0, 0)] + bowl + [(0, 0.48)],
              [(w * 0.62, 0.48)] + arc(w * 0.64, 0.24, w * 0.36, 0.24, 90, -90) + [(0, 0)]],
        "C": [arc(m, 0.5, m, 0.5, 42, 318, 24)],
        "D": [[(0, 0), (0, 1), (w * 0.48, 1)] + arc(w * 0.48, 0.5, w * 0.52, 0.5, 90, -90, 20)
              + [(0, 0)]],
        "E": [[(w * 0.9, 1), (0, 1), (0, 0), (w * 0.9, 0)], [(0, 0.46), (w * 0.72, 0.46)]],
        "F": [[(w * 0.9, 1), (0, 1), (0, 0)], [(0, 0.46), (w * 0.72, 0.46)]],
        "G": [arc(m, 0.5, m, 0.5, 42, 345, 24) + [(w, 0.42), (w * 0.58, 0.42)]],
        "H": [[(0, 0), (0, 1)], [(w, 0), (w, 1)], [(0, 0.46), (w, 0.46)]],
        "I": [[(0, 0), (0, 1)]],
        "J": [[(w * 0.7, 1), (w * 0.7, 0.3)] + arc(w * 0.35, 0.3, w * 0.35, 0.3, 0, -180)],
        "K": [[(0, 0), (0, 1)], [(w * 0.92, 1), (0, 0.38)], [(w * 0.30, 0.58), (w, 0)]],
        "L": [[(0, 1), (0, 0), (w * 0.84, 0)]],
        "M": [[(0, 0), (w * 0.06, 1), (w * 0.55, 0.2), (w * 1.04, 1), (w * 1.1, 0)]],
        "N": [[(0, 0), (0, 1), (w, 0), (w, 1)]],
        "O": [arc(m, 0.5, m * 1.06, 0.5, 100, 462, 32)],
        "P": [[(0, 0)] + bowl + [(0, 0.48)]],
        "Q": [arc(m, 0.5, m * 1.06, 0.5, 100, 462, 32), [(w * 0.62, 0.26), (w * 1.05, -0.06)]],
        "R": [[(0, 0)] + bowl + [(0, 0.48)], [(w * 0.46, 0.48), (w * 0.98, 0)]],
        "S": [arc(m, 0.745, w * 0.45, 0.255, 30, 250, 16)
              + arc(m, 0.255, w * 0.48, 0.265, 75, -155, 18)],
        "T": [[(0, 1), (w, 1)], [(m, 1), (m, 0)]],
        "U": [[(0, 1), (0, 0.36)] + arc(m, 0.36, m, 0.36, 180, 360, 18) + [(w, 1)]],
        "V": [[(0, 1), (m, 0), (w, 1)]],
        "W": [[(0, 1), (w * 0.3, 0), (w * 0.6, 0.9), (w * 0.9, 0), (w * 1.2, 1)]],
        "X": [[(0, 1), (w, 0)], [(w, 1), (0, 0)]],
        "Y": [[(0, 1), (m, 0.46), (w, 1)], [(m, 0.46), (m, 0)]],
        "Z": [[(0, 1), (w, 1), (0, 0), (w, 0)]],
        "Þ": [[(0, 0), (0, 1)], [(0, 0.78), (w * 0.55, 0.78)]
              + arc(w * 0.55, 0.52, w * 0.36, 0.26, 90, -90) + [(0, 0.26)]],
        "Æ": [[(0, 0), (w * 0.66, 1), (w * 1.36, 1)], [(w * 0.66, 1), (w * 0.66, 0),
              (w * 1.36, 0)], [(w * 0.19, 0.28), (w * 0.66, 0.28)],
              [(w * 0.66, 0.50), (w * 1.2, 0.50)]],
        "0": [arc(w * 0.40, 0.5, w * 0.40, 0.5, 100, 462, 28)],
        "1": [[(0, 0.78), (w * 0.24, 1), (w * 0.24, 0)]],
        "2": [arc(w * 0.38, 0.70, w * 0.38, 0.30, 165, -35, 16) + [(0, 0), (w * 0.80, 0)]],
        "3": [arc(w * 0.36, 0.755, w * 0.34, 0.245, 150, -90, 16),
              arc(w * 0.36, 0.255, w * 0.40, 0.255, 90, -150, 18)],
        "4": [[(w * 0.60, 0), (w * 0.60, 1), (0, 0.28), (w * 0.84, 0.28)]],
        "5": [[(w * 0.74, 1), (w * 0.10, 1), (w * 0.04, 0.54)]
              + arc(w * 0.36, 0.31, w * 0.42, 0.31, 125, -145, 18)],
        "6": [[(w * 0.66, 1)] + arc(w * 0.62, 0.34, w * 0.62, 0.62, 110, 180, 10)
              + arc(w * 0.40, 0.30, w * 0.40, 0.30, 180, 540, 24)],
        "7": [[(0, 1), (w * 0.78, 1), (w * 0.24, 0)]],
        "8": [arc(w * 0.39, 0.755, w * 0.31, 0.245, -90, 270, 22),
              arc(w * 0.39, 0.255, w * 0.39, 0.255, 90, 450, 24)],
        "9": [arc(w * 0.40, 0.70, w * 0.40, 0.30, 0, 360, 24)
              + arc(w * 0.18, 0.66, w * 0.62, 0.64, 0, -70, 10)],
        "–": [[(0, 0.46), (w * 0.62, 0.46)]],
        "-": [[(0, 0.46), (w * 0.40, 0.46)]],
        ",": [[(w * 0.06, 0.06), (0, -0.14)]],
        ".": [[(0, 0.0), (0.02, 0.02)]],
        "·": [[(0, 0.44), (0.03, 0.47)]],
    }
    base["Ð"] = base["D"] + [[(-w * 0.15, 0.5), (w * 0.32, 0.5)]]
    base["Ö"] = base["O"] + [[(w * 0.30, 1.17), (w * 0.32, 1.19)],
                             [(w * 0.70, 1.17), (w * 0.72, 1.19)]]
    for plain, accented, x in (("A", "Á", m), ("E", "É", w * 0.45), ("I", "Í", 0.0),
                               ("O", "Ó", m), ("U", "Ú", m), ("Y", "Ý", m)):
        base[accented] = base[plain] + [[(x - 0.04, 1.12), (x + 0.16, 1.30)]]
    return base


GLYPHS = glyphs()
SPACING, SPACE = 0.27, 0.60


def letter(text, height):
    """Strokes of a line of text from (0, 0) and its width."""
    strokes, x = [], 0.0
    for char in text.upper():
        if char == " ":
            x += SPACE
            continue
        if char not in GLYPHS:
            raise SystemExit(f"No glyph for {char!r}: add it to make_plaque.py")
        glyph = GLYPHS[char]
        x -= min(0.0, min(px for s in glyph for px, _ in s))
        strokes += [[((x + px) * height, py * height) for px, py in s] for s in glyph]
        x += max(0.0, max(px for s in glyph for px, _ in s)) + SPACING
    return strokes, (x - SPACING) * height


# Sheet ----------------------------------------------------------------------


class Sheet:
    def __init__(self, seed):
        self.height = round(WIDTH_PX * OVERSAMPLE * make_stand.TEXT_HEIGHT / make_stand.TEXT_WIDTH)
        self.width = WIDTH_PX * OVERSAMPLE
        self.aspect = self.width / self.height
        self.ink = np.zeros((self.height, self.width), np.float32)  # row 0 at the bottom
        self.random = np.random.default_rng(seed)

    def stroke(self, points, width, strength=1.0, wobble=0.0005):
        """Pen line through the points: slightly unsteady, with uneven pressure."""
        points = np.asarray(points, float)
        steps = np.hypot(*np.diff(points, axis=0).T)
        along = np.concatenate([[0], np.cumsum(steps)])
        count = max(2, int(along[-1] / 0.012) + 1)
        t = np.union1d(np.linspace(0, along[-1], count), along)
        x, y = np.interp(t, along, points[:, 0]), np.interp(t, along, points[:, 1])
        phase = self.random.uniform(0, math.tau, 4)
        x = x + wobble * (np.sin(t * 19 + phase[0]) + 0.5 * np.sin(t * 47 + phase[1]))
        y = y + wobble * (np.sin(t * 23 + phase[2]) + 0.5 * np.sin(t * 41 + phase[3]))
        h = self.height
        for i in range(len(t) - 1):
            radius = width * h / 2 * (1 + 0.14 * math.sin(t[i] * 17 + phase[1]))
            a = np.array((x[i], y[i])) * h
            b = np.array((x[i + 1], y[i + 1])) * h
            x0, x1 = int(min(a[0], b[0]) - radius - 2), int(max(a[0], b[0]) + radius + 3)
            y0, y1 = int(min(a[1], b[1]) - radius - 2), int(max(a[1], b[1]) + radius + 3)
            x0, y0 = max(x0, 0), max(y0, 0)
            x1, y1 = min(x1, self.width), min(y1, self.height)
            if x0 >= x1 or y0 >= y1:
                continue
            px, py = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            d = b - a
            k = np.clip(((px - a[0]) * d[0] + (py - a[1]) * d[1]) / max(d @ d, 1e-9), 0, 1)
            away = np.hypot(px - a[0] - k * d[0], py - a[1] - k * d[1])
            part = self.ink[y0:y1, x0:x1]
            np.maximum(part, np.clip(radius + 0.5 - away, 0, 1) * strength, out=part)

    def text(self, text, x, y, height, width, strength=1.0):
        strokes, length = letter(text, height)
        for s in strokes:
            self.stroke([(x + px, y + py) for px, py in s], width, strength, 0.0010)
        return length

    def dimension(self, x0, x1, y, text):
        """Dimension line with oblique ticks and the number above it."""
        self.stroke([(x0 - 0.035, y), (x1 + 0.035, y)], HAIR, 0.85)
        for x in (x0, x1):
            self.stroke([(x - 0.020, y - 0.020), (x + 0.020, y + 0.020)], PEN, 1.0, 0)
            self.stroke([(x, y - 0.028), (x, y + 0.055)], HAIR, 0.75)
        height = 0.046
        self.text(text, (x0 + x1 - letter(text, height)[1]) / 2, y + 0.018, height, THIN)

    def picture(self, lines, x, y):
        """Lay a rendered line drawing, lower left corner at (x, y)."""
        h, w = lines.shape
        col, row = round(x * self.height), round(y * self.height)
        part = self.ink[row:row + h, col:col + w]
        np.maximum(part, lines[:part.shape[0], :part.shape[1]], out=part)

    def noise(self, cells):
        """Smooth noise, about -1..1, with the given number of cells in the height."""
        rows, cols = int(cells) + 2, int(cells * self.aspect) + 2
        grid = self.random.uniform(-1, 1, (rows, cols))
        v = np.linspace(0, cells, self.height, endpoint=False)
        u = np.linspace(0, cells * self.aspect, self.width, endpoint=False)
        i, j = v.astype(int), u.astype(int)
        fv, fu = v - i, u - j
        fv, fu = fv * fv * (3 - 2 * fv), fu * fu * (3 - 2 * fu)
        top = grid[i][:, j] * (1 - fu) + grid[i][:, j + 1] * fu
        low = grid[i + 1][:, j] * (1 - fu) + grid[i + 1][:, j + 1] * fu
        return top * (1 - fv)[:, None] + low * fv[:, None]

    def image(self, fold):
        """Ink on yellowed tracing paper, RGB, row 0 at the bottom."""
        v = (np.arange(self.height) + 0.5)[:, None] / self.height
        u = (np.arange(self.width) + 0.5)[None, :] / self.height
        blot = 0.5 * self.noise(2.3) + 0.3 * self.noise(6) + 0.2 * self.noise(17)
        fibre = 0.6 * self.noise(90) + 0.4 * self.noise(210)
        edge = np.minimum(np.minimum(u, self.aspect - u), np.minimum(v, 1 - v))
        burn = 0.62 * np.exp(-np.maximum(edge, 0) / (0.034 * (1 + 0.95 * blot)))
        crease = np.abs(u - fold - 0.004 * np.sin(v * 9))
        burn = np.maximum(burn, 0.30 * np.exp(-crease / (0.030 * (1 + 0.6 * blot))))
        burn = np.clip(burn + 0.07 * blot, 0, 1)[..., None]
        paper = PAPER * (1 + 0.018 * blot + 0.014 * fibre)[..., None]
        paper = paper * (1 - burn) + BURN * burn
        paper *= (1 - 0.10 * np.exp(-(crease / 0.0035) ** 2))[..., None]
        # The pen skips a little on the grain of the paper.
        ink = np.clip(self.ink * (0.95 + 0.10 * fibre), 0, 1)[..., None]
        result = np.clip(paper * (1 - ink) + INK * ink, 0, 1)
        k = OVERSAMPLE
        rows, cols = result.shape[0] // k, result.shape[1] // k
        return result[:rows * k, :cols * k].reshape(rows, k, cols, k, 3).mean((1, 3))


# Elevations -----------------------------------------------------------------


def load_house(model):
    """Import a model without its surroundings, plain white; return the bounds."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(model), merge_vertices=True)
    white = bpy.data.materials.new("White")
    tree = white.node_tree
    shine = tree.nodes.new("ShaderNodeEmission")
    output = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    tree.links.new(shine.outputs[0], output.inputs[0])
    corners = []
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        if obj.name.startswith(SURROUNDINGS):
            bpy.data.objects.remove(obj)
            continue
        obj.data.materials.clear()
        obj.data.materials.append(white)
        corners += [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    return [(min(c[i] for c in corners), max(c[i] for c in corners)) for i in range(3)]


def elevation(side, bounds, pixels_per_metre, pen_px):
    """Line drawing with hidden lines removed: ink 0..1, row 0 at the bottom, and its
    left edge on the sheet axis, in metres."""
    direction, axis, sign = SIDES[side]
    low, high = sorted((bounds[axis][0] * sign, bounds[axis][1] * sign))
    pad = 0.25
    low, high = low - pad, high + pad
    bottom, top = bounds[2][0] - pad, bounds[2][1] + pad
    scene = bpy.context.scene
    render = scene.render
    render.resolution_x = round((high - low) * pixels_per_metre)
    render.resolution_y = round((top - bottom) * pixels_per_metre)
    camera = bpy.data.objects.new("View", bpy.data.cameras.new("View"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.ortho_scale = high - low
    camera.data.clip_end = 500
    forward = Vector(direction)
    place = -forward * 100
    place[axis] = (low + high) / 2 * sign
    place[2] = (bottom + top) / 2
    camera.location = place
    camera.rotation_euler = forward.to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera

    render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    world = bpy.data.worlds.new("White")
    scene.world = world
    next(n for n in world.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (
        1, 1, 1, 1)
    scene.view_settings.view_transform = "Raw"
    render.image_settings.file_format = "PNG"
    render.use_freestyle = True
    render.line_thickness_mode = "ABSOLUTE"
    settings = bpy.context.view_layer.freestyle_settings
    settings.crease_angle = math.radians(140)
    lines = settings.linesets[0] if settings.linesets else settings.linesets.new("Lines")
    lines.select_silhouette = lines.select_border = lines.select_crease = True
    if lines.linestyle is None:
        lines.linestyle = bpy.data.linestyles.new("Pen")
    lines.linestyle.thickness = pen_px
    lines.linestyle.color = (0, 0, 0)
    with tempfile.TemporaryDirectory() as folder:
        render.filepath = str(Path(folder) / "view.png")
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(render.filepath)
        image.colorspace_settings.name = "Non-Color"
        width, height = image.size
        pixels = np.array(image.pixels[:], np.float32).reshape(height, width, 4)
        bpy.data.images.remove(image)
    bpy.data.objects.remove(camera)
    return 1 - pixels[..., 0], low, bottom


def draw(house, plan, model):
    """Compose the whole sheet."""
    sheet = Sheet(sum(map(ord, house["id"])))
    bounds = load_house(model)
    tall = bounds[2][1] - bounds[2][0]
    spans = []
    for view in plan["views"]:
        axis = SIDES[view["side"]][1]
        spans.append(bounds[axis][1] - bounds[axis][0])
    room = DRAWING_WIDTH - GAP * (len(spans) - 1)
    scale = min(DRAWING_HEIGHT / tall, room / sum(spans))  # sheet units in a metre
    ground = GROUND + (DRAWING_HEIGHT - scale * tall) * 0.42

    x = MARGIN + 0.11
    start = x
    for view, span in zip(plan["views"], spans):
        _, axis, sign = SIDES[view["side"]]
        lines, left, bottom = elevation(view["side"], bounds, scale * sheet.height,
                                        THIN * sheet.height * 0.62)
        edge = min(bounds[axis][0] * sign, bounds[axis][1] * sign)

        def along(metres, x=x, edge=edge):
            return x + (metres - edge) * scale

        sheet.picture(lines * 0.92, along(left), ground + (bottom - bounds[2][0]) * scale)
        sheet.stroke([(x - 0.075, ground - 0.004), (x + span * scale * 0.5, ground - 0.001),
                      (x + span * scale + 0.075, ground - 0.005)], PEN, 1.0, 0.0011)
        width = view["width"]
        sheet.dimension(along(width["from"]), along(width["to"]), ground - 0.085, width["text"])
        height = 0.042
        sheet.text(view["caption"], x + (span * scale - letter(view["caption"], height)[1]) / 2,
                   ground - 0.085 - 0.088, height, THIN, 0.9)
        x += span * scale + GAP
    end = x - GAP

    # Title block: the name as large as fits, then the address and the years.
    left = end + TEXT_GAP
    right = sheet.aspect - MARGIN - 0.09
    title, address, years = house["title"], house["address"], house["years"]
    rows = [(title, 0.235, 0.0215)]
    if address != title:
        rows.append((address, 0.118, 0.0130))
    rows.append((years, 0.118, 0.0130))
    sized = []
    for text, height, pen in rows:
        fit = min(1.0, (right - left) / letter(text, height)[1])
        sized.append((text, height * fit, pen * max(fit, 0.8)))
    space = 0.098
    y = 0.5 + (sum(h for _, h, _ in sized) + space * (len(sized) - 1) + 0.02) / 2
    for index, (text, height, pen) in enumerate(sized):
        y -= height
        sheet.text(text, left, y, height, pen)
        if index == 0:
            sheet.stroke([(left - 0.02, y - 0.058), (right + 0.03, y - 0.055)], THIN, 0.85)
            y -= 0.025
        y -= space

    # Border of the sheet: lines cross at the corners, as drawn with a ruler.
    m, o = MARGIN, 0.022
    w = sheet.aspect
    for line in (((m - o, m), (w - m + o, m)), ((m - o, 1 - m), (w - m + o, 1 - m)),
                 ((m, m - o), (m, 1 - m + o)), ((w - m, m - o), (w - m, 1 - m + o))):
        sheet.stroke(line, THIN, 0.9, 0.0004)
    print(f"PLAQUE {house['id']}: {start:.2f}..{end:.2f}, text {left:.2f}..{right:.2f} "
          f"of {w:.2f}")
    return sheet.image(fold=(end + left) / 2)


def save_jpeg(pixels, path):
    rows, cols, _ = pixels.shape
    image = bpy.data.images.new("Sheet", cols, rows)
    rgba = np.ones((rows, cols, 4), np.float32)
    rgba[..., :3] = pixels
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw, image.file_format = str(path), "JPEG"
    image.save(quality=JPEG_QUALITY)


def export(picture, out):
    """A textured rectangle exactly over the blank sheet of the stand."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    w, h = make_stand.TEXT_WIDTH / 2, make_stand.TEXT_HEIGHT / 2
    mesh = bpy.data.meshes.new("Plaque_Drawing")
    mesh.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    layer = mesh.uv_layers.new(name="UVMap")
    for loop, uv in zip(layer.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = uv
    mesh.transform(make_stand.label_matrix(LIFT))
    mat = bpy.data.materials.new("Plaque_Drawing")
    tree = mat.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.85
    texture = tree.nodes.new("ShaderNodeTexImage")
    texture.image = bpy.data.images.load(str(picture))
    tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    mesh.materials.append(mat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("Plaque_Drawing", mesh))
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(out), export_format="GLB", export_yup=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="+")
    parser.add_argument("--preview", type=Path, help="also save the sheets as pictures here")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    houses = {h["id"]: h for h in json.loads(
        (ROOT / "Web/src/data/buildings.json").read_text(encoding="utf-8"))}
    plans = json.loads(
        (ROOT / "Blender/Buildings/specs/plaques.json").read_text(encoding="utf-8"))
    for name in args.ids:
        pixels = draw(houses[name], plans[name], MODELS / f"{name}.glb")
        with tempfile.TemporaryDirectory() as folder:
            picture = (args.preview or Path(folder)).resolve() / f"{name}.jpg"
            picture.parent.mkdir(parents=True, exist_ok=True)
            save_jpeg(pixels, picture)
            out = MODELS / "plaques" / f"{name}.glb"
            export(picture, out)
            print(f"WROTE {out} {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
