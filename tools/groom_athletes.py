"""为 6 名乒乓球员重建贴合历史赛事形象的三维发型（精密耳周渐变基底 + 防穿模三层立体发卡 + 高清晰度发丝贴图）。
必须通过 Blender 的 Python 运行。
"""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, exp, pi, sin, tau
from pathlib import Path
from random import Random
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


@dataclass(frozen=True)
class Hairstyle:
    key: str
    name: str
    label: str
    # 16 点基底发际线角度（theta，0 为头顶最高点）：
    # 0=正前额, 1=右额角, 2=右太阳穴侧缘, 3=右耳前鬓角, 4=右耳正上沿, 5=右耳后, 6=右后脑, 7=右后颈,
    # 8=正后颈, 9=左后颈, 10=左后脑, 11=左耳后, 12=左耳正上沿, 13=左耳前鬓角, 14=左太阳穴侧缘, 15=左额角
    edge: tuple
    volume: float
    side_depth: float
    crown_bias: float
    sweep: float
    sweep_front: float
    quiff_lift: float
    bangs_len: float
    part: float
    fade_level: float
    temple: float
    tint: tuple
    skin: tuple
    roughness: float
    is_bob: bool = False
    is_quiff_crop: bool = False


# 修复 idx 2 太阳穴侧缘 (1.32~1.40) 与 idx 4 耳廓根部上缘 (1.36~1.46)，彻底消除耳前与耳上 V 型露皮三角；
# 结合实测耳后 idx 5 (1.84~1.96) 实现无死角平滑过渡。
ROSTER = {
    "fan": Hairstyle(
        key="fan",
        name="樊振东",
        label="硬朗国乒短寸渐变",
        edge=(0.86, 1.02, 1.34, 1.56, 1.36, 1.86, 1.98, 2.06, 2.08, 2.06, 1.98, 1.86, 1.36, 1.56, 1.34, 1.02),
        volume=0.056,
        side_depth=0.018,
        crown_bias=0.14,
        sweep=0.08,
        sweep_front=0.12,
        quiff_lift=0.022,
        bangs_len=0.0,
        part=0.0,
        fade_level=0.88,
        temple=0.08,
        tint=(0.015, 0.014, 0.014),
        skin=(0.36, 0.23, 0.17),
        roughness=0.58,
        is_quiff_crop=True,
    ),
    "ma": Hairstyle(
        key="ma",
        name="马龙",
        label="经典露额三七侧分上梳",
        edge=(0.78, 0.96, 1.30, 1.52, 1.32, 1.84, 1.96, 2.04, 2.06, 2.04, 1.96, 1.84, 1.32, 1.52, 1.30, 0.96),
        volume=0.122,
        side_depth=0.024,
        crown_bias=0.40,
        sweep=-0.62,
        sweep_front=0.86,
        quiff_lift=0.084,
        bangs_len=0.0,
        part=-0.46,
        fade_level=0.76,
        temple=0.08,
        tint=(0.014, 0.012, 0.011),
        skin=(0.35, 0.22, 0.16),
        roughness=0.46,
    ),
    "wang": Hairstyle(
        key="wang",
        name="王楚钦",
        label="蓬松纹理偏分括号碎盖",
        edge=(0.82, 1.02, 1.38, 1.62, 1.40, 1.90, 2.00, 2.07, 2.10, 2.07, 2.00, 1.90, 1.40, 1.62, 1.38, 1.02),
        volume=0.142,
        side_depth=0.044,
        crown_bias=0.22,
        sweep=0.38,
        sweep_front=0.46,
        quiff_lift=0.032,
        bangs_len=0.46,
        part=-0.30,
        fade_level=0.44,
        temple=0.10,
        tint=(0.016, 0.014, 0.013),
        skin=(0.37, 0.23, 0.18),
        roughness=0.48,
    ),
    "harimoto": Hairstyle(
        key="harimoto",
        name="张本智和",
        label="日系清爽圆润碎盖短发",
        edge=(0.84, 1.02, 1.36, 1.58, 1.42, 1.88, 1.98, 2.05, 2.08, 2.05, 1.98, 1.88, 1.42, 1.58, 1.36, 1.02),
        volume=0.116,
        side_depth=0.040,
        crown_bias=0.08,
        sweep=-0.34,
        sweep_front=-0.44,
        quiff_lift=0.018,
        bangs_len=0.40,
        part=0.28,
        fade_level=0.40,
        temple=0.09,
        tint=(0.015, 0.013, 0.012),
        skin=(0.36, 0.23, 0.17),
        roughness=0.50,
    ),
    "sun": Hairstyle(
        key="sun",
        name="孙颖莎",
        label="清爽齐耳甜飒短波波配空气刘海",
        edge=(0.84, 1.04, 1.42, 1.68, 1.46, 1.96, 2.12, 2.20, 2.24, 2.20, 2.12, 1.96, 1.46, 1.68, 1.42, 1.04),
        volume=0.108,
        side_depth=0.066,
        crown_bias=-0.02,
        sweep=0.08,
        sweep_front=0.12,
        quiff_lift=0.014,
        bangs_len=0.42,
        part=0.0,
        fade_level=0.05,
        temple=0.11,
        tint=(0.024, 0.019, 0.015),
        skin=(0.41, 0.27, 0.20),
        roughness=0.42,
        is_bob=True,
    ),
    "ovtcharov": Hairstyle(
        key="ovtcharov",
        name="奥恰洛夫",
        label="欧式高渐变短侧浅灰棕纹理背头",
        edge=(0.74, 0.94, 1.28, 1.54, 1.36, 1.84, 1.96, 2.06, 2.10, 2.06, 1.96, 1.84, 1.36, 1.54, 1.28, 0.94),
        volume=0.144,
        side_depth=0.018,
        crown_bias=0.40,
        sweep=-0.42,
        sweep_front=-0.68,
        quiff_lift=0.090,
        bangs_len=0.0,
        part=0.48,
        fade_level=0.90,
        temple=0.08,
        tint=(0.068, 0.051, 0.036),
        skin=(0.42, 0.29, 0.22),
        roughness=0.50,
        is_quiff_crop=True,
    ),
}


