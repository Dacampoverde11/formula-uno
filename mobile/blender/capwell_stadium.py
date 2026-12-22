"""Estadio inspirado en el Arena Capwell (Guayaquil) para el video del monoplaza.

Referencia: foto aérea de la reinauguración (08-02-2017, Agencia Andes, CC BY-SA 2.0):
  * planta RECTANGULAR, tribunas pegadas a la cancha en los 4 lados (sin óvalo);
  * dos bandejas con una franja de palcos vidriados entre ellas;
  * cubierta plana con faldón azul oscuro y el cántico en letras blancas
    "Y YA LO VE, Y YA LO VE ... ES EL EQUIPO DE EMELEC";
  * bloques de concreto blanco en las esquinas, vallas LED al borde de la cancha,
    pantalla gigante en una cabecera y la ciudad iluminada detrás.
Licencia creativa: entre la cancha y las tribunas se abre una pista de asfalto para el F1
(el estadio real no la tiene). Skills aplicados: genre-racing-sports (bordes de pista
legibles a alta velocidad, pianos azul/blanco, kit modular de tribunas, colores del
equipo), environment-artist/set-dressing (público, pantalla, ciudad) y lighting
(cada luz tiene su luminaria visible en la cubierta).
"""

import math
import os
from dataclasses import dataclass

import bmesh
import bpy

PITCH_HALF = (52.5, 34.0)          # cancha 105 x 68 m (dato oficial)
STAND_FRONT = (69.0, 51.0)         # cara interior de las tribunas
STAND_DEPTH = 38.0
ROOF_Z = 33.0
TRACK_HALF_WIDTH = 6.0
BOLD_FONT = "C:/Windows/Fonts/arialbd.ttf"
CHANT = "Y YA LO VE,  Y YA LO VE,  ES EL EQUIPO DE EMELEC"


# --------------------------------------------------------------------------- pista
@dataclass(frozen=True)
class TrackPath:
    """Línea central de la pista: rectángulo de esquinas redondeadas, sentido antihorario.

    point(s, offset) devuelve (x, y, rumbo) a s metros recorridos; offset > 0 es hacia
    afuera (derecha del sentido de marcha). Una sola fuente de verdad para la pista,
    sus líneas, los pianos, el recorrido del auto y la ubicación de las cámaras.
    """

    half_x: float = 61.5
    half_y: float = 43.0
    radius: float = 12.0          # <= 12.9 m para que la esquina de la cancha quede
                                  # dentro de las vallas LED (offset -7.4 m)

    def _segments(self):
        hx, hy, r = self.half_x, self.half_y, self.radius
        sx, sy = hx - r, hy - r
        return [
            ("line", (hx, -sy), math.pi / 2, 2 * sy),
            ("arc", (sx, sy), 0.0, r * math.pi / 2),
            ("line", (sx, hy), math.pi, 2 * sx),
            ("arc", (-sx, sy), math.pi / 2, r * math.pi / 2),
            ("line", (-hx, sy), -math.pi / 2, 2 * sy),
            ("arc", (-sx, -sy), math.pi, r * math.pi / 2),
            ("line", (-sx, -hy), 0.0, 2 * sx),
            ("arc", (sx, -sy), -math.pi / 2, r * math.pi / 2),
        ]

    @property
    def length(self) -> float:
        return sum(seg[3] for seg in self._segments())

    def point(self, s: float, offset: float = 0.0) -> tuple[float, float, float]:
        s %= self.length
        for kind, origin, angle, seg_len in self._segments():
            if s <= seg_len:
                break
            s -= seg_len
        if kind == "line":
            heading = angle
            x = origin[0] + s * math.cos(angle)
            y = origin[1] + s * math.sin(angle)
        else:                                   # origin = centro, angle = ángulo inicial
            theta = angle + s / self.radius
            x = origin[0] + self.radius * math.cos(theta)
            y = origin[1] + self.radius * math.sin(theta)
            heading = theta + math.pi / 2
        # Normal exterior = derecha del rumbo
        return x + offset * math.sin(heading), y - offset * math.cos(heading), heading

    def is_corner(self, s: float) -> bool:
        s %= self.length
        for kind, _, _, seg_len in self._segments():
            if s <= seg_len:
                return kind == "arc"
            s -= seg_len
        return False

    def samples(self, step: float = 1.0) -> list[float]:
        count = int(self.length / step)
        return [i * self.length / count for i in range(count)]


TRACK = TrackPath()


