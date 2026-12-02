"""在既有球员头模上重建发型。必须通过 Blender 的 Python 运行。"""

from dataclasses import dataclass
from functools import lru_cache
from math import cos, exp, pi, sin, tau
from pathlib import Path
from random import Random
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


@dataclass(frozen=True)
class Hairstyle:
    name: str
    label: str
    edge: tuple
    volume: float
    side_depth: float
    sweep: float
    sweep_front: float
    crop: float
    tint: tuple


# 角度从正前方开始，绕过右侧、后颈、左侧回到正面。
# 每位球员单独描出额角、耳上、鬓角与后颈折点。
ROSTER = {
    "fan": Hairstyle("樊振东", "两侧短推、顶部短茬",
        (1.04,1.05,1.08,1.16,1.10,1.27,1.39,1.52,1.56,1.54,1.42,1.27,1.10,1.16,1.13,1.08),
        .084,.042,.12,.28,.62,(.017,.013,.010)),
    "ma": Hairstyle("马龙", "露额、侧分上梳",
        (.82,.85,.79,.96,1.10,1.24,1.43,1.57,1.61,1.55,1.37,1.22,1.12,1.19,1.10,.95),
        .135,.036,-.57,.68,.50,(.018,.013,.010)),
    "wang": Hairstyle("王楚钦", "偏分、眉上分束刘海",
        (1.28,1.33,1.25,1.35,1.285,1.40,1.54,1.63,1.68,1.65,1.54,1.42,1.255,1.36,1.18,1.11),
        .149,.066,.57,.79,.92,(.015,.011,.009)),
    "harimoto": Hairstyle("张本智和", "短鬓角、右长左短碎刘海",
        (1.15,1.20,1.28,1.35,1.21,1.29,1.41,1.54,1.60,1.58,1.44,1.30,1.18,1.23,1.02,1.06),
        .101,.042,-.32,-.57,.78,(.018,.013,.010)),
    "sun": Hairstyle("孙颖莎", "低顶短发、轻薄齐碎刘海",
        (1.24,1.23,1.27,1.40,1.28,1.42,1.58,1.69,1.72,1.67,1.55,1.41,1.30,1.38,1.22,1.19),
        .071,.033,.37,.36,.90,(.019,.014,.011)),
    "ovtcharov": Hairstyle("奥恰洛夫", "短侧渐变、棕色上梳",
        (.78,.78,.83,1.02,1.07,1.16,1.35,1.47,1.52,1.47,1.32,1.17,1.10,1.17,1.04,.90),
        .184,.024,-.54,-.80,.42,(.030,.019,.012)),
}


def mix(a, b, t):
    return a + (b - a) * t


def ease(a, b, value):
    x = min(1, max(0, (value - a) / (b - a)))
    return x * x * (3 - 2 * x)


def sample_edge(style, azimuth):
    t = (azimuth % tau) * len(style.edge) / tau
    i = int(t) % len(style.edge)
    f = t % 1
    a, b, c, d = (style.edge[(i + j) % len(style.edge)] for j in (-1, 0, 1, 2))
    value = .5 * ((2*b) + (-a+c)*f + (2*a-5*b+4*c-d)*f*f + (-a+3*b-3*c+d)*f*f*f)
    return value + .008 * sin(19*azimuth) + .005 * sin(37*azimuth+.63)


def color(style, shade):
    return tuple(min(1, channel*shade) for channel in style.tint) + (1,)


def colored_mesh(name, vertices, polygons, tones, collection):
    data = bpy.data.meshes.new(name)
    data.from_pydata(vertices, [], polygons)
    data.update()
    mesh = bpy.data.objects.new(name, data)
    collection.objects.link(mesh)
    attribute = data.color_attributes.new(name="发丝颜色", type="FLOAT_COLOR", domain="POINT")
    attribute.data.foreach_set("color", [channel for rgba in tones for channel in rgba])
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = .82
    shader.inputs["Specular IOR Level"].default_value = .24
    vertex_color = nodes.new("ShaderNodeVertexColor")
    vertex_color.layer_name = attribute.name
    material.node_tree.links.new(vertex_color.outputs["Color"], shader.inputs["Base Color"])
    data.materials.append(material)
    for face in data.polygons:
        face.use_smooth = True
    return mesh


