"""Genera el monoplaza de Formula Uno con Blender y lo exporta a GLB.

Uso:
    blender --background --python generate_f1_car.py -- <directorio_salida>   (headless)
    python tools/run_via_mcp.py                                              (en vivo, vía MCP)

Produce:
    <salida>/f1_car.glb          -> monoplaza (solo SM_Vehicle_*) con ruedas animadas
    <salida>/f1_car_preview.png  -> render de estudio de referencia

Skills de blender-skills (arjun988, en .claude/skills/) aplicados:
  * vehicle-artist : proporciones de F1 real (5,6 m de largo, batalla 3,6 m), simetría
                     en el eje central, sistemas separados (SM_Vehicle_Body_*,
                     SM_Vehicle_Wheel_*, SM_Vehicle_Light_*), ruedas independientes animadas.
  * hard-surface   : volúmenes primarios afilados (nariz, pontones "coke bottle", cubierta
                     de motor con aleta de tiburón), alerones multi-elemento, difusor,
                     bisel por ángulo + Weighted Normal (keep sharp) y suavizado por ángulo.
  * materials      : MAT_* PBR; decoración Emelec (azul eléctrico con barniz, blanco y
                     plata), carbono, emisivo; texto "EMELEC" en el alerón trasero.
  * lighting       : estudio de tres puntos LGT_Key_Main / LGT_Fill_Soft / LGT_Rim_Back
                     en COL_Lights, suelo con sombras y cámara 3/4 (no se exportan).
  * export-pipeline: GLB con solo el vehículo, +Y arriba, modificadores aplicados y
                     verificación de dimensiones.
"""

import math
import os
import sys

import bpy
import mathutils

# Nota Blender 5.2: transform_apply() también aplica la POSICIÓN si no se indica lo
# contrario; por eso cada llamada fija location/rotation/scale de forma explícita
# (si no, el origen de las ruedas cae en el centro del auto y "orbitan" al girar).
WHEEL_SPIN_FRAMES = 24      # una vuelta de rueda por segundo a 24 fps
BEVEL_PRIMARY = 0.02        # hard-surface: bisel de bordes primarios (m)
BEVEL_SECONDARY = 0.006
SMOOTH_ANGLE = math.radians(35)


# --------------------------------------------------------------------------- escena
def output_dir() -> str:
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    default = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "models")
    target = os.path.abspath(args[0] if args else default)
    os.makedirs(target, exist_ok=True)
    return target


def reset_scene() -> None:
    # No se reinicia Blender "de fábrica": dentro del Blender abierto desactivaría el
    # addon MCP y cortaría la conexión. Se vacía la escena a mano.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for collection in (bpy.data.meshes, bpy.data.materials, bpy.data.actions,
                       bpy.data.cameras, bpy.data.lights):
        for block in list(collection):
            collection.remove(block)
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"


