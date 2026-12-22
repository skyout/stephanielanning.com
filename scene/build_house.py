"""
Builds the snowy house for the Christmas card, entirely from code: house, porches, garland, lights, snow, trees and lettering.

  python scene/build_house.py -- --export                         (with the packages in requirements.txt)
  blender --background --python scene/build_house.py -- --export  (with an installed copy of Blender)

Options, all after the "--":
  --export            also write christmas-house.glb (a .blend is always written)
  --out DIR           where to write (default: scene/out)
  --render 1          also render a preview image with Cycles; 3 adds a view from each side
  --samples N         Cycles samples for --render (default 32)
  --res WIDTHxHEIGHT  size for --render (default 1500x1000)
  --tex DIR, --font FILE   use other textures or lettering

Everything exports cleanly to Three.js: real meshes only (no particles, geometry nodes or live modifiers), Principled BSDF
materials with baked image textures, and an emission strength of 3 to 8 on anything that glows.

The house faces -Y and is about 15 m wide. House parts use local coordinates; W() converts them to world coordinates.
"""
import bpy, bmesh, math, sys, os, random
import numpy as np
from mathutils import Vector, Matrix, Euler, noise

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default
HERE = os.path.dirname(os.path.abspath(__file__))
TEX = arg("--tex", os.path.join(HERE, "textures"))
OUT = arg("--out", os.path.join(HERE, "out")); os.makedirs(OUT, exist_ok=True)
FONT = arg("--font", os.path.join(HERE, "fonts", "PlayfairDisplay-SemiBold.ttf"))
rng = random.Random(5)
LOG = []
def log(*a):
    s = " ".join(str(x) for x in a); print(s); LOG.append(s)

for o in list(bpy.data.objects): bpy.data.objects.remove(o, do_unlink=True)
for blk in (bpy.data.meshes, bpy.data.materials, bpy.data.curves, bpy.data.lights, bpy.data.cameras, bpy.data.images):
    for b in list(blk): blk.remove(b)

# ------------------------------------------------------------------ materials
def srgb(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1.0,)

def load_img(name, color=True):
    im = bpy.data.images.load(os.path.join(TEX, name)); im.pack()
    if not color: im.colorspace_settings.name = 'Non-Color'
    return im

def mat(name, color="#ffffff", rough=0.6, metal=0.0, tex=None, emit=None, emit_tex=False, strength=0.0, coat=0.0, coat_rough=0.15):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = srgb(color) if isinstance(color, str) else color
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    ek = 'Emission Color' if 'Emission Color' in b.inputs else 'Emission'
    if tex:
        t = nt.nodes.new('ShaderNodeTexImage'); t.image = load_img(tex)
        nt.links.new(t.outputs['Color'], b.inputs['Base Color'])
        if emit_tex: nt.links.new(t.outputs['Color'], b.inputs[ek])
    if emit is not None or emit_tex:
        assert 3.0 <= strength <= 8.0
        if emit is not None: b.inputs[ek].default_value = srgb(emit) if isinstance(emit, str) else emit
        b.inputs['Emission Strength'].default_value = strength
    if coat > 0:                                    # Principled clearcoat (exported as KHR_materials_clearcoat)
        for k_, v_ in (('Coat Weight', coat), ('Clearcoat', coat), ('Coat Roughness', coat_rough), ('Clearcoat Roughness', coat_rough)):
            if k_ in b.inputs: b.inputs[k_].default_value = v_
    return m

M = dict(
    siding=mat("Siding", "#b9a88e", rough=0.85),   # wall behind the clapboards (shows in the shadow lines)
    clap=mat("Clapboard", "#ecdcc0", rough=0.82),   # warm storybook cream boards
    muntin=mat("MuntinWood", "#3a2516", rough=0.8),
    deck_a=mat("DeckWoodA", "#e8e3d8", rough=0.85), deck_b=mat("DeckWoodB", "#dad3c4", rough=0.85),   # painted white deck boards, as on the house
    brick_a=mat("BrickA", "#9a3c26", rough=0.88), brick_b=mat("BrickB", "#b04a2e", rough=0.88), brick_c=mat("BrickC", "#7e3220", rough=0.88),
    fstone=mat("FieldStone", "#857868", rough=0.9), fstone2=mat("FieldStone2", "#6f665c", rough=0.9),
    garland=mat("GarlandGreen", "#2c5a36", rough=0.85),
    trim=mat("WhiteTrim", "#eef0f4", rough=0.55),
    roof=mat("RoofShingle", "#3a3f4c", rough=0.8),
    snow=mat("Snow", tex="snow.png", rough=0.85),   # soft matte white #F4F6FF that diffuses sky and window light
    glow=mat("WindowGlow", tex="window_glow.png", emit_tex=True, strength=5.0),   # golden-amber beacons
    brick=mat("Brick", tex="brick.png", rough=0.85),
    lattice=mat("GreenLattice", tex="lattice.png", rough=0.8, emit_tex=True, strength=3.0),   # holds its green under the warm porch light
    door=mat("DoorWood", "#e8e4dc", rough=0.5),
    shutter=mat("Shutter", "#2b3140", rough=0.6),
    needle=mat("PineNeedles", "#2a5a43", rough=0.85),
    needle2=mat("PineNeedlesBlue", "#2b5157", rough=0.85),
    bark=mat("Bark", "#4a2e1c", rough=0.9),
    bush=mat("BushGreen", "#1c5c3c", rough=0.85),
    ice=mat("Icicle", "#dbeaff", rough=0.15),
    wire=mat("LightWire", "#1a2a1e", rough=0.6),
    pavers=mat("Pavers", tex="pavers.png", rough=0.85),
    packed=mat("PackedSnow", tex="packed.png", rough=0.8),
    stone=mat("CurbStone", tex="stone.png", rough=0.9),
    lamp=mat("LampGlow", "#FFC46B", emit="#FFAA33", strength=5.0),
    iron=mat("BlackIron", "#16181c", rough=0.45, metal=0.7),
    sky=mat("TwilightSky", tex="sky.png", emit_tex=True, strength=3.0, rough=1.0),
)
BULBS = [mat("Bulb_WarmWhite", "#FFF0D0", emit="#FFD9A0", strength=4.0), mat("Bulb_Gold", "#FFD060", emit="#FFB84A", strength=4.0)]   # warm-white & gold fairy lights

# ------------------------------------------------------------------ mesh helpers
COLL = bpy.context.scene.collection
def link(name, bm, mats, smooth=False, uv_scale=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    if smooth: me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    if uv_scale: planar_uv(me, uv_scale)
    ob = bpy.data.objects.new(name, me); COLL.objects.link(ob); return ob

def planar_uv(me, scale):
    """world-planar UVs: each face projected on its dominant axis, `scale` metres per texture tile"""
    uv = me.uv_layers.new(name="UVMap")
    for p in me.polygons:
        n = p.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            u, v = ((co.y, co.z) if ax == 0 else (co.x, co.z) if ax == 1 else (co.x, co.y))
            uv.data[li].uv = (u / scale, v / scale)

class B:
    """bmesh builder with per-primitive material index"""
    def __init__(s): s.bm = bmesh.new()
    def _tag(s, verts, mi):
        for f in {f for v in verts for f in v.link_faces}: f.material_index = mi
    def box(s, x0, x1, y0, y1, z0, z1, mi=0):
        M_ = Matrix.Translation(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)) @ Matrix.Diagonal((x1 - x0, y1 - y0, z1 - z0, 1))
        r = bmesh.ops.create_cube(s.bm, size=1.0, matrix=M_); s._tag(r['verts'], mi); return r['verts']
    def hull(s, pts, mi=0, bevel=0.0, segs=3):
        tmp = bmesh.new(); vs = [tmp.verts.new(p) for p in pts]
        bmesh.ops.convex_hull(tmp, input=vs)
        bmesh.ops.delete(tmp, geom=[v for v in tmp.verts if not v.link_faces], context='VERTS')
        bmesh.ops.dissolve_limit(tmp, angle_limit=math.radians(1.0), verts=tmp.verts[:], edges=tmp.edges[:])
        if bevel > 0:
            bmesh.ops.bevel(tmp, geom=tmp.edges[:] + tmp.verts[:], offset=bevel, offset_type='OFFSET', segments=segs, profile=0.5, affect='EDGES', clamp_overlap=True)
        for f in tmp.faces: f.material_index = mi
        me = bpy.data.meshes.new("_t"); tmp.to_mesh(me); tmp.free(); s.bm.from_mesh(me); bpy.data.meshes.remove(me)
    def cyl(s, c, r1, r2, h, mi=0, seg=12, rot=None):
        M_ = Matrix.Translation(c) @ (rot.to_4x4() if rot else Matrix.Identity(4))
        res = bmesh.ops.create_cone(s.bm, cap_ends=True, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h, matrix=M_)
        s._tag(res['verts'], mi); return res['verts']
    def sphere(s, c, r, mi=0, sc=(1, 1, 1), sub=2):
        res = bmesh.ops.create_icosphere(s.bm, subdivisions=sub, radius=r, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*sc, 1)))
        s._tag(res['verts'], mi); return res['verts']

def tube(name, paths, r, m, res=2):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = res; cu.fill_mode = 'FULL'
    for pts in paths:
        sp = cu.splines.new('POLY'); sp.points.add(len(pts) - 1)
        for p, q in zip(sp.points, pts): p.co = (*q, 1.0)
    ob = bpy.data.objects.new(name, cu); COLL.objects.link(ob)
    for o in bpy.context.view_layer.objects:
        if o: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target='MESH'); ob = bpy.context.view_layer.objects.active
    ob.data.materials.clear(); ob.data.materials.append(m)
    ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons)); ob.name = name
    return ob

# ------------------------------------------------------------------ HOUSE  (measured from photos and a 3D scan of the real one)
# Local frame = measured frame: x along the street facade (right door's left edge at x=0), y = depth (negative toward the street), z up from grade.
HOUSE_M = Matrix.Translation((3.0, 2.0, 0.0))
def W(p):
    q = HOUSE_M @ Vector((p[0], p[1], p[2] if len(p) > 2 else 0.0)); return (q.x, q.y, q.z)
def to_local(x, y):
    q = HOUSE_M.inverted() @ Vector((x, y, 0)); return q.x, q.y
H_OBJS = []
def hlink(*a, **k):
    ob = link(*a, **k); H_OBJS.append(ob); return ob

# depths from the scan, widths and heights from the photos
WG = dict(x0=-11.0, x1=-3.64, yf=-7.4, h=2.9, ridge_x=-7.32, peak=6.05)  # chimney wing (front gable)
TS = dict(x0=-8.0, x1=-0.56, yf=-3.03, yb=3.0, h=5.6, ridge_y=0.0, ridge=7.25)  # two-storey block
RW = dict(x0=-0.56, x1=4.6, yf=-1.68, yb=4.4, h=3.0, ridge_y=1.4, ridge=6.4)     # right wing
GZ = dict(cx=-4.75, cy=-7.25, r=1.95, eave=3.0, peak=4.3)                       # corner porch: V-shaped front, pyramid-hip roof tied into both roofs
DOORY, NOTCH = -5.69, -5.54   # measured: front door wall (faces the street) and the cut-back corner of the gable for the porch
pitch = (WG['peak'] - WG['h'] + 0.15) / (WG['ridge_x'] - WG['x0'])
# The card looks into the inside corner of the house's V, like the driveway photo (solved camera: ~41 deg right of the gable axis)
AZ = 41.5
_a = math.radians(AZ)
DIRC = Vector((math.sin(_a), -math.cos(_a), 0.0))      # from the house toward the viewer
PERP = Vector((math.cos(_a), math.sin(_a), 0.0))       # the viewer's right
TGT = Vector((0.55, -1.03, 3.0))                       # world: the main window in the corner
S = Vector((1.55, -7.45, 0.0))                         # local: foot of the front steps (scan + photo)
def fr_(al, ac, z=0.0):
    q = S + DIRC * al + PERP * ac; return (q.x, q.y, z)
def to_fr(lx, ly):
    d = Vector((lx, ly, 0.0)) - S; return d.dot(DIRC), d.dot(PERP)