def mix(a, b, t):
    return a + (b - a) * t


def ease(a, b, value):
    x = min(1.0, max(0.0, (value - a) / (b - a)))
    return x * x * (3.0 - 2.0 * x)


def sample_edge(style, azimuth):
    t = (azimuth % tau) * len(style.edge) / tau
    i = int(t) % len(style.edge)
    f = t % 1.0
    a, b, c, d = (style.edge[(i + j) % len(style.edge)] for j in (-1, 0, 1, 2))
    value = 0.5 * ((2 * b) + (-a + c) * f + (2 * a - 5 * b + 4 * c - d) * f * f + (-a + 3 * b - 3 * c + d) * f * f * f)
    front = max(0.0, cos(azimuth))
    breaks = 0.006 * sin(19 * azimuth + 0.7 * sin(5 * azimuth)) + 0.003 * sin(37 * azimuth + 0.4)
    side_angle = abs((azimuth + pi) % tau - pi)
    sideburn = style.temple * 0.55 * exp(-((side_angle - 1.18) / 0.16) ** 2)
    return value + sideburn + breaks * (0.5 + 0.5 * front)


def color(style, shade):
    return tuple(min(1.0, channel * shade) for channel in style.tint) + (1.0,)


def _build_hair_atlas():
    """生成 1024x512 抗缩小剔除的写实发丝图集：
    发丝采用适度饱满宽度与高中心透明度（保证缩小视图下经过 alphaCutoff=0.22 依然根根清楚可见）。
      Band 0 [0.00, 0.25): 致密主发簇（厚实、渐细分梢）
      Band 1 [0.25, 0.50): 层次分束发缕（多簇并排，条理清晰）
      Band 2 [0.50, 0.75): 空气感碎刘海（3~4 股独立立体发缕 + 明显透肤隙）
      Band 3 [0.75, 1.00): 细腻短纹理发束（蓬松抓发质感）
    """
    w, h = 1024, 512
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, h, endpoint=True, dtype=np.float32)[:, None]

    rgba = np.ones((h, w, 4), dtype=np.float32)
    luma = np.full((h, w), 0.82, dtype=np.float32)
    alpha = np.zeros((h, w), dtype=np.float32)
    rng = np.random.default_rng(20261204)

    bands = [
        # (u0, u1, strand_count, gap_prob, root_fade, tip_len, half_w_min, half_w_max)
        (0.00, 0.25, 26, 0.04, 0.04, 0.18, 0.036, 0.056),
        (0.25, 0.50, 18, 0.10, 0.05, 0.24, 0.038, 0.060),
        (0.50, 0.75, 11, 0.18, 0.06, 0.26, 0.046, 0.072),
        (0.75, 1.00, 22, 0.08, 0.05, 0.20, 0.034, 0.054),
    ]

    for b_idx, (u0, u1, count, gap_prob, root_fade, tip_len, hw0, hw1) in enumerate(bands):
        cols = np.where((u[0] >= u0) & (u[0] < u1))[0]
        local_u = (u[:, cols] - u0) / (u1 - u0)
        band_a = np.zeros((h, len(cols)), dtype=np.float32)
        band_l = np.full((h, len(cols)), 0.80, dtype=np.float32)

        centers = np.linspace(0.10, 0.90, count) + rng.uniform(-0.015, 0.015, count)
        for s_i, cx in enumerate(centers):
            if rng.random() < gap_prob and not (0.28 < cx < 0.72 and b_idx == 2):
                continue
            wiggle = rng.uniform(-0.022, 0.022) * np.sin(v * pi * rng.uniform(0.6, 1.3) + rng.uniform(0, tau))
            strand_hw = rng.uniform(hw0, hw1)
            tip_start = rng.uniform(0.01, tip_len)
            taper_w = strand_hw * np.clip((v - tip_start) / 0.22, 0.28, 1.0)
            dist = np.abs(local_u - (cx + wiggle)) / np.maximum(taper_w, 1e-4)
            # 更饱满的发丝中心，保证缩小渲染不丢丝
            strand_shape = np.clip(1.0 - (dist ** 1.65), 0.0, 1.0)

            tip_mask = np.clip((v - tip_start) / rng.uniform(0.06, 0.12), 0.0, 1.0)
            root_mask = np.clip((1.0 - v) / root_fade, 0.55, 1.0)
            edge_fade = np.clip((local_u - 0.02) / 0.05, 0.0, 1.0) * np.clip((0.98 - local_u) / 0.05, 0.0, 1.0)
            s_alpha = strand_shape * tip_mask * root_mask * edge_fade

            # 细微多丝纹理条纹，在单束里压出丝绸质感
            fine_groove = 0.90 + 0.12 * np.sin(local_u * 140.0 + s_i * 1.7 + v * 4.0)
            tone = (rng.uniform(0.70, 1.04) + 0.16 * np.sin(v * pi) ** 1.3) * fine_groove
            band_l = np.where(s_alpha > band_a * 0.5, np.clip(tone, 0.48, 1.15), band_l)
            band_a = np.maximum(band_a, s_alpha)

        if b_idx == 2:
            env = np.clip(1.0 - ((local_u - 0.5) / 0.46) ** 4, 0.0, 1.0)
            band_a *= env

        alpha[:, cols] = np.clip(band_a, 0.0, 1.0)
        luma[:, cols] = np.clip(band_l, 0.45, 1.15)

    rgba[:, :, 0] = luma
    rgba[:, :, 1] = luma * 0.99
    rgba[:, :, 2] = luma * 0.98
    rgba[:, :, 3] = alpha

    img = bpy.data.images.new("HairStrandAtlas", width=w, height=h, alpha=True)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(rgba.ravel())
    img.file_format = "PNG"
    img.pack()
    return img


