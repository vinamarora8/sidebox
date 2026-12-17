#!/usr/bin/env -S uv run --script
# /// script
# requires-python = "==3.13.*"
# dependencies = ["bpy==5.3.1", "numpy>=2", "pillow==12.0.0"]
# ///
"""Render the sidebox on a desk, next to a mechanical keyboard, with any picture on its screen.

    tools/make-render.py screen.png out.png                             # 4K, takes a few minutes
    tools/make-render.py screen.png out.png --width 1200 --samples 64   # a quick look, in seconds

screen.png is what's on the sidebox's screen, e.g. a screenshot from the simulator. It has to be
square. One that's bigger than the real screen (720x720) looks sharper.

This runs Blender as a Python package, so there's nothing to install. The first run downloads that,
and ~50MB for the wood, the light and the font on the keys (into ~/Library/Caches/sidebox/render).

All the models are made in here. Lengths are in mm: X goes right, Y away from you and Z up. The
sidebox is in the middle.
"""

import argparse
import hashlib
import math
import os
import tempfile
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFont

CACHE = Path.home() / "Library/Caches/sidebox/render"
POLY_HAVEN = "https://dl.polyhaven.org/file/ph-assets"  # all of it is CC0
GOOGLE_FONTS = (
    "https://raw.githubusercontent.com/google/fonts/ed7143b8f0c9587f9dcfbcdf5b34ec1a7bc07fca"
)


@dataclass(frozen=True)
class Download:
    url: str
    sha256: str

    def path(self) -> Path:
        """Where it is on this Mac. Gets it first, if it isn't there yet."""
        path = CACHE / self.url.rsplit("/", 1)[1]
        if path.exists():
            return path
        print(f"Downloading {path.name}", flush=True)
        # Poly Haven turns away Python's own user agent
        request = urllib.request.Request(self.url, headers={"User-Agent": "make-render"})
        with urllib.request.urlopen(request) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != self.sha256:
            raise SystemExit(f"error: {self.url} isn't the file it used to be")
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.{os.getpid()}")
        part.write_bytes(data)
        part.rename(path)  # so that there's never half a file
        return path


OAK_COLOR = Download(
    f"{POLY_HAVEN}/Textures/jpg/8k/oak_veneer_04/oak_veneer_04_diff_8k.jpg",
    "dd63e97e62efa11a4a429ef6eacaefc2a02587b0ab5cd7018012929188c2e7f8",
)
OAK_ROUGHNESS = Download(
    f"{POLY_HAVEN}/Textures/jpg/4k/oak_veneer_04/oak_veneer_04_rough_4k.jpg",
    "ac1877be49f227ffb626fe16c42ad813444844ca4031351ff9991c0c8e96dea4",
)
OAK_NORMALS = Download(
    f"{POLY_HAVEN}/Textures/jpg/4k/oak_veneer_04/oak_veneer_04_nor_gl_4k.jpg",
    "589ff98700ee35341fa69beac19ac27e58846edcebb120d51c8b0da47d93696c",
)
OAK_SIDE = 1000  # how much wood is in the picture
ROOM = Download(
    f"{POLY_HAVEN}/HDRIs/hdr/2k/photo_studio_loft_hall_2k.hdr",
    "2eadabfce70a1f27d958aa18b2572d75883f9964f4656c10e706a44cafe129d0",
)
FIRA_SANS = Download(  # SIL OFL 1.1
    f"{GOOGLE_FONTS}/ofl/firasans/FiraSans-Medium.ttf",
    "cbc1842cbed8c1d1146ba7c9db97d8f28c9bedfd25f41c5b0e1259ca48622328",
)

SCALE = 0.1  # Blender gets everything in cm

CREAM, GREY, ORANGE = "#f0ece3", "#a39e96", "#ee8435"
INK, INK_ON_ORANGE = "#3a3d45", "#fff6ea"


@dataclass(frozen=True)
class Shot:
    """Where the camera is, and what it looks at."""

    target: tuple[float, float, float]
    distance: float
    azimuth: float  # see direction_to()
    elevation: float
    fstop: float
    ratio: float
    glare: tuple[float, float]  # where the reflection on the glass starts. It goes right from there


SHOTS = {
    "hero": Shot((37, 9, 4), 610, 196, 48, fstop=20, ratio=3 / 2, glare=(22, 10)),
    "close": Shot((12, 8, 8), 440, 204, 37, fstop=24, ratio=4 / 3, glare=(26, 10)),
}

# --- Meshes ---------------------------------------------------------------------------------------

Part = tuple[np.ndarray, list[tuple[int, ...]]]  # vertices and faces