walls = B()
walls.box(WG['x0'], NOTCH, WG['yf'], TS['yb'], 0.0, WG['h'], 0)
walls.box(NOTCH, WG['x1'], DOORY, TS['yb'], 0.0, WG['h'], 0)              # porch tucks under the gable's right corner
walls.hull([(x, y, z) for y in (WG['yf'], TS['yb']) for (x, z) in [(WG['x0'], WG['h']), (WG['x1'], WG['h']), (WG['ridge_x'], WG['peak'] - 0.12)]], 0)
walls.box(TS['x0'], TS['x1'], TS['yf'], TS['yb'], 0.0, TS['h'], 0)
HIP = TS['x0'] + 2.6   # the two-storey roof is hipped at its left end (seen from the front-left photo)
walls.hull([(x, y, z) for x in (HIP, TS['x1']) for (y, z) in [(TS['yf'], TS['h']), (TS['yb'], TS['h']), (TS['ridge_y'], TS['ridge'] - 0.15)]], 0)
walls.box(RW['x0'], RW['x1'], RW['yf'], RW['yb'], 0.0, RW['h'], 0)
_zr = 2.95 + (RW['yf'] - (TS['yf'] - 0.85)) / (RW['ridge_y'] - (TS['yf'] - 0.85)) * (RW['ridge'] - 2.95)   # the long porch roof passes over the wing's front wall here
walls.hull([(x, y, z) for x in (RW['x0'] + 0.05, RW['x1']) for (y, z) in [(RW['yf'], RW['h']), (RW['yf'], _zr - 0.18), (RW['yb'], RW['h']), (RW['ridge_y'], RW['ridge'] - 0.15)]], 0)
walls.box(0.5, 3.1, -1.75, 0.8, 3.9, 5.55, 0)                                   # shed dormer (measured window band 4.27-5.12 m)
house_walls = hlink("HouseWalls", walls.bm, [M['siding']], uv_scale=1.0)

VP = [(-7.45, -7.4), (-6.55, -9.15), (-5.1, -9.15), (-3.65, -7.4)]   # V-shaped porch front, traced from the scan
def slab(p_lo, p_hi, y0, y1, t=0.18):
    (xa, za), (xb, zb) = p_lo, p_hi
    return [(x, y, z) for y in (y0, y1) for (x, z) in [(xa, za), (xb, zb), (xa, za - t), (xb, zb - t)]]
def slab_x(p_lo, p_hi, x0, x1, t=0.18):
    (ya, za), (yb, zb) = p_lo, p_hi
    return [(x, y, z) for x in (x0, x1) for (y, z) in [(ya, za), (yb, zb), (ya, za - t), (yb, zb - t)]]
def octagon(cx, cy, r, z):
    return [(cx + r * math.cos(math.radians(22.5 + 45 * k)), cy + r * math.sin(math.radians(22.5 + 45 * k)), z) for k in range(8)]
ov = 0.35
EX, EY = WG['x1'] + 0.36, TS['yf'] - 0.85   # the continuous porch eave: along the wing at x=EX, across the front at y=EY
RSX0, RSX1 = RW['x0'], RW['x0'] + 1.5          # right stairs: left side flush with the deck's left end, under the door
RPY = -2.6                                  # right porch: a shallow deck along the wing, the door opening straight onto its steps
ROOFS = dict(
    wg_L=slab((WG['x0'] - ov, WG['h'] - ov * pitch), (WG['ridge_x'], WG['peak'] + 0.06), WG['yf'] - ov, TS['yb'] + ov),
    wg_R=slab((WG['x1'] - 0.02, WG['h'] + 0.02), (WG['ridge_x'], WG['peak'] + 0.06), WG['yf'] - ov, TS['yb'] + ov),   # tucked under the wrap-around porch roof
    ts_F=[(x, y, z - dz) for dz in (0.0, 0.18) for (x, y, z) in [(TS['x0'] - ov, TS['yf'] - ov, TS['h'] - 0.2), (TS['x1'] + ov, TS['yf'] - ov, TS['h'] - 0.2), (HIP, TS['ridge_y'], TS['ridge']), (TS['x1'] + ov, TS['ridge_y'], TS['ridge'])]],
    ts_B=[(x, y, z - dz) for dz in (0.0, 0.18) for (x, y, z) in [(TS['x0'] - ov, TS['yb'] + ov, TS['h'] - 0.2), (TS['x1'] + ov, TS['yb'] + ov, TS['h'] - 0.2), (HIP, TS['ridge_y'], TS['ridge']), (TS['x1'] + ov, TS['ridge_y'], TS['ridge'])]],
    ts_H=[(x, y, z - dz) for dz in (0.0, 0.18) for (x, y, z) in [(TS['x0'] - ov, TS['yf'] - ov, TS['h'] - 0.2), (TS['x0'] - ov, TS['yb'] + ov, TS['h'] - 0.2), (HIP, TS['ridge_y'], TS['ridge'])]],
    rw_F=slab_x((EY, 2.95), (RW['ridge_y'], RW['ridge']), RW['x0'] - 0.25, RW['x1'] + ov),            # ...and on along the right wing's porch
    rw_B=slab_x((RW['yb'] + ov, 4.4), (RW['ridge_y'], RW['ridge']), RW['x0'], RW['x1'] + ov),
    dormer=[(x, y, z) for x in (0.35, 3.25) for (y, z) in [(-2.0, 5.62), (1.0, 5.95), (-2.0, 5.46), (1.0, 5.79)]],
    gazebo=[(x, y, GZ['eave']) for (x, y) in [(-7.85, -7.25), (-6.8, -9.5), (-4.85, -9.5), (-3.3, -7.3), (-3.3, -5.55)]] + [(-5.6, -7.2, GZ['peak'])],
)
roof_b = B(); snow_b = B()
def snow_shell(pts, lift=0.30, grow=0.14):
    P = np.array(pts, float); c = P.mean(0); zmin = P[:, 2].min(); out = []
    for p in P:
        d = p[:2] - c[:2]; n = np.linalg.norm(d) + 1e-9; top = p[2] > zmin + 0.05
        q = p.copy(); q[:2] += d / n * (grow * (0.4 if top else 1.0)); q[2] += lift if top else 0.04; out.append(tuple(q))
    return out
for k, pts in ROOFS.items():
    roof_b.hull(pts, 0)
    if k == "gazebo":
        snow_b.hull([(x, y, z + (0.3 if z > GZ['eave'] + 0.1 else 0.05)) for (x, y, z) in pts], 0, bevel=0.12, segs=3)
    else:
        snow_b.hull([(x, y, z + 0.28) for (x, y, z) in pts], 0, bevel=0.1, segs=3)
# the porch roof that wraps the inside corner of the V: two planes meeting on a hip, one eave line all the way round
ZT = 3.45
LEGS = [[(EX, -5.58, 2.95), (EX, EY, 2.95), (WG['x1'], TS['yf'], ZT), (WG['x1'], -5.58, ZT)],                   # along the wing
        [(EX, EY, 2.95), (TS['x1'] + 0.12, EY, 2.95), (TS['x1'] + 0.12, TS['yf'], ZT), (WG['x1'], TS['yf'], ZT)]]   # across the corner
for q in LEGS:
    roof_b.hull(q + [(x, y, z - 0.16) for (x, y, z) in q], 0)
    _cq = np.mean(q, 0); qg = [(x + (x - _cq[0]) * 0.12, y + (y - _cq[1]) * 0.12, z) for (x, y, z) in q]     # snow spreads a little past each leg
    snow_b.hull([(x, y, z + 0.22) for (x, y, z) in qg] + [(x, y, z + 0.03) for (x, y, z) in qg], 0, bevel=0.07, segs=3)
roof_obj = hlink("Roofs", roof_b.bm, [M['roof']])
snow_obj = hlink("RoofSnow", snow_b.bm, [M['snow']], smooth=True, uv_scale=3.0)
_vr = [(-7.95, -7.25), (-6.86, -9.58), (-4.81, -9.58), (-3.23, -7.3), (EX + 0.05, -5.6), (EX + 0.05, EY - 0.05), (RW['x1'] + ov, EY - 0.05)]
_lp = []
for a_, b_ in zip(_vr[:-1], _vr[1:]):                     # one snow lip along the whole porch eave, bay to right end
    n_ = max(2, int(math.dist(a_, b_) / 0.25))
    _lp += [W((a_[0] + (b_[0] - a_[0]) * k / n_, a_[1] + (b_[1] - a_[1]) * k / n_, 2.97 + 0.03 * noise.noise(Vector((a_[0] + k, a_[1], 0.7))))) for k in range(n_)]
_lp.append(W((*_vr[-1], 2.97)))
lip = tube("PorchSnowLip", [_lp], 0.18, M['snow'], res=3)
hip = tube("PorchHipSnow", [[W((EX - 0.05, EY - 0.05, 3.05)), W(((EX + WG['x1']) / 2, (EY + TS['yf']) / 2, (2.95 + ZT) / 2 + 0.14)), W((WG['x1'] + 0.06, TS['yf'] - 0.08, ZT + 0.1))]], 0.17, M['snow'], res=3)   # snow along the hip where the two roof legs meet

trim = B()
trim.box(EX, EX + 0.12, -5.56, EY + 0.12, 2.62, 2.97, 0)                                  # one deep white fascia: along the wing...
trim.box(EX, RW['x1'] + ov, EY - 0.12, EY + 0.02, 2.62, 2.97, 0)                                  # ...round the corner and across both fronts
trim.box(WG['x1'], EX + 0.05, -5.56, EY + 0.05, 2.74, 2.8, 0)                               # soffits
trim.box(EX, RW['x1'], EY, TS['yf'], 2.74, 2.8, 0); trim.box(RW['x0'], RW['x1'], TS['yf'], RW['yf'], 2.74, 2.8, 0)
trim.box(TS['x0'] - ov, TS['x1'] + ov, TS['yf'] - ov - 0.12, TS['yf'] - ov + 0.02, TS['h'] - 0.42, TS['h'] - 0.18, 0)
trim.box(0.35, 3.25, -2.12, -1.98, 5.25, 5.5, 0)                               # dormer fascia
for (x, y, h) in [(WG['x0'], WG['yf'], WG['h']), (WG['x1'], WG['yf'], WG['h']), (TS['x1'], TS['yf'], TS['h']), (RW['x1'], RW['yf'], RW['h'])]:
    trim.box(x - 0.08, x + 0.08, y - 0.08, y + 0.08, 0.0, h, 0)
for (p0, p1) in [((WG['x0'] - ov, WG['yf'] - 0.4, WG['h'] - ov * pitch), (WG['ridge_x'], WG['yf'] - 0.4, WG['peak'])),
                 ((WG['ridge_x'], WG['yf'] - 0.4, WG['peak']), (WG['x1'] + ov, WG['yf'] - 0.4, WG['h'] - ov * pitch))]:
    d = Vector(p1) - Vector(p0); c_ = (Vector(p0) + Vector(p1)) / 2
    trim.cyl(tuple(c_), 0.09, 0.09, d.length, 0, seg=4, rot=d.to_track_quat('Z', 'Y').to_matrix())
for sx in (-1,):                                                                # eave return on the street gable (the right one is under the porch roof)
    xr = WG['ridge_x'] + sx * (WG['ridge_x'] - WG['x0'])
    trim.box(xr - 0.45, xr + 0.45, WG['yf'] - 0.45, WG['yf'], WG['h'] - 0.25, WG['h'] - 0.05, 0)
for i in range(6):                                                              # louvered vent near the peak
    trim.box(WG['ridge_x'] - 0.42 + i * 0.03, WG['ridge_x'] + 0.42 - i * 0.03, WG['yf'] - 0.06, WG['yf'], 4.55 + i * 0.1, 4.6 + i * 0.1, 0)
vr = [(-7.85, -7.25), (-6.8, -9.5), (-4.85, -9.5), (-3.3, -7.3), (-3.3, -5.55)]
for a_, b_ in zip(vr[:-1], vr[1:]):                                              # fascia around the V porch roof
    d = Vector((b_[0] - a_[0], b_[1] - a_[1], 0)); c_ = Vector(((a_[0] + b_[0]) / 2, (a_[1] + b_[1]) / 2, 0))
    trim.box(-d.length / 2, d.length / 2, -0.05, 0.05, -0.14, 0.14, 0)
    rot = d.normalized().to_track_quat('X', 'Z').to_matrix()
    for v in (trim.bm.verts.ensure_lookup_table() or trim.bm.verts[-8:]): v.co = rot @ v.co + Vector((c_.x, c_.y, GZ['eave'] - 0.1))