def _make_scalp_material(name):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.76
    if "Specular IOR Level" in shader.inputs:
        shader.inputs["Specular IOR Level"].default_value = 0.22
    vc = nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "发丝颜色"
    material.node_tree.links.new(vc.outputs["Color"], shader.inputs["Base Color"])
    return material


def _make_strand_material(name, atlas_image, roughness):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    if hasattr(material, "blend_method"):
        material.blend_method = "CLIP"
    if hasattr(material, "alpha_threshold"):
        material.alpha_threshold = 0.22
    if hasattr(material, "use_backface_culling"):
        material.use_backface_culling = False
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in shader.inputs:
        shader.inputs["Specular IOR Level"].default_value = 0.34

    tex = nodes.new("ShaderNodeTexImage")
    tex.image = atlas_image
    tex.extension = "CLIP"

    vc = nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "发丝颜色"

    mix_node = nodes.new("ShaderNodeMix")
    mix_node.data_type = "RGBA"
    mix_node.blend_type = "MULTIPLY"
    mix_node.clamp_result = True
    mix_node.inputs["Factor"].default_value = 1.0
    rgba_ins = [s for s in mix_node.inputs if s.type == "RGBA"]
    rgba_outs = [s for s in mix_node.outputs if s.type == "RGBA"]
    links.new(vc.outputs["Color"], rgba_ins[0])
    links.new(tex.outputs["Color"], rgba_ins[1])
    links.new(rgba_outs[0], shader.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], shader.inputs["Alpha"])
    return material