def outline(w: float, h: float, r: float, at=(0, 0), n: int = 8, side: int = 0) -> np.ndarray:
    """A rectangle with round corners, counterclockwise. It has `n` points in each corner and
    `side` on each straight part, which only something that isn't flat needs."""
    r = min(r, w / 2 - 1e-3, h / 2 - 1e-3)
    corners = []
    for k, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        a = np.linspace(0, math.pi / 2, n) + k * math.pi / 2
        middle = (sx * (w / 2 - r), sy * (h / 2 - r))
        corners.append(np.column_stack([np.cos(a), np.sin(a)]) * r + middle)
    points = []
    for k, corner in enumerate(corners):
        straight = np.linspace(corner[-1], corners[(k + 1) % 4][0], side + 2)
        points += [corner, straight[1:-1]]
    return np.concatenate(points) + at


def loft(rings: list[np.ndarray]) -> Part:
    """Rings of points on top of each other, from bottom to top, closed at both ends."""
    n = len(rings[0])
    faces = [tuple(range(n - 1, -1, -1))]
    for k in range(len(rings) - 1):
        a, b = k * n, (k + 1) * n
        faces += [(a + i, a + (i + 1) % n, b + (i + 1) % n, b + i) for i in range(n)]
    faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))
    return np.concatenate(rings), faces


def slab(w, h, r, z0, z1, bevel=0.5, bevel_bottom=None, at=(0, 0)) -> Part:
    """A plate with round corners and soft edges."""
    bottom = bevel if bevel_bottom is None else bevel_bottom
    arc = np.linspace(0, math.pi / 2, 6)
    profile = [(bottom * (1 - math.sin(a)), z0 + bottom * (1 - math.cos(a))) for a in arc]
    profile += [(bevel * (1 - math.cos(a)), z1 - bevel * (1 - math.sin(a))) for a in arc]
    rings = []
    for inset, z in profile:
        xy = outline(w - 2 * inset, h - 2 * inset, max(r - inset, 0.05), at)
        rings.append(np.column_stack([xy, np.full(len(xy), z)]))
    return loft(rings)


def cylinder(radius: float, z0: float, z1: float, n: int = 40, bevel: float = 0) -> Part:
    arc = np.linspace(0, math.pi / 2, 8) if bevel else [0]
    profile = [(radius, z0)]
    profile += [(radius - bevel * (1 - math.cos(a)), z1 - bevel * (1 - math.sin(a))) for a in arc]
    angles = np.linspace(0, 2 * math.pi, n, endpoint=False)
    around = np.column_stack([np.cos(angles), np.sin(angles)])
    return loft([np.column_stack([r * around, np.full(n, z)]) for r, z in profile])


def moved(part: Part, offset: tuple[float, float, float], turn: Matrix | None = None) -> Part:
    vertices, faces = part
    if turn is not None:
        vertices = vertices @ np.array(turn).T
    return vertices + np.array(offset), faces


def join(parts: list[Part]) -> Part:
    vertices, faces, at = [], [], 0
    for v, f in parts:
        vertices.append(v)
        faces += [tuple(i + at for i in face) for face in f]
        at += len(v)
    return np.concatenate(vertices), faces


def add(name: str, part: Part, material=None, uv: np.ndarray | None = None):
    """Put a part into the scene. `uv` is where each vertex is on the picture in its material."""
    vertices, faces = part
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((vertices * SCALE).tolist(), [], faces)
    if uv is not None:
        index = np.empty(len(mesh.loops), dtype=np.int32)
        mesh.loops.foreach_get("vertex_index", index)
        layer = mesh.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", uv.astype(np.float32)[index].ravel())
    if material:
        mesh.materials.append(material)
    mesh.shade_smooth()
    thing = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(thing)
    keep_flat(thing)
    return thing


def keep_flat(thing) -> None:
    """Smooth shading bends the light on a flat face next to a soft edge. This straightens it."""
    thing.modifiers.new("normals", "WEIGHTED_NORMAL").keep_sharp = True


def cut(thing, parts: list[Part]) -> None:
    """Take parts away from a thing."""
    cutter = add("cutter", join(parts))
    cutter.modifiers.clear()
    thing.modifiers.clear()
    mod = thing.modifiers.new("cut", "BOOLEAN")
    mod.operation, mod.object, mod.solver = "DIFFERENCE", cutter, "EXACT"
    graph = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(thing.evaluated_get(graph))
    thing.modifiers.clear()
    thing.data = mesh
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(35))
    keep_flat(thing)
    bpy.data.objects.remove(cutter)


# --- Materials ------------------------------------------------------------------------------------


def linear(color: str) -> tuple[float, ...]:
    """A #rrggbb color, as Blender wants it."""
    c = np.array([int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    return (*np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4).tolist(), 1.0)


def make_material(name, color="#ffffff", rough=0.5, metal=0.0, grain=0.0, grain_scale=60):
    m = bpy.data.materials.new(name)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    shader = shader_of(m)
    shader.inputs["Base Color"].default_value = linear(color)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    if grain:  # so that plastic doesn't look like porcelain
        where = nodes.new("ShaderNodeTexCoord")
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = grain_scale
        noise.inputs["Detail"].default_value = 3
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = grain
        bump.inputs["Distance"].default_value = 0.004
        links.new(where.outputs["Object"], noise.inputs["Vector"])
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return m


def shader_of(material):
    return material.node_tree.nodes["Principled BSDF"]


def add_picture(material, path: Path, where=None, is_color: bool = True):
    """A picture in a material. Returns its color. Without `where`, the mesh's `uv` places it."""
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(path), check_existing=True)
    node.interpolation = "Cubic"
    if not is_color:
        node.image.colorspace_settings.name = "Non-Color"
    if where:
        material.node_tree.links.new(where, node.inputs["Vector"])
    return node.outputs["Color"]