def sculpt_hair(head, style, seed):
    collection = bpy.data.collections.new(f"{style.name} · 头发")
    bpy.context.scene.collection.children.link(collection)
    vertices = [v.co.copy() for v in head.data.vertices]
    scalp = BVHTree.FromPolygons(vertices, [tuple(p.vertices) for p in head.data.polygons])
    low = min(p.z for p in vertices)
    high = max(p.z for p in vertices)
    center = Vector((-.02, .015, mix(low, high, .651)))

    @lru_cache(maxsize=56000)
    def sample(azimuth, length, filament=False):
        theta = sample_edge(style, azimuth)*length
        axis = Vector((sin(theta)*sin(azimuth), -sin(theta)*cos(azimuth), cos(theta)))
        point, _, _, _ = scalp.ray_cast(center + axis * 3.5, -axis, 3.5)
        if point is None:
            raise ValueError(f"{style.name} 的发根超出头皮表面")
        front = max(0, cos(azimuth))
        crown = max(0, 1 - length**1.55)
        puff = style.volume * crown + style.side_depth * sin(min(1, length)*pi)
        quiff = .73 if style.crop < .58 else .31
        puff += style.volume*quiff*front**3*exp(-((length-.51)/.23)**2)
        flow = azimuth+style.sweep*.78*length
        puff += (.017*sin(11*flow+4*length)+.008*sin(24*flow-3*length))*sin(pi*min(length,1))
        # 发际线外壳沉入头皮，单根发丝仍有厚度。
        base = mix(puff, -.006, ease(.90, 1.013, length))
        if filament:
            base = max(.0035, base)
        return point + axis*base, axis

    cap = [sample(0, 0)[0]]
    faces = []
    tones = [color(style, 1.03)]
    slices, rows = 164, 40
    for row in range(1, rows+1):
        t = 1.015 * row / rows
        for i in range(slices):
            angle = i*tau/slices
            cap.append(sample(angle, t)[0])
            lanes = sin(34*angle - style.sweep*21*t) + .4*sin(83*angle - 7*t)
            tint = 1 + lanes*.10 + .10*cos(2*angle+1.4)*sin(t*pi)
            # 两侧短发露出少量头皮，额前则保留深色发梢和不规则间隙。
            side = max(0, 1-max(0,cos(angle))**2)
            taper = ease(.85, .997, t)*(.11 + side*(.27-.12*style.crop))
            taper *= .78 + .22*sin(angle*24 + t*12)
            scalp_tone = (.25,.139,.089)
            tones.append(tuple(mix(c,skin,taper) for c,skin in zip(color(style,tint),scalp_tone))+(1,))
            current = len(cap)-1
            right = current-i+(i+1)%slices
            faces.append((0,current,right) if row == 1 else
                         (current-slices,current,right,right-slices))
    shell = colored_mesh(f"发型底层 · {style.label}", cap, faces, tones, collection)

    points, strips, strand_tones = [], [], []
    rng = Random(seed)

    def ribbon(angle, start, end, w, bend, lift, shade):
        origin = len(points)
        for k in range(10):
            u = k / 9
            t = mix(start, end, u)
            across = angle + bend*u*(1.2-.2*u)
            width = max(.07, (1-u)**.78) * w
            raised = lift*sin(u*pi*.85)
            for offset in (-width, width):
                p, normal = sample(across+offset,t,True)
                points.append(p + normal*raised)
                strand_tones.append(color(style, shade*(.88+.24*sin(u*pi))))
            if k:
                i = origin + k*2
                strips.append((i-2,i,i+1,i-1))

    # 分层覆盖，较宽的发束控制轮廓，细发丝交错穿过上层。
    for n in range(860):
        angle = n*tau/860+rng.uniform(-.012,.012)
        front = max(0,cos(angle))
        root = rng.uniform(.09,.67)
        long = rng.random() < .23
        end = min(1.004, root+rng.uniform(.22,.52)*style.crop+(.25 if long else 0))
        bend = (.15+.85*front)*style.sweep*(end-root)*rng.uniform(.62,1.15)
        bend += front*style.sweep_front*.105 + rng.uniform(-.03,.035)
        ribbon(angle,root,end,rng.uniform(.003,.010) if long else rng.uniform(.0018,.0047),
               bend,rng.uniform(.004,.016),rng.uniform(.73,1.52))

    # 较宽的分束提供刘海走向。短梳发把这些发束收在顶部，露出额头。
    for n in range(120):
        angle = n*tau/120+rng.uniform(-.019,.019)
        front = max(0,cos(angle))
        start = rng.uniform(.25,.50)
        end = mix(.78,.991,style.crop*front)+rng.uniform(-.04,.018)
        bend = style.sweep_front*(.22+.32*front)+rng.uniform(-.046,.047)
        ribbon(angle,start,end,rng.uniform(.009,.018),bend,rng.uniform(.010,.027),
               rng.uniform(.94,1.37))

    # 额前发丝长短有别，两侧用更细更短的线条连接头皮。
    for n in range(452):
        angle = n*tau/452+rng.uniform(-.013,.013)
        front = max(0,cos(angle))
        taper = .29+.71*front
        end = 1 + style.crop*taper*rng.uniform(.008,.109)
        root = rng.uniform(.80,.91)
        bend = style.sweep_front*(.078+.102*front)+rng.uniform(-.033,.038)
        ribbon(angle,root,end,rng.uniform(.0021,.0059),bend,rng.uniform(.003,.008),
               rng.uniform(.85,1.65))
    strands = colored_mesh("交错发束与细碎发梢", points, strips, strand_tones, collection)
    return shell, strands


def main():
    folder, key = sys.argv[sys.argv.index("--")+1:]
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
    shell, strands = sculpt_hair(head, style, 7301+tuple(ROSTER).index(key)*149)
    assert before == tuple(tuple(p.co) for p in head.data.vertices)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(output / f"{style.name}-FaceBuilder.blend"), compress=True)
    for obj in bpy.context.selected_objects:
        obj.select_set(False)
    for obj in (head, shell, strands):
        obj.scale *= .1
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(output / f"{style.name}-头模.glb"),
                              export_format="GLB", use_selection=True, export_all_vertex_colors=True)
    print("GROOM_OK", key, style.label, len(shell.data.vertices), len(strands.data.vertices), flush=True)


if __name__ == "__main__":
    main()