def _build_mesh_object(name, vertices, polygons, tones, material, collection, uvs=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], polygons)
    if uvs is not None:
        uv_layer = data.uv_layers.new(name="UVMap")
        uv_flat = [coord for poly in polygons for vi in poly for coord in uvs[vi]]
        uv_layer.data.foreach_set("uv", uv_flat)
    data.update()
    mesh = bpy.data.objects.new(name, data)
    collection.objects.link(mesh)
    attribute = data.color_attributes.new(name="发丝颜色", type="FLOAT_COLOR", domain="POINT")
    attribute.data.foreach_set("color", [channel for rgba in tones for channel in rgba])
    data.materials.append(material)
    for face in data.polygons:
        face.use_smooth = True
    return mesh


def sculpt_hair(head, style, seed, atlas_image, reference=None):
    collection = bpy.data.collections.new(f"{style.name} · 头发")
    bpy.context.scene.collection.children.link(collection)
    source = reference or head
    vertices = [(source.matrix_world @ v.co) * 10 if reference else v.co.copy() for v in source.data.vertices]
    scalp = BVHTree.FromPolygons(vertices, [tuple(p.vertices) for p in source.data.polygons])
    low = min(p.z for p in vertices)
    high = max(p.z for p in vertices)
    center = Vector((-0.02, 0.015, mix(low, high, 0.651)))

    @lru_cache(maxsize=64000)
    def sample(azimuth, length, filament=False):
        theta = sample_edge(style, azimuth) * length
        axis = Vector((sin(theta) * sin(azimuth), -sin(theta) * cos(azimuth), cos(theta)))
        point, _, _, _ = scalp.ray_cast(center + axis * 3.5, -axis, 3.5)
        if point is None:
            raise ValueError(f"{style.name} 的发根超出头皮表面 (az={azimuth:.2f}, th={theta:.2f})")
        front = max(0.0, cos(azimuth))
        back = max(0.0, -cos(azimuth))
        side = max(0.0, 1.0 - front * front)

        crown = max(0.0, 1.0 - length ** 1.42)
        puff = style.volume * (crown + max(0.0, style.crown_bias) * front * exp(-((length - 0.55) / 0.26) ** 2))
        puff += style.side_depth * sin(min(1.0, length) * pi)
        if style.is_bob:
            puff += 0.040 * (side * 0.90 + back * 0.72) * sin(min(1.0, length) * pi * 0.92)
        if style.quiff_lift > 0:
            puff += style.quiff_lift * (front ** 2.1) * exp(-((length - 0.60) / 0.25) ** 2)

        flow = azimuth + style.sweep * 0.7 * length
        wave = sin(12 * flow + 2.8 * length + 0.5 * sin(5 * flow))
        puff += (0.007 * wave + 0.0025 * sin(29 * flow - 3 * length)) * sin(pi * min(length, 1.0))

        if style.part:
            part = azimuth - style.part + style.sweep * 0.30 * length
            divide = exp(-((sin(part / 2) / 0.078) ** 2))
            puff -= 0.022 * divide * front * sin(pi * min(1.0, length))

        base = mix(puff, 0.005, ease(0.78, 0.98, length))
        if length > 0.98:
            base = mix(0.005, -0.011, ease(0.98, 1.024, length))
        if filament:
            base = max(0.012, base + 0.005)
        return point + axis * base, axis

    def push_outside_skin(pos, clearance):
        """确保刘海与波波垂发束浮在皮肤外侧安全距离之外，绝不穿进额头或面颊变灰斑。"""
        near, nrm, _, _ = scalp.find_nearest(pos)
        if near is not None and nrm is not None:
            delta = pos - near
            if delta.dot(nrm) < clearance:
                return near + nrm * clearance, nrm
        return pos, nrm or Vector((0.0, -1.0, 0.0))

    # ---------------- 1. 完整包覆渐变头皮基底 ----------------
    cap = [sample(0.0, 0.0)[0]]
    faces = []
    tones = [color(style, 1.02)]
    slices, rows = 208, 48
    for row in range(1, rows + 1):
        t = 1.024 * row / rows
        for i in range(slices):
            angle = i * tau / slices
            cap.append(sample(angle, t)[0])
            flow = angle - style.sweep * (0.4 + t) * t
            lanes = sin(48 * flow + 0.5 * sin(9 * flow)) + 0.35 * sin(88 * flow - 5 * t)
            tint = 1.0 + lanes * 0.05 + 0.08 * cos(2 * angle + 1.2) * sin(t * pi)
            front = max(0.0, cos(angle))
            side = max(0.0, 1.0 - front * front * 0.75)
            # 前额发际最外圈做自然胎毛碎色淡出，避免硬黑边或露齿缝
            fade_span = mix(0.90, 0.64, style.fade_level * side)
            taper = ease(fade_span, 1.01, t) * (0.55 + 0.40 * style.fade_level * side)
            if style.is_bob:
                taper = ease(0.90, 1.015, t) * (0.48 if front > 0.5 else 0.24)
            taper *= 0.88 + 0.08 * sin(angle * 27 + t * 14) + 0.04 * sin(angle * 79 - t * 19)
            taper = min(0.94, max(0.0, taper))
            hair_rgba = color(style, tint)
            blended = tuple(mix(hair_rgba[c], style.skin[c], taper) for c in range(3)) + (1.0,)
            tones.append(blended)
            current = len(cap) - 1
            right = current - i + (i + 1) % slices
            faces.append((0, current, right) if row == 1 else (current - slices, current, right, right - slices))

    scalp_mat = _make_scalp_material("发型基底材质")
    shell = _build_mesh_object(f"发型基底 · {style.label}", cap, faces, tones, scalp_mat, collection)

    # ---------------- 2. 防穿模三层立体弧面发丝卡 ----------------
    points, strips, strand_tones, strand_uvs = [], [], [], []
    rng = Random(seed)

    def ribbon(angle, start, end, w, bend, lift, arch, shade, band, drop_dist=0.0, puff_out=0.055, tuck_in=False, segments=9):
        """生成 3 顶点拱形横截面发卡；drop_dist > 0 时越过基底后顺着面外/重力悬垂至眉际或耳下。"""
        u0 = band * 0.25 + 0.008
        u1 = (band + 1) * 0.25 - 0.008
        u_mid = 0.5 * (u0 + u1)
        origin = len(points)
        # 顺着略向前倾的垂直方向垂落，斜侧面额角处不会外翘
        down_vec = Vector((sin(angle) * 0.03, -cos(angle) * 0.04, -1.0)).normalized()

        for k in range(segments + 1):
            u = k / segments
            t_raw = mix(start, end, u)
            across = angle + bend * u * (1.12 - 0.12 * u) + 0.006 * sin(pi * u) * sin(angle * 17)
            width = max(0.32, (1.0 - 0.36 * u)) * w
            raised = lift * sin(u * pi * 0.88)

            if t_raw <= 1.0:
                center_p, normal = sample(across, t_raw, True)
            else:
                over_u = min(1.0, (t_raw - 1.0) / max(0.05, end - 1.0)) if end > 1.0 else 0.0
                edge_p, _edge_n = sample(across, 1.0, True)
                raw_p = edge_p + down_vec * (drop_dist * over_u)
                # 孙颖莎波波尾段柔和内扣贴颈，刘海温和蓬出眉上
                if tuck_in:
                    clearance = puff_out * (0.75 + 0.25 * sin(pi * over_u) - 0.55 * (over_u ** 1.6))
                else:
                    clearance = puff_out * (0.40 + 0.55 * sin(pi * over_u * 0.82))
                center_p, normal = push_outside_skin(raw_p, max(0.020, clearance))

            tangent_lat = Vector((cos(across), sin(across), 0.0)).normalized()
            mid_pos = center_p + normal * (raised + arch * sin(min(1.0, u * 1.35) * pi * 0.85))
            left_pos = center_p - tangent_lat * (width * 2.25) + normal * raised
            right_pos = center_p + tangent_lat * (width * 2.25) + normal * raised

            v_uv = 1.0 - u
            s_val = shade * (0.78 + 0.24 * u + 0.15 * sin(u * pi))
            rgba = color(style, s_val)
            points.extend((left_pos, mid_pos, right_pos))
            strand_tones.extend((rgba, color(style, s_val * 1.06), rgba))
            strand_uvs.extend(((u0, v_uv), (u_mid, v_uv), (u1, v_uv)))

            if k > 0:
                i = origin + k * 3
                strips.append((i - 3, i, i + 1, i - 2))
                strips.append((i - 2, i + 1, i + 2, i - 1))

    # A. 内层蓬松体积发簇（覆盖完整头冠）
    for n in range(440):
        angle = n * tau / 440 + rng.uniform(-0.015, 0.015)
        front = max(0.0, cos(angle))
        side = max(0.0, 1.0 - front * front)
        max_end = 0.96 - 0.30 * style.fade_level * side if not style.is_bob else 1.04
        root = rng.uniform(0.06, 0.56)
        end = min(max_end, root + rng.uniform(0.28, 0.56))
        if end <= root + 0.12:
            continue
        part_sign = 1.0
        if style.part:
            d_ang = ((angle - style.part + pi) % tau) - pi
            part_sign = 0.85 if abs(d_ang) > 0.25 else 0.3
        bend = ((0.22 + 0.78 * front) * style.sweep * (end - root) * rng.uniform(0.65, 1.1) * part_sign)
        bend += front * style.sweep_front * 0.09 + rng.uniform(-0.025, 0.025)
        ribbon(
            angle, root, end,
            w=rng.uniform(0.028, 0.048),
            bend=bend,
            lift=rng.uniform(0.008, 0.024) + style.quiff_lift * front * 0.35,
            arch=rng.uniform(0.008, 0.016),
            shade=rng.uniform(0.86, 1.18),
            band=0 if not style.is_quiff_crop else 3,
            drop_dist=0.35 if style.is_bob else 0.0,
            puff_out=0.060 if style.is_bob else 0.036,
            tuck_in=style.is_bob,
            segments=8,
        )

    # B. 中层定向造型主发束（马龙背梳、王楚钦/张本顶冠前垂、孙颖莎齐耳波波垂发）
    main_count = 240 if not style.is_bob else 360
    for n in range(main_count):
        angle = n * tau / main_count + rng.uniform(-0.016, 0.016)
        front = max(0.0, cos(angle))
        back = max(0.0, -cos(angle))
        side = max(0.0, 1.0 - front * front)

        part_push = 0.0
        if style.part:
            d_ang = ((angle - style.part + pi) % tau) - pi
            part_push = 0.16 if d_ang >= 0 else -0.11

        start = rng.uniform(0.18, 0.50)
        if style.is_bob:
            # 孙颖莎：两侧耳前/耳后发束顺垂内扣至耳垂与后颈，温柔饱满短波波
            bob_reach = 0.24 * front + 0.82 * side + 0.58 * back
            end = 1.0 + 0.34 * bob_reach + rng.uniform(-0.04, 0.04)
            drop_dist = 0.62 * bob_reach
            bend = style.sweep_front * (0.10 + 0.16 * front) + rng.uniform(-0.03, 0.03)
            if side > 0.35:
                bend += (-0.12 if angle > 0 else 0.12)
            puff_out = 0.068
            w_card = rng.uniform(0.030, 0.048)
        elif style.bangs_len > 0 and front > 0.35:
            end = 1.26 + rng.uniform(-0.04, 0.05)
            drop_dist = style.bangs_len * rng.uniform(0.70, 0.96) * (0.55 + 0.45 * front)
            bend = style.sweep_front * (0.18 + 0.28 * front) + part_push + rng.uniform(-0.04, 0.04)
            puff_out = 0.060
            w_card = rng.uniform(0.028, 0.046)
        else:
            end = mix(0.84, 0.95 - 0.24 * style.fade_level * side, 0.7) + rng.uniform(-0.04, 0.02)
            drop_dist = 0.0
            bend = style.sweep_front * (0.20 + 0.34 * front) + part_push + rng.uniform(-0.04, 0.04)
            puff_out = 0.035
            w_card = rng.uniform(0.024, 0.042)

        if style.is_quiff_crop and front > 0.45:
            lift_val = rng.uniform(0.018, 0.036) + style.quiff_lift * 0.50
            band = 3
        else:
            lift_val = rng.uniform(0.010, 0.024)
            band = 1
        ribbon(
            angle, start, end,
            w=w_card,
            bend=bend,
            lift=lift_val,
            arch=rng.uniform(0.008, 0.018),
            shade=rng.uniform(0.90, 1.24),
            band=band,
            drop_dist=drop_dist,
            puff_out=puff_out,
            tuck_in=style.is_bob,
            segments=9,
        )

    # C. 表层空气感碎刘海（缩短两侧角度收贴太阳穴，根部从顶冠顺流垂落彻底消除横向锯齿线）
    if style.bangs_len > 0:
        wisp_count = 128
        for n in range(wisp_count):
            angle = mix(-0.92, 0.92, n / max(1, wisp_count - 1)) + rng.uniform(-0.020, 0.020)
            front = max(0.0, cos(angle))
            side_tap = max(0.45, front ** 1.2)
            if style.key == "wang":
                # 王楚钦：四六偏分括号碎刘海，分缝居中偏左留出自然透气空隙
                d_part = angle - (-0.22)
                if abs(d_part) < 0.13:
                    drop = style.bangs_len * rng.uniform(0.42, 0.62) * side_tap
                    bend = 0.24 if d_part >= 0 else -0.22
                else:
                    drop = style.bangs_len * rng.uniform(0.82, 1.08) * side_tap
                    bend = (-0.18 if d_part > 0 else 0.15) + rng.uniform(-0.03, 0.03)
            elif style.key == "harimoto":
                # 张本智和：轻薄斜分碎盖（整体顺向左眉梢微斜垂落）
                drop = style.bangs_len * rng.uniform(0.76, 1.04) * side_tap
                bend = -0.22 * front + rng.uniform(-0.04, 0.04)
            else:
                # 孙颖莎：柔顺空气齐碎刘海，中段柔和齐眉，外角自然收窄衔接波波耳发
                drop = style.bangs_len * rng.uniform(0.72, 0.96) * side_tap
                bend = 0.05 * sin(angle * 2) + rng.uniform(-0.03, 0.03)

            root = rng.uniform(0.30, 0.62)
            ribbon(
                angle, root, 1.34,
                w=rng.uniform(0.034, 0.056),
                bend=bend,
                lift=rng.uniform(0.012, 0.026),
                arch=rng.uniform(0.008, 0.015),
                shade=rng.uniform(0.92, 1.26),
                band=1 if (n % 3 == 0) else 2,
                drop_dist=drop,
                puff_out=0.058 * side_tap + 0.014,
                segments=9,
            )

    # D. 边缘与鬓角细碎修饰发丝
    for n in range(200):
        angle = rng.uniform(0.0, tau)
        front = max(0.0, cos(angle))
        side = max(0.0, 1.0 - front * front)
        if style.fade_level > 0.72 and side > 0.45:
            continue
        if front > 0.72 and style.bangs_len == 0 and (n % 2 == 0):
            continue
        root = rng.uniform(0.68, 0.92)
        end = min(0.99, root + rng.uniform(0.06, 0.18))
        bend = 0.08 * style.sweep + rng.uniform(-0.03, 0.03)
        ribbon(
            angle, root, end,
            w=rng.uniform(0.016, 0.026),
            bend=bend,
            lift=rng.uniform(0.004, 0.010),
            arch=rng.uniform(0.004, 0.007),
            shade=rng.uniform(0.88, 1.26),
            band=3 if side > 0.5 else 2,
            drop_dist=0.24 if style.is_bob else 0.0,
            puff_out=0.048,
            segments=5,
        )

    strand_mat = _make_strand_material("头发发丝材质", atlas_image, style.roughness)
    strands = _build_mesh_object(
        "立体发束与空气发丝",
        points, strips, strand_tones, strand_mat, collection, uvs=strand_uvs,
    )
    return shell, strands