trim_obj = hlink("Trim", trim.bm, [M['trim']])

ch = B(); ch.box(-8.05, -6.95, -7.2, -6.3, 2.9, 6.85, 0); ch.box(-8.15, -6.85, -7.3, -6.2, 6.85, 7.0, 1)
chim = hlink("Chimney", ch.bm, [M['brick'], M['trim']], uv_scale=1.2)
cs = B(); cs.hull(snow_shell([(-8.15, -7.3, 7.0), (-6.85, -7.3, 7.0), (-8.15, -6.2, 7.0), (-6.85, -6.2, 7.0), (-7.5, -6.75, 7.12)], lift=0.12, grow=0.06), 0, bevel=0.05, segs=3)
chim_snow = hlink("ChimneySnow", cs.bm, [M['snow']], smooth=True)
bk = B(); bk.hull([(-10.4, WG['yf'], 0.0), (-9.2, WG['yf'], 0.0), (-10.4, WG['yf'], 0.55), (-9.2, WG['yf'], 0.55), (-10.4, WG['yf'] - 1.2, 0.0), (-9.2, WG['yf'] - 1.2, 0.0)], 0)
hlink("Bulkhead", bk.bm, [mat("BulkheadGreen", "#1f4a36", rough=0.5)])

gl = B(); fr = B(); dr = B(); mu = B(); OPEN = []
def fbox(b, face, w, u0, u1, d0, d1, z0, z1):
    if face == 'y': b.box(u0, u1, w - d1, w - d0, z0, z1, 0)
    else: b.box(w + d0, w + d1, u0, u1, z0, z1, 0)
WINS = []; SILLS = []
def window(face, w, u0, u1, z0, z1, cols=1, rows=1, transom=False):
    t = 0.08
    nrm = (0.0, -1.0) if face == 'y' else (1.0, 0.0)
    pt = lambda u, d, z: ((u, w - d, z) if face == 'y' else (w + d, u, z))
    WINS.append((pt((u0 + u1) / 2, 0.0, (z0 + z1) / 2), nrm, (u1 - u0) * (z1 - z0)))
    SILLS.append([pt(u0 - t - 0.06, 0.13, z0 - 0.0), pt(u1 + t + 0.06, 0.13, z0 - 0.0)])
    OPEN.append((face, w, u0 - t, u1 + t, z0 - t, z1 + t))
    fbox(gl, face, w, u0, u1, 0.01, 0.03, z0, z1)
    for (ca, cb_) in ((u0 - t - 0.08, u0 - t + 0.01), (u1 + t - 0.01, u1 + t + 0.08)):                     # flat outer casing, proud of the clapboards
        fbox(fr, face, w, ca, cb_, -0.01, 0.045, z0 - t, z1 + t + 0.08)
    fbox(fr, face, w, u0 - t - 0.08, u1 + t + 0.08, -0.01, 0.045, z1 + t - 0.01, z1 + t + 0.08)
    fbox(fr, face, w, u0 - t - 0.12, u1 + t + 0.12, -0.01, 0.13, z1 + t + 0.08, z1 + t + 0.15)            # drip cap over the head
    fbox(fr, face, w, u0 - t, u1 + t, 0.02, 0.09, z1, z1 + t)
    fbox(fr, face, w, u0 - t - 0.13, u1 + t + 0.13, -0.01, 0.2, z0 - t - 0.04, z0 + 0.01)                 # chunky sill
    # thin dark-wood muntins in front of the glowing glass: cottage panes (~0.3 m wide, ~0.36 m tall)
    secs = [(u0 + (u1 - u0) * c / cols, u0 + (u1 - u0) * (c + 1) / cols) for c in range(cols)]
    zt_ = z1 - (z1 - z0) * 0.22 if transom else z1
    for (a_, b_) in secs:
        nc = max(1, int(round((b_ - a_) / 0.3)))
        for k in range(1, nc): um = a_ + (b_ - a_) * k / nc; fbox(mu, face, w, um - 0.016, um + 0.016, 0.03, 0.055, z0, zt_)
    for rr_ in range(rows):
        za, zb = z0 + (zt_ - z0) * rr_ / rows, z0 + (zt_ - z0) * (rr_ + 1) / rows
        nr = max(1, int(round((zb - za) / 0.36)))
        for k in range(1, nr): zm = za + (zb - za) * k / nr; fbox(mu, face, w, u0, u1, 0.03, 0.055, zm - 0.016, zm + 0.016)
    fbox(fr, face, w, u0 - t, u0, 0.02, 0.09, z0, z1); fbox(fr, face, w, u1, u1 + t, 0.02, 0.09, z0, z1)
    for c in range(1, cols):
        um = u0 + (u1 - u0) * c / cols; fbox(fr, face, w, um - 0.04, um + 0.04, 0.02, 0.08, z0, z1)
    for r in range(1, rows):
        zm = z0 + (z1 - z0) * r / rows; fbox(fr, face, w, u0, u1, 0.02, 0.08, zm - 0.02, zm + 0.02)
    if transom:
        zt = z1 - (z1 - z0) * 0.22; fbox(fr, face, w, u0, u1, 0.02, 0.08, zt - 0.03, zt + 0.03)
def door(face, w, u0, u1, z0, z1, sidelights=False):
    sl = 0.3 if sidelights else 0.0
    OPEN.append((face, w, u0 - 0.1 - sl, u1 + 0.1 + sl, z0 - 0.4, z1 + 0.12))
    for (ca, cb_) in ((u0 - 0.18 - sl, u0 - 0.09 - sl), (u1 + 0.09 + sl, u1 + 0.18 + sl)):              # outer casing
        fbox(fr, face, w, ca, cb_, -0.01, 0.05, z0, z1 + 0.2)
    fbox(fr, face, w, u0 - 0.18 - sl, u1 + 0.18 + sl, -0.01, 0.05, z1 + 0.11, z1 + 0.2)
    fbox(fr, face, w, u0 - 0.24 - sl, u1 + 0.24 + sl, -0.01, 0.13, z1 + 0.2, z1 + 0.27)                 # head cap
    fbox(fr, face, w, u0 - 0.1 - sl, u1 + 0.1 + sl, 0.01, 0.08, z0, z1 + 0.12)
    fbox(gl, face, w, u0 + 0.1, u1 - 0.1, 0.08, 0.1, z0 + 0.95, z1 - 0.15)
    fbox(dr, face, w, u0, u1, 0.07, 0.11, z0, z0 + 0.9)
    if sidelights:
        for s0 in (u0 - 0.28, u1 + 0.1): fbox(gl, face, w, s0, s0 + 0.16, 0.08, 0.1, z0 + 0.5, z1 - 0.2)
# street gable of the chimney wing
window('y', WG['yf'], -10.35, -8.9, 1.84, 2.48, cols=3)
# wing's right-side wall (faces +X, under the side porch): green door with sidelights + 3-light window
door('y', DOORY, -5.12, -4.4, 0.85, 2.42, sidelights=True)               # measured: faces the street at the back of the corner porch
window('x', WG['x1'], -5.1, -3.6, 1.41, 2.45, cols=3, transom=True)
# two-storey wall (behind the wing)
window('y', TS['yf'], -3.45, -1.45, 1.44, 2.61, cols=3, transom=True)
window('y', TS['yf'], -5.85, -5.2, 4.84, 5.48)
window('y', TS['yf'], -4.13, -3.4, 4.0, 5.32, rows=2)
window('y', TS['yf'], -2.11, -1.48, 3.91, 5.18, rows=2)
window('x', TS['x1'], 2.0, 2.7, 6.2, 6.8)                                     # attic window, right gable end of the two-storey block
# right wing
door('y', RW['yf'], 0.0, 0.62, 0.85, 2.58)
window('y', -1.75, 0.85, 1.25, 4.27, 5.12); window('y', -1.75, 1.34, 2.23, 4.27, 5.12); window('y', -1.75, 2.32, 2.72, 4.27, 5.12)   # dormer
window('x', RW['x1'], 1.0, 1.6, 1.4, 2.7, rows=2); window('x', RW['x1'], 3.6, 4.2, 1.4, 2.7, rows=2)
win_glow = hlink("WindowGlow", gl.bm, [M['glow']])
me = win_glow.data; uv = me.uv_layers.new(name="UVMap")
for p in me.polygons:
    vs = [me.vertices[me.loops[li].vertex_index].co for li in p.loop_indices]
    side = abs(p.normal.x) > 0.5
    xs_ = [(v.y if side else v.x) for v in vs]; zs_ = [v.z for v in vs]
    for li in p.loop_indices:
        co = me.vertices[me.loops[li].vertex_index].co
        uv.data[li].uv = (((co.y if side else co.x) - min(xs_)) / max(1e-4, max(xs_) - min(xs_)), (co.z - min(zs_)) / max(1e-4, max(zs_) - min(zs_)))
win_frames = hlink("WindowFrames", fr.bm, [M['trim']])
hlink("Muntins", mu.bm, [M['muntin']])
hlink("Doors", dr.bm, [mat("DoorGreen", "#173d2c", rough=0.4)])

# porches
po = B(); FL = 0.85; LD = 0.42      # upper porch decks, and the low white deck behind the shrubs
RAIL_SNOW = []
def rail(p0, p1):
    RAIL_SNOW.append([(p0[0], p0[1], FL + 0.99), (p1[0], p1[1], FL + 0.99)])
    p0 = Vector((p0[0], p0[1], 0)); p1 = Vector((p1[0], p1[1], 0)); d = p1 - p0; L_ = d.length
    rot = d.normalized().to_track_quat('X', 'Z').to_matrix(); c_ = (p0 + p1) / 2
    for zc, hz, hw in ((FL + 0.93, 0.055, 0.065), (FL + 0.12, 0.045, 0.05)):        # chunky top and bottom rails
        po.hull([tuple(rot @ Vector((sx * L_ / 2, sy * hw, sz * hz)) + Vector((c_.x, c_.y, zc))) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)], 0)
    n = max(2, int(L_ / 0.14))
    for i in range(1, n):
        q = p0 + d * (i / n); po.box(q.x - 0.026, q.x + 0.026, q.y - 0.026, q.y + 0.026, FL + 0.16, FL + 0.88, 0)
    for q in (p0, p1):                                                                 # sturdy posts at each end, with caps
        po.box(q.x - 0.07, q.x + 0.07, q.y - 0.07, q.y + 0.07, FL, FL + 1.04, 0); po.box(q.x - 0.09, q.x + 0.09, q.y - 0.09, q.y + 0.09, FL + 1.04, FL + 1.1, 0)
def beam(a, b, w=0.09, h=0.09):
    a = Vector(a); b = Vector(b); d = b - a; sd = Vector((-d.y, d.x, 0.0)).normalized() * (w / 2); up = Vector((0, 0, h / 2))
    po.hull([tuple(p + sx * sd + sz * up) for p in (a, b) for sx in (-1, 1) for sz in (-1, 1)], 0)
def stair_rail(top, bot, ztop=None, zbot=None):
    """white balustrade down a stair side: top/bottom rails parallel to the stair, square balusters, newel post at the foot"""
    ztop = FL if ztop is None else ztop; zbot = LD if zbot is None else zbot
    t = Vector((top[0], top[1], 0)); b_ = Vector((bot[0], bot[1], 0))
    RAIL_SNOW.append([(top[0], top[1], ztop + 0.99), (bot[0], bot[1], zbot + 0.99)])
    beam(t + Vector((0, 0, ztop + 0.93)), b_ + Vector((0, 0, zbot + 0.93)), 0.13, 0.11)
    beam(t + Vector((0, 0, ztop + 0.12)), b_ + Vector((0, 0, zbot + 0.12)), 0.1, 0.09)
    n = max(2, int((b_ - t).length / 0.14))
    for i in range(1, n):
        f = i / n; q = t + (b_ - t) * f; z0 = ztop + (zbot - ztop) * f
        po.box(q.x - 0.026, q.x + 0.026, q.y - 0.026, q.y + 0.026, z0 + 0.16, z0 + 0.88, 0)
    po.box(b_.x - 0.065, b_.x + 0.065, b_.y - 0.065, b_.y + 0.065, zbot, zbot + 1.05, 0)
    po.box(b_.x - 0.08, b_.x + 0.08, b_.y - 0.08, b_.y + 0.08, zbot + 1.05, zbot + 1.1, 0)