# ----------------------------------------------------------------------- materiales
def mat(name, color, roughness=0.5, metallic=0.0, emission=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*color, 1)
        bsdf.inputs["Emission Strength"].default_value = emission
    return m


def crowd_material():
    """Tribuna llena: camisetas azules/blancas por celda y flashes de celulares (la foto
    de referencia muestra el estadio repleto con luces de teléfonos)."""
    m = mat("MAT_Stand_Crowd", (0.0, 0.1, 0.55), roughness=0.8)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")
    cells = nodes.new("ShaderNodeTexVoronoi")
    cells.inputs["Scale"].default_value = 2.2
    links.new(coords.outputs["Object"], cells.inputs["Vector"])
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(cells.outputs["Color"], split.inputs["Color"])
    ramp = nodes.new("ShaderNodeValToRGB")          # R aleatorio -> color del hincha
    els = ramp.color_ramp.elements
    ramp.color_ramp.interpolation = "CONSTANT"
    els[0].position, els[0].color = 0.0, (0.0, 0.06, 0.45, 1)     # camiseta azul
    els[1].position, els[1].color = 0.68, (0.75, 0.78, 0.82, 1)   # camiseta blanca
    third = els.new(0.85)
    third.color = (0.25, 0.14, 0.09, 1)                           # piel / oscuro
    links.new(split.outputs["Red"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    flash = nodes.new("ShaderNodeMath")             # G > 0.985 -> flash de celular
    flash.operation = "GREATER_THAN"
    flash.inputs[1].default_value = 0.985
    links.new(split.outputs["Green"], flash.inputs[0])
    strength = nodes.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    strength.inputs[1].default_value = 6.0
    links.new(flash.outputs[0], strength.inputs[0])
    bsdf.inputs["Emission Color"].default_value = (1.0, 1.0, 1.0, 1)
    links.new(strength.outputs[0], bsdf.inputs["Emission Strength"])
    return m


def striped_grass():
    """Césped con franjas de corte cada 5.25 m (105 m / 20)."""
    m = mat("MAT_Pitch_Grass", (0.03, 0.22, 0.04), roughness=0.9)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    coords = nodes.new("ShaderNodeTexCoord")
    xyz = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Object"], xyz.inputs["Vector"])
    scale = nodes.new("ShaderNodeMath")
    scale.operation = "DIVIDE"
    scale.inputs[1].default_value = 10.5
    links.new(xyz.outputs["X"], scale.inputs[0])
    fract = nodes.new("ShaderNodeMath")
    fract.operation = "FRACT"
    links.new(scale.outputs[0], fract.inputs[0])
    band = nodes.new("ShaderNodeMath")
    band.operation = "GREATER_THAN"
    band.inputs[1].default_value = 0.5
    links.new(fract.outputs[0], band.inputs[0])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.03, 0.2, 0.035, 1)
    mix.inputs["B"].default_value = (0.05, 0.3, 0.06, 1)
    links.new(band.outputs[0], mix.inputs["Factor"])
    links.new(mix.outputs["Result"], nodes["Principled BSDF"].inputs["Base Color"])
    return m


def city_material():
    m = mat("MAT_City_Lights", (0.0, 0.0, 0.0), roughness=1.0)
    nodes, links = m.node_tree.nodes, m.node_tree.links
    bsdf = nodes["Principled BSDF"]
    coords = nodes.new("ShaderNodeTexCoord")
    cells = nodes.new("ShaderNodeTexVoronoi")
    cells.inputs["Scale"].default_value = 0.9
    links.new(coords.outputs["Object"], cells.inputs["Vector"])
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(cells.outputs["Color"], split.inputs["Color"])
    lit = nodes.new("ShaderNodeMath")
    lit.operation = "GREATER_THAN"
    lit.inputs[1].default_value = 0.93
    links.new(split.outputs["Red"], lit.inputs[0])
    strength = nodes.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    strength.inputs[1].default_value = 4.0
    links.new(lit.outputs[0], strength.inputs[0])
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.7, 0.35, 1)
    links.new(strength.outputs[0], bsdf.inputs["Emission Strength"])
    return m


