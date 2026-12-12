"""
德农馆夜间展厅 — Blender 参数化建模
产出 gallery.glb：真正的 3D 网格（墙/门洞/踢脚线/画框/玻璃罩/家具/灯具）
坐标系：与 roam3d.js 一致，X 东、Z 南，房间中心：
  hall(0,0) cctv(-8,0) restore(8,0) office(0,-8) corridor(8,-8) center(0,8) exit(0,16)
Blender 用 Y=-Z（因为 glTF 导出会把 Blender Y 翻成 -Z）→ 这里直接用 Blender (x, y)，导出后 JS 用 (x, -y)。
为了对齐，建模时把房间中心 (x, z) 写成 Blender (x, -z)。
"""
import bpy, math, sys, os
from mathutils import Vector, Matrix

W, D, H = 6.0, 6.0, 3.4
DOOR_W, DOOR_H = 1.8, 2.45
EYE = 1.62

ROOMS = {
    'hall':     (0, 0),
    'cctv':     (-8, 0),
    'restore':  (8, 0),
    'office':   (0, -8),
    'corridor': (8, -8),
    'center':   (0, 8),
    'exit':     (0, 16),
}
LINKS = [
    ('hall','cctv'), ('hall','restore'), ('hall','office'),
    ('hall','center'), ('office','corridor'), ('center','exit'),
    ('corridor','restore'),  # SKIN-1212k：东侧走廊↔修复台的暗门（平面叙事地图 p-cor2）
]

def bpos(x, z):
    """JS (x,z) -> Blender (x, -y)"""
    return (x, -z)

def clear():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)