def column(x, y, top=2.8): po.cyl((x, y, (FL + top) / 2), 0.125, 0.11, top - FL, 0, seg=24); po.cyl((x, y, top - 0.07), 0.16, 0.16, 0.14, 0, seg=24); po.box(x - 0.17, x + 0.17, y - 0.17, y + 0.17, FL, FL + 0.18, 0)
def steps_y(x0, x1, y_top, n=3, bot=0.0):
    for i in range(n): po.box(x0, x1, y_top - 0.32 * (i + 1), y_top - 0.32 * i, 0, FL - (i + 1) * (FL - bot) / (n + 1), 0)
po.hull([(x, y, z) for (x, y) in VP for z in (FL - 0.12, FL)], 0)
po.hull([(x, y + (-0.04 if y < -7.45 else 0), z) for (x, y) in VP for z in (0.0, FL - 0.12)], 1)
po.box(NOTCH, WG['x1'], WG['yf'] - 0.05, DOORY, FL - 0.12, FL, 0)                 # porch floor inside the notch, up to the door
for (x, y) in VP[1:5]: column(x, y, top=GZ['eave'] - 0.15)
for a_, b_ in zip(VP[:-1], VP[1:]): rail(a_, b_)
LSY0, LSY1 = WG['yf'], WG['yf'] + 1.5          # left stairs: front side flush with the porch's front edge
for i in range(3): po.box(WG['x1'] + 0.3 * i, WG['x1'] + 0.3 * (i + 1), LSY0, LSY1, 0, FL - (i + 1) * (FL - LD) / 4, 0)   # steps from the corner porch down onto the low deck
for y_ in (LSY0 + 0.05, LSY1 - 0.05): stair_rail((WG['x1'], y_), (WG['x1'] + 0.9, y_))
def obox(al0, al1, ac0, ac1, z0, z1, mi=0):
    po.hull([fr_(al, ac, z) for al in (al0, al1) for ac in (ac0, ac1) for z in (z0, z1)], mi)
# the low white deck: a wide L behind both shrubs, from the corner porch's steps round to the right porch's steps,
# with the front steps dropping from its outer corner to the walk
# the low deck is an L: one arm runs along the front from the corner porch's stairs, the other runs straight out from the right
# stairs (its right edge flush with theirs); the front steps leave from the outer corner
_ly0, _ly1 = WG['yf'] - 0.05, LSY1 + 0.05
LDECKS = [[(WG['x1'] + 0.9, _ly0), (RSX1, _ly0), (RSX1, _ly1), (WG['x1'] + 0.9, _ly1)],                 # front arm
          [(RSX0, _ly1 - 0.05), (RSX1, _ly1 - 0.05), (RSX1, RPY - 0.9), (RSX0, RPY - 0.9)],               # arm out from the right stairs
          [fr_(-1.25, -0.95)[:2], fr_(-1.25, 0.95)[:2], fr_(-0.15, 0.95)[:2], fr_(-0.15, -0.95)[:2]]]     # landing at the head of the front steps
for poly in LDECKS:
    _c = np.mean(poly, 0)
    po.hull([(x, y, z) for (x, y) in poly for z in (LD - 0.09, LD)], 0)
    po.hull([(x + (_c[0] - x) * 0.02, y + (_c[1] - y) * 0.02, z) for (x, y) in poly for z in (0.0, LD - 0.09)], 1)     # green lattice skirt
    po.hull([(x + (_c[0] - x) * 0.008, y + (_c[1] - y) * 0.008, z) for (x, y) in poly for z in (LD - 0.16, LD - 0.09)], 0)   # white rim board
PLANTER = (-2.35, RSX0 - 0.05, _ly1 + 0.05, _ly1 + 1.25)                            # white planter of flowers in the crook of the L
po.box(PLANTER[0], PLANTER[1], PLANTER[2], PLANTER[3], 0.0, LD + 0.3, 0)
for i in range(3): obox(-0.15 + 0.3 * i, 0.17 + 0.3 * i, -0.68, 0.68, 0.0, LD * (3 - i) / 4, 0)   # three wide steps toward the drive
po.box(RW['x0'], 4.45, RPY, RW['yf'], FL - 0.12, FL, 0)
po.box(RW['x0'] + 0.05, 4.4, RPY, RPY + 0.07, 0.0, FL - 0.12, 1)
for cx_ in (4.3, RW['x0'] + 0.12): po.cyl((cx_, EY + 0.2, 1.4), 0.125, 0.11, 2.8, 0, seg=24); po.box(cx_ - 0.17, cx_ + 0.17, EY + 0.03, EY + 0.37, 0.0, 0.25, 0)      # posts carrying the long eave
rail((RSX1, RPY + 0.05), (4.4, RPY + 0.05)); rail((4.4, RPY + 0.05), (4.4, RW['yf']))
steps_y(RSX0, RSX1, RPY, bot=LD)
for x_ in (RSX0 + 0.05, RSX1 - 0.05): stair_rail((x_, RPY), (x_, RPY - 0.96))                                                                       # steps straight down from the right door onto the low deck (scan: x 0.15-1.35)
porches = hlink("Porches", po.bm, [M['trim'], M['lattice']], uv_scale=0.9)

sc_b = B()
sc_b.box(NOTCH, NOTCH + 0.2, -6.6, -6.4, 2.0, 2.32, 1); sc_b.box(NOTCH + 0.02, NOTCH + 0.17, -6.57, -6.43, 2.03, 2.28, 0)   # lantern on the cut-back wall
sc_b.box(0.82, 1.02, RW['yf'] - 0.2, RW['yf'], 2.0, 2.32, 1); sc_b.box(0.84, 1.0, RW['yf'] - 0.17, RW['yf'] - 0.03, 2.03, 2.28, 0)   # lantern beside the right door
LANTERNS = [(NOTCH + 0.45, -6.5, 2.16), (0.92, RW['yf'] - 0.5, 2.16)]
sconces = hlink("Sconces", sc_b.bm, [M['lamp'], M['iron']])

# ================================================================== handcrafted detail pass (local coordinates, before the house is placed)
def prism(b, bot, top, mi=0):
    """closed prism between two matching vertex loops (any convex n-gon cross-section)"""
    vb = [b.bm.verts.new(p) for p in bot]; vt = [b.bm.verts.new(p) for p in top]; n = len(vb)
    fs = [b.bm.faces.new(vb[::-1]), b.bm.faces.new(vt)]
    for i in range(n): fs.append(b.bm.faces.new((vb[i], vb[(i + 1) % n], vt[(i + 1) % n], vt[i])))
    for f in fs: f.material_index = mi
def clip_poly(P, nx, ny, c):   # keep the part of convex polygon P with nx*x + ny*y <= c
    out = []
    for i in range(len(P)):
        a, b_ = P[i], P[(i + 1) % len(P)]; da = nx * a[0] + ny * a[1] - c; db = nx * b_[0] + ny * b_[1] - c
        if da <= 0: out.append(a)
        if (da < 0) != (db < 0) and da != db:
            t = da / (da - db); out.append((a[0] + (b_[0] - a[0]) * t, a[1] + (b_[1] - a[1]) * t))
    return out

# (1) clapboard siding: overlapping horizontal boards on every wall face, cut around windows and doors
cb = B(); EXPO = 0.165; planes = {}
mw = house_walls.data
for poly in mw.polygons:
    n_ = poly.normal
    if abs(n_.z) > 0.05 or poly.area < 0.04: continue
    nh = Vector((n_.x, n_.y, 0)).normalized(); t_ = Vector((-nh.y, nh.x, 0))
    P = [mw.vertices[i].co.copy() for i in poly.vertices]; off = P[0].dot(nh)
    key = (round(nh.x, 2), round(nh.y, 2), round(off, 2))
    planes.setdefault(key, [nh, t_, off, []])[3].append([(p.dot(t_), p.z) for p in P])
def span_at(uz, z):
    xs = []
    for i in range(len(uz)):
        (u0, z0), (u1, z1) = uz[i], uz[(i + 1) % len(uz)]
        if (z0 - z) * (z1 - z) <= 0 and z0 != z1: xs.append(u0 + (u1 - u0) * (z - z0) / (z1 - z0))
    return (min(xs), max(xs)) if len(xs) >= 2 else None
def ivl_union(iv):
    iv = sorted(iv); out = []
    for a, b_ in iv:
        if out and a <= out[-1][1]: out[-1][1] = max(out[-1][1], b_)
        else: out.append([a, b_])
    return out
def ivl_sub(iv, cut):
    out = []
    for a, b_ in iv:
        segs = [(a, b_)]
        for c0, c1 in cut:
            nxt = []
            for s0, s1 in segs:
                if c1 <= s0 or c0 >= s1: nxt.append((s0, s1))
                else:
                    if c0 > s0: nxt.append((s0, c0))
                    if c1 < s1: nxt.append((c1, s1))
            segs = nxt
        out += segs
    return [(a, b_) for a, b_ in out if b_ - a > 0.08]
n_boards = 0
for key, (nh, t_, off, polys) in planes.items():
    zmin = min(z for uz in polys for _, z in uz); zmax = max(z for uz in polys for _, z in uz)
    cuts = []
    for (face, w, u0, u1, z0, z1) in OPEN:
        on = (face == 'y' and abs(nh.y + 1) < 0.05 and abs(off - (-w)) < 0.12) or (face == 'x' and abs(nh.x - 1) < 0.05 and abs(off - w) < 0.12)
        if on: cuts.append((u0 - 0.1, u1 + 0.1, z0 - 0.06, z1 + 0.2))
    zb = max(0.12, zmin)
    while zb + 0.05 < zmax:
        zt = min(zb + EXPO, zmax)
        iv = []
        for uz in polys:
            s0 = span_at(uz, zb + 0.002); s1 = span_at(uz, zt - 0.002)
            if s0 and s1: iv.append([max(s0[0], s1[0]) + 0.005, min(s0[1], s1[1]) - 0.005])
        iv = ivl_sub(ivl_union([v for v in iv if v[1] > v[0]]), [(c0, c1) for (c0, c1, cz0, cz1) in cuts if cz0 < zt and cz1 > zb])
        for (ua, ub) in iv:
            sec = lambda u: [tuple(t_ * u + nh * (off + d) + Vector((0, 0, z))) for (z, d) in ((zb, 0.0), (zb, 0.036), (zt + 0.02, 0.008), (zt + 0.02, 0.0))]
            prism(cb, sec(ua), sec(ub), 0); n_boards += 1
        zb += EXPO
hlink("Clapboards", cb.bm, [M['clap']])
log(f"clapboards: {n_boards} boards")

# (2) chimney: rounded, slightly irregular bricks standing proud of the mortar
brk = B(); crng = random.Random(21); CX0, CX1, CY0, CY1 = -8.05, -6.95, -7.2, -6.3
row = 0; z = 4.0
while z < 6.78:
    for side in range(4):
        L0, L1 = ((CX0, CX1) if side < 2 else (CY0, CY1)); u = L0 - (0.11 if row % 2 else 0.0)
        while u < L1:
            ua, ub = max(L0, u + 0.006), min(L1, u + 0.21 - 0.006); dp = crng.uniform(0.014, 0.028); hz = 0.064 + crng.uniform(-0.006, 0.004)
            if ub - ua > 0.05:
                if side == 0: brk.box(ua, ub, CY0 - dp, CY0 + 0.01, z, z + hz, crng.randrange(3))
                elif side == 1: brk.box(ua, ub, CY1 - 0.01, CY1 + dp, z, z + hz, crng.randrange(3))
                elif side == 2: brk.box(CX0 - dp, CX0 + 0.01, ua, ub, z, z + hz, crng.randrange(3))
                else: brk.box(CX1 - 0.01, CX1 + dp, ua, ub, z, z + hz, crng.randrange(3))
            u += 0.21
    z += 0.077; row += 1