def build_materials():
    return {
        "asphalt": mat("MAT_Track_Asphalt", (0.022, 0.022, 0.025), roughness=0.85),
        "apron": mat("MAT_Apron_Concrete", (0.09, 0.095, 0.11), roughness=0.9),
        "grass": striped_grass(),
        "white": mat("MAT_Line_White", (0.95, 0.95, 0.95), roughness=0.4),
        "kerb_blue": mat("MAT_Kerb_Blue", (0.0, 0.09, 0.62), roughness=0.5),
        "concrete": mat("MAT_Concrete_White", (0.78, 0.79, 0.8), roughness=0.7),
        "structure": mat("MAT_Structure_Grey", (0.38, 0.39, 0.42), roughness=0.8),
        "ground": mat("MAT_City_Ground", (0.012, 0.012, 0.014), roughness=1.0),
        "crowd": crowd_material(),
        "glass": mat("MAT_Suites_Glass", (0.25, 0.35, 0.5), roughness=0.1, emission=1.2),
        "fascia": mat("MAT_Roof_Fascia_Navy", (0.01, 0.03, 0.14), roughness=0.5),
        "lamp": mat("MAT_Floodlight_Strip", (1.0, 0.97, 0.9), emission=30.0),
        "led_white": mat("MAT_LED_White", (0.9, 0.93, 1.0), emission=3.0),
        "led_blue": mat("MAT_LED_Blue", (0.0, 0.12, 0.9), emission=4.0),
        "screen": mat("MAT_Screen_Blue", (0.0, 0.08, 0.5), emission=2.5),
        "screen_text": mat("MAT_Screen_Text", (1.0, 1.0, 1.0), emission=6.0),
        "chant": mat("MAT_Chant_Letters", (1.0, 1.0, 1.0), emission=2.5),
        "city": city_material(),
    }


# ------------------------------------------------------------------------ geometría
def mesh_object(name, build):
    """Crea un objeto de malla llenando un bmesh con build(bm) -> material por cara."""
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bm = bmesh.new()
    build(bm)
    bm.to_mesh(mesh)
    bm.free()
    return obj


def track_strip(name, offset, width, z, materials, pick=lambda s: 0, step=1.0):
    """Cinta plana que sigue la pista (asfalto, líneas, pianos). pick(s) elige material."""
    samples = TRACK.samples(step)

    def build(bm):
        inner, outer = [], []
        for s in samples:
            ix, iy, _ = TRACK.point(s, offset - width / 2)
            ox, oy, _ = TRACK.point(s, offset + width / 2)
            inner.append(bm.verts.new((ix, iy, z)))
            outer.append(bm.verts.new((ox, oy, z)))
        n = len(samples)
        for i in range(n):
            j = (i + 1) % n
            face = bm.faces.new((inner[i], outer[i], outer[j], inner[j]))
            face.material_index = pick(samples[i])

    obj = mesh_object(name, build)
    for m in materials:
        obj.data.materials.append(m)
    return obj


def track_wall(name, offset, height, materials, pick=lambda s: 0, z0=0.0, step=1.0):
    """Pared vertical que sigue la pista (vallas LED)."""
    samples = TRACK.samples(step)

    def build(bm):
        low, high = [], []
        for s in samples:
            x, y, _ = TRACK.point(s, offset)
            low.append(bm.verts.new((x, y, z0)))
            high.append(bm.verts.new((x, y, z0 + height)))
        n = len(samples)
        for i in range(n):
            j = (i + 1) % n
            face = bm.faces.new((low[i], low[j], high[j], high[i]))
            face.material_index = pick(samples[i])

    obj = mesh_object(name, build)
    for m in materials:
        obj.data.materials.append(m)
    return obj


def track_fill(name, offset, z, material):
    """Superficie cerrada dentro de la curva offset (el césped)."""
    def build(bm):
        verts = [bm.verts.new((*TRACK.point(s, offset)[:2], z)) for s in TRACK.samples(1.0)]
        bm.faces.new(verts)

    obj = mesh_object(name, build)
    obj.data.materials.append(material)
    return obj


def box(name, center, size, material):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    return obj


def flat_rect_lines(name, rects, width, z, material):
    """Líneas de la cancha a partir de rectángulos (cx, cy, half_w, half_h) y círculos."""
    def build(bm):
        def quad(x0, y0, x1, y1):
            bm.faces.new([bm.verts.new(p) for p in
                          ((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))])

        w = width / 2
        for kind, *data in rects:
            if kind == "rect":
                cx, cy, hw, hh = data
                quad(cx - hw - w, cy - hh - w, cx + hw + w, cy - hh + w)
                quad(cx - hw - w, cy + hh - w, cx + hw + w, cy + hh + w)
                quad(cx - hw - w, cy - hh - w, cx - hw + w, cy + hh + w)
                quad(cx + hw - w, cy - hh - w, cx + hw + w, cy + hh + w)
            else:                                    # ("circle", cx, cy, r)
                cx, cy, r = data
                n = 64
                for i in range(n):
                    a0, a1 = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
                    pts = [(cx + rr * math.cos(a), cy + rr * math.sin(a), z)
                           for rr, a in ((r - w, a0), (r + w, a0), (r + w, a1), (r - w, a1))]
                    bm.faces.new([bm.verts.new(p) for p in pts])

    obj = mesh_object(name, build)
    obj.data.materials.append(material)
    return obj


