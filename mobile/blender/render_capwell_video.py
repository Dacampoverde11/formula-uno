"""Video corto (10 s, 5 planos): el monoplaza Formula Uno con decoración Emelec rodando
en una pista dentro de un estadio inspirado en el Arena Capwell (ver capwell_stadium.py).

Uso:
    blender --background --python render_capwell_video.py -- <dir_salida>           video MP4
    blender --background --python render_capwell_video.py -- <dir_salida> still     1 fotograma
    blender --background --python render_capwell_video.py -- <dir_salida> preview   3 cuadros por plano

Skills aplicados:
  * vehicle-artist / hard-surface / materials: el mismo monoplaza de la app (generate_f1_car).
  * genre-racing-sports / environment-artist: estadio y pista (capwell_stadium).
  * camera-cinematography: 5 planos con intención y lente propio, cámaras CAM_[Plano]_[Ángulo]
    en COL_Cameras, objetivo EMPTY_CamTarget_Car, cortes con marcadores de cámara, grúa con
    ease-in/out y profundidad de campo en el plano heroico.
  * lighting: noche con proyectores reales en las cubiertas y cielo con resplandor urbano.
"""

import math
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import capwell_stadium as stadium  # noqa: E402
import generate_f1_car as car  # noqa: E402

FPS = 24
DURATION_FRAMES = 240              # 10 s
SPEED = 52.0                       # m/s (~187 km/h)
WHEEL_SPIN_PER_FRAME = 0.9         # rad/frame (visual; con motion blur se lee como giro)
HERO_STOP_BEFORE_END = 14.0        # m antes del final de la recta para el plano heroico
TRACK = stadium.TRACK

# Plano: (nombre, primer fotograma, intención)
SHOTS = [
    ("CAM_Establish_Aerial", 1, "Grúa descendente: escala del estadio y la pista"),
    ("CAM_Trackside_Low", 55, "A ras de pista con paneo: el auto pasa rozando la cámara"),
    ("CAM_Chase_Rear", 109, "Persecución 3/4 trasera: se lee EMELEC en el alerón"),
    ("CAM_Side_Tracking", 163, "Travelling lateral: tribunas barridas = velocidad"),
    ("CAM_Hero_Tele", 205, "Tele 85 mm de frente: el auto llega al primer plano"),
]


def args():
    argv = sys.argv
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "renders")
    out = os.path.abspath(rest[0] if rest else root)
    os.makedirs(out, exist_ok=True)
    mode = "preview" if "preview" in rest else "still" if "still" in rest else "video"
    return out, mode


# --------------------------------------------------------------------- recorrido
def start_distance() -> float:
    """Elige dónde arranca el auto para que el plano heroico (final) caiga en la recta
    superior, la más larga, y el auto termine HERO_STOP_BEFORE_END metros antes de la curva."""
    segs = TRACK._segments()
    top_end = segs[0][3] + segs[1][3] + segs[2][3]
    return (top_end - HERO_STOP_BEFORE_END) - SPEED * (DURATION_FRAMES - 1) / FPS


S0 = start_distance()


def distance_at(frame: int) -> float:
    return S0 + SPEED * (frame - 1) / FPS


def build_car_rig():
    materials = car.build_materials()
    car.build_car(materials)
    car.apply_vehicle_naming()

    bpy.ops.object.empty_add(type="PLAIN_AXES", location=(0, 0, 0))
    rig = bpy.context.active_object
    rig.name = "CarRig"
    for obj in car.vehicle_objects():
        if obj.parent is None:
            obj.parent = rig
    for obj in car.vehicle_objects():
        if obj.name.startswith("SM_Vehicle_Wheel_") and obj.parent is rig:
            obj.animation_data_clear()
            obj.driver_add("rotation_euler", 1).driver.expression = \
                f"-frame*{WHEEL_SPIN_PER_FRAME}"

    # Un keyframe lineal por fotograma siguiendo TrackPath (rumbo "desenrollado" para
    # que el auto nunca gire 360° de golpe al cruzar ±180°).
    prefs = bpy.context.preferences.edit
    previous = prefs.keyframe_new_interpolation_type
    prefs.keyframe_new_interpolation_type = "LINEAR"
    heading_prev = None
    for frame in range(1, DURATION_FRAMES + 1):
        x, y, heading = TRACK.point(distance_at(frame))
        if heading_prev is not None:
            heading += 2 * math.pi * round((heading_prev - heading) / (2 * math.pi))
        heading_prev = heading
        rig.location = (x, y, 0)
        rig.rotation_euler = (0, 0, heading)
        rig.keyframe_insert("location", frame=frame)
        rig.keyframe_insert("rotation_euler", index=2, frame=frame)
    prefs.keyframe_new_interpolation_type = previous
    return rig


# ----------------------------------------------------------------------- cámaras
def new_camera(col, name, lens, location, target, parent=None):
    cam = bpy.data.objects.new(name, bpy.data.cameras.new(name))
    col.objects.link(cam)
    cam.data.lens = lens
    cam.data.sensor_fit = "HORIZONTAL"
    cam.data.sensor_width = 36.0          # lentes en equivalente full-frame
    cam.data.clip_end = 1000
    cam.parent = parent
    cam.location = location
    look = cam.constraints.new("TRACK_TO")
    look.target = target
    look.track_axis = "TRACK_NEGATIVE_Z"
    look.up_axis = "UP_Y"
    return cam