hlink("ChimneyBricks", brk.bm, [M['brick_a'], M['brick_b'], M['brick_c']])
# field-stone foundation: a band of rounded stones along the exposed wall bases
fs_ = B()
def stone_band(face, w, u0, u1):
    for r_ in range(2):
        u = u0 + (0.15 if r_ else 0.0)
        while u < u1 - 0.1:
            L = crng.uniform(0.28, 0.46); H = crng.uniform(0.15, 0.21); zc = 0.12 + r_ * 0.2
            c_ = (u + L / 2, w - 0.02, zc) if face == 'y' else (w + 0.02, u + L / 2, zc)
            sc_ = (L / 2, 0.075, H / 2) if face == 'y' else (0.075, L / 2, H / 2)
            fs_.sphere(c_, 1.0, crng.randrange(2), sc=sc_, sub=2); u += L + 0.02
stone_band('y', WG['yf'], WG['x0'], -7.6)                    # street gable of the chimney wing, left of the porch
stone_band('x', WG['x0'] - 0.04, WG['yf'], TS['yb'])          # the wing's left side
stone_band('x', RW['x1'] + 0.04, RW['yf'], RW['yb'])          # the right wing's end
hlink("FoundationStones", fs_.bm, [M['fstone'], M['fstone2']], smooth=True)

# (3) deck boards: individual, slightly gapped planks over every porch and deck floor
pk = B(); n_pl = 0
DECKS = [(list(VP), FL, (1.0, 0.0)), ([(NOTCH, WG['yf'] - 0.05), (WG['x1'], WG['yf'] - 0.05), (WG['x1'], DOORY), (NOTCH, DOORY)], FL, (1.0, 0.0)),
         ([(RW['x0'], RPY), (4.45, RPY), (4.45, RW['yf']), (RW['x0'], RW['yf'])], FL, (1.0, 0.0))] + \
        [(pl_, LD, (1.0, 0.0) if i_ < 2 else (PERP.x, PERP.y)) for i_, pl_ in enumerate(LDECKS)]
for (poly, ztop, (qx, qy)) in DECKS:
    qs = [qx * x + qy * y for (x, y) in poly]; s_ = min(qs) + 0.004
    while s_ < max(qs) - 0.02:
        P = clip_poly(clip_poly(poly, -qx, -qy, -s_), qx, qy, s_ + 0.135)
        if len(P) >= 3:
            zt_ = ztop + 0.03 + crng.uniform(-0.003, 0.003)
            prism(pk, [(x, y, ztop - 0.004) for (x, y) in P], [(x, y, zt_) for (x, y) in P], crng.randrange(2)); n_pl += 1
        s_ += 0.147
hlink("DeckPlanks", pk.bm, [M['deck_a'], M['deck_b']])
log(f"deck planks: {n_pl}")

# (4) evergreen garland with warm-gold lights: swagged along every railing and along the porch roofline
ga = B(); GARLAND_LIGHTS = []
def garland(pts, sag, swag=1.3, r=0.075):
    for a_, b_ in zip(pts[:-1], pts[1:]):
        a_ = Vector(a_); b_ = Vector(b_); L = (b_ - a_).length; ns = max(1, int(round(L / swag))); m = max(2, int(L / 0.055))
        for k in range(m + 1):
            f = k / m; p = a_ + (b_ - a_) * f; p.z -= sag * abs(math.sin(math.pi * f * ns))
            j = Vector((crng.uniform(-1, 1), crng.uniform(-1, 1), crng.uniform(-1, 1))) * 0.025
            ga.sphere(tuple(p + j), r * crng.uniform(0.75, 1.15), 0, sub=1)
            if k % 5 == 2: GARLAND_LIGHTS.append(tuple(p + j + DIRC * 0.06 + Vector((0, 0, 0.03))))
for sp_ in RAIL_SNOW: garland([(x, y, z - 0.12) for (x, y, z) in sp_], 0.1)
garland([(x, y, 2.66) for (x, y) in _vr], 0.17, swag=1.4, r=0.085)
hlink("Garland", ga.bm, [M['garland']], smooth=True)

# (5) pillowy snow patches: deck corners, stair treads and post tops
sp_b = B()
for (poly, ztop, _) in DECKS:
    for (x, y) in poly: sp_b.sphere((x, y, ztop + 0.035), 1.0, 0, sc=(0.13, 0.13, 0.05), sub=2)
for i in range(3):                                                   # corner-porch stairs
    zt_ = FL - (i + 1) * (FL - LD) / 4
    for y_ in (LSY0 + 0.14, LSY1 - 0.14): sp_b.sphere((WG['x1'] + 0.3 * i + 0.15, y_, zt_ + 0.02), 1.0, 0, sc=(0.13, 0.12, 0.055), sub=2)
for i in range(3):                                                   # right-door stairs
    zt_ = FL - (i + 1) * (FL - LD) / 4; y_ = RPY - 0.32 * i - 0.16
    for x_ in (RSX0 + 0.14, RSX1 - 0.14): sp_b.sphere((x_, y_, zt_ + 0.02), 1.0, 0, sc=(0.12, 0.13, 0.055), sub=2)
for i in range(3):                                                   # front steps
    for ac in (-0.55, 0.55): sp_b.sphere(fr_(i * 0.3 + 0.01, ac, LD * (3 - i) / 4 + 0.02), 1.0, 0, sc=(0.14, 0.14, 0.055), sub=2)
hlink("SnowPatches", sp_b.bm, [M['snow']], smooth=True)
for ob in H_OBJS: ob.data.transform(HOUSE_M); ob.data.update()

# ------------------------------------------------------------------ eaves: icicles + string lights (local coords -> world)
EAVES = [((EX + 0.18, -5.5, 2.78), (EX + 0.18, EY - 0.18, 2.78)), ((EX + 0.18, EY - 0.18, 2.78), (RW['x1'] + ov, EY - 0.18, 2.78)),
         ((WG['x1'] + ov, TS['yf'] - ov - 0.16, TS['h'] - 0.25), (TS['x1'] + ov, TS['yf'] - ov - 0.16, TS['h'] - 0.25)),
         ((0.35, -2.18, 5.36), (3.25, -2.18, 5.36))]
RAKES = [[(WG['x0'] - ov - 0.05, WG['yf'] - 0.52, WG['h'] - ov * pitch + 0.05), (WG['ridge_x'], WG['yf'] - 0.52, WG['peak'] + 0.14)],
         [(WG['ridge_x'], WG['yf'] - 0.52, WG['peak'] + 0.14), (WG['x1'] + ov + 0.05, WG['yf'] - 0.52, WG['h'] - ov * pitch + 0.05)],
         [(RW['x1'] + 0.45, -3.35, 3.0), (RW['x1'] + 0.45, RW['ridge_y'], RW['ridge'] + 0.1)], [(RW['x1'] + 0.45, RW['ridge_y'], RW['ridge'] + 0.1), (RW['x1'] + 0.45, RW['yb'] + 0.3, 4.5)],
         [(TS['x1'] + 0.45, TS['yf'] - 0.3, TS['h'] - 0.1), (TS['x1'] + 0.45, TS['ridge_y'], TS['ridge'] + 0.1)]]
N_RAKES = len(RAKES)
vring = [(-7.95, -7.25), (-6.88, -9.62), (-4.78, -9.62), (-3.2, -7.3)]
RAKES += [[(a_[0], a_[1], GZ['eave'] - 0.2), (b_[0], b_[1], GZ['eave'] - 0.2)] for a_, b_ in zip(vring[:-1], vring[1:])]
RAILS = [((a_[0], a_[1], FL + 0.97), (b_[0], b_[1], FL + 0.97)) for a_, b_ in zip(VP[:-1], VP[1:])] + [((RSX1, RPY + 0.05, FL + 0.97), (4.4, RPY + 0.05, FL + 0.97))] + [((WG['x1'], y_, FL + 0.97), (WG['x1'] + 0.9, y_, LD + 0.97)) for y_ in (LSY0 + 0.05, LSY1 - 0.05)] + [((x_, RPY, FL + 0.97), (x_, RPY - 0.96, LD + 0.97)) for x_ in (RSX0 + 0.05, RSX1 - 0.05)]
ice = B(); wires = []; bulbs = [B() for _ in BULBS]; sock = B(); nb = 0
def string_along(pts, sag=0.09, spacing=0.3, hook=0.8, r=0.034, local=True):
    global nb
    P = np.array([W(p) if local else p for p in pts], float)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    n = max(2, int(L[-1] / hook) + 1); hs = np.linspace(0, L[-1], n)
    H = np.array([[np.interp(s, L, P[:, i]) for i in range(3)] for s in hs])
    path = []
    for a, b in zip(H[:-1], H[1:]):
        for k in range(10):
            t = k / 10; q = a + (b - a) * t; q[2] -= sag * 4 * t * (1 - t); path.append(q)
    path.append(H[-1]); path = np.array(path); wires.append([tuple(p) for p in path])
    cl = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    s = spacing / 2; i = 0
    while s < cl[-1]:
        p = np.array([np.interp(s, cl, path[:, j]) for j in range(3)])
        c = 0 if (i % 3) else 1
        bulbs[c].sphere((p[0], p[1], p[2] - 0.05), r, 0, sc=(1, 1, 1.3), sub=1)
        sock.cyl((p[0], p[1], p[2]), 0.018, 0.018, 0.04, 0, seg=6)
        s += spacing; i += 1; nb += 1
def icicles_along(p0, p1):
    a = Vector(W(p0)); b = Vector(W(p1)); L_ = (b - a).length; s = 0.2
    while s < L_ - 0.1:
        q = a + (b - a) * (s / L_); ln = rng.uniform(0.15, 0.5) * (1.0 if rng.random() > 0.3 else 0.5)
        ice.cyl((q.x, q.y, q.z - 0.02 - ln / 2), 0.028, 0.0, ln, 0, seg=6, rot=Matrix.Rotation(math.pi, 3, 'X'))
        s += rng.uniform(0.12, 0.3)
for i_, (p0, p1) in enumerate(EAVES):
    if i_ >= 2: string_along([p0, p1])                  # the porch eave carries the garland instead
    icicles_along(p0, p1)
for rk in RAKES[:N_RAKES]: string_along(rk, sag=0.05)
for a_, b_ in zip(vring[:-1], vring[1:]): icicles_along((a_[0], a_[1], GZ['eave'] - 0.1), (b_[0], b_[1], GZ['eave'] - 0.1))
for (p0, p1) in RAILS: string_along([p0, p1], sag=0.06, spacing=0.3, r=0.038)
icicles = link("Icicles", ice.bm, [M['ice']], smooth=True)
# thick rounded drifts: on every window sill, along the porch and stair rails, and rolled over the upper eaves
tube("SillSnow", [[W(p_) for p_ in sp_] for sp_ in SILLS], 0.055, M['snow'], res=2)
tube("RailSnow", [[W(p_) for p_ in sp_] for sp_ in RAIL_SNOW], 0.06, M['snow'], res=2)
tube("EaveSnow", [[W((p0[0], p0[1] + 0.12, p0[2] + 0.32)), W((p1[0], p1[1] + 0.12, p1[2] + 0.32))] for (p0, p1) in EAVES[2:]], 0.16, M['snow'], res=3)

# ------------------------------------------------------------------ yard: ground, bushes, arborvitae, path lights
RECTS = [(-11.4, -2.9, -9.7, 3.8), (-11.4, 5.0, -3.9, 4.8)]     # house + porches footprint (local)
def house_dist(x, y):
    lx, ly = to_local(x, y); d = 1e9
    for (x0, x1, y0, y1) in RECTS:
        dx = max(x0 - lx, 0, lx - x1); dy = max(y0 - ly, 0, ly - y1); d = min(d, math.hypot(dx, dy))
    return d
# front walk, beds and drive, laid out in the viewer's frame around the foot of the steps (local coords)
BEDS = [(0.3, -1.62), (0.3, 1.62)]; BED_R = 1.0
PATHS = []   # the low deck now links both porches' steps to the front steps
def deck_sd(lx, ly):   # signed distance to the low deck (union of convex pieces), <0 inside
    return min(_poly_sd(np.array(pl_), lx, ly) for pl_ in LDECKS + [[(PLANTER[0], PLANTER[2]), (PLANTER[1], PLANTER[2]), (PLANTER[1], PLANTER[3]), (PLANTER[0], PLANTER[3])]])