def main():
    folder, key, *reference_path = sys.argv[sys.argv.index("--") + 1:]
    output = Path(folder)
    output.mkdir(parents=True, exist_ok=True)
    style = ROSTER[key]
    scene = bpy.context.scene
    head = next(o for o in scene.objects if o.type == "MESH" and "多角度拟合头模" in o.name)
    before = tuple(tuple(p.co) for p in head.data.vertices)
    previous = bpy.data.collections.get(f"{style.name} · 头发")
    assert previous, style.name
    for old in list(previous.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    bpy.data.collections.remove(previous)

    imported = set()
    reference = None
    if reference_path:
        existing = set(scene.objects)
        bpy.ops.import_scene.gltf(filepath=reference_path[0])
        imported = set(scene.objects) - existing
        reference = next(obj for obj in imported if obj.type == "MESH" and "多角度拟合头模" in obj.name)

    atlas_image = _build_hair_atlas()
    shell, strands = sculpt_hair(head, style, 7301 + tuple(ROSTER).index(key) * 149, atlas_image, reference)
    for obj in imported:
        bpy.data.objects.remove(obj, do_unlink=True)
    assert before == tuple(tuple(p.co) for p in head.data.vertices)

    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(output / f"{style.name}-FaceBuilder.blend"), compress=True)

    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for obj in (head, shell, strands):
        obj.scale *= 0.1
        obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(output / f"{style.name}-头模.glb"),
        export_format="GLB",
        use_selection=True,
        export_all_vertex_colors=True,
    )
    print("GROOM_OK", key, style.label, len(shell.data.vertices), len(strands.data.vertices), flush=True)


if __name__ == "__main__":
    main()