def text_on(parent, body, local_loc, size, material, name):
    """Texto en el plano local XZ mirando hacia -Y local (hacia la cancha)."""
    bpy.ops.object.text_add()
    text = bpy.context.active_object
    text.name = name
    text.data.body = body
    text.data.size = size
    text.data.extrude = 0.03
    text.data.align_x = "CENTER"
    text.data.align_y = "CENTER"
    if os.path.exists(BOLD_FONT):
        text.data.font = bpy.data.fonts.load(BOLD_FONT, check_existing=True)
    text.data.materials.append(material)
    text.parent = parent
    text.location = local_loc
    text.rotation_euler = (math.radians(90), 0, 0)
    return text


# ------------------------------------------------------------------------ estadio
# Perfil de tribuna (profundidad d desde el frente, altura z) y material de cada tramo.
# 0 estructura, 1 público, 2 palcos vidriados.
STAND_PROFILE = [
    ((0.0, 0.0), 0), ((0.0, 1.6), 1), ((15.0, 11.0), 0), ((15.0, 11.4), 2),
    ((15.0, 14.2), 0), ((17.5, 14.2), 1), ((STAND_DEPTH - 3, 29.0), 0),
    ((STAND_DEPTH, 29.0), 0), ((STAND_DEPTH, 0.0), 0),
]


def stand(name, length, location, rotation_z, m):
    def build(bm):
        half = length / 2
        left = [bm.verts.new((-half, d, z)) for (d, z), _ in STAND_PROFILE]
        right = [bm.verts.new((half, d, z)) for (d, z), _ in STAND_PROFILE]
        n = len(STAND_PROFILE)
        for i in range(n):
            j = (i + 1) % n
            face = bm.faces.new((left[i], left[j], right[j], right[i]))
            face.material_index = STAND_PROFILE[i][1]
        bm.faces.new(list(reversed(left)))
        bm.faces.new(right)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    obj = mesh_object(name, build)
    for key in ("structure", "crowd", "glass"):
        obj.data.materials.append(m[key])
    obj.location = location
    obj.rotation_euler = (0, 0, rotation_z)

    # Cubierta: losa sobre la bandeja alta + faldón azul marino con letras blancas
    roof = box(f"{name}_Roof", (0, STAND_DEPTH / 2 + 5, ROOF_Z + 1.2),
               (length, STAND_DEPTH - 8, 0.6), m["structure"])
    fascia = box(f"{name}_Fascia", (0, 9.0, ROOF_Z), (length, 0.5, 3.4), m["fascia"])
    strip = box(f"{name}_FloodStrip", (0, 9.6, ROOF_Z - 1.9), (length - 4, 1.2, 0.25), m["lamp"])
    for part in (roof, fascia, strip):
        part.parent = obj
    return obj


def add_floodlights(stand_obj, length, count):
    """Proyectores reales bajo la tira luminosa del faldón (luz motivada)."""
    for i in range(count):
        x = -length / 2 + length * (i + 0.5) / count
        bpy.ops.object.light_add(type="SPOT")
        light = bpy.context.active_object
        light.name = f"LGT_Key_Flood_{stand_obj.name}_{i}"
        light.data.energy = 45000
        light.data.spot_size = math.radians(75)
        light.data.spot_blend = 0.6
        light.data.color = (1.0, 0.97, 0.92)
        light.parent = stand_obj
        light.location = (x, 9.6, ROOF_Z - 2.2)
        light.rotation_euler = (math.radians(-30), 0, 0)