def _poly_sd(P_, lx, ly):
    c_ = P_.mean(0); d = -1e9
    for a_, b_ in zip(P_, np.roll(P_, -1, 0)):
        e = b_ - a_; n_ = np.array([e[1], -e[0]]) / np.linalg.norm(e)
        if n_ @ (a_ - c_) < 0: n_ = -n_
        d = max(d, n_ @ (np.array([lx, ly]) - a_))
    return d
def _seg_d(p, a, b):
    ab = b - a; t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared)); return (p - (a + ab * t)).length
def walk_d(lx, ly):
    """distance outside the shovelled walks (<= 0 inside)"""
    al, ac = to_fr(lx, ly)
    alc = max(-2.0, min(4.4, al))
    hw = 0.95 if alc < -0.15 else min(2.7, 0.68 + max(0.0, alc - 0.45) * 0.62)
    d = max(abs(ac) - hw, -2.0 - al, al - 4.4)
    for (ba, bc) in BEDS:
        db = math.hypot(al - ba, ac - bc) - BED_R
        if db < 0: d = max(d, -db)
    p = Vector((lx, ly, 0.0))
    for a, b, w_ in PATHS: d = min(d, _seg_d(p, a, b) - w_)
    return min(d, deck_sd(lx, ly) + 0.15)
def drive_d(lx, ly):
    al, ac = to_fr(lx, ly); return abs(al - (6.2 + 0.012 * ac * ac)) - 2.8
def view_frame(x, y):   # world -> (along toward viewer, across to the right) relative to the card's target
    d = Vector((x, y, 0.0)) - Vector((TGT.x, TGT.y, 0.0)); return d.dot(DIRC), d.dot(PERP)
def smooth01(t): t = max(0.0, min(1.0, t)); return t * t * (3 - 2 * t)
def ground_h(x, y):
    d = house_dist(x, y)
    if d == 0: return 0.0
    h = 0.42 * math.exp(-((d - 0.6) / 1.0) ** 2) * (0.75 + 0.25 * noise.noise(Vector((x * 0.5, y * 0.5, 1.1))))   # drifts banked against the porches
    h += 0.25 * noise.noise(Vector((x * 0.12, y * 0.12, 0.3))) * min(1, max(0, (d - 4) / 8))
    h += 0.15 * noise.noise(Vector((x * 0.35, y * 0.35, 2.0))) * min(1, d / 2)
    lx, ly = to_local(x, y); wd = walk_d(lx, ly); dd = drive_d(lx, ly)
    if wd < 0 or dd < 0: return -0.03
    h = h * smooth01(min(wd, dd) / 1.1) + 0.16 * math.exp(-((wd - 0.28) / 0.2) ** 2) + 0.24 * math.exp(-((dd - 0.45) / 0.35) ** 2)   # shovelled banks
    al, ac = view_frame(x, y)
    if al < -14: h += (-14 - al) * 0.07
    if abs(ac) > 21: h += (abs(ac) - 21) * 0.05
    return h
# ground grid laid out in the view frame, dense near the house and walk
def warp(u, span, k=1.8): return span * math.copysign(abs(u) ** k, u)
NA, NC = 190, 230
ALs = [6.0 + warp(u, 70.0) for u in np.linspace(-1, 1, NA)]
ACs = [warp(u, 95.0) for u in np.linspace(-1, 1, NC)]
gb = bmesh.new(); grid = []
for al in ALs:
    row = []
    for ac in ACs:
        q = Vector((TGT.x, TGT.y, 0.0)) + DIRC * al + PERP * ac
        row.append(gb.verts.new((q.x, q.y, ground_h(q.x, q.y))))
    grid.append(row)
for j in range(NA - 1):
    for i in range(NC - 1): gb.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
ground = link("SnowGround", gb, [M['snow']], smooth=True, uv_scale=4.0)
for v in ground.data.vertices:
    if house_dist(v.co.x, v.co.y) == 0: v.co.z = min(v.co.z, 0.05)

# pavers in the walks + packed snow on the drive (fine patches that sit just above the dug-out ground)
def patch(name, inside, al_rng, ac_rng, step, mt, uvs, zoff):
    pb = bmesh.new(); vid = {}
    A = np.arange(al_rng[0], al_rng[1] + 1e-6, step); Cs = np.arange(ac_rng[0], ac_rng[1] + 1e-6, step)
    def vert(i, j):
        if (i, j) not in vid:
            lp = S + DIRC * A[i] + PERP * Cs[j]; wp = W((lp.x, lp.y, 0.0))
            vid[(i, j)] = pb.verts.new((wp[0], wp[1], zoff + 0.012 * noise.noise(Vector((wp[0] * 3, wp[1] * 3, 0.5)))))
        return vid[(i, j)]
    for i in range(len(A) - 1):
        for j in range(len(Cs) - 1):
            lp = S + DIRC * (A[i] + step / 2) + PERP * (Cs[j] + step / 2)
            if inside(lp.x, lp.y): pb.faces.new((vert(i, j), vert(i, j + 1), vert(i + 1, j + 1), vert(i + 1, j)))
    return link(name, pb, [mt], smooth=True, uv_scale=uvs)
walk_obj = patch("FrontWalk", lambda lx, ly: walk_d(lx, ly) < 0.02, (-5.0, 4.6), (-4.2, 3.0), 0.1, M['pavers'], 1.2, 0.0)
drive_obj = patch("Driveway", lambda lx, ly: drive_d(lx, ly) < 0.05, (2.8, 14.0), (-24.0, 24.0), 0.25, M['packed'], 3.0, -0.005)

# stone curbs ringing the two front beds, capped with snow
cb = B(); caps = []
for (ba, bc) in BEDS:
    pts = []
    for k in range(29):
        th = math.radians(-120 + 240 * k / 28)                   # front and inner sides of the bed
        al = ba + math.cos(th) * (BED_R + 0.08); ac = bc + math.sin(th) * (BED_R + 0.08) * (1 if bc > 0 else -1)
        lp = S + DIRC * al + PERP * ac; pts.append(Vector(W((lp.x, lp.y, 0.0))))
    for a_, b_ in zip(pts[:-1], pts[1:]):
        d = b_ - a_; c_ = (a_ + b_) / 2; rot = d.normalized().to_track_quat('X', 'Z').to_matrix()
        cb.box(-d.length / 2 - 0.01, d.length / 2 + 0.01, -0.11, 0.11, -0.05, 0.24, 0)
        for v in (cb.bm.verts.ensure_lookup_table() or cb.bm.verts[-8:]): v.co = rot @ v.co + c_
    caps.append([(p.x, p.y, 0.25) for p in pts])
curbs = link("Curbs", cb.bm, [M['stone']], uv_scale=0.8)
curb_snow = tube("CurbSnow", caps, 0.1, M['snow'], res=3)
for v in curb_snow.data.vertices: v.co.z = 0.25 + (v.co.z - 0.25) * 0.6

bu = B(); bulbs_b = bulbs
def bush(cx, cy, rx, rz, lights=14, z0=0.0):
    vs = bu.sphere((cx, cy, z0 + rz * 0.75), 1.0, 0, sc=(rx, rx, rz), sub=5)
    for v in vs:
        v.co += (v.co - Vector((cx, cy, z0 + rz * 0.75))).normalized() * 0.07 * noise.noise(v.co * 3.0)
    bm = bu.bm; bm.normal_update()
    for f in {f for v in vs for f in v.link_faces}:
        f.material_index = 1 if f.normal.z > 0.35 + 0.15 * noise.noise(f.calc_center_median() * 2.0) else 0
    global nb
    for k in range(lights):   # fairy lights on the side facing the viewer
        a = rng.uniform(0, 2 * math.pi); e = rng.uniform(-0.15, 0.55)
        dv = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), 0))
        if dv.dot(DIRC) < -0.25: continue
        p = Vector((cx + dv.x * rx * 1.02, cy + dv.y * rx * 1.02, z0 + rz * 0.75 + rz * math.sin(e) * 1.02))
        bulbs_b[rng.randrange(len(BULBS))].sphere(tuple(p), 0.028, 0, sub=1); nb += 1
for (al, ac, r_, h_) in [(0.25, -1.2, 0.8, 0.64), (0.25, 1.2, 0.78, 0.62)]:     # the two round shrubs flanking the steps
    q = W(fr_(al, ac)); bush(q[0], q[1], r_, h_)
for (al, ac, r_, h_) in [(0.6, -2.05, 0.36, 0.3), (0.0, 2.15, 0.36, 0.3), (0.75, 2.0, 0.3, 0.26), (-0.2, -2.25, 0.3, 0.25)]:   # low plantings under snow
    q = W(fr_(al, ac)); bush(q[0], q[1], r_, h_, lights=0)
for px_ in (-1.95, -1.05):                                                       # flowers in the planter, under snow
    q = W((px_, (PLANTER[2] + PLANTER[3]) / 2)); bush(q[0], q[1], 0.36, 0.3, lights=10, z0=LD + 0.25)
bushes = link("Bushes", bu.bm, [M['bush'], M['snow']], smooth=True)

# arborvitae (tall lumpy column) with a spiral of lights, at the right wing's front corner
av = bmesh.new(); TX, TY = W((5.8, -3.6))[:2]; TH = 7.6
rings, segs = 96, 48
prof = lambda t: 0.86 * (1 - t) ** 0.8 * (0.9 + 0.1 * math.sin(t * 9)) + 0.04
rows = []
for r in range(rings + 1):
    t = r / rings; z = t * TH; row = []
    for s_ in range(segs):
        a = 2 * math.pi * s_ / segs; rr = prof(t) * (1 + 0.12 * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, z * 0.8))) + 0.07 * noise.noise(Vector((math.cos(a) * 6, math.sin(a) * 6, z * 3.0))))
        row.append(av.verts.new((TX + math.cos(a) * rr, TY + math.sin(a) * rr, z + 0.3)))
    rows.append(row)
top = av.verts.new((TX, TY, TH + 0.55))
for r in range(rings):
    for s_ in range(segs): av.faces.new((rows[r][s_], rows[r][(s_ + 1) % segs], rows[r + 1][(s_ + 1) % segs], rows[r + 1][s_]))
for s_ in range(segs): av.faces.new((rows[-1][s_], rows[-1][(s_ + 1) % segs], top))
av.faces.new(rows[0][::-1])
bmesh.ops.recalc_face_normals(av, faces=av.faces[:])
for f in av.faces:
    c = f.calc_center_median(); n = f.normal
    f.material_index = 1 if (n.z > 0.38 + 0.15 * noise.noise(c * 0.9)) else 0
arbor = link("Arborvitae", av, [M['needle'], M['snow']], smooth=True)
sp = []
for k in range(260):
    t = k / 260; z = 0.5 + t * (TH - 0.6); a = t * 2 * math.pi * 6.5
    rr = prof(min(0.98, (z - 0.3) / TH)) + 0.12
    sp.append((TX + math.cos(a) * rr, TY + math.sin(a) * rr, z))
string_along([p for p in sp], sag=0.0, spacing=0.7, hook=0.4, r=0.032, local=False)

# path lights along the walk (warm glow)
pl = B()
LAMPS = [W(fr_(1.05, -0.8)), W(fr_(1.0, 0.82)), W(fr_(0.6, 2.62)), W(fr_(0.6, -2.62))]
for i, (x, y, z) in enumerate(LAMPS):
    g = max(0.0, ground_h(x, y)) if walk_d(*to_local(x, y)) > 0 else 0.0
    pl.cyl((x, y, g + 0.3), 0.025, 0.025, 0.6, 1, seg=12)
    pl.cyl((x, y, g + 0.64), 0.07, 0.07, 0.1, 0, seg=16)
    pl.cyl((x, y, g + 0.74), 0.16, 0.02, 0.1, 1, seg=16)
# glowing luminaria lanterns lining both edges of the front walk, leading the eye up to the door
for al in (1.5, 2.3, 3.1, 3.9):
    hw = min(2.7, 0.68 + max(0.0, al - 0.45) * 0.62) + 0.18
    for sgn in (-1, 1):
        lx, ly, _ = fr_(al, sgn * hw); x, y, _ = W((lx, ly, 0)); g = max(0.0, ground_h(x, y)) * 0.6
        pl.box(x - 0.08, x + 0.08, y - 0.08, y + 0.08, g, g + 0.2, 0); pl.box(x - 0.095, x + 0.095, y - 0.095, y + 0.095, g + 0.2, g + 0.24, 1)