def build_cameras(rig):
    col = bpy.data.collections.new("COL_Cameras")
    bpy.context.scene.collection.children.link(col)
    target = bpy.data.objects.new("EMPTY_CamTarget_Car", None)
    col.objects.link(target)
    target.parent = rig
    target.location = (0.3, 0, 0.5)

    def track_point(distance, offset, z):
        x, y, _ = TRACK.point(distance, offset)
        return (x, y, z)

    cams = {}
    # 1. Grúa: gran angular alto que baja con ease-in/out (keyframes Bézier por defecto)
    aerial = new_camera(col, "CAM_Establish_Aerial", 22, (-30, -190, 120), target)
    aerial.keyframe_insert("location", frame=SHOTS[0][1])
    aerial.location = (-5, -165, 100)
    aerial.keyframe_insert("location", frame=SHOTS[1][1] - 1)
    cams[aerial.name] = aerial
    # 2. A ras de pista, en el borde exterior, paneando al pasar el auto
    pass_frame = (SHOTS[1][1] + SHOTS[2][1]) // 2 + 14
    cams["CAM_Trackside_Low"] = new_camera(
        col, "CAM_Trackside_Low", 28, track_point(distance_at(pass_frame), 5.2, 0.6), target)
    # 3. Persecución 3/4 trasera enganchada al auto
    cams["CAM_Chase_Rear"] = new_camera(col, "CAM_Chase_Rear", 35, (-10.5, -4.5, 2.6),
                                        target, parent=rig)
    # 4. Travelling lateral por el lado interior (izquierda = +Y local), delante de las
    #    vallas: por fuera la cámara quedaba dentro del muro de la tribuna.
    cams["CAM_Side_Tracking"] = new_camera(col, "CAM_Side_Tracking", 35, (0.8, 6.4, 1.1),
                                           target, parent=rig)
    # 5. Tele heroico de frente, bajo, con profundidad de campo sobre el auto
    hero = new_camera(col, "CAM_Hero_Tele", 85,
                      track_point(distance_at(DURATION_FRAMES) + 12, -2.5, 0.7), target)
    hero.data.dof.use_dof = True
    hero.data.dof.focus_object = target
    hero.data.dof.aperture_fstop = 2.8
    cams[hero.name] = hero

    # Cortes: un marcador por plano con su cámara asignada
    scene = bpy.context.scene
    for name, frame, _ in SHOTS:
        scene.timeline_markers.new(name, frame=frame).camera = cams[name]
    scene.camera = cams[SHOTS[0][0]]
    return cams


# ------------------------------------------------------------------- iluminación
def build_lighting():
    """Cielo nocturno con resplandor urbano en el horizonte + luna fría de relleno.
    La luz principal son los proyectores de las cubiertas (capwell_stadium)."""
    world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    coords = nodes.new("ShaderNodeTexCoord")
    xyz = nodes.new("ShaderNodeSeparateXYZ")
    links.new(coords.outputs["Generated"], xyz.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.035, 0.018, 0.01, 1)  # resplandor naranja
    ramp.color_ramp.elements[1].position = 0.35
    ramp.color_ramp.elements[1].color = (0.004, 0.005, 0.015, 1)
    links.new(xyz.outputs["Z"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], nodes["Background"].inputs["Color"])
    bpy.context.scene.world = world

    bpy.ops.object.light_add(type="SUN")
    moon = bpy.context.active_object
    moon.name = "LGT_Fill_Moon"
    moon.data.energy = 0.9
    moon.data.color = (0.7, 0.8, 1.0)
    moon.rotation_euler = (math.radians(50), 0, math.radians(-40))


# ------------------------------------------------------------------------ render
def configure_render(out_dir, mode):
    scene = bpy.context.scene
    for engine in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            scene.render.engine = engine
            break
        except TypeError:
            continue
    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = 32
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.5
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 50 if mode == "preview" else 100
    scene.render.fps = FPS
    scene.frame_start = 1
    scene.frame_end = DURATION_FRAMES
    if mode != "video":
        return
    settings = scene.render.image_settings
    if hasattr(settings, "media_type"):   # Blender 5.x
        settings.media_type = "VIDEO"
    settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "HIGH"
    scene.render.filepath = os.path.join(out_dir, "formula_uno_capwell.mp4")


def render_frame(path, frame):
    scene = bpy.context.scene
    scene.frame_set(frame)                 # los marcadores cambian la cámara activa
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print(f"[formula-uno] Render listo en {path}")


def main():
    out_dir, mode = args()
    car.reset_scene()
    # El auto va PRIMERO: apply_vehicle_naming() renombra como SM_Vehicle_* toda malla
    # que exista en ese momento; si el estadio ya estuviera, viajaría pegado al auto.
    rig = build_car_rig()
    stadium.build_stadium()
    build_lighting()
    build_cameras(rig)
    configure_render(out_dir, mode)
    if mode == "preview":
        ends = [s[1] for s in SHOTS[1:]] + [DURATION_FRAMES + 1]
        for i, ((name, start, _), end) in enumerate(zip(SHOTS, ends), 1):
            for tag, frame in (("a", start), ("b", (start + end - 1) // 2), ("c", end - 1)):
                render_frame(os.path.join(out_dir, f"preview_{i}{tag}_{name}.png"), frame)
    elif mode == "still":
        render_frame(os.path.join(out_dir, "capwell_still.png"), 130)
    else:
        bpy.ops.render.render(animation=True)
        print(f"[formula-uno] Render listo en {bpy.context.scene.render.filepath}")


if __name__ == "__main__":
    main()