def mat(name, color, rough=0.8, metal=0.0, emit=None, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if emit:
        # Blender 4.x: 'Emission'; Blender 5.x: 'Emission Color'
        for key in ('Emission Color', 'Emission'):
            if key in bsdf.inputs:
                bsdf.inputs[key].default_value = (*emit, 1)
                break
        if 'Emission Strength' in bsdf.inputs:
            bsdf.inputs['Emission Strength'].default_value = 1.4
    if alpha < 1:
        bsdf.inputs['Alpha'].default_value = alpha
        m.blend_method = 'BLEND'
        m.use_nodes = True
    m.diffuse_color = (*color, alpha)
    return m

M = {}
def mats():
    M['floor'] = mat('stone_floor', (0.10,0.095,0.085), .55, .18)
    M['wall']  = mat('wall_plaster', (0.13,0.125,0.115), .95, 0)
    M['ceil']  = mat('ceiling', (0.045,0.05,0.06), 1, 0)
    M['trim']  = mat('gold_trim', (0.42,0.33,0.17), .4, .7)
    M['wood']  = mat('dark_wood', (0.16,0.10,0.06), .8, .05)
    M['metal'] = mat('brushed_metal', (0.32,0.35,0.38), .35, .8)
    M['glass'] = mat('glass', (0.55,0.68,0.78), .08, .05, alpha=.18)
    M['screen']= mat('screen', (0.05,0.10,0.14), .3, .2, emit=(0.05,0.16,0.22))
    M['off']   = mat('screen_off', (0.03,0.035,0.04), .5, 0)
    M['paper'] = mat('paper', (0.6,0.57,0.5), .95, 0)
    M['fabric']= mat('chair_fabric', (0.16,0.13,0.10), .98, 0)
    M['uv']    = mat('uv_lamp', (0.35,0.16,0.75), .4, 0, emit=(0.25,0.08,0.6))
    M['lamp']  = mat('lamp_glow', (1.0,0.82,0.55), .3, 0, emit=(1.0,0.75,0.4))
    M['mona']  = mat('mona_canvas', (0.35,0.26,0.16), .9, 0)
    M['door']  = mat('door', (0.09,0.10,0.115), .7, .15)
    M['figure']= mat('figure_cloth', (0.115,0.118,0.135), .92, 0)
    M['skin']  = mat('figure_skin', (0.56,0.46,0.39), .78, 0)
    M['hair']  = mat('figure_hair', (0.10,0.08,0.06), .95, 0)
    M['shoe']  = mat('figure_shoe', (0.10,0.07,0.05), .8, 0)
    M['snow']  = mat('screen_snow', (0.42,0.42,0.44), .6, 0, emit=(0.5,0.5,0.52))
    M['tcode'] = mat('timecode_red', (0.5,0.06,0.05), .5, 0, emit=(0.9,0.08,0.05))
    M['frost'] = mat('glass_frost', (0.85,0.87,0.9), .3, 0, alpha=.38)
    M['cap']   = mat('figure_cap', (0.10,0.11,0.13), .85, 0)
    # SKIN-1212i：剧情材质（台词点名的实物）
    M['rust']  = mat('iron_rust', (0.24,0.13,0.08), .95, .25)
    M['bright']= mat('fresh_metal', (0.72,0.73,0.75), .25, .9)
    M['kraft'] = mat('kraft_paper', (0.58,0.44,0.28), .92, 0)
    M['ink']   = mat('ink_line', (0.22,0.22,0.24), .9, 0)
    M['book_a']= mat('book_a', (0.28,0.09,0.08), .9, 0)
    M['book_b']= mat('book_b', (0.09,0.16,0.12), .9, 0)
    M['book_c']= mat('book_c', (0.22,0.17,0.09), .9, 0)
    M['book_d']= mat('book_d', (0.08,0.10,0.18), .9, 0)
    M['book_e']= mat('book_e', (0.33,0.28,0.20), .9, 0)
    M['painting']=mat('painting_canvas', (0.42,0.38,0.30), .9, 0)
    M['frieze']= mat('frieze_light', (0.78,0.74,0.66), .92, 0)
    M['iron']  = mat('iron_dark', (0.13,0.13,0.14), .5, .6)

def cube(name, loc, scale, material, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object
    o.name = name
    o.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = o.modifiers.new('bevel', 'BEVEL')
        mod.width = bevel
        mod.segments = 2
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    o.data.materials.append(material)
    return o

def wall_segment(cx, cz, along, length, material=None):
    if material is None: material = M['wall']
    """沿 X 或 Z 的墙段，带厚度 0.18、高度 H，中心 (cx,cz)"""
    bx, by = bpos(cx, cz)
    if along == 'x':
        o = cube('wall', (bx, by, H/2), (length, 0.18, H), material)
    else:
        o = cube('wall', (bx, by, H/2), (0.18, length, H), material)
    return o

def build_room(key, cx, cz, neighbors):
    bx, by = bpos(cx, cz)
    # 地面 / 天花（带厚度）
    cube(f'{key}_floor', (bx, by, -0.06), (W, D, 0.12), M['floor'])
    cube(f'{key}_ceil',  (bx, by, H+0.06), (W, D, 0.12), M['ceil'])
    # 踢脚线
    for off in (-D/2+0.09, D/2-0.09):
        cube(f'{key}_trim', (bx, by+off, 0.09), (W, 0.05, 0.18), M['trim'])
    for off in (-W/2+0.09, W/2-0.09):
        cube(f'{key}_trim', (bx+off, by, 0.09), (0.05, D, 0.18), M['trim'])

    # 四面墙：north(-Z, by+), south(+Z, by-), west(-X), east(+X)
    # neighbors 里记录哪面有门
    sides = [
        ('n', cx, cz-D/2, 'x', 'z', -1),
        ('s', cx, cz+D/2, 'x', 'z',  1),
        ('w', cx-W/2, cz, 'z', 'x', -1),
        ('e', cx+W/2, cz, 'z', 'x',  1),
    ]
    for side, wx, wz, along, axis, sgn in sides:
        has_door = bool(neighbors.get(side))  # SKIN-1212i fix: 空集合≠有邻居，关闭通向虚空的幽灵门洞
        if not has_door:
            wall_segment(wx, wz, along, W if along=='x' else D)
        else:
            # 门洞：左右两段 + 门楣 + 门框
            seg = (W - DOOR_W)/2
            if along == 'x':
                wall_segment(wx - (DOOR_W/2+seg/2), wz, 'x', seg)
                wall_segment(wx + (DOOR_W/2+seg/2), wz, 'x', seg)
                # 门楣
                bx2, by2 = bpos(wx, wz)
                cube(f'{key}_lintel', (bx2, by2, DOOR_H+(H-DOOR_H)/2), (DOOR_W, 0.18, H-DOOR_H), M['wall'])
                # 门框（金色竖边）
                cube(f'{key}_doorframe', (bx2-DOOR_W/2, by2, DOOR_H/2), (0.06, 0.22, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2+DOOR_W/2, by2, DOOR_H/2), (0.06, 0.22, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2, by2, DOOR_H), (DOOR_W, 0.22, 0.06), M['trim'])
            else:
                wall_segment(wx, wz - (DOOR_W/2+seg/2), 'z', seg)
                wall_segment(wx, wz + (DOOR_W/2+seg/2), 'z', seg)
                bx2, by2 = bpos(wx, wz)
                cube(f'{key}_lintel', (bx2, by2, DOOR_H+(H-DOOR_H)/2), (0.18, DOOR_W, H-DOOR_H), M['wall'])
                cube(f'{key}_doorframe', (bx2, by2-DOOR_W/2, DOOR_H/2), (0.22, 0.06, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2, by2+DOOR_W/2, DOOR_H/2), (0.22, 0.06, DOOR_H), M['trim'])
                cube(f'{key}_doorframe', (bx2, by2, DOOR_H), (0.22, DOOR_W, 0.06), M['trim'])

def neighbors_of(key):
    d = {'n':set(),'s':set(),'w':set(),'e':set()}
    cx, cz = ROOMS[key]
    for a,b in LINKS:
        other = None
        if a==key: other=b
        elif b==key: other=a
        if other:
            ox, oz = ROOMS[other]
            dx, dz = ox-cx, oz-cz
            if abs(dz)>abs(dx): d['s' if dz>0 else 'n'].add(other)
            else: d['e' if dx>0 else 'w'].add(other)
    return d

# ---------- 家具建模 ----------
def add_mona(cx, cz):
    bx, by = bpos(cx, cz-2.82)
    # 多层画框（带倒角浮雕感）
    cube('mona_frame_out', (bx, by, 1.72), (1.15, 0.09, 1.52), M['trim'], bevel=.02)
    cube('mona_frame_in',  (bx, by, 1.72), (1.02, 0.12, 1.38), M['wood'], bevel=.015)
    cube('mona_canvas',    (bx, by-0.03, 1.72), (0.86, 0.03, 1.16), M['mona'])
    # 玻璃罩：底座 + 4 立柱 + 顶框 + 玻璃面
    gz = cz-2.05
    gbx, gby = bpos(cx, gz)
    cube('glass_base', (gbx, gby, 0.12), (1.45, 0.55, 0.24), M['metal'], bevel=.02)
    for sx in (-0.68,0.68):
        cube('glass_post', (gbx+sx, gby, 1.0), (0.04, 0.5, 1.76), M['metal'])
    cube('glass_top', (gbx, gby, 1.88), (1.4, 0.5, 0.05), M['metal'])
    # 玻璃（四面，透明）
    cube('glass_front', (gbx, gby-0.24, 1.0), (1.36, 0.012, 1.72), M['glass'])
    cube('glass_back',  (gbx, gby+0.24, 1.0), (1.36, 0.012, 1.72), M['glass'])
    cube('glass_side',  (gbx-0.68, gby, 1.0), (0.012, 0.48, 1.72), M['glass'])
    cube('glass_side',  (gbx+0.68, gby, 1.0), (0.012, 0.48, 1.72), M['glass'])
    # 射灯轨道
    rbx, rby = bpos(cx, cz-2.6)
    cube('rail', (rbx, rby, 2.95), (3.4, 0.06, 0.07), M['metal'])
    for k in (-1.1, 0, 1.1):
        cube('rail_head', (rbx+k, rby, 2.84), (0.13, 0.13, 0.2), M['trim'], bevel=.02)

def add_screens(cx, cz):
    bx, by = bpos(cx, cz-2.82)
    cube('monitor_frame', (bx, by, 1.72), (3.1, 0.12, 1.7), M['metal'], bevel=.015)
    for row in range(2):
        for col in range(3):
            sx = bx + (col-1)*1.0
            sy = 1.72 + (0.5 if row==0 else -0.5)
            material = M['off'] if (row==1 and col==1) else M['screen']
            cube('monitor', (sx, by-0.07, sy), (0.92, 0.02, 0.58), material)
    # 值班桌
    tbx, tby = bpos(cx-1.6, cz+0.6)
    cube('desk_top', (tbx, tby, 0.8), (1.9, 0.9, 0.07), M['wood'], bevel=.01)
    for dx in (-0.85,0.85):
        for dy in (-0.38,0.38):
            cube('desk_leg', (tbx+dx, tby+dy, 0.4), (0.07,0.07,0.8), M['wood'])
    cube('duty_log', (tbx+0.4, tby, 0.85), (0.4,0.3,0.02), M['paper'])

def add_lab(cx, cz):
    # 工作台
    bx, by = bpos(cx+1.0, cz+0.4)
    cube('lab_top', (bx, by, 0.92), (2.3, 1.0, 0.09), M['metal'], bevel=.01)
    for dx in (-1.0,1.0):
        cube('lab_leg', (bx+dx, by, 0.45), (0.08,0.9,0.9), M['metal'])
    # UV 灯
    ux, uy = bpos(cx-1.2, cz-2.65)
    cube('uv_body', (ux, uy, 1.9), (0.34,0.2,0.16), M['metal'], bevel=.02)
    cube('uv_tube', (ux, uy-0.05, 1.83), (0.3,0.06,0.05), M['uv'])
    # 工具（刮刀缺口：只放刷子+树脂瓶）
    cube('brush', (bx-0.6, by, 0.99), (0.25,0.03,0.02), M['wood'])
    cube('resin', (bx-0.2, by, 1.02), (0.09,0.09,0.18), M['glass'])

def add_office(cx, cz):
    bx, by = bpos(cx, cz-1.5)
    cube('desk_top', (bx, by, 0.82), (2.0,0.95,0.08), M['wood'], bevel=.01)
    for dx in (-0.9,0.9):
        for dy in (-0.4,0.4):
            cube('desk_leg', (bx+dx, by+dy, 0.41), (0.08,0.08,0.82), M['wood'])
    # 档案柜
    ax, ay = bpos(cx-2.2, cz-2.1)
    cube('cabinet', (ax, ay, 0.95), (1.0,0.55,1.9), M['wood'], bevel=.015)
    for d in range(3):
        cube('drawer_line', (ax, ay-0.28, 0.4+d*0.55), (0.85,0.02,0.02), M['trim'])
    cube('letter', (bx+0.45, by, 0.87), (0.42,0.3,0.02), M['paper'])
    # 椅子
    add_chair(cx, cz-0.4, 0)

def add_chair(cx, cz, ry=0):
    bx, by = bpos(cx, cz)
    cube('chair_seat', (bx, by, 0.47), (0.46,0.46,0.06), M['fabric'], bevel=.02)
    cube('chair_back', (bx, by-0.2, 0.78), (0.46,0.06,0.6), M['fabric'], bevel=.02)
    for dx in (-0.19,0.19):
        for dy in (-0.19,0.19):
            cube('chair_leg', (bx+dx, by+dy, 0.23), (0.05,0.05,0.46), M['wood'])

def add_center(cx, cz):
    seats = [(-1.9,-1.5,.3), (0,-1.5,0), (1.9,-1.5,-.3),
             (-1.9,1.5,2.8), (0,1.5,3.14), (1.9,1.5,-2.8)]
    for sx,sz,ry in seats:
        add_chair(cx+sx, cz+sz, ry)
    # 中央吊灯
    bx, by = bpos(cx, cz)
    cube('lamp_rod', (bx, by, H-0.25), (0.03,0.03,0.5), M['metal'])
    cube('lamp_shade', (bx, by, H-0.55), (0.5,0.5,0.28), M['trim'], bevel=.03)
    cube('lamp_bulb', (bx, by, H-0.72), (0.3,0.3,0.08), M['lamp'])

def add_exit(cx, cz):
    bx, by = bpos(cx, cz-2.4)
    cube('sign_board', (bx, by, 1.15), (1.2,0.05,0.7), M['paper'], bevel=.01)
    tbx, tby = bpos(cx, cz-1.4)
    cube('sign_desk', (tbx, tby, 0.85), (1.6,0.8,0.07), M['wood'], bevel=.01)
    for dx in (-0.7,0.7):
        cube('sign_leg', (tbx+dx, tby, 0.42), (0.07,0.07,0.84), M['wood'])
    cube('sign_pen', (tbx+0.4, tby-0.1, 0.9), (0.02,0.22,0.02), M['metal'])

def add_corridor(cx, cz):
    bx, by = bpos(cx, cz-2.85)
    cube('corridor_door', (bx, by, 1.22), (1.55,0.1,2.44), M['door'], bevel=.01)
    cube('corridor_knob', (bx+0.55, by-0.08, 1.2), (0.06,0.06,0.06), M['trim'])
    # 摄像头（盲区暗示）
    cube('camera', (bpos(cx+2.35, cz-2.6)[0], bpos(cx+2.35, cz-2.6)[1], 2.75), (0.2,0.3,0.14), M['metal'])

# ---------- 角色人形 v6（一体车削躯干 + 雕刻头 + 结构帽） ----------
import bmesh

def lathe(name, loc, rot_z, profile, material, seg=22, caps=True):
    """旋转成型：profile = [(半径, z高度), ...] 自底向上，单一网格连续剪裁"""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        ring = [bm.verts.new((r*math.cos(2*math.pi*i/seg), r*math.sin(2*math.pi*i/seg), z)) for i in range(seg)]
        rings.append(ring)
    for i in range(len(rings)-1):
        for j in range(seg):
            bm.faces.new((rings[i][j], rings[i][(j+1)%seg], rings[i+1][(j+1)%seg], rings[i+1][j]))
    if caps:
        top = bm.verts.new((0, 0, profile[-1][1]))
        bot = bm.verts.new((0, 0, profile[0][1]))
        for j in range(seg):
            bm.faces.new((rings[-1][j], rings[-1][(j+1)%seg], top))
            bm.faces.new((rings[0][(j+1)%seg], rings[0][j], bot))
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    o = bpy.data.objects.new(name, mesh)
    o.location = loc
    o.rotation_euler = (0, 0, rot_z)
    bpy.context.collection.objects.link(o)
    for p in mesh.polygons: p.use_smooth = True
    mesh.materials.append(material)
    return o

def soft_cube(name, loc, dims, material, bevel=0.03, segments=4):
    bpy.ops.mesh.primitive_cube_add(location=loc)
    o = bpy.context.object; o.name = name
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = o.modifiers.new('bevel', 'BEVEL')
    mod.width = min(bevel, min(dims)*0.35)
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = math.radians(120)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    for p in o.data.polygons: p.use_smooth = True
    o.data.materials.append(material)
    return o

def ellipsoid(name, loc, radii, material, rot=None, segs=22, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segs, ring_count=rings, radius=1.0, location=loc)
    o = bpy.context.object; o.name = name
    o.scale = radii
    if rot: o.rotation_euler = rot
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    for p in o.data.polygons: p.use_smooth = True
    o.data.materials.append(material)
    return o

def add_figure(key, cx, cz, yaw=0.0):
    """v6：车削一体躯干（肩-胸-腰-下摆）+ 单件手臂 + 雕刻头 + 结构帽。局部 +Y 面向。"""
    bx, by = bpos(cx, cz)
    cos_y, sin_y = math.cos(yaw), math.sin(yaw)
    def wpos(lx, ly, lz):
        wx = bx + lx * cos_y - ly * sin_y
        wy = by + lx * sin_y + ly * cos_y
        return (wx, wy, lz)

    parts = []
    def add(o, part_name):
        o.name = 'fig_' + part_name
        parts.append(o)
        return o
    def soft(part_name, lx, ly, lz, dims, material, bevel=0.03, rot=None):
        o = soft_cube('t', wpos(lx, ly, lz), dims, material, bevel=bevel)
        if rot: o.rotation_euler = rot
        return add(o, part_name)
    def ell(part_name, lx, ly, lz, radii, material, rot=None):
        return add(ellipsoid('t', wpos(lx, ly, lz), radii, material, rot=rot), part_name)

    # ================= 下肢：单件裤腿 + 靴 =================
    for s in (-1, 1):
        ell('leg', 0.10*s, 0, 0.50, (0.053, 0.053, 0.36), M['figure'])
        soft('shoe', 0.10*s, 0.06, 0.045, (0.11, 0.24, 0.09), M['shoe'], bevel=.03)
        soft('shoe', 0.10*s, -0.02, 0.115, (0.095, 0.10, 0.15), M['shoe'], bevel=.025)
    # ================= 躯干：一体车削（含大衣下摆） =================
    if key in ('ilya', 'ada'):
        prof = [(0.150, 0.58), (0.162, 0.72), (0.170, 0.90), (0.163, 1.05), (0.175, 1.20), (0.192, 1.34), (0.150, 1.44)]
    elif key == 'henry':
        prof = [(0.152, 0.72), (0.163, 0.88), (0.166, 1.02), (0.176, 1.20), (0.192, 1.34), (0.150, 1.44)]
    else:
        prof = [(0.150, 0.82), (0.160, 0.94), (0.158, 1.06), (0.172, 1.20), (0.190, 1.34), (0.148, 1.44)]
    torso = lathe('fig_torso', (bx, by, 0), yaw, prof, M['figure'])
    parts.append(torso)
    # 服装细节层
    soft('shirt', 0, 0.118, 1.34, (0.10, 0.02, 0.09), M['paper'], bevel=.008)
    if key == 'marcus':
        soft('tie', 0, 0.128, 1.25, (0.034, 0.014, 0.17), M['cap'], bevel=.006)
    for s in (-1, 1):
        soft('lapel', 0.055*s, 0.115, 1.27, (0.045, 0.016, 0.15), M['figure'], bevel=.008,
             rot=(math.radians(s*-14), 0, math.radians(s*6)))
    if key in ('ilya', 'henry'):
        soft('belt', 0, 0.105, 1.00, (0.36, 0.024, 0.055), M['shoe'], bevel=.008)
    if key in ('ilya', 'marcus'):
        for s in (-1, 1):
            soft('strap', 0.145*s, 0, 1.415, (0.07, 0.05, 0.02), M['figure'], bevel=.008)
    # ================= 手臂：单件 + 袖口 + 手（带拇指） =================
    for s in (-1, 1):
        ell('arm', 0.19*s, 0.015, 1.13, (0.052, 0.055, 0.235), M['figure'],
            rot=(0, math.radians(s*7), 0))
        ell('cuff', 0.205*s, 0.035, 0.895, (0.055, 0.055, 0.028), M['figure'])
        ell('hand', 0.205*s, 0.05, 0.83, (0.038, 0.05, 0.052), M['skin'])
        ell('hand', 0.215*s, 0.088, 0.865, (0.016, 0.02, 0.02), M['skin'])
    # ================= 颈 / 头（颅+颌+五官） =================
    ell('neck', 0, 0, 1.485, (0.05, 0.05, 0.06), M['skin'])
    ell('head', 0, 0.01, 1.60, (0.098, 0.108, 0.118), M['skin'])
    ell('jaw', 0, 0.035, 1.545, (0.072, 0.06, 0.058), M['skin'])
    soft('nose', 0, 0.108, 1.585, (0.032, 0.05, 0.036), M['skin'], bevel=.012,
         rot=(math.radians(-8), 0, 0))
    for s in (-1, 1):
        ell('ear', 0.096*s, -0.01, 1.598, (0.013, 0.016, 0.024), M['skin'])
        # v7 五官补全：眼白 + 瞳孔（远距可读）+ 眉毛加浓
        ell('eye', 0.037*s, 0.096, 1.628, (0.016, 0.011, 0.013), M['paper'])
        ell('pupil', 0.037*s, 0.107, 1.627, (0.0075, 0.007, 0.0075), M['shoe'])
        soft('brow', 0.04*s, 0.102, 1.657, (0.05, 0.014, 0.009), M['hair'], bevel=.003)
    # 嘴（细横线，有胡须者在髭下）
    soft('mouth', 0, 0.101, 1.543, (0.048, 0.013, 0.009), M['shoe'], bevel=.003)
    # ---- 发型（壳加大包住颅顶，前发际线压低） ----
    ell('hair', 0, -0.025, 1.628, (0.116, 0.115, 0.115), M['hair'])
    soft('hair', 0, 0.078, 1.652, (0.108, 0.022, 0.03), M['hair'], bevel=.006)
    if key == 'ada':
        ell('bun', 0, -0.115, 1.65, (0.055, 0.055, 0.05), M['hair'])
    # ---- 身份帽 ----
    if key == 'ilya':
        ell('cap', 0, 0, 1.70, (0.118, 0.118, 0.05), M['cap'])
        ell('cap', 0, 0, 1.742, (0.126, 0.126, 0.012), M['cap'])
        soft('visor', 0, 0.115, 1.686, (0.14, 0.10, 0.014), M['shoe'], bevel=.005,
             rot=(math.radians(-10), 0, 0))
    elif key == 'marcus':
        ell('cap', 0, 0, 1.718, (0.1, 0.105, 0.078), M['cap'])
        soft('pinch', 0, 0.0, 1.762, (0.055, 0.05, 0.02), M['cap'], bevel=.015)
        ell('brim', 0, 0.005, 1.692, (0.175, 0.185, 0.01), M['cap'],
            rot=(math.radians(-7), 0, 0))
        ell('band', 0, 0, 1.698, (0.104, 0.108, 0.018), M['hair'])
    elif key == 'henry':
        ell('brim', 0, 0, 1.69, (0.18, 0.18, 0.008), M['cap'])
        ell('cap', 0, 0, 1.728, (0.105, 0.105, 0.04), M['cap'])
        ell('band', 0, 0, 1.696, (0.108, 0.108, 0.016), M['hair'])
    if key in ('ilya', 'henry'):
        soft('mustache', 0, 0.1, 1.556, (0.072, 0.02, 0.026), M['hair'], bevel=.008)

    allp = parts
    for o in allp:
        o.name = f'figure_{key}_{o.name}'
    empty = bpy.data.objects.new(f'figure_{key}', None)
    bpy.context.collection.objects.link(empty)
    empty.location = (bx, by, 0)
    empty.rotation_euler = (0, 0, yaw)
    empty_mw = Matrix.Translation((bx, by, 0)) @ Matrix.Rotation(yaw, 4, 'Z')
    for o in allp:
        o.parent = empty
        o.matrix_parent_inverse = empty_mw.inverted()
    return empty

def add_empty_frames(cx, cz):
    """SKIN-1212g：正厅红墙的空画框与挂钩群 —— 参考片'画被摘走'母题，
    扣'今晚玻璃还在，但信任碎了'的悬疑主题。几何为附加装饰，不占行走区。"""
    for sx in (-3, 3):
        for sz in (-1.95, 1.95):
            bx, by = bpos(cx+sx, cz+sz)
            # 外金框 + 内暗龛（画布已不在）
            cube('wallframe_out', (bx, by, 1.75), (0.07, 0.92, 1.24), M['trim'], bevel=.015)
            cube('wallframe_in',  (bx - sx*0.035, by, 1.75), (0.03, 0.74, 1.04), M['wood'])
        # 门旁挂钩群（四枚挂钩，画不在了）
        for sz, n in ((1.25, 4),):
            hx = cx + sx
            hz0 = cz + sz
            for k in range(n):
                bx, by = bpos(hx - sx*0.10, hz0 + (k-1.5)*0.075)
                if sx < 0 and k == 3:
                    # 台词：『4号，铁锈被蹭掉一小块。新茬』——锈体 + 露出的亮金属
                    cube('wallhook4', (bx, by, 1.62 + (k%2)*0.09), (0.025, 0.02, 0.02), M['rust'])
                    cube('wallhook4_fresh', (bx - sx*0.012, by, 1.62 + (k%2)*0.09),
                         (0.010, 0.016, 0.016), M['bright'])
                else:
                    cube('wallhook', (bx, by, 1.62 + (k%2)*0.09), (0.025, 0.02, 0.02), M['metal'])

def add_wall_clock(cx, cz):
    """剧情实体：『挂钟停了』——停在 01:43（录像中断的时刻）。
    北墙（法线沿 Blender Y，朝室内 = -y）。钟面在 x-z 平面，指针绕 Y 轴旋转。"""
    wx, wz = cx - 1.35, cz - 2.9
    bx, by = bpos(wx, wz)
    cy = 2.25
    # 外框：薄沿 Y，方盘沿 x/z
    cube('clock_rim',  (bx, by, cy), (0.06, 0.36, 0.36), M['wood'], bevel=.02)
    # 白面：略凸向室内（-y）
    cube('clock_face', (bx, by - 0.021, cy), (0.27, 0.012, 0.27), M['paper'])
    import math as _m
    def hand(name, ang_deg, ln, wd):
        """指针：长边沿 Z，绕 Y 轴转 ang_deg；中心偏移 dir*(ln/2 - 0.015)。"""
        a = _m.radians(ang_deg)
        dx, dz = _m.sin(a), _m.cos(a)
        o = cube(name, (bx + dx*(ln/2 - 0.015), by - 0.03, cy + dz*(ln/2 - 0.015)),
                 (wd, 0.008, ln), M['shoe'])
        o.rotation_euler = (0, a, 0)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
    hand('clock_hand_h', 51, 0.075, 0.018)    # 时针：1 点过一点
    hand('clock_hand_m', 258, 0.115, 0.013)   # 分针：43 分（左下）

def add_glass_marks(cx, cz):
    """剧情实体：玻璃上的三道痕——底 1956 旧痕 / 中钝器痕 / 顶『内侧左手拇指印』。"""
    gbx, gby = bpos(cx, cz - 2.05)
    # 玻璃前面 z = gby-0.246，痕迹贴在玻璃外表面
    xf = gby - 0.249
    cube('glass_mark', (gbx - 0.35, xf, 0.55), (0.30, 0.004, 0.05), M['frost'])   # 底：旧痕（斜缓）
    cube('glass_mark', (gbx + 0.1,  xf, 1.15), (0.26, 0.004, 0.035), M['frost'])  # 中：钝器痕
    # 顶：拇指印（小椭圆团，指纹感用两段短条）
    ell_local = None
    cube('glass_mark', (gbx - 0.06, xf, 1.62), (0.05, 0.004, 0.065), M['frost'])
    cube('glass_mark', (gbx - 0.06, xf - 0.004, 1.62), (0.032, 0.004, 0.045), M['frost'])

def fix_cctv_screens(cx, cz):
    """剧情实体：六联屏第四块=雪花（01:43 后无录像）+ 红色时间码 01:43。"""
    bx, by = bpos(cx, cz - 2.82)
    # row1col1 那块（原 screen_off）在 (bx, by-0.07, 1.22)
    off = None
    for o in bpy.context.scene.objects:
        if o.type=='MESH' and o.name.startswith('monitor') and abs(o.location.x-bx)<0.01            and abs(o.location.y-(by-0.07))<0.02 and abs(o.location.z-1.22)<0.02:
            off = o; break
    if off:
        off.data.materials.clear()
        off.data.materials.append(M['snow'])
    # 时间码 LED：监视屏框下沿
    cube('timecode', (bx + 1.35, by - 0.075, 0.85), (0.22, 0.015, 0.05), M['tcode'])

def fix_rail_aim(cx, cz):
    """剧情实体：第三组射灯角度被人动过——现在照的是玻璃，不是画。"""
    rbx, rby = bpos(cx, cz - 2.6)
    for o in bpy.context.scene.objects:
        if o.type=='MESH' and o.name.startswith('rail_head') and abs(o.location.x-rbx)<0.01:
            if abs(o.location.z - rby) < 0.01:   # 居中那组
                o.rotation_euler = (0, 0, 0)
                # 绕 X 轴前倾 38°：射向玻璃面而非画心
                o.rotation_euler = (math.radians(38), 0, 0)


# ---------- SKIN-1212i：台词点名的剧情实体 ----------
def add_duty_sheet(cx, cz):
    """『墙上钉着一张旧值班表的复印件，1991年的。有人在列宁格勒四个字底下，
    用铅笔划了一道横线。划得很重，纸都起毛了。』——画厅西墙（避开门洞与画框）。"""
    bx, by = bpos(cx - 3 + 0.10, cz - 1.2)   # 西墙内面 x=-2.91，纸略凸出
    # 图钉
    cube('duty_pin',   (bx + 0.006, by, 1.645), (0.010, 0.012, 0.012), M['metal'])
    # 纸（A4 竖放）
    cube('duty_sheet', (bx, by, 1.50), (0.014, 0.21, 0.30), M['paper'], bevel=.002)
    # 打印字行（四行淡墨）
    for i in range(4):
        cube('duty_line', (bx + 0.006, by, 1.585 - i*0.042), (0.004, 0.155, 0.007), M['ink'])
    # 铅笔重横线（列宁格勒底下）
    cube('duty_pencil', (bx + 0.008, by, 1.408), (0.005, 0.150, 0.012), M['shoe'])

def _shelf_unit(tag, bx, by, along, span_c, span_len):
    """木质书架单元：背板 + 上下竖板 + 4 层横板 + 三排书。along='x' 沿 X 走向。"""
    d = 0.26
    if along == 'x':
        cube(f'{tag}_back',  (span_c, by, 1.05), (span_len, 0.02, 2.1), M['wood'])
        for e in (-1, 1):
            cube(f'{tag}_upright', (span_c + e*(span_len/2 - 0.03), by, 1.05),
                 (0.06, d, 2.1), M['wood'])
        for zb in (0.55, 1.10, 1.65, 2.05):
            cube(f'{tag}_board', (span_c, by, zb), (span_len, d, 0.04), M['wood'])
        rows = [(0.57, 0.24, 0.42), (1.12, 0.24, 0.42), (1.67, 0.24, 0.42)]
        import random
        rnd = random.Random(11 if tag.endswith('n') else 23)
        palette = [M['book_a'], M['book_b'], M['book_c'], M['book_d'], M['book_e']]
        for zb, bt, hh in rows:
            x = span_c - span_len/2 + 0.12
            i = 0
            while x < span_c + span_len/2 - 0.12:
                t = 0.05 + rnd.random()*0.05
                h = 0.24 + rnd.random()*0.16
                cube(f'{tag}_book{i}', (x + t/2, by, zb + h/2), (t, d - 0.04, h),
                     palette[rnd.randrange(5)])
                x += t + 0.012
                i += 1
    else:
        cube(f'{tag}_back',  (bx, span_c, 1.05), (0.02, span_len, 2.1), M['wood'])
        for e in (-1, 1):
            cube(f'{tag}_upright', (bx, span_c + e*(span_len/2 - 0.03), 1.05),
                 (d, 0.06, 2.1), M['wood'])
        for zb in (0.55, 1.10, 1.65, 2.05):
            cube(f'{tag}_board', (bx, span_c, zb), (d, span_len, 0.04), M['wood'])
        rows = [(0.57,), (1.12,), (1.67,)]
        import random
        rnd = random.Random(23)
        palette = [M['book_a'], M['book_b'], M['book_c'], M['book_d'], M['book_e']]
        for (zb,) in rows:
            y = span_c - span_len/2 + 0.12
            i = 0
            while y < span_c + span_len/2 - 0.12:
                t = 0.05 + rnd.random()*0.05
                h = 0.24 + rnd.random()*0.16
                cube(f'{tag}_book{i}', (bx, y + t/2, zb + h/2), (d - 0.04, t, h),
                     palette[rnd.randrange(5)])
                y += t + 0.012
                i += 1

def add_bookshelves(cx, cz):
    """『办公室很整洁。两面墙的书，全是艺术史。』——北墙 + 西墙（均无门）。
    避开北墙角档案柜（JS x -2.7..-1.7, z -10.375..-9.825）。"""
    # 北墙（JS z=-11 内面 -10.91）：书架背板 Blender y=10.85 → JS z=-10.85
    bx, by = bpos(cx, cz - 2.85)
    _shelf_unit('sheln', 0, by, 'x', 0.0, 5.20)
    # 西墙（JS x=-3 内面 -2.91）：'z' 走向的 span_c 是 Blender y = -JS z
    bx2, by2 = bpos(cx - 3 + 0.13, cz)
    _shelf_unit('shelw', bx2, by2, 'z', 7.60, 4.10)

def add_kraft_envelope(cx, cz):
    """『亨利拉开抽屉，拿出一份封存文件。牛皮纸袋，边角发脆。』——档案柜顶。"""
    ax, ay = bpos(cx - 2.2, cz - 2.1)
    cube('kraft_env',   (ax - 0.18, ay + 0.05, 1.93), (0.32, 0.23, 0.045), M['kraft'], bevel=.004)
    cube('kraft_flap',  (ax - 0.18, ay + 0.05, 1.955), (0.10, 0.23, 0.012), M['kraft'])


# ---------- SKIN-1212j：1911 新闻史实层（台词沉默区按史实渲染） ----------
PAINT = [
    # (key, w, h)  w/h 与真迹画幅比例一致
    ('veronese',   1.40, 1.00),
    ('correggio',  1.05, 1.05),
    ('titian',     0.95, 1.07),
    ('castiglione',0.92, 1.15),
    ('sarto',      0.88, 1.19),
    ('leonardo',   0.90, 1.17),
]

def _paint_unit(key, w, h, wall, off):
    """wall: 'e'/'w'（JS x=±3 墙）或 's'（JS z=+3 墙）；off = 墙面走向坐标（JS）。"""
    cy = 1.78
    if wall in ('e', 'w'):
        sx = 3 if wall == 'e' else -3
        s = 1 if wall == 'e' else -1
        bx, by = bpos(s * 2.865, off)   # 墙内面 2.91，框体 2.83..2.90 凸出 1cm
        cube(f'pframe_{key}',  (bx, by, cy), (0.07, w + 0.16, h + 0.16), M['trim'], bevel=.012)
        cube(f'painting_{key}', (s * 2.845, by, cy), (0.035, w, h), M['painting'])
        cube(f'plabel_{key}',  (s * 2.845, by, 1.16), (0.012, 0.15, 0.05), M['paper'])
    else:  # 南墙
        bx, by = bpos(off, 3 - 0.045)
        cube(f'pframe_{key}',  (bx, by, cy), (w + 0.16, 0.07, h + 0.16), M['trim'], bevel=.012)
        cube(f'painting_{key}', (bx, by + 0.02, cy), (w, 0.035, h), M['painting'])
        cube(f'plabel_{key}',  (bx, by + 0.02, 1.16), (0.15, 0.012, 0.05), M['paper'])

def add_paintings(cx, cz):
    """1911 史实：沙龙厅满墙挂画（提香/柯勒乔/韦罗内塞…真迹公有领域渲染），
    仅蒙娜丽莎原位留白（bare patch + 四铁钩 + 铭牌）。"""
    _paint_unit('veronese',   1.40, 1.00, 'e', -1.95)
    _paint_unit('correggio',  1.05, 1.05, 'e',  1.95)
    _paint_unit('titian',     0.95, 1.07, 'w', -1.95)
    _paint_unit('castiglione',0.92, 1.15, 'w',  1.95)
    _paint_unit('sarto',      0.88, 1.19, 's', -1.95)
    _paint_unit('leonardo',   0.90, 1.17, 's',  1.95)

def add_bare_patch(cx, cz):
    """北墙蒙娜丽莎原位：微亮裸墙 + 四枚铁钩 + 小铭牌——复刻 1911 空墙新闻照片。"""
    bx, by = bpos(cx + 1.5, cz - 3 + 0.09)
    cube('bare_patch', (bx, by - 0.02, 1.75), (1.00, 0.012, 1.35), M['paper'])
    for i, (hx, hz) in enumerate(((-0.13, 0.42), (0.13, 0.42), (-0.13, 0.18), (0.13, 0.18))):
        if i == 3:
            # 台词：『4号，铁锈被蹭掉一小块。新茬。最近有人拧过』
            cube(f'bare_hook{i}', (bx + hx, by - 0.035, 1.75 + hz), (0.022, 0.03, 0.022), M['rust'])
            cube(f'bare_hook{i}_fresh', (bx + hx, by - 0.052, 1.75 + hz), (0.014, 0.014, 0.014), M['bright'])
        else:
            cube(f'bare_hook{i}', (bx + hx, by - 0.035, 1.75 + hz), (0.022, 0.03, 0.022), M['metal'])
    cube('bare_label', (bx, by - 0.03, 0.92), (0.16, 0.012, 0.05), M['paper'])

def add_hall_wainscot(cx, cz):
    """史实：深木护壁板（0→1.1m，菱形镶板区）+ 压顶沿，避开门洞。"""
    segs = [(-1.93, 1.96), (1.93, 1.96)]
    for sgn in (-1, 1):
        for c, ln in segs:
            bx, by = bpos(cx + sgn * 2.885, cz + c)
            cube('wainscot', (bx, by, 0.55), (0.03, ln, 1.10), M['wood'])
            cube('wainscot_cap', (bx - sgn * 0.015, by, 1.125), (0.06, ln, 0.05), M['wood'])
        for c, ln in segs:
            bx, by = bpos(cx + c, cz + sgn * 2.885)
            cube('wainscot', (bx, by, 0.55), (ln, 0.03, 1.10), M['wood'])
            cube('wainscot_cap', (bx, by - sgn * 0.015, 1.125), (ln, 0.06, 0.05), M['wood'])

def add_frieze(cx, cz):
    """史实：墙顶浅色檐口带（画作铭牌所在层），四面连续。"""
    for sgn in (-1, 1):
        bx, by = bpos(cx + sgn * 2.885, cz)
        cube('frieze', (bx, by, 3.08), (0.03, 6.0, 0.20), M['frieze'])
        bx, by = bpos(cx, cz + sgn * 2.885)
        cube('frieze', (bx, by, 3.08), (6.0, 0.03, 0.20), M['frieze'])

def add_stanchions(cx, cz):
    """史实：铁质隔离栏（1911 照片中央立柱），横绳连接。"""
    xs = [-1.35, -0.45, 0.45, 1.35]
    for i, x in enumerate(xs):
        bx, by = bpos(cx + x, cz - 0.55)
        cube(f'stanch{i}', (bx, by, 0.475), (0.05, 0.05, 0.95), M['iron'])
        cube(f'stanch_ball{i}', (bx, by, 0.99), (0.09, 0.09, 0.09), M['iron'])
    for i in range(3):
        bx, by = bpos(cx + (xs[i] + xs[i+1]) / 2, cz - 0.55)
        cube(f'stanch_rope{i}', (bx, by, 0.80), (0.90, 0.045, 0.04), M['fabric'])


# ---------- SKIN-1212k：房间连接走道（2m 空腔补实体） ----------
def add_passages():
    for a, b in LINKS:
        ax, az = ROOMS[a]; bx, bz = ROOMS[b]
        if abs(az - bz) < 0.1:      # 水平连接：沿 X 走
            x0, x1 = min(ax, bx) + W/2, max(ax, bx) - W/2
            cx, cz = (x0 + x1) / 2, az
            ln = x1 - x0
            fx, fz = bpos(cx, cz)
            cube(f'pass_floor_{a}_{b}', (fx, fz, -0.06), (ln, 1.8, 0.12), M['floor'])
            cube(f'pass_ceil_{a}_{b}',  (fx, fz, H + 0.06), (ln, 1.8, 0.12), M['ceil'])
            for s in (-1, 1):
                cube(f'pass_wall_{a}_{b}', (fx, fz + s * 0.945, H / 2), (ln, 0.09, H), M['wall'])
        else:                        # 垂直连接：沿 Z 走
            z0, z1 = min(az, bz) + W/2, max(az, bz) - W/2
            cx, cz = ax, (z0 + z1) / 2
            ln = z1 - z0
            fx, fz = bpos(cx, cz)
            cube(f'pass_floor_{a}_{b}', (fx, fz, -0.06), (1.8, ln, 0.12), M['floor'])
            cube(f'pass_ceil_{a}_{b}',  (fx, fz, H + 0.06), (1.8, ln, 0.12), M['ceil'])
            for s in (-1, 1):
                cube(f'pass_wall_{a}_{b}', (fx + s * 0.945, fz, H / 2), (0.09, ln, H), M['wall'])

def add_figures():
    add_figure('ilya',   1.7,  -1.15, math.radians(18))
    add_figure('marcus', -9.2, -1.50, math.radians(-12))
    add_figure('ada',     8.9,  1.75, math.radians(-150))
    add_figure('henry',   0.6, -10.15, math.radians(185))

def export_glb(path):
    # 只导出 mesh，不导出相机/灯光（光照在 JS 端做，随阶段联动）
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        use_selection=False,
        export_apply=True,
        export_yup=True,
        export_cameras=False,
        export_lights=False,
        export_materials='EXPORT',
    )
    print('EXPORTED', path, os.path.getsize(path))

def main():
    out = sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'gallery.glb'
    clear(); mats()
    for key,(cx,cz) in ROOMS.items():
        build_room(key, cx, cz, neighbors_of(key))
    add_mona(*ROOMS['hall'])
    add_screens(*ROOMS['cctv'])
    add_lab(*ROOMS['restore'])
    add_office(*ROOMS['office'])
    add_center(*ROOMS['center'])
    add_exit(*ROOMS['exit'])
    add_corridor(*ROOMS['corridor'])
    add_figures()
    add_hall_wainscot(*ROOMS['hall'])
    add_frieze(*ROOMS['hall'])
    add_paintings(*ROOMS['hall'])
    add_bare_patch(*ROOMS['hall'])
    add_stanchions(*ROOMS['hall'])
    add_wall_clock(*ROOMS['hall'])
    add_glass_marks(*ROOMS['hall'])
    fix_cctv_screens(*ROOMS['cctv'])
    fix_rail_aim(*ROOMS['hall'])
    add_passages()
    add_duty_sheet(*ROOMS['hall'])
    add_bookshelves(*ROOMS['office'])
    add_kraft_envelope(*ROOMS['office'])
    export_glb(out)
    # 统计
    tris = sum(len(o.data.polygons)*2 for o in bpy.context.scene.objects if o.type=='MESH')
    print('MESH_OBJECTS', len([o for o in bpy.context.scene.objects if o.type=='MESH']))
    print('TRIANGLES_APPROX', tris)

if __name__ == '__main__':
    main()