def make_oak():
    m = make_material("oak")
    nodes, links, shader = m.node_tree.nodes, m.node_tree.links, shader_of(m)
    position = nodes.new("ShaderNodeTexCoord")
    place = nodes.new("ShaderNodeMapping")
    place.inputs["Scale"].default_value = (1 / (OAK_SIDE * SCALE),) * 3
    place.inputs["Location"].default_value = (0.13, 0.36, 0)  # a nice piece of it
    links.new(position.outputs["Object"], place.inputs["Vector"])
    where = place.outputs["Vector"]

    contrast = nodes.new("ShaderNodeGamma")
    contrast.inputs["Gamma"].default_value = 1.25
    tone = nodes.new("ShaderNodeHueSaturation")
    tone.inputs["Hue"].default_value = 0.508  # a little less pink
    tone.inputs["Saturation"].default_value = 0.64
    links.new(add_picture(m, OAK_COLOR.path(), where), contrast.inputs["Color"])
    links.new(contrast.outputs["Color"], tone.inputs["Color"])
    links.new(tone.outputs["Color"], shader.inputs["Base Color"])

    shine = nodes.new("ShaderNodeMapRange")
    shine.inputs["To Min"].default_value = 0.3
    shine.inputs["To Max"].default_value = 0.62
    roughness = add_picture(m, OAK_ROUGHNESS.path(), where, is_color=False)
    links.new(roughness, shine.inputs["Value"])
    links.new(shine.outputs["Result"], shader.inputs["Roughness"])

    grain = nodes.new("ShaderNodeNormalMap")
    grain.inputs["Strength"].default_value = 0.6
    normals = add_picture(m, OAK_NORMALS.path(), where, is_color=False)
    links.new(normals, grain.inputs["Color"])
    links.new(grain.outputs["Normal"], shader.inputs["Normal"])
    return m


# --- The sidebox ----------------------------------------------------------------------------------

# From the drawing on Waveshare's product page
SIZE, THICKNESS = 86.5, 14
LCD = 71.93
# Estimated from their photos
GLASS = SIZE - 1.9
PORTS = [(0, SIZE / 2, 6.6), (15, SIZE / 2, 6.6)]  # the cable is in the first one
SPEAKER_HOLES = [((i - 5) * 2.05, -SIZE / 2 + 1, 7.6) for i in range(11)]

BRIGHTNESS = 1.3  # of the screen. White paper in the sun is about 1