lamps = link("Lamps", pl.bm, [M['lamp'], M['iron']])

# ------------------------------------------------------------------ forest backdrop + framing pines
def pine(b, x, y, h, mi_n=0, mi_s=1, tiers=9, rad=0.3):
    """layered spruce: each tier is a drooping, star-edged skirt of branches; a separate snow cap with a wavy edge lies on top"""
    g = ground_h(x, y) - 0.1; bm_ = b.bm; seg = 36
    b.cyl((x, y, g + 0.06 * h), 0.035 * h, 0.045 * h, 0.12 * h, 2, seg=10)
    for i in range(tiers):
        t = i / tiers
        base = g + 0.09 * h + t * 0.80 * h
        ht = 0.27 * h * (1 - 0.35 * t)
        r = rad * h * (1 - 0.84 * t) * rng.uniform(0.92, 1.08)
        ph = rng.uniform(0, 6.3); droop = 0.07 * h * (1 - 0.4 * t)
        prof_ = [(0.0, ht), (0.36, ht * 0.62), (0.72, ht * 0.27 - droop * 0.18), (1.0, -droop)]
        def zat(f):
            for (f0, z0), (f1, z1) in zip(prof_[:-1], prof_[1:]):
                if f <= f1: return z0 + (z1 - z0) * (f - f0) / (f1 - f0)
            return prof_[-1][1]
        tip = bm_.verts.new((x, y, base + ht)); rings_ = []
        for fr_r, fz in ((0.36, 0.62), (0.72, 0.27), (1.0, 0.0)):
            ring = []
            for s_ in range(seg):
                a = 2 * math.pi * s_ / seg
                if fr_r > 0.9:
                    jag = (1.0 if s_ % 2 == 0 else 0.88) * (1 + 0.12 * math.sin(a * 4 + ph) + 0.04 * rng.uniform(-1, 1))
                    z = base - droop * (1.0 if s_ % 2 == 0 else 0.75)
                else:
                    jag = 1 + 0.05 * math.sin(a * 4 + ph); z = base + zat(fr_r)
                ring.append(bm_.verts.new((x + math.cos(a) * r * fr_r * jag, y + math.sin(a) * r * fr_r * jag, z)))
            rings_.append(ring)
        under = [bm_.verts.new((x + math.cos(2 * math.pi * s_ / seg) * r * 0.55, y + math.sin(2 * math.pi * s_ / seg) * r * 0.55, base - droop * 0.2)) for s_ in range(seg)]
        for s_ in range(seg):
            s2 = (s_ + 1) % seg
            for vs in ((tip, rings_[0][s_], rings_[0][s2]), (rings_[0][s_], rings_[1][s_], rings_[1][s2], rings_[0][s2]),
                       (rings_[1][s_], rings_[2][s_], rings_[2][s2], rings_[1][s2]), (rings_[2][s_], under[s_], under[s2], rings_[2][s2])):
                bm_.faces.new(vs).material_index = mi_n
        # snow cap: wavy lower edge from smooth noise around the tier
        lift = 0.022 * h; stip = bm_.verts.new((x, y, base + ht + lift)); ra, rb, rb2 = [], [], []
        for s_ in range(seg):
            a = 2 * math.pi * s_ / seg
            nz = noise.noise(Vector((math.cos(a) * 1.3 + i * 1.7, math.sin(a) * 1.3, ph)))
            fb = max(0.55, min(0.98, 0.84 + 0.4 * nz))
            ca, sa = math.cos(a), math.sin(a)
            ra.append(bm_.verts.new((x + ca * r * 0.36, y + sa * r * 0.36, base + zat(0.36) + lift * 1.3)))
            rb.append(bm_.verts.new((x + ca * r * fb, y + sa * r * fb, base + zat(fb) + lift)))
            rb2.append(bm_.verts.new((x + ca * r * fb * 0.97, y + sa * r * fb * 0.97, base + zat(fb) - lift * 0.6)))
        for s_ in range(seg):
            s2 = (s_ + 1) % seg
            for vs in ((stip, ra[s_], ra[s2]), (ra[s_], rb[s_], rb[s2], ra[s2]), (rb[s_], rb2[s_], rb2[s2], rb[s2])):
                bm_.faces.new(vs).material_index = mi_s
fo = B()
trees = []
def vf(al, ac):
    q = Vector((TGT.x, TGT.y, 0.0)) + DIRC * al + PERP * ac; return q.x, q.y
for i in range(80):   # back arc behind the house
    a = rng.uniform(-1.3, 1.3); d = rng.uniform(14, 38)
    trees.append((*vf(-(11 + math.cos(a) * d * 0.7), math.sin(a) * d * 1.25), rng.uniform(10, 19), 0))
for side in (-1, 1):   # side groves framing the house
    for i in range(16):
        trees.append((*vf(rng.uniform(-14, 6), side * rng.uniform(16, 30)), rng.uniform(8, 15), 1))
trees.append((*vf(5.0, -17.5), 8.0, 1)); trees.append((*vf(7.5, 18.0), 9.0, 1))
kept = 0; KEPT = []
for (x, y, h, kind) in trees:
    al, ac = view_frame(x, y)
    if (al > -9 and abs(ac) < 15 + max(0.0, al) * 0.45) or house_dist(x, y) < 4.5: continue
    pine(fo, x, y, h, mi_n=0 if rng.random() > 0.45 else 3, tiers=10 if kind == 0 else 9, rad=0.26 if kind == 0 else 0.3); kept += 1; KEPT.append((x, y, h, kind, al, ac))
forest = link("Forest", fo.bm, [M['needle'], M['snow'], M['bark'], M['needle2']], smooth=True)
log(f"forest: {kept} pines")
# warm-white and gold fairy lights draped on the evergreens nearest the house
near = sorted([t_ for t_ in KEPT if -18 < t_[4] < -8 and abs(t_[5]) < 15], key=lambda t_: abs(t_[5]))[:5]
for (x, y, h, kind, _, _) in near:
    rad = 0.26 if kind == 0 else 0.3; g = ground_h(x, y) - 0.1
    for k in range(70):
        t_ = k / 70 * 0.82; z = g + 0.12 * h + t_ * 0.8 * h; r_ = rad * h * (1 - 0.84 * t_) * 0.9; a_ = k * 2.4
        bulbs[0 if k % 3 else 1].sphere((x + math.cos(a_) * r_, y + math.sin(a_) * r_, z), 0.045, 0, sub=1); nb += 1

# ------------------------------------------------------------------ bare winter trees framing the scene (painting style): dark trunks, snow along every branch
RAD = [0.30, 0.13, 0.065, 0.032, 0.016]
bt_paths = [[] for _ in RAD]; bt_snow = [[] for _ in RAD]; trunk_lines = []
def grow(p, d, L, depth, r_):
    pts = [p.copy()]; n = 6
    for k in range(n):
        d = (d + Vector((r_.uniform(-1, 1), r_.uniform(-1, 1), r_.uniform(-0.3, 0.6))) * 0.18).normalized()
        if depth > 0: d = (d + Vector((0, 0, -0.04 * depth))).normalized()          # outer twigs droop a little
        p = p + d * (L / n); pts.append(p.copy())
    bt_paths[depth].append([tuple(q) for q in pts])
    if depth >= 1:   # snow lying along the top of the branch
        bt_snow[depth].append([tuple(q + Vector((0, 0, RAD[depth] * 0.85))) for q in pts[1:]])
    if depth == 0: trunk_lines.append(pts)
    if depth < len(RAD) - 1:
        kids = 4 if depth == 0 else (3 if depth < 3 else 2)
        for c in range(kids):
            i0 = r_.randint(2 if depth == 0 else 1, n - 1); base = pts[i0]
            az_ = r_.uniform(0, 2 * math.pi); el_ = r_.uniform(0.25, 0.75) if depth == 0 else r_.uniform(-0.15, 0.6)
            nd = (Vector((math.cos(az_) * math.cos(el_), math.sin(az_) * math.cos(el_), math.sin(el_))) + d * 0.6).normalized()
            grow(base, nd, L * r_.uniform(0.5, 0.68), depth + 1, r_)
def bare_tree(x, y, h, seed):
    r_ = random.Random(seed); g = ground_h(x, y) - 0.25
    grow(Vector((x, y, g)), Vector((r_.uniform(-0.05, 0.05), r_.uniform(-0.05, 0.05), 1)).normalized(), h * 0.62, 0, r_)
BARE = [(9.5, -8.6, 17, 1), (9.0, 8.2, 16, 2), (-6.0, -13.0, 15, 3), (-8.0, 13.5, 14, 4), (2.0, -14.5, 13, 5), (3.0, 14.5, 15, 6), (-14.0, -6.5, 16, 7), (-15.0, 5.5, 17, 8)]
for (al, ac, h, sd) in BARE: bare_tree(*vf(al, ac), h, sd)
bark2 = mat("WinterBark", "#3a2c26", rough=0.9)
bare_objs = [tube(f"BareTrees_{k}", bt_paths[k], RAD[k], bark2, res=2 if k < 2 else 1) for k in range(len(RAD))]
bare_objs += [tube(f"BranchSnow_{k}", bt_snow[k], RAD[k] * 0.8, M['snow'], res=1) for k in range(1, len(RAD)) if bt_snow[k]]
# warm-white fairy lights spiralling up the right-hand framing tree
tl = trunk_lines[1]; P_ = np.array([tuple(q) for q in tl]); Ls = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P_, axis=0), axis=1))]
for k in range(36):
    sL = 1.0 + k / 36 * (Ls[-1] - 3.0); c_ = np.array([np.interp(sL, Ls, P_[:, j]) for j in range(3)]); a_ = k * 1.1
    bulbs[0 if k % 3 else 1].sphere((c_[0] + math.cos(a_) * 0.36, c_[1] + math.sin(a_) * 0.36, c_[2]), 0.032, 0, sub=1); nb += 1
log(f"bare trees: {len(BARE)}")

# sky dome (emissive twilight gradient)
skb = bmesh.new(); bmesh.ops.create_uvsphere(skb, u_segments=48, v_segments=24, radius=160)
bmesh.ops.delete(skb, geom=[v for v in skb.verts if v.co.z < -8], context='VERTS')
bmesh.ops.reverse_faces(skb, faces=skb.faces[:])
skm = bpy.data.meshes.new("Sky"); skb.to_mesh(skm); skb.free()
uvl = skm.uv_layers.new(name="UVMap")
for p in skm.polygons:
    for li in p.loop_indices:
        co = skm.vertices[skm.loops[li].vertex_index].co
        uvl.data[li].uv = ((math.atan2(co.x, co.y) / (2 * math.pi)) + 0.5, max(0.0, co.z) / 160)
skm.materials.append(M['sky']); skm.polygons.foreach_set('use_smooth', [True] * len(skm.polygons))
sky = bpy.data.objects.new("Sky", skm); COLL.objects.link(sky)

# ------------------------------------------------------------------ string-light objects
light_objs = [tube("LightWire", wires, 0.012, M['wire'])]
light_objs.append(link("LightSockets", sock.bm, [M['wire']]))
for p_ in GARLAND_LIGHTS: bulbs[1].sphere(W(p_), 0.026, 0, sub=1); nb += 1      # warm-gold lights in the garland
for k, b in enumerate(bulbs):
    if not b.bm.verts: continue
    light_objs.append(link(f"Bulbs_{k}", b.bm, [BULBS[k]], smooth=True))
log(f"string lights: {nb} bulbs")

# ------------------------------------------------------------------ lettering: classic storybook serif in soft, slightly see-through white
def text_obj(name, offset, extrude, bevel, res=8):
    cu = bpy.data.curves.new(name, 'FONT'); cu.body = "Merry Christmas"
    cu.font = bpy.data.fonts.load(FONT); cu.align_x = 'CENTER'; cu.align_y = 'CENTER'
    cu.extrude = extrude; cu.bevel_depth = bevel; cu.bevel_resolution = 3; cu.offset = offset; cu.resolution_u = res
    ob = bpy.data.objects.new(name, cu); COLL.objects.link(ob)
    for o in bpy.context.view_layer.objects:
        if o: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    bpy.ops.object.convert(target='MESH'); ob = bpy.context.view_layer.objects.active; ob.name = name
    return ob
