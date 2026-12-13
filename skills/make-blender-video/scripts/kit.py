"""Библиотека приёмов для Blender: из неё собран ролик film.py, из неё же собирается ваша сцена.

Оси: плоскость XY — экран, Y вверх, Z — к зрителю. Камера и свет смотрят по этим осям.
Работает внутри Blender 5.x:  blender -b --factory-startup -P film.py -- build/project.json stills
"""
from __future__ import annotations

import json
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

D = bpy.data
PROJECT: dict = {}
STYLE: dict = {}


# ═════════════ проект и цвета ═════════════
def load_project():
    """Читает build/project.json, который подготовил video.py, и очищает Blender."""
    for out in (sys.stdout, sys.stderr):
        if hasattr(out, "reconfigure"):
            out.reconfigure(encoding="utf-8", errors="replace")   # в Windows Blender иначе падает на русских буквах
    if bpy.app.version < (5, 0, 0):
        sys.exit(f"ОШИБКА: нужен Blender 5.0 или новее, а это {bpy.app.version_string}")
    args = sys.argv[sys.argv.index("--") + 1:]
    with open(args[0], encoding="utf-8") as f:
        PROJECT.update(json.load(f))
    PROJECT["args"] = args[1:] or ["stills"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    c = dict(PROJECT["colors"])
    c.setdefault("primary_light", blend(c["primary"], "#FFFFFF", 0.35))
    c.setdefault("primary_deep", scale(c["primary"], 0.62))
    c.setdefault("magenta", blend(c["primary"], c["violet"], 0.55))
    STYLE.update(c)
    return PROJECT


def rgb(h):
    return [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def to_hex(c):
    return "#" + "".join(f"{round(max(0, min(1, v)) * 255):02X}" for v in c)


def blend(a, b, t):
    return to_hex([x + (y - x) * t for x, y in zip(rgb(a), rgb(b))])


def scale(a, k):
    return to_hex([x * k for x in rgb(a)])


def lin(h, a=1.0):
    """Цвет #RRGGBB → линейный, каким его ждёт рендер."""
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb(h)) + (a,)


def calm(h, level=0.34):
    """Во сколько раз ослабить свет на предмете цвета h: светлые фирменные цвета иначе выгорают."""
    r, g, b, _ = lin(h)
    return min(1.0, level / (0.2126 * r + 0.7152 * g + 0.0722 * b))


def vec(*a):
    return Vector(a)


def look(eye, target):
    """Поворот камеры или света: смотрит из точки в точку, верх кадра — ось Y.
    Обычный to_track_quat считает верхом ось Z, и камера ложится на бок."""
    z = (Vector(eye) - Vector(target)).normalized()
    x = Vector((0, 1, 0)).cross(z).normalized()
    return Matrix((x, z.cross(x), z)).transposed().to_quaternion()


# ═════════════ сцена и рендер ═════════════
def pick_gpu():
    """Включает видеокарту, какая есть; без неё считает процессор."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == kind
            return kind
    return "CPU"


def new_scene(name, frames, world=0.35):
    """Сцена с настройками рендера: смазывание движения, шумоподавление, свечение на ярких местах."""
    v = PROJECT["video"]
    s = D.scenes.new(name)
    s.frame_start, s.frame_end = frames
    r = s.render
    r.engine, r.fps = "CYCLES", v["fps"]
    r.resolution_x, r.resolution_y = v["width"], v["height"]
    r.use_motion_blur, r.motion_blur_shutter = True, 0.5
    r.dither_intensity, r.use_persistent_data, r.use_stamp = 1.0, True, False
    r.image_settings.file_format, r.image_settings.color_mode = "PNG", "RGB"
    c = s.cycles
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = v["samples"], True, 0.02
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    c.denoising_input_passes, c.denoising_prefilter = "RGB_ALBEDO_NORMAL", "ACCURATE"
    c.max_bounces, c.transmission_bounces, c.transparent_max_bounces, c.glossy_bounces, c.diffuse_bounces = 10, 8, 16, 4, 3
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect, c.blur_glossy = 6, 0.5
    # «Khronos PBR Neutral» не выцветает: цвета карточек остаются цветами вашего бренда
    s.view_settings.view_transform, s.view_settings.look = "Khronos PBR Neutral", "None"
    w = D.worlds.new(name)
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = lin(STYLE["dark"])
    w.node_tree.nodes["Background"].inputs[1].default_value = world
    s.world = w
    _bloom(s, name)
    return s


def _bloom(s, name):
    g = D.node_groups.new("bloom " + name, "CompositorNodeTree")
    g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    layers, glare, out = g.nodes.new("CompositorNodeRLayers"), g.nodes.new("CompositorNodeGlare"), g.nodes.new("NodeGroupOutput")
    layers.scene = s
    for k, val in (("Type", "Bloom"), ("Quality", "High"), ("Threshold", 0.9), ("Strength", 0.22), ("Size", 0.55)):
        glare.inputs[k].default_value = val
    g.links.new(layers.outputs["Image"], glare.inputs["Image"])
    g.links.new(glare.outputs["Image"], out.inputs[0])
    s.compositing_node_group = g


def link(s, o):
    s.collection.objects.link(o)
    return o


def empty(s, name):
    return link(s, D.objects.new(name, None))


# ═════════════ материалы ═════════════
def material(name, **inputs):
    """Материал Principled; имена полей — как в Blender, пробел заменён на подчёркивание."""
    m = D.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    for k, val in inputs.items():
        b.inputs[k.replace("_", " ")].default_value = val
    return m, m.node_tree, b


def glass(name, ior=1.45, dispersion=1.0, film=0.0):
    """Стекло с цветной радугой по краю: дисперсия, а film (нанометры) даёт мыльный перелив."""
    m, _, b = material(name, Base_Color=(1, 1, 1, 1), Roughness=0.0, IOR=ior, Transmission_Weight=1.0,
                       Transmission_Dispersion_Scale=dispersion, Transmission_Dispersion_Abbe_Number=14.0)
    b.inputs["Thin Film Thickness"].default_value = film
    b.inputs["Thin Film IOR"].default_value = 1.35
    return m


_card_mats: dict = {}


def _card_materials(info):
    png = info["png"]
    if "rim" not in _card_mats:
        _card_mats["rim"] = material("кромка", Base_Color=lin("#8FA0B4"), Roughness=0.16, Metallic=0.55, Coat_Weight=1.0, Coat_Roughness=0.05)[0]
        _card_mats["back"] = material("спинка", Base_Color=lin(scale(STYLE["dark"], 1.8)), Roughness=0.35, Coat_Weight=0.6, Coat_Roughness=0.12)[0]
    if png not in _card_mats:
        # картинка и отражает свет, и чуть светится сама: текст читается даже в тени
        m, t, b = material("карточка " + os.path.basename(png), Roughness=0.42, Coat_Weight=0.55, Coat_Roughness=0.09, Specular_IOR_Level=0.35)
        i = t.nodes.new("ShaderNodeTexImage")
        i.image, i.extension, i.interpolation = D.images.load(png), "EXTEND", "Cubic"
        t.links.new(i.outputs[0], b.inputs["Base Color"])
        t.links.new(i.outputs[0], b.inputs["Emission Color"])
        # белой карточке хватает света, тёмной — нет: светлые светятся слабее
        b.inputs["Emission Strength"].default_value = PROJECT["video"]["card_glow"] * (1 - 0.5 * info.get("light", 0))
        _card_mats[png] = m
    return _card_mats[png], _card_mats["rim"], _card_mats["back"]


# ═════════════ предметы ═════════════
def card(s, name, info, unit, thickness=0.10, bevel=0.026, bendy=False):
    """Карточка интерфейса с толщиной и скруглённой кромкой; картинка только на лицевой стороне.

    info — запись из cards.json (png, w, h, outline), unit — сколько единиц сцены в одной точке экрана.
    bendy=True добавляет формы «bend» и «wave»: карточка гнётся, как лист."""
    w, h = info["w"] * unit, info["h"] * unit
    pts = [vec(x * unit - w / 2, h / 2 - y * unit) for x, y in info["outline"]][::-1]
    n = len(pts)
    inward = []
    for i in range(n):
        d = ((pts[i] - pts[i - 1]).normalized() + (pts[(i + 1) % n] - pts[i]).normalized()).normalized()
        inward.append(vec(-d.y, d.x))
    profile = [(bevel, 0), (0, bevel), (0, thickness - bevel)]
    profile += [(bevel * (1 - math.cos(a)), thickness - bevel + bevel * math.sin(a)) for a in (math.pi / 8, math.pi / 4, 3 * math.pi / 8, math.pi / 2)]
    bm = bmesh.new()
    rings = [[bm.verts.new((p.x + q.x * ins, p.y + q.y * ins, z)) for p, q in zip(pts, inward)] for ins, z in profile]
    for a, b in zip(rings, rings[1:]):
        for i in range(n):
            f = bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
            f.material_index, f.smooth = 1, True
    bm.faces.new(rings[-1]).material_index = 0
    bm.faces.new(rings[0][::-1]).material_index = 2
    if bendy:
        for axis, size, cuts in ((vec(1, 0, 0), w, 22), (vec(0, 1, 0), h, 8)):
            for i in range(1, cuts):
                bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=axis * (size * (i / cuts - 0.5)), plane_no=axis)
        for f in bm.faces:
            f.smooth = True
    uv = bm.loops.layers.uv.new("uv")
    for f in bm.faces:
        for c in f.loops:
            c[uv].uv = (c.vert.co.x / w + 0.5, c.vert.co.y / h + 0.5)
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.set_sharp_from_angle(angle=math.radians(32))
    for m in _card_materials(info):
        me.materials.append(m)
    o = link(s, D.objects.new(name, me))
    if bendy:
        o.shape_key_add(name="flat")
        bend, wave = o.shape_key_add(name="bend"), o.shape_key_add(name="wave")
        for i, vert in enumerate(me.vertices):
            x, y, z = vert.co
            a, b = 2 * x / w, 2 * y / h
            bend.data[i].co = (x, y, z - 0.22 * w * a * a)
            wave.data[i].co = (x, y, z + 0.10 * w * math.sin(a * 2.2 + b * 0.9))
        for k in (bend, wave):
            k.slider_min, k.slider_max = -2, 2
    return o


_icons: dict = {}


def icon(s, name, info, size=1.0, depth=0.22):
    """Плоская картинка на прозрачном фоне → объёмный предмет: рельеф надут по силуэту."""
    png = info["png"]
    if png not in _icons:
        hgt = np.load(info["relief"])
        n = hgt.shape[0]
        near = hgt > 0
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                near = near | np.roll(np.roll(hgt > 0, dy, 0), dx, 1)
        bm = bmesh.new()
        uv = bm.loops.layers.uv.new("uv")
        verts: dict = {}

        def vert(r, c):
            if (r, c) not in verts:
                verts[r, c] = bm.verts.new((c / (n - 1) - 0.5, 0.5 - r / (n - 1), hgt[r, c] * depth))
            return verts[r, c]

        for r in range(n - 1):
            for c in range(n - 1):
                if near[r, c] or near[r + 1, c] or near[r, c + 1] or near[r + 1, c + 1]:
                    f = bm.faces.new((vert(r + 1, c), vert(r + 1, c + 1), vert(r, c + 1), vert(r, c)))
                    f.smooth = True
                    for q in f.loops:
                        q[uv].uv = (q.vert.co.x + 0.5, q.vert.co.y + 0.5)
        me = D.meshes.new("иконка")
        bm.to_mesh(me)
        bm.free()
        m, t, b = material("иконка " + os.path.basename(png), Roughness=0.38, Coat_Weight=0.35, Coat_Roughness=0.12, Emission_Strength=0.42)
        i = t.nodes.new("ShaderNodeTexImage")
        i.image, i.extension = D.images.load(png), "CLIP"
        t.links.new(i.outputs[0], b.inputs["Base Color"])
        t.links.new(i.outputs[0], b.inputs["Emission Color"])
        t.links.new(i.outputs[1], b.inputs["Alpha"])
        me.materials.append(m)
        _icons[png] = me
    o = link(s, D.objects.new(name, _icons[png]))
    o.scale = (size,) * 3
    return o


_logo: list = []


def _logo_parts(svg, accent, thickness):
    """Контуры SVG → мягкий объём без острых рёбер. Нужны залитые фигуры, обводку Blender не читает."""
    tmp = D.scenes.new("logo")
    bpy.context.window.scene = tmp
    before = set(D.objects)
    bpy.ops.import_curve.svg(filepath=svg)
    curves = [o for o in D.objects if o not in before]
    if not curves:
        sys.exit("ОШИБКА: в SVG знака нет залитых фигур. Переведите обводку в контуры (outline stroke) и повторите")
    box = [vec(*c) for o in curves for c in o.bound_box]
    x0, x1, y0, y1 = min(c.x for c in box), max(c.x for c in box), min(c.y for c in box), max(c.y for c in box)
    k = min(3.0 / (x1 - x0), 2.3 / (y1 - y0))
    move = Matrix.Scale(k, 4) @ Matrix.Translation(-vec((x0 + x1) / 2, (y0 + y1) / 2, 0))
    for i, o in enumerate(curves):
        c = o.data
        c.transform(move)
        c.dimensions, c.fill_mode, c.resolution_u, c.extrude, c.bevel_depth, c.offset = "2D", "BOTH", 24, 0.17, 0.0, 0.0
        me = D.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        me.materials.clear()
        # толщину выравниваем сами: масштаб кривой умножает и extrude
        top = max(abs(q.co.z) for q in me.vertices)
        me.transform(Matrix.Diagonal((1, 1, thickness / 2 / top, 1)))
        t = link(tmp, D.objects.new("t", me))
        r = t.modifiers.new("r", "REMESH")
        r.mode, r.voxel_size, r.use_smooth_shade = "VOXEL", 0.016, True
        sm = t.modifiers.new("s", "SMOOTH")
        sm.factor, sm.iterations = 0.5, 60
        bpy.context.view_layer.update()
        g = D.meshes.new_from_object(t.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        for f in g.polygons:
            f.use_smooth = True
        is_accent = accent is not None and i == accent % len(curves)
        m, tr, b = material(f"знак {i}", Roughness=0.24, Coat_Weight=1.0, Coat_Roughness=0.04, Subsurface_Weight=0.12, Subsurface_Scale=0.25)
        tc, sep, ramp = tr.nodes.new("ShaderNodeTexCoord"), tr.nodes.new("ShaderNodeSeparateXYZ"), tr.nodes.new("ShaderNodeValToRGB")
        tr.links.new(tc.outputs["Generated"], sep.inputs[0])
        tr.links.new(sep.outputs["Y"], ramp.inputs[0])
        tr.links.new(ramp.outputs[0], b.inputs["Base Color"])
        ramp.color_ramp.elements[0].color = lin(STYLE["primary_deep"])
        ramp.color_ramp.elements[1].color = lin(STYLE["primary_light"])
        ramp.color_ramp.elements.new(0.55).color = lin(STYLE["primary"])
        if is_accent:
            b.inputs["Emission Color"].default_value = lin(STYLE["primary"])
        g.materials.clear()
        g.materials.append(m)
        _logo.append((g, is_accent))
    for o in list(tmp.collection.objects):
        D.objects.remove(o)
    D.scenes.remove(tmp)


def logo(s, size=1.0):
    """Объёмный знак из SVG. Возвращает (родитель, [части], акцентная часть или None)."""
    if not _logo:
        b = PROJECT["brand"]
        _logo_parts(b["logo"], b.get("accent"), b["logo_thickness"])
    root = empty(s, "ЗНАК")
    root.scale = (size,) * 3
    parts, accent = [], None
    for i, (mesh, is_accent) in enumerate(_logo):
        me = mesh.copy()
        me.materials[0] = mesh.materials[0].copy()      # у каждой сцены своё мигание
        o = link(s, D.objects.new(f"знак {i}", me))
        o.parent = root
        if is_accent:
            accent = o
        else:
            parts.append(o)
    return root, parts, accent


def text(s, body, font, size, color, glow=0.35, depth=0.0, fit=None):
    """Надпись шрифтом из файла. fit — вписать в ширину."""
    c = D.curves.new("надпись", "FONT")
    c.body, c.size, c.align_x, c.extrude, c.space_character = body, size, "CENTER", depth, 1.04
    c.font = D.fonts.load(font)
    o = link(s, D.objects.new("надпись", c))
    if fit:
        bpy.context.window.scene = s
        bpy.context.view_layer.update()
        c.size = min(size, size * fit / max(o.dimensions.x, 1e-6))
    c.materials.append(material("надпись", Base_Color=lin(color), Emission_Color=lin(color), Emission_Strength=glow, Roughness=0.25, Coat_Weight=1.0)[0])
    return o


def ball(s, name, radius, mat):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=radius)
    me = D.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    return link(s, D.objects.new(name, me))


def slat_wall(s, depth=9.0, color=None):
    """Рейчатая стена позади предметов: ловит свет и тень, даёт глубину."""
    count, step = 230, 0.46
    x = np.linspace(-count * step / 2, count * step / 2, count * 10 + 1)
    z = 0.22 * np.abs(np.cos(np.pi * x / step)) ** 0.55
    k = len(x)
    me = D.meshes.new("стена")
    me.from_pydata([(a, y, b - depth) for y in (-26, 26) for a, b in zip(x, z)], [], [(i, i + 1, k + i + 1, k + i) for i in range(k - 1)])
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(40))
    me.materials.append(material("стена", Base_Color=lin(color or scale(STYLE["dark"], 2.1)), Roughness=0.34, Coat_Weight=0.3, Coat_Roughness=0.2)[0])
    return link(s, D.objects.new("стена", me))


# ═════════════ свет и фон ═════════════
def softbox(s, name, eye, target, size, power, color, size_y=None):
    """Мягкий большой свет. Сам в кадре и сквозь стекло не виден, только его блик."""
    d = D.lights.new(name, "AREA")
    d.energy, d.color, d.size = power, lin(color)[:3], size
    if size_y:
        d.shape, d.size_y = "RECTANGLE", size_y
    o = link(s, D.objects.new(name, d))
    o.location, o.rotation_euler = eye, look(eye, target).to_euler()
    o.visible_camera = o.visible_transmission = False
    return o


def gobo(s, name, eye, target, power, color, angle, pattern=4.2, edge=0.5, hardness=0.06, radius=0.3, wave=0.0, dark=0.03, along=None, stretch=(1, 1, 1)):
    """Прожектор с тенью-узором, будто свет идёт сквозь листву. Плоская карточка сразу становится предметом.

    wave > 0 — одна волнистая граница света вместо пятен; along — вдоль какого направления она лежит.
    Возвращает (свет, вход «Location»): двигая его ключами, вы двигаете тень."""
    d = D.lights.new(name, "SPOT")
    d.energy, d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = power, lin(color)[:3], math.radians(angle), 0.6, radius
    o = link(s, D.objects.new(name, d))
    o.location, o.rotation_euler = eye, look(eye, target).to_euler()
    if along:
        z = (Vector(eye) - Vector(target)).normalized()
        x = Vector(along)
        x = (x - z * x.dot(z)).normalized()
        o.rotation_euler = Matrix((x, z.cross(x), z)).transposed().to_euler()
    d.use_nodes = True
    t = d.node_tree
    emission = next(n for n in t.nodes if n.type == "EMISSION")
    # направление луча в осях прожектора даёт только TexCoord → Normal; Geometry → Incoming тут не работает
    tc, sep, flat = t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeSeparateXYZ"), t.nodes.new("ShaderNodeCombineXYZ")
    t.links.new(tc.outputs["Normal"], sep.inputs[0])
    for i in (0, 1):
        q = _math(t, "DIVIDE", sep.outputs[i], sep.outputs[2])
        t.links.new(q, flat.inputs[i])
    shift = t.nodes.new("ShaderNodeMapping")
    shift.inputs["Scale"].default_value = stretch
    t.links.new(flat.outputs[0], shift.inputs[0])
    noise = t.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = pattern, 1.2
    t.links.new(shift.outputs[0], noise.inputs[0])
    value = noise.outputs[0]
    if wave:
        y = t.nodes.new("ShaderNodeSeparateXYZ")
        t.links.new(flat.outputs[0], y.inputs[0])
        value = _math(t, "MULTIPLY_ADD", value, wave, _math(t, "MULTIPLY", y.outputs[1], -1.0))
    cut = t.nodes.new("ShaderNodeMapRange")
    cut.interpolation_type = "SMOOTHSTEP"
    cut.inputs[1].default_value, cut.inputs[2].default_value, cut.inputs[3].default_value = edge - hardness, edge + hardness, dark
    t.links.new(value, cut.inputs[0])
    t.links.new(cut.outputs[0], emission.inputs["Strength"])
    return o, shift.inputs["Location"]


def _math(t, op, *args):
    n = t.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, a in enumerate(args):
        if isinstance(a, (int, float)):
            n.inputs[i].default_value = a
        else:
            t.links.new(a, n.inputs[i])
    return n.outputs[0]


def reflections(s, strength):
    """Студия, которую видно только в отражениях и сквозь стекло: тёплый низ, холодный верх, два узких окна."""
    c = STYLE
    t = s.world.node_tree
    bg = t.nodes["Background"]
    out = next(n for n in t.nodes if n.type == "OUTPUT_WORLD")
    path, tc, sep = t.nodes.new("ShaderNodeLightPath"), t.nodes.new("ShaderNodeTexCoord"), t.nodes.new("ShaderNodeSeparateXYZ")
    t.links.new(tc.outputs["Generated"], sep.inputs[0])
    rng, ramp = t.nodes.new("ShaderNodeMapRange"), t.nodes.new("ShaderNodeValToRGB")
    rng.inputs[1].default_value = -1
    t.links.new(sep.outputs["Y"], rng.inputs[0])
    t.links.new(rng.outputs[0], ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].color, e[1].color = lin(c["primary"]), lin(blend(c["blue"], "#FFFFFF", 0.6))
    for pos, col in ((0.36, scale(c["primary"], 0.4)), (0.5, scale(c["dark"], 0.9)), (0.66, scale(blend(c["blue"], c["violet"], 0.5), 0.6))):
        e.new(pos).color = lin(col)
    windows = None
    for x0 in (-0.62, 0.72):
        edge = t.nodes.new("ShaderNodeMapRange")
        edge.interpolation_type = "SMOOTHSTEP"
        for i, val in ((1, 0.05), (2, 0.10), (3, 2.2), (4, 0.0)):
            edge.inputs[i].default_value = val
        t.links.new(_math(t, "ABSOLUTE", _math(t, "SUBTRACT", sep.outputs["X"], x0)), edge.inputs[0])
        windows = edge.outputs[0] if windows is None else _math(t, "ADD", windows, edge.outputs[0])
    add, studio, mixer = t.nodes.new("ShaderNodeVectorMath"), t.nodes.new("ShaderNodeBackground"), t.nodes.new("ShaderNodeMixShader")
    t.links.new(ramp.outputs[0], add.inputs[0])
    t.links.new(windows, add.inputs[1])
    t.links.new(add.outputs[0], studio.inputs[0])
    studio.inputs[1].default_value = strength
    t.links.new(_math(t, "MAXIMUM", path.outputs["Is Glossy Ray"], path.outputs["Is Transmission Ray"]), mixer.inputs[0])
    t.links.new(bg.outputs[0], mixer.inputs[1])
    t.links.new(studio.outputs[0], mixer.inputs[2])
    t.links.new(mixer.outputs[0], out.inputs[0])


def backdrop(s, cam, distance, spots, base, leaves=0.0):
    """Размытый фон из цветных пятен. Прикреплён к камере, поэтому не уезжает при облёте.

    spots — список (x, y, радиус, цвет, сила) в долях ширины кадра от центра; leaves — мягкие тени поверх."""
    unit = distance * 0.72
    w = unit * 3.2
    me = D.meshes.new("фон")
    me.from_pydata([(-w / 2, -w / 2, 0), (w / 2, -w / 2, 0), (w / 2, w / 2, 0), (-w / 2, w / 2, 0)], [], [(0, 1, 2, 3)])
    o = link(s, D.objects.new("ФОН", me))
    o.parent, o.location = cam, (0, 0, -distance)
    m = D.materials.new("фон")
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    tc, place, out, em = (t.nodes.new(k) for k in ("ShaderNodeTexCoord", "ShaderNodeMapping", "ShaderNodeOutputMaterial", "ShaderNodeEmission"))
    place.inputs["Scale"].default_value = (1 / unit,) * 3
    t.links.new(tc.outputs["Object"], place.inputs[0])
    start = t.nodes.new("ShaderNodeRGB")
    start.outputs[0].default_value = lin(base)
    color = start.outputs[0]
    for x, y, radius, col, power in spots:
        d = t.nodes.new("ShaderNodeVectorMath")
        d.operation, d.inputs[1].default_value = "DISTANCE", (x, y, 0)
        t.links.new(place.outputs[0], d.inputs[0])
        dist = d.outputs["Value"]
        fall = _math(t, "EXPONENT", _math(t, "MULTIPLY", _math(t, "MULTIPLY", dist, dist), -3.2 / radius / radius))
        add = t.nodes.new("ShaderNodeVectorMath")
        add.operation, add.inputs[0].default_value = "MULTIPLY_ADD", lin(col)[:3]
        t.links.new(_math(t, "MULTIPLY", fall, power), add.inputs[1])
        t.links.new(color, add.inputs[2])
        color = add.outputs[0]
    if leaves:
        noise, cut = t.nodes.new("ShaderNodeTexNoise"), t.nodes.new("ShaderNodeMapRange")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = 4.2, 1.0
        cut.interpolation_type = "SMOOTHSTEP"
        cut.inputs[1].default_value, cut.inputs[2].default_value, cut.inputs[3].default_value = 0.36, 0.62, 1 - leaves
        t.links.new(place.outputs[0], noise.inputs[0])
        t.links.new(noise.outputs[0], cut.inputs[0])
        t.links.new(cut.outputs[0], em.inputs[1])
    t.links.new(color, em.inputs[0])
    t.links.new(em.outputs[0], out.inputs[0])
    me.materials.append(m)
    o.visible_shadow = o.visible_diffuse = False
    return o


# ═════════════ камера и ключи ═════════════
def camera(s, lens):
    c = D.cameras.new("камера " + s.name)
    c.lens, c.clip_end, c.dof.use_dof = lens, 400, True
    o = link(s, D.objects.new("КАМЕРА", c))
    s.camera = o
    return o


def orbit(target, distance, side, up, roll=0.0):
    """Облёт: сторона, высота и крен в градусах. Возвращает (место, поворот)."""
    a, b = math.radians(side), math.radians(up)
    p = Vector(target) + distance * vec(math.sin(a) * math.cos(b), math.sin(b), math.cos(a) * math.cos(b))
    return p, look(p, target) @ Quaternion((0, 0, 1), math.radians(roll))


def in_frame(pose, cam, x, y, distance):
    """Точка мира, которая видна в кадре на месте (x, y): 0 — центр, ±1 — края кадра."""
    p, q = pose
    half = 18 / cam.data.lens * distance
    return p + q @ vec(x * half, y * half * PROJECT["video"]["height"] / PROJECT["video"]["width"], -distance)


def key(o, f, loc=None, rot=None, scl=None):
    """Ключ на кадре f. Движение считаем формулой на каждом кадре, поэтому между ключами — прямая."""
    if loc is not None:
        o.location = loc
        o.keyframe_insert("location", frame=f)
    if isinstance(rot, Quaternion):
        o.rotation_mode = "QUATERNION"
        if o.get("_q") and Quaternion(o["_q"]).dot(rot) < 0:
            rot = -rot                                  # иначе предмет провернётся длинным путём
        o["_q"] = list(rot)
        o.rotation_quaternion = rot
        o.keyframe_insert("rotation_quaternion", frame=f)
    elif rot is not None:
        o.rotation_euler = rot
        o.keyframe_insert("rotation_euler", frame=f)
    if scl is not None:
        o.scale = (scl,) * 3
        o.keyframe_insert("scale", frame=f)


def key_camera(cam, f, pose, focus, fstop):
    key(cam, f, *pose)
    d = cam.data.dof
    d.focus_distance, d.aperture_fstop = focus, fstop
    d.keyframe_insert("focus_distance", frame=f)
    d.keyframe_insert("aperture_fstop", frame=f)


def key_value(socket, f, value):
    socket.default_value = value
    socket.keyframe_insert("default_value", frame=f)


def key_glow(o, f, value):
    if o:
        key_value(o.data.materials[0].node_tree.nodes["Principled BSDF"].inputs["Emission Strength"], f, value)


def _linear():
    for action in D.actions:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        curve.keyframe_points.foreach_set("interpolation", [1] * len(curve.keyframe_points))
                        curve.update()


# ═════════════ запуск ═════════════
def run(scenes, stills, fine=()):
    """Режимы фильма. scenes — список (сцена, предметы для проверки на пересечения), по порядку.

    stills — номера пробных кадров; fine — кадры, которым нужно больше проходов (стекло крупно)."""
    for s in list(D.scenes):
        if s not in [x for x, _ in scenes]:
            D.scenes.remove(s)
    _linear()
    device = pick_gpu()
    for s, _ in scenes:
        s.cycles.device = "CPU" if device == "CPU" else "GPU"
        s.cycles.denoising_use_gpu = device != "CPU"
    v, build = PROJECT["video"], PROJECT["build"]
    total = scenes[-1][0].frame_end
    with open(f"{build}/film.json", "w", encoding="utf-8") as f:
        json.dump({"frames": total, "fps": v["fps"], "cuts": [s.frame_start for s, _ in scenes[1:]], "device": device}, f)
    print("ГОТОВО сцена собрана, считает", device, flush=True)

    def shoot(f, path, size, samples):
        s = next(x for x, _ in scenes if x.frame_start <= f <= x.frame_end)
        bpy.context.window.scene = s
        s.render.resolution_percentage, s.cycles.samples, s.render.filepath = round(size * 100), samples, path
        s.frame_set(f)
        t = time.time()
        bpy.ops.render.render(write_still=True, scene=s.name)
        print(f"КАДР {f} {time.time() - t:.1f}", flush=True)

    mode, *rest = PROJECT["args"]
    if mode == "stills":
        frames = [int(x) for x in rest[0].split(",")] if rest and rest[0] else stills
        size, samples = (float(rest[1]) if len(rest) > 1 else 0.5), (int(rest[2]) if len(rest) > 2 else 40)
        for f in frames:
            shoot(f, f"{build}/stills/{f:04d}.png", size, samples)
    elif mode == "draft":
        for f in range(1, total + 1):
            shoot(f, f"{build}/draft/{f:04d}.png", 1 / 3, 24)
    elif mode == "render":
        a, b = (int(x) for x in rest[0].split("-")) if rest and rest[0] else (1, total)
        for f in range(a, b + 1):
            path = f"{build}/frames/{f:04d}.png"
            if not os.path.exists(path):                # рендер можно прервать и продолжить
                shoot(f, path, 1.0, v["samples"] * 6 if f in fine else v["samples"])
    elif mode == "check":
        _check(scenes)
    elif mode == "blend":
        s = scenes[-1][0]
        bpy.context.window.scene = s
        s.frame_set(stills[-1])
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=rest[0], compress=True)
    else:
        sys.exit(f"ОШИБКА: неизвестный режим {mode}")


def _check(scenes):
    """Ищет предметы, которые проходят друг сквозь друга: каждый второй кадр, по настоящей геометрии."""
    for s, objects in scenes:
        bpy.context.window.scene = s
        bad: dict = {}
        for f in range(s.frame_start, s.frame_end + 1, 2):
            s.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            trees = []
            for o in objects:
                e = o.evaluated_get(dg)
                if e.matrix_world.to_scale().x < 0.01:
                    continue
                me = e.to_mesh()
                mw = e.matrix_world
                trees.append((o.name.split(".")[0], BVHTree.FromPolygons([mw @ q.co for q in me.vertices], [tuple(p.vertices) for p in me.polygons])))
                e.to_mesh_clear()
            for i, (a, ta) in enumerate(trees):
                for b, tb in trees[i + 1:]:
                    if ta.overlap(tb):
                        bad.setdefault((a, b), []).append(f)
        print("ПРОВЕРКА", s.name, "пересечений:", len(bad), flush=True)
        for (a, b), fr in bad.items():
            print(f"ПЕРЕСЕЧЕНИЕ {a} × {b}: кадры {', '.join(map(str, fr[:6]))}", flush=True)


__all__ = [n for n in globals() if not n.startswith("_")] + ["Euler", "Matrix", "Quaternion", "Vector"]