def draw_glass(screen: Image.Image, folder: Path) -> Path:
    """What's on the whole glass: the screen, with the black border around it."""
    side = round(screen.width * GLASS / LCD)
    glass = Image.new("RGB", (side, side))
    glass.paste(screen, ((side - screen.width) // 2,) * 2)
    path = folder / "glass.png"
    glass.save(path)
    return path


def add_sidebox(screen: Image.Image, folder: Path) -> None:
    plastic = make_material("case", "#f3f1ec", rough=0.42, grain=0.25, grain_scale=70)
    shape = slab(SIZE, SIZE, 2.4, 0.4, THICKNESS, bevel=0.35, bevel_bottom=0.6)
    case = add("sidebox case", shape, plastic)
    sideways = Matrix.Rotation(math.radians(90), 3, "X")
    cut(
        case,
        [
            slab(GLASS + 0.04, GLASS + 0.04, 1.5, THICKNESS - 1.6, THICKNESS + 2, bevel=0.01),
            *(moved(cylinder(0.45, -1, 3, n=20), at, sideways) for at in SPEAKER_HOLES),
            *(moved(slab(9.2, 3.4, 1.7, -4, 4, bevel=0.01), at, sideways) for at in PORTS),
        ],
    )

    dark = make_material("inside", "#0b0b0c", rough=0.6)
    add("sidebox inside", slab(SIZE - 8, SIZE - 8, 1, 1.5, THICKNESS - 2, bevel=0.1), dark)
    feet = [moved(cylinder(4, 0, 0.6), (x, y, 0)) for x in (-34, 34) for y in (-34, 34)]
    add("sidebox feet", join(feet), dark)

    glass = make_material("glass", "#020203", rough=0.035)
    picture = add_picture(glass, draw_glass(screen, folder))
    glass.node_tree.links.new(picture, shader_of(glass).inputs["Emission Color"])
    shader_of(glass).inputs["Emission Strength"].default_value = BRIGHTNESS
    plate = slab(GLASS, GLASS, 1.48, THICKNESS - 1.5, THICKNESS - 0.1, bevel=0.12)
    add("sidebox glass", plate, glass, uv=plate[0][:, :2] / GLASS + 0.5)


# --- The cable ------------------------------------------------------------------------------------

# Over the desk, behind the sidebox and out of the picture
ROUTE = [(3, 105), (14, 150), (40, 195), (62, 245), (60, 310), (30, 380), (20, 460)]
CABLE_RADIUS = 2.15


def smooth_line(points: list[tuple[float, float, float]], step: float = 0.25) -> np.ndarray:
    """A smooth curve through points, as many small steps (a centripetal Catmull-Rom spline)."""
    p = np.array(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    pieces = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:], strict=False):
        lengths = [np.linalg.norm(end - start) ** 0.5 for start, end in ((a, b), (b, c), (c, d))]
        t0, t1, t2, t3 = np.cumsum([0, *lengths])
        t = np.linspace(t1, t2, 200, endpoint=False)[:, None]
        ab, bc, cd = between(a, b, t0, t1, t), between(b, c, t1, t2, t), between(c, d, t2, t3, t)
        abc, bcd = between(ab, bc, t0, t2, t), between(bc, cd, t1, t3, t)
        pieces.append(between(abc, bcd, t1, t2, t))
    line = np.concatenate(pieces)
    far = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    even = np.arange(0, far[-1], step)
    return np.column_stack([np.interp(even, far, line[:, k]) for k in range(3)])


def between(a, b, start, end, t):
    """From `a` at `start` to `b` at `end`."""
    return ((end - t) * a + (t - start) * b) / (end - start)


def braid(line: np.ndarray, radius: float, strands: int = 12, pitch: float = 26) -> Part:
    """A braided sleeve: two sets of yarn that wind opposite ways, over and under each other."""
    tangent = np.gradient(line, axis=0)
    step = np.linalg.norm(tangent[0])
    tangent /= np.linalg.norm(tangent, axis=1)[:, None]
    side = np.cross(tangent, (0, 0, 1))
    side /= np.linalg.norm(side, axis=1)[:, None]
    up = np.cross(side, tangent)

    along = np.arange(len(line))[:, None] * step * 2 * math.pi / pitch
    angle = np.linspace(0, 2 * math.pi, 144, endpoint=False)[None, :]
    left, right = strands * (angle + along) / 2, strands * (angle - along) / 2
    over = np.sin(left) * np.sin(right)  # 1 where `left` is on top, -1 where `right` is
    height = np.maximum(yarn(left) * (0.7 + 0.3 * over), yarn(right) * (0.7 - 0.3 * over))
    r = (radius - 0.4 + 0.4 * height)[..., None]
    out = np.cos(angle)[..., None] * side[:, None] + np.sin(angle)[..., None] * up[:, None]
    vertices = line[:, None] + r * out

    n, m = height.shape
    i, j = np.meshgrid(np.arange(n - 1), np.arange(m), indexing="ij")
    a, b = i * m + j, i * m + (j + 1) % m
    faces = np.stack([a, b, b + m, a + m], axis=-1).reshape(-1, 4)
    return vertices.reshape(-1, 3), faces.tolist()


def yarn(angle: np.ndarray) -> np.ndarray:
    """How high a yarn is across its width: half a circle, once every pi."""
    return np.sqrt(np.clip(1 - (2 * ((angle / math.pi) % 1) - 1) ** 2, 0, 1))


def add_cable() -> None:
    x, y, z = PORTS[0]
    rubber = make_material("plug", "#2b2c30", rough=0.5, grain=0.2)
    steel = make_material("plug tip", "#c9c9cc", rough=0.25, metal=1)
    back = Matrix.Rotation(math.radians(-90), 3, "X")  # what was up now goes away from you
    body = slab(11.8, 6.4, 3.1, 1.2, 23, bevel=1, bevel_bottom=0.5)
    add("plug", moved(body, PORTS[0], back), rubber)
    add("plug tip", moved(slab(8.3, 2.5, 1.2, -3, 2, bevel=0.1), PORTS[0], back), steel)
    neck = [slab(4.6, 4.6, 2.25, 22, 32.5, bevel=0.4)]
    for i in range(6):
        side, far = 5.6 - i * 0.12, 22.6 + i * 1.5
        neck.append(slab(side, side, 2.75, far, far + 1.1, bevel=0.3))
    add("plug neck", moved(join(neck), PORTS[0], back), rubber)

    cloth = make_material("cable", ORANGE, rough=0.85)
    shader_of(cloth).inputs["Sheen Weight"].default_value = 0.4
    on_desk = [(*spot, CABLE_RADIUS + 0.05) for spot in ROUTE]
    line = smooth_line([(x, y + 28, z), (x, y + 38, z - 0.3), *on_desk])
    add("cable", braid(line, CABLE_RADIUS), cloth)


# --- The keyboard ---------------------------------------------------------------------------------

U = 19.05  # from one key to the next
GAP, SPACE = (None, 1 / 3), ("", 6.25)
# From the back to the front: what's on each key, with its width if that's not 1
# fmt: off
ROWS = [
    ["esc", GAP, "F1", "F2", "F3", "F4", GAP, "F5", "F6", "F7", "F8", GAP, "F9", "F10", "F11",
     "F12"],
    ["~`", "!1", "@2", "#3", "$4", "%5", "^6", "&7", "*8", "(9", ")0", "_-", "+=", ("delete", 2),
     "home"],
    [("tab", 1.5), *"QWERTYUIOP", "{[", "}]", ("|\\", 1.5), "pg up"],
    [("caps lock", 1.75), *"ASDFGHJKL", ":;", "\"'", ("return", 2.25), "pg dn"],
    [("shift", 2.25), *"ZXCVBNM", "<,", ">.", "?/", ("shift", 1.75), "up", "end"],
    [("control", 1.25), ("option", 1.25), ("command", 1.25), SPACE, "cmd", "opt", "fn", "left",
     "down", "right"],
]
# fmt: on
FUNCTION_GROUPS = [(0, 1), (4 / 3, 4), (17 / 3, 4), (10, 4)]  # start and width of each, in keys
KEYS_W, KEYS_H = 16 * U, 6.25 * U
ARROWS = {"right": 0, "up": 90, "left": 180, "down": 270}
ORANGE_KEYS = {"esc", "return"}
GREY_F_KEYS = {"F5", "F6", "F7", "F8"}
PROFILE = [(9.6, 5), (9.6, 5), (8.2, 3), (7.6, 0), (8, -4), (8, -4)]  # height and lean of each row

BORDER, RIM, PLATE = 8.5, 17.5, 9  # the case around the keys, its height, and where the keys are on
CORNER = (72, -66)  # front left
LEAN = 5.5  # degrees


@dataclass(frozen=True)
class Key:
    legend: str
    x: float  # the middle of it
    row: int
    width: float  # in keys

    @property
    def y(self) -> float:
        gap = 0.25 if self.row else 0  # there's one below the function keys
        return KEYS_H - (self.row + 0.5 + gap) * U

    @property
    def is_space(self) -> bool:
        return self.legend == ""

    @property
    def has_symbols(self) -> bool:
        """Two of them, like "!1"."""
        return len(self.legend) == 2 and not self.legend.isalnum()

    @property
    def color(self) -> str:
        if self.legend in ORANGE_KEYS:
            return ORANGE
        is_plain = len(self.legend) <= 1 or self.has_symbols or self.row == 0
        return CREAM if is_plain and self.legend not in GREY_F_KEYS else GREY


def all_keys() -> Iterator[Key]:
    for row, items in enumerate(ROWS):
        x = 0
        for item in items:
            legend, width = item if isinstance(item, tuple) else (item, 1)
            if legend is not None:
                yield Key(legend, (x + width / 2) * U, row, width)
            x += width


TOP_SHIFT = 0.9  # the top of a key is a little further back than its bottom


def make_keycap(key: Key) -> tuple[Part, np.ndarray]:
    """A key with a dished top, at 0, and which of its vertices are on the top."""
    height, lean = PROFILE[key.row]
    slope = math.tan(math.radians(lean))
    base_w, base_h = key.width * U - 0.95, U - 0.95
    top_w, top_h = base_w - 5.6, base_h - 3.9
    edge = 1.35  # how wide the round edge of the top is
    drop = 0.81  # and how far it goes down
    points = {"n": 10, "side": round(14 * max(1, key.width**0.7))}

    def surface(xy: np.ndarray) -> np.ndarray:
        x, y = xy[:, 0], xy[:, 1] - TOP_SHIFT
        if key.is_space:
            return height + slope * y - 0.9 * (y / (top_h / 2)) ** 2
        # On a wide key, only the ends go up. They are like those of a normal one
        reach = np.clip(np.abs(x) - (top_w / 2 - 6.2), 0, None) / 6.2
        return height + slope * y + 0.85 * (reach**2 - 0.4)

    rings = []
    for t in np.linspace(0, 1, 8):  # up the walls, which are a little round
        bulge = 0.35 * math.sin(math.pi * t)
        w = base_w + (top_w + edge - base_w) * t + bulge
        h = base_h + (top_h + edge - base_h) * t + bulge
        xy = outline(w, h, 0.7 + 2 * t, (0, TOP_SHIFT * t), **points)
        rings.append(np.column_stack([xy, t * (surface(xy) - drop)]))
    for a in np.linspace(0, math.pi / 2, 7)[1:]:  # over the edge
        left = 1 - math.sin(a)
        w, h, r = top_w + edge * left, top_h + edge * left, 2.4 + edge * left / 2
        xy = outline(w, h, r, (0, TOP_SHIFT), **points)
        rings.append(np.column_stack([xy, surface(xy) - drop * left]))
    top_starts = (len(rings) - 1) * len(rings[0])
    for s in np.linspace(1, 0, 24)[1:]:  # and to the middle of the top
        h = max(top_h * s, 0.02)
        w = top_w - (top_h - h) if key.width > 1.2 else max(top_w * s, 0.02)
        xy = outline(w, h, 2.4 * s + 0.005, (0, TOP_SHIFT), **points)
        rings.append(np.column_stack([xy, surface(xy)]))
    vertices, faces = loft(rings)
    is_top = np.arange(len(vertices)) >= top_starts
    return (vertices, faces[1:]), is_top  # open at the bottom, or the walls look bent down there


def draw_legends(folder: Path, px: int = 40) -> Path:
    """What's written on the keys: one picture that lies over all of them, `px` pixels per mm."""
    picture = Image.new("L", (round(KEYS_W * px), round(KEYS_H * px)))
    draw = ImageDraw.Draw(picture)
    file = str(FIRA_SANS.path())
    letter, word, symbol = (ImageFont.truetype(file, round(mm * px)) for mm in (5.6, 2.75, 4.3))
    for key in all_keys():
        x, y = key.x * px, (KEYS_H - key.y - TOP_SHIFT) * px
        if key.legend in ARROWS:
            a = math.radians(ARROWS[key.legend])
            turn = np.array([[math.cos(a), -math.sin(a)], [-math.sin(a), -math.cos(a)]])
            arrow = np.array([(1.5, 0), (-0.9, 1.5), (-0.9, -1.5)]) @ turn.T * px + (x, y)
            draw.polygon([tuple(point) for point in arrow], fill=255)
        elif key.has_symbols:
            draw.text((x, y - 2.5 * px), key.legend[0], 255, symbol, anchor="mm")
            draw.text((x, y + 2.5 * px), key.legend[1], 255, symbol, anchor="mm")
        elif len(key.legend) == 1:
            draw.text((x, y - 0.2 * px), key.legend, 255, letter, anchor="mm")
        else:
            draw.text((x, y), key.legend, 255, word, anchor="mm")
    path = folder / "legends.png"
    picture.save(path)
    return path


def make_keycap_material(color: str, legends: Path):
    m = make_material(f"keys {color}", rough=0.52, grain=0.3, grain_scale=45)
    nodes, links, shader = m.node_tree.nodes, m.node_tree.links, shader_of(m)
    shader.inputs["Subsurface Weight"].default_value = 0.08
    shader.inputs["Subsurface Scale"].default_value = 0.15
    ink = nodes.new("ShaderNodeMix")
    ink.data_type = "RGBA"
    factor, bottom, top = ink.inputs[0], ink.inputs[6], ink.inputs[7]  # each type has its own
    bottom.default_value = linear(color)
    top.default_value = linear(INK_ON_ORANGE if color == ORANGE else INK)
    links.new(add_picture(m, legends, is_color=False), factor)
    links.new(ink.outputs[2], shader.inputs["Base Color"])
    return m


def add_keys(folder: Path) -> None:
    legends = draw_legends(folder)
    for color in (CREAM, GREY, ORANGE):
        parts, uvs = [], []
        for key in all_keys():
            if key.color != color:
                continue
            cap, is_top = make_keycap(key)
            vertices, faces = moved(cap, (key.x, key.y, PLATE + 7.2))
            parts.append((vertices, faces))
            # The walls get the corner of the picture, where nothing is written
            uvs.append(np.where(is_top[:, None], vertices[:, :2] / (KEYS_W, KEYS_H), 0.0005))
        add(f"keys {color}", join(parts), make_keycap_material(color, legends), np.concatenate(uvs))


def add_keyboard(folder: Path) -> None:
    before = set(bpy.data.objects)
    w, h, middle = KEYS_W + 2 * BORDER, KEYS_H + 2 * BORDER, (KEYS_W / 2, KEYS_H / 2)
    metal = make_material(
        "aluminium", "#e9e6df", rough=0.38, metal=0.6, grain=0.12, grain_scale=120
    )
    shape = slab(w, h, 9, 0, RIM, bevel=1.3, bevel_bottom=2.5, at=middle)
    case = add("keyboard case", shape, metal)

    function_row = KEYS_H - U / 2
    openings = [((x + n / 2) * U, function_row, n * U, U) for x, n in FUNCTION_GROUPS]
    openings.append((KEYS_W / 2, 2.5 * U, KEYS_W, 5 * U))
    cut(
        case,
        [slab(w + 0.6, h + 0.6, 1.4, PLATE, RIM + 5, 0.01, at=(x, y)) for x, y, w, h in openings],
    )
    dark = make_material("keyboard plate", "#26272a")
    add("keyboard plate", slab(KEYS_W, KEYS_H, 1, PLATE - 1, PLATE + 0.3, 0.1, at=middle), dark)
    add_keys(folder)

    vertices, faces = cylinder(11, RIM - 1, RIM + 13, n=360, bevel=1)
    is_side = (vertices[:, 2] > RIM + 1) & (np.hypot(vertices[:, 0], vertices[:, 1]) > 10.9)
    is_groove = np.arange(len(vertices)) % 4 < 2
    vertices[is_side & is_groove, :2] *= 0.975
    steel = make_material("knob", "#d9d6cf", rough=0.3, metal=1)
    add("keyboard knob", moved((vertices, faces), (15.05 * U, function_row, 0)), steel)

    rubber = make_material("keyboard feet", "#1b1b1d", rough=0.7)
    feet = [moved(cylinder(4.5, -3, 1), (x, 4, 0)) for x in (12, KEYS_W - 12)]
    add("keyboard feet", join(feet), rubber)
    stand = slab(KEYS_W * 0.8, 8, 3, -14, 1, bevel=1, at=(KEYS_W / 2, KEYS_H - 4))
    add("keyboard stand", stand, metal)

    place = Matrix.Translation(Vector((CORNER[0] + BORDER, CORNER[1] + BORDER, 2.2)) * SCALE)
    lean = Matrix.Rotation(math.radians(LEAN), 4, "X")
    for thing in set(bpy.data.objects) - before:
        thing.matrix_world = place @ lean


# --- Light ----------------------------------------------------------------------------------------

SUN = (-52, 38)  # azimuth and elevation, see direction_to()
# The bars of a window, as the sun sees them: where, and whether they go across
WINDOW_BARS = [(-95, False), (250, False), (150, True), (-190, True)]
# Twigs of a plant, by where their shadows start and end on the desk
TWIGS = [
    ((-260, 250), (-35, 135)),
    ((-170, 360), (-5, 215)),
    ((-300, 130), (-85, 62)),
    ((-40, 420), (95, 270)),
]


def add_light(name: str, kind: str, power: float, color: tuple[float, float, float]):
    light = bpy.data.lights.new(name, kind)
    light.energy, light.color = power, color
    thing = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(thing)
    return thing


def add_sun() -> None:
    """Morning sun that comes in through a window, past a plant. Those two are only shadows."""
    direction = direction_to(*SUN)
    turn = direction.to_track_quat("Z", "Y").to_matrix()
    sun = add_light("sun", "SUN", 4.2, (1, 0.9, 0.76))
    sun.data.angle = math.radians(1.6)
    sun.rotation_euler = turn.to_euler()

    bars = [
        slab(3000, 34, 0.1, 0, 5, 0.05, at=(0, where))
        if across
        else slab(34, 3000, 0.1, 0, 5, 0.05, at=(where, 0))
        for where, across in WINDOW_BARS
    ]
    rng = np.random.default_rng(4)  # a seed that looks nice
    seen = np.array(turn)[:, :2]  # from a spot on the desk to where the sun sees it
    twigs = []
    for start, end in TWIGS:
        twigs += make_twig(np.array((*start, 0)) @ seen, np.array((*end, 0)) @ seen, rng)
    for name, parts, distance in (("window", bars, 1500), ("plant", twigs, 330)):
        thing = add(name, join(parts))
        thing.matrix_world = Matrix.Translation(direction * distance * SCALE) @ turn.to_4x4()
        thing.visible_camera = thing.visible_glossy = thing.visible_diffuse = False


def make_twig(start: np.ndarray, end: np.ndarray, rng: np.random.Generator) -> list[Part]:
    """A twig with a leaf every 15mm, left and right in turns. They get smaller towards its end."""
    length = np.linalg.norm(end - start)
    angle = math.atan2(*(end - start)[::-1])
    bend = rng.uniform(-0.5, 0.5)
    t = np.linspace(0, math.pi, 14)
    half = np.column_stack([(1 - np.cos(t)) / 2 * 62, np.sin(t) ** 1.3 * 8.5])
    leaf = np.vstack([half, half[-2:0:-1] * (1, -1)])

    parts, at = [], start
    for i, far in enumerate(np.arange(0, length, 15)):
        heading = angle + bend * far / length
        stem = slab(17, 2.6, 0.5, 0, 1, 0.05)
        ahead = 15 * np.array([math.cos(heading), math.sin(heading)])
        parts.append(moved(stem, (*(at + ahead / 2), 0), Matrix.Rotation(heading, 3, "Z")))
        at = at + ahead
        side = -1 if i % 2 == 0 else 1
        turn = Matrix.Rotation(heading + side * rng.uniform(0.5, 1), 3, "Z")
        size = rng.uniform(0.75, 1.15) * (1.1 - 0.5 * far / length)
        flat = np.column_stack([leaf * size, np.zeros(len(leaf))])
        face = [tuple(range(len(leaf)))]
        parts.append(moved((flat, face), (*at, rng.uniform(-40, 40)), turn))
    return parts


def add_room() -> None:
    """The light from everywhere else."""
    world = bpy.data.worlds.new("room")
    bpy.context.scene.world = world
    nodes, links = world.node_tree.nodes, world.node_tree.links
    where, turn = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeMapping")
    turn.inputs["Rotation"].default_value[2] = math.radians(120)
    room = nodes.new("ShaderNodeTexEnvironment")
    room.image = bpy.data.images.load(str(ROOM.path()))
    links.new(where.outputs["Generated"], turn.inputs["Vector"])
    links.new(turn.outputs["Vector"], room.inputs["Vector"])

    # The room is warm, which makes black glass look brown. So its reflections are grey
    ray, saturation = nodes.new("ShaderNodeLightPath"), nodes.new("ShaderNodeMath")
    saturation.operation = "SUBTRACT"
    saturation.inputs[0].default_value = 1
    links.new(ray.outputs["Is Glossy Ray"], saturation.inputs[1])
    tone = nodes.new("ShaderNodeHueSaturation")
    links.new(saturation.outputs["Value"], tone.inputs["Saturation"])
    links.new(room.outputs["Color"], tone.inputs["Color"])
    links.new(tone.outputs["Color"], nodes["Background"].inputs["Color"])
    nodes["Background"].inputs["Strength"].default_value = 0.6


def add_reflection(camera, edge: tuple[float, float]) -> None:
    """Another window, which is only seen in the glass: to the right of `edge`, a spot on it."""
    width, height, away = 320, 700, 900
    spot = Vector((*edge, THICKNESS))
    ray = (spot - camera.location / SCALE).normalized()
    ray.z *= -1
    right = ray.cross((0, 0, 1)).normalized()
    window = add_light("reflection", "AREA", 4500, (0.93, 0.96, 1))
    window.data.shape = "RECTANGLE"
    window.data.size, window.data.size_y = width * SCALE, height * SCALE
    window.location = (spot + away * ray + width / 2 * right) * SCALE
    point_at(window, spot)
    window.rotation_euler.rotate_axis("Z", math.radians(14))  # not quite upright looks more real
    window.visible_diffuse = False


# --- The picture ----------------------------------------------------------------------------------


def direction_to(azimuth: float, elevation: float) -> Vector:
    """In degrees. The azimuth is 0 behind the desk, 90 to the right and 180 where you sit."""
    a, e = math.radians(azimuth), math.radians(elevation)
    return Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))