txt = text_obj("MerryChristmas", 0.0, 0.05, 0.008, res=10)
V = np.array([v.co[:] for v in txt.data.vertices]); w = V[:, 0].max() - V[:, 0].min(); sc_ = 11.5 / w
TPOS = TGT + Vector((0, 0, 6.6)) + DIRC * 2.0
XF = (Matrix.Translation(TPOS) @ Matrix.Rotation(_a, 4, 'Z') @ Matrix.Rotation(math.pi / 2, 4, 'X') @ Matrix.Diagonal((sc_, sc_, sc_, 1)) @
      Matrix.Translation((-(V[:, 0].max() + V[:, 0].min()) / 2, -(V[:, 1].max() + V[:, 1].min()) / 2, 0)))
txt.data.transform(XF)
# soft white, slightly see-through lettering (Principled alpha -> glTF alphaMode BLEND)
letter_mat = mat("SoftWhiteLetters", "#F6F1E8", rough=0.5, emit="#A39E95", strength=3.0)
letter_mat.node_tree.nodes['Principled BSDF'].inputs['Alpha'].default_value = 0.82
for attr, val in (('surface_render_method', 'BLENDED'), ('blend_method', 'BLEND')):
    try: setattr(letter_mat, attr, val)
    except Exception: pass
txt.data.materials.clear(); txt.data.materials.append(letter_mat)
txt.data.polygons.foreach_set('use_smooth', [True] * len(txt.data.polygons))

# ------------------------------------------------------------------ warm point lights (exported as KHR_lights_punctual)
LIGHTS = []
def plight(name, loc, power, color=(1.0, 0.72, 0.38), radius=0.3):
    ld = bpy.data.lights.new(name, 'POINT'); ld.energy = power; ld.color = color; ld.shadow_soft_size = radius
    o = bpy.data.objects.new(name, ld); o.location = loc; COLL.objects.link(o); LIGHTS.append(o)
# warm golden pools of light spilling from the windows: cluster nearby windows, one point light ~0.9 m outside each cluster
cl_ = []
for (c_, n_, ar) in WINS:
    q = Vector((c_[0] + n_[0] * 0.9, c_[1] + n_[1] * 0.9, c_[2] - 0.35))
    for k in cl_:
        if (k[0] / k[1] - q).length < 2.8: k[0] += q; k[1] += 1; k[2] += ar; break
    else: cl_.append([q.copy(), 1, ar])
for i_, (qs, n_, ar) in enumerate(cl_):
    plight(f"Glow_Window{i_}", W(tuple(qs / n_)), min(120.0, 40.0 + 22.0 * ar), color=(1.0, 0.62, 0.25), radius=0.8)
for i_, lp_ in enumerate(LANTERNS): plight(f"Glow_Lantern{i_}", W(lp_), 70, color=(1.0, 0.58, 0.2), radius=0.3)
for i_, al_ in enumerate((1.6, 3.4)): plight(f"Glow_Path{i_}", W(fr_(al_, 0.0, 1.6)), 14, color=(1.0, 0.6, 0.22), radius=1.0)   # soft pools along the walk
log(f"warm lights: {len(cl_)} window pools, {len(LANTERNS)} lanterns, 2 path lights")
moon = bpy.data.lights.new("Moon", 'SUN'); moon.energy = 0.3; moon.color = (0.142, 0.335, 1.0); moon.angle = math.radians(4)   # cool twilight moonlight, hue of #1a2b4c
mo = bpy.data.objects.new("Moon", moon); COLL.objects.link(mo); LIGHTS.append(mo)
mo.rotation_euler = (-DIRC * 0.5 + PERP * 0.35 + Vector((0, 0, -0.8))).to_track_quat('-Z', 'Y').to_euler()

# ------------------------------------------------------------------ painterly finish: soft bevels, smooth shading, matte materials, pillowy snow
dg_ = bpy.context.evaluated_depsgraph_get
def bake_mods(ob):
    """apply every modifier by baking the evaluated mesh into the object (no modifiers left for the export)"""
    if not ob.modifiers: return
    ev = ob.evaluated_get(dg_()); me = bpy.data.meshes.new_from_object(ev)
    old = ob.data; ob.modifiers.clear(); ob.data = me; me.name = old.name; bpy.data.meshes.remove(old)
BEVEL = {"HouseWalls": (0.03, 2), "Trim": (0.012, 2), "Roofs": (0.025, 2), "Chimney": (0.02, 2), "ChimneyBricks": (0.008, 1),
         "Porches": (0.01, 2), "DeckPlanks": (0.006, 1), "WindowFrames": (0.008, 2), "Muntins": (0.004, 1), "Doors": (0.012, 2),
         "Bulkhead": (0.015, 2), "Sconces": (0.006, 1), "Lamps": (0.006, 1), "Curbs": (0.02, 2), "Clapboards": (0.003, 1)}
for name, (wd, sg) in BEVEL.items():
    ob = bpy.data.objects.get(name)
    if not ob: continue
    md = ob.modifiers.new("Bevel", 'BEVEL'); md.width = wd; md.segments = sg; md.limit_method = 'ANGLE'
    md.angle_limit = math.radians(30); md.use_clamp_overlap = True
    bake_mods(ob)
    me = ob.data
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:]); bm.to_mesh(me); bm.free()   # outward normals
    me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(35))    # rounded edges shade softly, flat faces stay flat
# roof and chimney snow: one level of subdivision rounds the overhangs like frosting, then a gentle large-scale wave
ctex = bpy.data.textures.new("SnowWaves", 'CLOUDS'); ctex.noise_scale = 1.4; ctex.noise_depth = 1
for name in ("RoofSnow", "ChimneySnow"):
    ob = bpy.data.objects.get(name)
    sd = ob.modifiers.new("Subdivision", 'SUBSURF'); sd.levels = 1; sd.render_levels = 1
    dp = ob.modifiers.new("Displace", 'DISPLACE'); dp.texture = ctex; dp.strength = 0.06; dp.mid_level = 0.5; dp.texture_coords = 'GLOBAL'
    bake_mods(ob); ob.data.shade_smooth()
# matte, painterly materials: everything that isn't a light source gets high roughness and low specular
for m_ in bpy.data.materials:
    if not m_.users or not m_.node_tree: continue
    b_ = m_.node_tree.nodes.get('Principled BSDF')
    if not b_ or m_.name in ('Ice', 'TwilightSky'): continue
    if b_.inputs['Emission Strength'].default_value > 0 and m_.name != 'GreenLattice': continue
    if m_.name == 'Snow': b_.inputs['Roughness'].default_value = 0.85
    else: b_.inputs['Roughness'].default_value = min(0.9, max(0.75, b_.inputs['Roughness'].default_value))
    if 'Specular IOR Level' in b_.inputs: b_.inputs['Specular IOR Level'].default_value = 0.25
    b_.inputs['Metallic'].default_value = 0.0
log("finish: bevelled", len(BEVEL), "objects, snow subdivided + displaced, matte materials")
# ------------------------------------------------------------------ audit, camera, render, export
SCENE_OBJS = [o for o in COLL.objects if o.type == 'MESH']
probs = []
for o in SCENE_OBJS:
    if o.modifiers: probs.append((o.name, 'modifiers'))
    if o.particle_systems: probs.append((o.name, 'particles'))
okn = {'BSDF_PRINCIPLED', 'OUTPUT_MATERIAL', 'TEX_IMAGE'}
for m in bpy.data.materials:
    if not m.users or not m.node_tree: continue
    bad = [n.type for n in m.node_tree.nodes if n.type not in okn]
    if bad: probs.append((m.name, bad))
    b = m.node_tree.nodes.get('Principled BSDF'); es = b.inputs['Emission Strength'].default_value
    if es > 0 and not 3.0 <= es <= 8.0: probs.append((m.name, f'emission {es}'))
log("export audit:", "clean - meshes only, no modifiers/particles, Principled BSDF + image textures only, emission 3-8" if not probs else probs)
log("objects:", len(SCENE_OBJS), "faces:", sum(len(o.data.polygons) for o in SCENE_OBJS))

sc = bpy.context.scene
cd = bpy.data.cameras.new("FrontCam"); cd.lens = 32; cd.clip_end = 500
cam = bpy.data.objects.new("FrontCam", cd); COLL.objects.link(cam); sc.camera = cam
TARGET = TGT.copy()
def place_cam(az_deg=AZ, el_deg=6.0, dist=25.0):
    a = math.radians(az_deg); e = math.radians(el_deg)
    cam.location = TARGET + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist
    cam.rotation_euler = (TARGET - cam.location).to_track_quat('-Z', 'Y').to_euler()
place_cam()
w = bpy.data.worlds.new("Night"); w.use_nodes = True
w.node_tree.nodes['Background'].inputs[0].default_value = srgb('#1a2b4c'); w.node_tree.nodes['Background'].inputs[1].default_value = 0.6   # deep twilight blue, soft ambient
sc.world = w
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "christmas-house.blend"))

nr = int(arg("--render", "0"))
if nr:
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = int(arg("--samples", "32")); sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 4
    rx, ry = [int(v) for v in arg("--res", "1500x1000").split("x")]
    sc.render.resolution_x, sc.render.resolution_y = rx, ry
    for vt in ('Khronos PBR Neutral', 'AgX'):
        try: sc.view_settings.view_transform = vt; break
        except Exception: pass
    # bloom-like glare for the preview (Three.js will use UnrealBloom)
    try:
        if hasattr(sc, 'compositing_node_group'):
            ng = bpy.data.node_groups.new("Bloom", 'CompositorNodeTree'); sc.compositing_node_group = ng
            ng.interface.new_socket("Image", in_out='OUTPUT', socket_type='NodeSocketColor')
            rl = ng.nodes.new('CompositorNodeRLayers'); go = ng.nodes.new('NodeGroupOutput'); gl_ = ng.nodes.new('CompositorNodeGlare')
            for k_, v_ in (('glare_type', 'FOG_GLOW'),):
                try: setattr(gl_, k_, v_)
                except Exception: pass
            for nm_, val_ in (('Threshold', 1.0), ('Size', 0.6), ('Strength', 0.8)):
                if nm_ in gl_.inputs:
                    try: gl_.inputs[nm_].default_value = val_
                    except Exception: pass
            if 'Type' in gl_.inputs:
                try: gl_.inputs['Type'].default_value = 'Fog Glow'
                except Exception: pass
            ng.links.new(rl.outputs['Image'], gl_.inputs['Image']); ng.links.new(gl_.outputs['Image'], go.inputs[0])
            raise StopIteration
        sc.use_nodes = True; nt = sc.node_tree
        rl = nt.nodes.get('Render Layers') or nt.nodes.new('CompositorNodeRLayers')
        comp = nt.nodes.get('Composite') or nt.nodes.new('CompositorNodeComposite')
        gl_ = nt.nodes.new('CompositorNodeGlare'); gl_.glare_type = 'FOG_GLOW'
        try: gl_.quality = 'HIGH'; gl_.threshold = 1.0; gl_.size = 8
        except Exception: pass
        nt.links.new(rl.outputs['Image'], gl_.inputs['Image']); nt.links.new(gl_.outputs['Image'], comp.inputs['Image'])
    except StopIteration: log("  preview glare on")
    except Exception as e: log("(no compositor glare:", e, ")")
    sc.render.image_settings.file_format = 'PNG'
    for dz in ([0] if nr == 1 else [0, -22, 22]):
        place_cam(AZ + dz); sc.render.filepath = os.path.join(OUT, f"preview_{dz:+d}.png" if dz else "preview.png")
        bpy.ops.render.render(write_still=True); log("rendered", sc.render.filepath)
    place_cam()

if "--export" in ARGS:
    for o in bpy.context.view_layer.objects:
        if o: o.select_set(False)
    for o in SCENE_OBJS + LIGHTS: o.select_set(True)
    path = os.path.join(OUT, "christmas-house.glb")
    for o in LIGHTS:   # Three.js (physically based, decay 2) needs ~1/5 of the Cycles wattage
        if o.data.type == 'POINT': o.data.energy *= 0.2
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True, export_yup=True,
                              export_cameras=False, export_lights=True, export_materials='EXPORT', export_image_format='AUTO',
                              export_import_convert_lighting_mode='COMPAT')
    log(f"exported {path} ({os.path.getsize(path) / 1e6:.1f} MB)")
print("DONE")