def build_stands(m):
    fx, fy = STAND_FRONT
    sides = [  # nombre, largo, ubicación, rotación, texto del faldón, proyectores
        ("Stand_North", 2 * fx, (0, fy, 0), 0.0, CHANT, 5),
        ("Stand_South", 2 * fx, (0, -fy, 0), math.pi, "ESTADIO  GEORGE  CAPWELL", 5),
        ("Stand_East", 2 * fy, (fx, 0, 0), -math.pi / 2, "EMELEC", 3),
        ("Stand_West", 2 * fy, (-fx, 0, 0), math.pi / 2, "EMELEC", 3),
    ]
    stands = {}
    for name, length, loc, rot, label, lights in sides:
        obj = stand(name, length, loc, rot, m)
        text_on(obj, label, (0, 8.7, ROOF_Z), 2.0, m["chant"], f"{name}_Chant")
        add_floodlights(obj, length, lights)
        stands[name] = obj

    # Bloques de concreto blanco en las esquinas (como en la foto de referencia)
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = sx * (fx + STAND_DEPTH / 2), sy * (fy + STAND_DEPTH / 2)
            box(f"Corner_Block_{sx}_{sy}", (cx, cy, 12), (STAND_DEPTH, STAND_DEPTH, 24),
                m["concrete"])

    # Pantalla gigante sobre la cabecera este
    screen = box("Screen_East", (0, 22, ROOF_Z + 6.5), (24, 0.6, 9), m["screen"])
    screen.parent = stands["Stand_East"]
    text_on(stands["Stand_East"], "EMELEC", (0, 21.6, ROOF_Z + 7.8), 3.4,
            m["screen_text"], "Screen_East_Text")
    text_on(stands["Stand_East"], "ARENA CAPWELL", (0, 21.6, ROOF_Z + 4.6), 1.6,
            m["screen_text"], "Screen_East_Sub")


def build_field(m):
    fx, fy = STAND_FRONT
    box("Ground_Apron", (0, 0, -0.05), (2 * fx, 2 * fy, 0.1), m["apron"])
    track_strip("Track_Asphalt", 0.0, 2 * TRACK_HALF_WIDTH, 0.01, [m["asphalt"]])
    for side in (-1, 1):
        track_strip(f"Track_EdgeLine_{side}", side * (TRACK_HALF_WIDTH - 0.3), 0.25, 0.02,
                    [m["white"]], step=0.5)
    # Pianos azul/blanco (colores del equipo) en el interior de las curvas
    track_strip("Track_Kerbs", -(TRACK_HALF_WIDTH + 0.6), 1.2, 0.025,
                [m["white"], m["kerb_blue"], m["apron"]], step=0.75,
                pick=lambda s: int(s / 1.5) % 2 if TRACK.is_corner(s) else 2)
    # Césped dentro de las vallas, líneas reglamentarias y arcos
    track_fill("Pitch_Grass", -7.2, 0.02, m["grass"])
    px, py = PITCH_HALF
    lines = [("rect", 0, 0, px, py), ("circle", 0, 0, 9.15), ("circle", 0, 0, 0.15)]
    for sx in (-1, 1):
        lines += [("rect", sx * (px - 8.25), 0, 8.25, 20.16),
                  ("rect", sx * (px - 2.75), 0, 2.75, 9.16)]
    flat_rect_lines("Pitch_Lines", lines, 0.12, 0.03, m["white"])
    box("Pitch_Halfway", (0, 0, 0.03), (0.12, 2 * py, 0.002), m["white"])
    for sx in (-1, 1):
        for dy in (-3.66, 3.66):
            box(f"Goal_Post_{sx}_{dy}", (sx * px, dy, 1.22), (0.12, 0.12, 2.44), m["white"])
        box(f"Goal_Bar_{sx}", (sx * px, 0, 2.44), (0.12, 7.44, 0.12), m["white"])
    # Vallas LED: tramos blancos y azules de 6 m entre la cancha y la pista
    track_wall("LED_Boards", -(TRACK_HALF_WIDTH + 1.4), 0.9, [m["led_white"], m["led_blue"]],
               pick=lambda s: int(s / 6) % 2)


def build_city(m):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=320, depth=40,
                                        location=(0, 0, 8), end_fill_type="NOTHING")
    city = bpy.context.active_object
    city.name = "City_Backdrop"
    city.data.materials.append(m["city"])
    # Suelo de la ciudad: sin él, bajo el horizonte se veía el color del cielo
    bpy.ops.mesh.primitive_circle_add(vertices=96, radius=320, fill_type="NGON",
                                      location=(0, 0, -0.12))
    ground = bpy.context.active_object
    ground.name = "City_Ground"
    ground.data.materials.append(m["ground"])


def build_stadium():
    """Construye todo el estadio. Llamar DESPUÉS de crear el auto (ver render script)."""
    m = build_materials()
    build_field(m)
    build_stands(m)
    build_city(m)
    return m