# --------------------------------------------------------------------------- materiales
def material(name, color, metallic=0.0, roughness=0.5, coat=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat
    bsdf.inputs["Coat Roughness"].default_value = 0.04
    return mat


def emissive(name, color, strength):
    mat = material(name, color, roughness=0.4)
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def build_materials() -> dict:
    return {
        # Decoración Emelec: azul eléctrico con barniz, blanco y plata
        "paint": material("MAT_Paint_Emelec_Blue", (0.0, 0.09, 0.62), metallic=0.45,
                          roughness=0.28, coat=1.0),
        "silver": material("MAT_Livery_Silver", (0.75, 0.76, 0.8), metallic=1.0,
                           roughness=0.22, coat=0.5),
        "white": material("MAT_Livery_White", (0.9, 0.9, 0.9), roughness=0.3, coat=0.6),
        "carbon": material("MAT_Carbon", (0.02, 0.02, 0.025), metallic=0.2,
                           roughness=0.35, coat=0.5),
        "tyre": material("MAT_Tyre_Rubber", (0.012, 0.012, 0.012), roughness=0.85),
        "compound": material("MAT_Tyre_Compound_Medium", (0.95, 0.75, 0.02), roughness=0.6),
        "rim": material("MAT_Rim_Metal", (0.35, 0.35, 0.38), metallic=1.0, roughness=0.25),
        "helmet": material("MAT_Helmet", (0.92, 0.93, 0.95), roughness=0.2, coat=1.0),
        "intake": material("MAT_Intake_Black", (0.0, 0.0, 0.0), roughness=0.9),
        "rain": emissive("MAT_Emissive_RainLight", (1.0, 0.05, 0.02), 8.0),
        "floor": material("MAT_Studio_Floor", (0.05, 0.05, 0.055), roughness=0.25),
    }


# --------------------------------------------------------------------------- geometría
def finish_surface(obj, bevel=0.0):
    """hard-surface: bisel por ángulo + Weighted Normal (keep sharp) + suavizado por ángulo."""
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
    wn = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.keep_sharp = True
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.shade_smooth_by_angle(angle=SMOOTH_ANGLE)
    obj.select_set(False)


def tapered_box(name, size, location, mat, front=(1.0, 1.0, 0.0), rear=(1.0, 1.0, 0.0),
                bevel=BEVEL_PRIMARY, rotation=(0.0, 0.0, 0.0)):
    """Caja cuyo extremo delantero (+X) y trasero (-X) se escalan en ancho/alto y se
    desplazan en Z: así salen nariz, pontones y cubierta de motor con forma real."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    for vertex in obj.data.vertices:
        width, height, z_shift = front if vertex.co.x > 0 else rear
        vertex.co.y *= width
        vertex.co.z = vertex.co.z * height + z_shift
    obj.data.materials.append(mat)
    finish_surface(obj, bevel)
    return obj


def cylinder_along_y(name, location, radius, depth, mat, vertices=32, bevel=0.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth,
                                        location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_euler = (math.radians(90), 0, 0)
    # Rotación aplicada: el eje queda en Y con rotación identidad -> la animación
    # solo modifica rotation_euler.y.
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    obj.data.materials.append(mat)
    finish_surface(obj, bevel)
    return obj


def wheel(name, location, radius, width, m):
    """vehicle-artist: rueda como objeto separado (neumático + banda de compuesto + llanta)."""
    tyre = cylinder_along_y(name, location, radius, width, m["tyre"], bevel=0.06)
    parts = [
        cylinder_along_y(f"{name}_Compound", location, radius * 0.74, width * 1.006,
                         m["compound"]),
        cylinder_along_y(f"{name}_Rim", location, radius * 0.66, width * 1.012, m["rim"],
                         vertices=16, bevel=0.01),
        cylinder_along_y(f"{name}_Nut", location, radius * 0.12, width * 1.03, m["carbon"],
                         vertices=6),
    ]
    for part in parts:
        part.parent = tyre
        part.matrix_parent_inverse = tyre.matrix_world.inverted()

    tyre.rotation_euler = (0, 0, 0)
    tyre.keyframe_insert("rotation_euler", index=1, frame=1)
    tyre.rotation_euler = (0, -2 * math.pi, 0)
    tyre.keyframe_insert("rotation_euler", index=1, frame=WHEEL_SPIN_FRAMES + 1)
    return tyre


def build_body(m) -> None:
    """Volúmenes primarios (hard-surface: la silueta primero). X = frente, Z = arriba."""
    # Suelo, tablón y difusor que sube hacia atrás
    tapered_box("Floor", (4.6, 1.35, 0.03), (-0.1, 0, 0.1), m["carbon"],
                front=(0.55, 1, 0), rear=(1.0, 1, 0), bevel=BEVEL_SECONDARY)
    tapered_box("Diffuser", (0.55, 1.0, 0.03), (-2.55, 0, 0.17), m["carbon"],
                rotation=(0, math.radians(-14), 0), bevel=BEVEL_SECONDARY)

    # Nariz: baja y se afila hacia el alerón delantero
    tapered_box("Nose", (1.45, 0.34, 0.24), (2.2, 0, 0.3), m["paint"],
                front=(0.42, 0.5, -0.08), rear=(1.0, 1.0, 0.0))

    # Monocasco y cabina
    tapered_box("Monocoque", (1.7, 0.62, 0.42), (0.75, 0, 0.42), m["paint"],
                front=(0.75, 0.75, -0.04), rear=(1.0, 1.0, 0.0))
    tapered_box("CockpitRim", (0.62, 0.48, 0.05), (0.62, 0, 0.64), m["carbon"],
                bevel=BEVEL_SECONDARY)

    # Pontones "coke bottle": anchos al frente, se estrechan y bajan hacia atrás
    for side in (-1, 1):
        tapered_box(f"Sidepod_{side}", (1.9, 0.42, 0.34), (-0.25, side * 0.5, 0.33),
                    m["paint"], front=(1.0, 1.0, 0.0), rear=(0.35, 0.45, -0.06))
        tapered_box(f"SidepodInlet_{side}", (0.05, 0.36, 0.22), (0.71, side * 0.52, 0.35),
                    m["intake"], bevel=0.0)

    # Cubierta de motor que cae hacia atrás + aleta de tiburón hasta el alerón
    tapered_box("EngineCover", (2.0, 0.5, 0.5), (-1.0, 0, 0.52), m["paint"],
                front=(1.0, 1.0, 0.0), rear=(0.3, 0.4, -0.12))
    tapered_box("SharkFin", (1.0, 0.015, 0.16), (-1.6, 0, 0.74), m["paint"],
                front=(1, 0.1, -0.07), rear=(1, 1, 0), bevel=0.003)
    tapered_box("AirBox", (0.42, 0.3, 0.3), (0.0, 0, 0.88), m["paint"],
                front=(0.8, 0.85, 0.0), rear=(1, 1, -0.02))
    tapered_box("AirBoxIntake", (0.03, 0.2, 0.18), (0.21, 0, 0.9), m["intake"], bevel=0.0)

    # Retrovisores
    for side in (-1, 1):
        tapered_box(f"MirrorStalk_{side}", (0.04, 0.22, 0.03), (0.95, side * 0.38, 0.66),
                    m["carbon"], bevel=0.0)
        tapered_box(f"Mirror_{side}", (0.06, 0.16, 0.08), (0.95, side * 0.52, 0.7),
                    m["silver"], bevel=0.01)


def build_cockpit(m) -> None:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.15, location=(0.55, 0, 0.73))
    helmet = bpy.context.active_object
    helmet.name = "Helmet"
    helmet.data.materials.append(m["helmet"])
    finish_surface(helmet)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.34, minor_radius=0.03,
                                     location=(0.58, 0, 0.88),
                                     rotation=(0, math.radians(-10), 0))
    halo = bpy.context.active_object
    halo.name = "Halo"
    halo.scale = (1.0, 0.78, 1.0)
    halo.data.materials.append(m["carbon"])
    finish_surface(halo)
    tapered_box("HaloPylon", (0.05, 0.06, 0.24), (0.93, 0, 0.76), m["carbon"], bevel=0.008)


def build_wings(m) -> None:
    # Alerón delantero de tres elementos, cada uno más alto y más inclinado
    for index, (z, angle, x, color) in enumerate(
            [(0.1, 0, 2.8, "carbon"), (0.15, 9, 2.68, "silver"), (0.2, 18, 2.58, "carbon")]):
        tapered_box(f"FrontWing_{index}", (0.3, 2.0, 0.025), (x, 0, z), m[color],
                    rotation=(0, math.radians(-angle), 0), bevel=0.006)
    for side in (-1, 1):
        tapered_box(f"FrontEndplate_{side}", (0.48, 0.025, 0.2), (2.7, side * 1.0, 0.18),
                    m["white"], bevel=0.006)

    # Alerón trasero: plano principal + flap (ranura DRS) + viga inferior
    tapered_box("RearWing_Main", (0.42, 1.1, 0.035), (-2.35, 0, 0.95), m["carbon"],
                rotation=(0, math.radians(8), 0), bevel=0.006)
    tapered_box("RearWing_Flap", (0.26, 1.1, 0.03), (-2.47, 0, 1.08), m["paint"],
                rotation=(0, math.radians(28), 0), bevel=0.006)
    tapered_box("BeamWing", (0.22, 0.9, 0.025), (-2.4, 0, 0.5), m["carbon"],
                rotation=(0, math.radians(12), 0), bevel=0.004)
    for side in (-1, 1):
        tapered_box(f"RearEndplate_{side}", (0.6, 0.025, 0.55), (-2.38, side * 0.56, 0.88),
                    m["white"], front=(1, 0.75, -0.06), bevel=0.006)
    tapered_box("SwanNeck", (0.1, 0.04, 0.4), (-2.3, 0, 0.75), m["carbon"], bevel=0.0)


LIVERY_TEXT = "EMELEC"
BOLD_FONT = "C:/Windows/Fonts/arialbd.ttf"


def livery_text(name, location, rotation, size, mat, rotation_mode="XYZ"):
    """Texto de la decoración convertido a malla (glTF no exporta curvas de texto)."""
    bpy.ops.object.text_add(location=location)
    text = bpy.context.active_object
    text.name = name
    text.data.body = LIVERY_TEXT
    text.data.size = size
    text.data.extrude = 0.002
    text.data.align_x = "CENTER"
    text.data.align_y = "CENTER"
    if os.path.exists(BOLD_FONT):
        text.data.font = bpy.data.fonts.load(BOLD_FONT, check_existing=True)
    text.rotation_mode = rotation_mode
    text.rotation_euler = rotation
    bpy.ops.object.convert(target="MESH")
    text.data.materials.clear()
    text.data.materials.append(mat)
    return text


def build_livery(m) -> None:
    # Sobre el flap del alerón trasero (inclinado 28°), legible desde delante/arriba.
    flap_angle = math.radians(28)
    normal = mathutils.Vector((math.sin(flap_angle), 0, math.cos(flap_angle)))
    on_flap = mathutils.Vector((-2.47, 0, 1.08)) + normal * 0.018
    livery_text("Livery_RearWing_Top", on_flap, (0, flap_angle, math.radians(90)), 0.15,
                m["white"], rotation_mode="ZYX")
    # En la cara exterior de cada placa lateral (blanca), en azul.
    for side, z_turn in ((-1, 0.0), (1, math.pi)):
        livery_text(f"Livery_Endplate_{side}", (-2.4, side * 0.5775, 0.88),
                    (math.radians(90), 0, z_turn), 0.11, m["paint"])


def build_suspension_and_wheels(m) -> None:
    for side in (-1, 1):
        wheel(f"Wheel_Front_{side}", (1.95, side * 0.84, 0.36), 0.36, 0.32, m)
        wheel(f"Wheel_Rear_{side}", (-1.65, side * 0.86, 0.36), 0.36, 0.42, m)
        # Doble brazo (wishbone superior e inferior) del chasis a cada rueda
        for x, inner in ((1.95, 0.25), (-1.65, 0.3)):
            for z in (0.3, 0.46):
                tapered_box(f"Wishbone_{x:+.0f}_{z}_{side}", (0.05, 0.62, 0.025),
                            (x, side * (inner + 0.29), z), m["carbon"], bevel=0.0)
    tapered_box("Light_Rain", (0.04, 0.16, 0.07), (-2.83, 0, 0.36), m["rain"], bevel=0.0)


def build_car(m) -> None:
    build_body(m)
    build_cockpit(m)
    build_wings(m)
    build_livery(m)
    build_suspension_and_wheels(m)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = WHEEL_SPIN_FRAMES
    scene.render.fps = 24


# --------------------------------------------------------------------------- estudio
def link_to_collection(obj, name: str) -> None:
    coll = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if coll.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(coll)
    for current in list(obj.users_collection):
        current.objects.unlink(obj)
    coll.objects.link(obj)


def area_light(name, location, energy, size, color=(1, 1, 1)):
    bpy.ops.object.light_add(type="AREA", location=location)
    light = bpy.context.active_object
    light.name = name
    light.data.energy = energy
    light.data.size = size
    light.data.color = color
    direction = mathutils.Vector((0, 0, 0.4)) - light.location
    light.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    link_to_collection(light, "COL_Lights")
    return light


def build_studio(m) -> None:
    """lighting: tres puntos (key 45° arriba/30° lateral, fill a 1/3, rim por detrás)."""
    area_light("LGT_Key_Main", (4.0, -4.5, 4.5), 1800, 4.0, (1.0, 0.96, 0.9))
    area_light("LGT_Fill_Soft", (-3.5, -4.0, 2.0), 600, 5.0, (0.85, 0.9, 1.0))
    area_light("LGT_Rim_Back", (-4.0, 4.5, 3.5), 2200, 3.0)

    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    floor = bpy.context.active_object
    floor.name = "SM_Studio_Floor"
    floor.data.materials.append(m["floor"])
    link_to_collection(floor, "COL_Studio")

    bpy.ops.object.camera_add(location=(6.2, -5.4, 2.4))
    camera = bpy.context.active_object
    camera.name = "CAM_Hero"
    camera.data.lens = 50
    target = mathutils.Vector((0.0, 0.0, 0.45))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    link_to_collection(camera, "COL_Studio")
    bpy.context.scene.camera = camera

    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.02, 0.022, 0.026, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    bpy.context.scene.world = world


# --------------------------------------------------------------------------- export
def apply_vehicle_naming() -> None:
    """vehicle-artist: un objeto por sistema; lo que no es rueda ni luz es carrocería.

    Renombra TODA malla sin prefijo SM_ presente en la escena: llamarla justo después
    de build_car() y antes de añadir escenografía (estudio, estadio)."""
    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj.name.startswith("SM_"):
            continue
        system = "" if obj.name.startswith(("Wheel_", "Light_")) else "Body_"
        obj.name = f"SM_Vehicle_{system}{obj.name}"


def vehicle_objects() -> list:
    return [o for o in bpy.data.objects if o.name.startswith("SM_Vehicle_")]


def measure_vehicle() -> tuple:
    """export-pipeline: verificar dimensiones conocidas (largo, ancho, alto) en metros."""
    points = [o.matrix_world @ mathutils.Vector(c) for o in vehicle_objects() for c in o.bound_box]
    xs, ys, zs = ([p[i] for p in points] for i in range(3))
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))


def export_glb(target: str) -> str:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in vehicle_objects():
        obj.select_set(True)
    path = os.path.join(target, "f1_car.glb")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,      # sin suelo, luces ni cámara del estudio
        export_apply=True,       # biseles y normales ponderadas horneados en la malla
        export_animations=True,
        export_yup=True,
    )
    bpy.ops.object.select_all(action="DESELECT")
    return path


def render_preview(target: str) -> str:
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "BLENDER_WORKBENCH"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = 128
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    path = os.path.join(target, "f1_car_preview.png")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def show_in_viewport() -> None:
    """En el Blender abierto: vista renderizada a través de la cámara del estudio."""
    if bpy.app.background:
        return
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.shading.type = "RENDERED"
                space.region_3d.view_perspective = "CAMERA"


def main() -> None:
    target = output_dir()
    reset_scene()
    materials = build_materials()
    build_car(materials)
    apply_vehicle_naming()
    build_studio(materials)
    length, width, height = measure_vehicle()
    print(f"[formula-uno] Dimensiones: largo={length:.2f} m ancho={width:.2f} m alto={height:.2f} m")
    print(f"[formula-uno] Piezas del vehículo: {len(vehicle_objects())}")
    glb = export_glb(target)
    print(f"[formula-uno] GLB exportado: {glb}")
    try:
        print(f"[formula-uno] Preview: {render_preview(target)}")
    except Exception as err:  # el render es opcional; el GLB ya está exportado
        print(f"[formula-uno] Preview omitido: {err}")
    show_in_viewport()


if __name__ == "__main__":
    main()