def point_at(thing, target: Vector) -> None:
    direction = target * SCALE - thing.location
    thing.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_camera(shot: Shot):
    data = bpy.data.cameras.new("camera")
    camera = bpy.data.objects.new("camera", data)
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.camera = camera

    direction = direction_to(shot.azimuth, shot.elevation)
    target = Vector(shot.target)
    camera.location = (target + shot.distance * direction) * SCALE
    point_at(camera, target)
    data.lens, data.sensor_width = 85, 36
    data.clip_end = 2000

    sharp = Vector((0, -5, THICKNESS)) * SCALE
    data.dof.use_dof = True
    data.dof.focus_distance = (camera.location - sharp).dot(direction)
    data.dof.aperture_fstop = shot.fstop * 0.001 / SCALE  # Blender takes our units for meters
    data.dof.aperture_blades = 9
    return camera


def build(screen: Image.Image, shot: Shot, folder: Path) -> None:
    """The whole scene. The pictures that it draws go into `folder`."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    add("desk", slab(2400, 1600, 6, -28, 0, bevel=2, at=(100, 200)), make_oak())
    add_sidebox(screen, folder)
    add_cable()
    add_keyboard(folder)
    add_room()
    add_sun()
    add_reflection(add_camera(shot), shot.glare)


def set_up_render(width: int, ratio: float, samples: int, out: Path) -> None:
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "METAL"

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "GPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.sample_clamp_indirect = 6  # or single bright dots stay
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width / ratio)
    scene.view_settings.view_transform = "Khronos PBR Neutral"  # keeps the colors of the screen
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(out.resolve())


def save_blend(path: Path) -> None:
    bpy.context.preferences.filepaths.save_version = 0  # no backup of the last one
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(path.resolve()))


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the sidebox on a desk")
    parser.add_argument("screen", type=Path, help="the picture on its screen. Has to be square")
    parser.add_argument("out", type=Path, help="where to put the PNG")
    parser.add_argument("--shot", choices=SHOTS, default="hero", help="default: %(default)s")
    parser.add_argument("--width", type=int, default=3840, help="default: %(default)s")
    parser.add_argument(
        "--samples", type=int, default=512, help="more is cleaner but slower. Default: %(default)s"
    )
    parser.add_argument(
        "--blend", type=Path, metavar="FILE", help="also save the scene, to open it in Blender"
    )
    args = parser.parse_args()

    screen = Image.open(args.screen).convert("RGB")
    if screen.width != screen.height:
        parser.error(f"{args.screen} is {screen.width}x{screen.height}, but it has to be square")
    shot = SHOTS[args.shot]
    with tempfile.TemporaryDirectory() as folder:
        build(screen, shot, Path(folder))
        set_up_render(args.width, shot.ratio, args.samples, args.out)
        if args.blend:
            save_blend(args.blend)
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
