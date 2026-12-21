# Tanitim videosu: TEK kesintisiz plan (Blender 4.2, Cycles OptiX, yazisiz, 1080x1920, 24 fps)
#   blender -b -noaudio -P video.py -- stills 40,200,470      (deneme kareleri, cikan kare no)
#   blender -b -noaudio -P video.py -- anim [bas son]         (kare kare, kaldigi yerden devam eder)
import bpy, bmesh, json, math, os, random, sys
import numpy as np
from mathutils import Vector, Matrix, Euler

KOK = os.path.dirname(os.path.abspath(__file__))
MON = f'{KOK}/cikti/montaj'
OLC = json.load(open(f'{MON}/olculer.json'))
W, H, h, z0, BZ, IX, IY = (OLC[k] for k in ('W', 'H', 'h', 'z0', 'BZ', 'IX', 'IY'))
NF = 384                        # cikan kare sayisi (16 sn, 24 fps)
ZAMAN = 839                     # zaman cizelgesinin uzunlugu (NF'e sikistirilir)
args = sys.argv[sys.argv.index('--') + 1:]
random.seed(4)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def link(o):
    sc.collection.objects.link(o); return o

# ---------------------------------------------------------------- malzemeler
def mat(name, color, rough=.5, metal=0., spec=.5, bump=0., bscale=300., emit=0., trans=0.):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*color, 1)
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    b.inputs['Specular IOR Level'].default_value = spec
    b.inputs['Transmission Weight'].default_value = trans
    if emit:
        b.inputs['Emission Color'].default_value = (*color, 1); b.inputs['Emission Strength'].default_value = emit
    if bump:
        tc = nt.nodes.new('ShaderNodeNewGeometry'); n = nt.nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = bscale; n.inputs['Detail'].default_value = 5
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump
        bp.inputs['Distance'].default_value = .0006
        nt.links.new(tc.outputs['Position'], n.inputs['Vector']); nt.links.new(n.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bp.outputs['Normal'], b.inputs['Normal'])
    return m

def baski(m, katman=True):
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    bv = nt.nodes.new('ShaderNodeBevel'); bv.samples = 6; bv.inputs['Radius'].default_value = .00045
    eski = b.inputs['Normal'].links[0].from_node if b.inputs['Normal'].links else None
    if eski:
        nt.links.new(bv.outputs['Normal'], eski.inputs['Normal'])
    else:
        nt.links.new(bv.outputs['Normal'], b.inputs['Normal'])
    if katman and eski:                                   # 0.4 mm araliklarla katman cizgisi
        tc = nt.nodes.new('ShaderNodeTexCoord'); w = nt.nodes.new('ShaderNodeTexWave')
        w.wave_type = 'BANDS'; w.bands_direction = 'Z'; w.inputs['Scale'].default_value = 1 / .4 * .314
        bp = nt.nodes.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = .25
        bp.inputs['Distance'].default_value = .00008
        nt.links.new(tc.outputs['Object'], w.inputs['Vector']); nt.links.new(w.outputs['Fac'], bp.inputs['Height'])
        nt.links.new(bv.outputs['Normal'], bp.inputs['Normal']); nt.links.new(bp.outputs['Normal'], eski.inputs['Normal'])

PLA = mat('pla_siyah', (.012, .012, .014), .46, spec=.35, bump=.12, bscale=1400)
PLA2 = mat('pla_siyah2', (.02, .02, .023), .4, spec=.35, bump=.12, bscale=1400)
BEYAZ = mat('pla_beyaz', (.78, .76, .72), .55, spec=.3, bump=.1, bscale=1400)
KABART = mat('pla_kabartma', (.006, .005, .005), .7, spec=.12)
PCB = mat('pcb', (.01, .08, .32), .35)
ALU = mat('alu', (.75, .76, .78), .32, 1.)
CELIK = mat('celik', (.45, .46, .48), .28, 1.)
PIRINC = mat('pirinc', (.8, .6, .2), .3, 1.)
PLASTIK = mat('yuva', (.008, .008, .009), .3)
SARF = mat('pil', (.015, .22, .09), .28)
KIRMIZI = mat('kablo_k', (.45, .008, .005), .35)
KARA = mat('kablo_s', (.005, .005, .005), .35)
CAM = mat('akrilik', (.97, .98, 1), .02, trans=1.)
CAM.node_tree.nodes['Principled BSDF'].inputs['IOR'].default_value = 1.49
LENS = mat('lens', (1, .86, .8), .05, trans=.92)
DIE = mat('die', (1, .03, .01), .4, emit=.0)
DUVAR = mat('duvar', (.74, .73, .70), .92, spec=.2, bump=.35, bscale=260)
AHSAP = mat('ahsap', (.17, .08, .033), .42)

for m_ in (PLA, PLA2, BEYAZ, KABART):
    baski(m_)

DUZ = mat('pla_duz', (.012, .012, .014), .46, spec=.35, bump=.12, bscale=1400)
DUZ_B = mat('beyaz_duz', (.7, .68, .64), .55, spec=.3, bump=.1, bscale=1400)

def wood(m):
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    g = nt.nodes.new('ShaderNodeNewGeometry'); mp = nt.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (4, 60, 60)
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 1; n.inputs['Detail'].default_value = 6
    r = nt.nodes.new('ShaderNodeValToRGB')
    r.color_ramp.elements[0].position = .35; r.color_ramp.elements[0].color = (.07, .03, .012, 1)
    r.color_ramp.elements[1].position = .68; r.color_ramp.elements[1].color = (.28, .14, .06, 1)
    nt.links.new(g.outputs['Position'], mp.inputs['Vector']); nt.links.new(mp.outputs[0], n.inputs['Vector'])
    nt.links.new(n.outputs['Fac'], r.inputs['Fac']); nt.links.new(r.outputs[0], b.inputs['Base Color'])
wood(AHSAP)

# ---------------------------------------------------------------- geometri
kutu = link(bpy.data.objects.new('kutu', None))        # yerel birim mm; z = duvardan disari
kutu.scale = (.001,) * 3

def mesh_obj(name, bm, m, parent=kutu, bevel=0.):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = link(bpy.data.objects.new(name, me)); me.materials.append(m); o.parent = parent
    if bevel:
        md = o.modifiers.new('pah', 'BEVEL'); md.width = bevel; md.segments = 3; md.limit_method = 'ANGLE'
    return o

def cube(name, x0, x1, y0, y1, z0_, z1, m, bevel=.3, parent=kutu):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0_), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0_ + z1) / 2), verts=bm.verts)
    return mesh_obj(name, bm, m, parent, bevel)

def cyl(name, p, r, length, m, axis='z', seg=48, r2=None, bevel=.2, parent=kutu):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=length)
    if axis != 'z':
        bmesh.ops.rotate(bm, matrix=Matrix.Rotation(math.pi / 2, 3, 'X' if axis == 'y' else 'Y'), verts=bm.verts)
    bmesh.ops.translate(bm, vec=p, verts=bm.verts)
    return mesh_obj(name, bm, m, parent, bevel)

def stl(path, m, name=None):
    bpy.ops.wm.stl_import(filepath=path)
    o = bpy.context.object; o.name = name or os.path.basename(path)[:-4]
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.001)
    bm.to_mesh(o.data); bm.free()
    o.data.materials.clear(); o.data.materials.append(m); o.parent = kutu
    return o

def wire(name, pts, m, r=.7):
    cu = bpy.data.curves.new(name, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 4
    s = cu.splines.new('BEZIER'); s.bezier_points.add(len(pts) - 1)
    for p, q in zip(s.bezier_points, pts):
        p.co = q; p.handle_left_type = p.handle_right_type = 'AUTO'
    cu.materials.append(m)
    o = link(bpy.data.objects.new(name, cu)); o.parent = kutu
    return o

Wd, SY, SZ, TPX, TPY, ASKI = (OLC[k] for k in ('Wd', 'anahtar_y', 'anahtar_z', 'usb_x', 'usb_y', 'askı_y'))
GAP = OLC['bosluk_boyu']

G = {}                                   # grup adi -> nesneler (birlikte hareket eder)
def grup(name, *objs):
    G.setdefault(name, []).extend(objs)

grup('kutu', stl(f'{MON}/kutu.stl', DUZ))
# Type-C soket karti (alt duvarda, soket disari)
x0, yb = TPX - 7.5, TPY
grup('usb', cube('usb_pcb', x0, x0 + 15, yb, yb + 15, 2, 3.4, PCB),
     cube('usb_soket', TPX - 4.5, TPX + 4.5, yb - 1.3, yb + 6, 3.4, 6.6, ALU, 1.2),
     cube('usb_ic', TPX - 3.1, TPX + 3.1, yb - 1.5, yb - .9, 4.5, 5.5, KARA, .2))
# yan duvardaki anahtar (KCD11)
X = Wd / 2
dugme = cube('sw_dugme', X + .8, X + 2.8, SY - 4.6, SY + 4.6, SZ - 3.2, SZ + 3.2, KIRMIZI, 1.0)
grup('anahtar', cube('sw_govde', X - 11, X, SY - 6.4, SY + 6.4, SZ - 4.2, SZ + 4.2, PLASTIK),
     cube('sw_flans', X, X + 1.2, SY - 7.4, SY + 7.4, SZ - 5, SZ + 5, PLASTIK, .5), dugme,
     cube('sw_u1', X - 15, X - 11, SY - 3.6, SY - 2.8, SZ - 1.5, SZ + 1.5, PIRINC, .1),
     cube('sw_u2', X - 15, X - 11, SY + 2.8, SY + 3.6, SZ - 1.5, SZ + 1.5, PIRINC, .1))

grup('plaka', stl(f'{MON}/resim_zemin.stl', DUZ_B), stl(f'{MON}/resim_kabartma.stl', KABART))
for sx, sy in OLC['screws']:
    grup('vida', cyl('m25', (sx, sy, z0 + .8), 2.4, 1.6, CELIK, bevel=.5),
         cube('m25_yarik', sx - 1.4, sx + 1.4, sy - .3, sy + .3, z0 + 1.45, z0 + 1.65, KARA, .05))
for n in ('sag', 'sol', 'ust', 'alt'):
    grup(n, stl(f'{MON}/{n}.stl', PLA))
grup('boru', stl(f'{MON}/led_borusu.stl', PLA2))
grup('baslik', stl(f'{MON}/led_basligi.stl', PLA2))
# ciplak 1W LED: govde (cap 8), onde mercek, bacaklar arkaya bukuk
bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=5, radius=2.85)
bmesh.ops.scale(bm, vec=(1, 1, 1.0), verts=bm.verts); bmesh.ops.translate(bm, vec=(0, 0, h + .3), verts=bm.verts)
lens = mesh_obj('led_mercek', bm, LENS); lens.visible_shadow = False
for p in lens.data.polygons:
    p.use_smooth = True
die = cube('led_die', -.7, .7, -.7, .7, h - .3, h + .1, DIE, .05); die.visible_shadow = False
grup('led', lens, die, cyl('led_govde', (0, 0, h + 1.3), 4.0, 2.4, PLASTIK, bevel=.3),
     cyl('led_taban', (0, 0, h + 2.6), 3.0, .3, ALU),
     cube('lehim1', -1.9, -.4, -5.0, -3.8, h + 1.0, h + 3.2, CELIK, .2),
     cube('lehim2', .4, 1.9, 3.8, 5.0, h + 1.0, h + 3.2, CELIK, .2))
# LED kablolari: yildiz pedinden seffaf borunun ve siyah borunun icinden kutuya
ust_ = h - GAP
for k, (m, d) in enumerate(((KIRMIZI, -1.), (KARA, 1.))):
    bacak = [(d * 1.0, -4.4, h + 3.0)] if k == 0 else [(.6, -4.0, h + 3.6), (.6, 0, h + 3.8), (1.0, 4.4, h + 3.0)]
    kb = wire(f'led_kablo{k}', [*bacak[::-1], (d * .45, -5.0, h + 1.2), (d * .45, -2.9, h - 3.5), (d * .8, -1.0, ust_ - 2),
                               (d * .8, 0, ust_ - 9), (d * .8, 0, z0 + 8), (d * .8, 0, BZ - 3), (d * 10, -18, 8)], m, .6)
    kb.visible_shadow = False
    grup('kablo', kb)
grup('ic_kablo',
     wire('k3', [(TPX - 3, TPY + 13, 3.6), (0, -55, 7), (28, -48, 10), (X - 15, SY - 3, SZ)], KIRMIZI, .8),
     wire('k4', [(X - 15, SY + 3, SZ), (26, -18, 10), (20, -16, 9)], KIRMIZI, .8),
     wire('k2', [(TPX + 3, TPY + 13, 3.6), (-8, -40, 10), (0, -12, 12)], KARA, .8))
grup('direnc', cyl('r_govde', (20, -10, 9), 2.4, 11, mat('direnc', (.45, .3, .16), .5), 'y', bevel=.8),
     *[cyl(f'r_h{i}', (20, -13 + i * 2.2, 9), 2.45, .8, m, 'y') for i, m in enumerate((PCB, CELIK, PIRINC, PIRINC))])

# tek duvar vidasi (kutunun arkasindaki aski deligine)
vida = link(bpy.data.objects.new('duvar_vida', None)); vida.scale = (.001,) * 3
for o in (cyl('v_govde', (0, 0, -6), 1.75, 18, CELIK, parent=vida),
          cyl('v_bas', (0, 0, 3.8), 3.5, 1.8, CELIK, r2=2.6, bevel=.5, parent=vida),
          cube('v_y1', -2.2, 2.2, -.45, .45, 4.45, 4.85, KARA, .05, vida),
          cube('v_y2', -.45, .45, -2.2, 2.2, 4.45, 4.85, KARA, .05, vida)):
    o.parent = vida
vy = ASKI + 8

# ---------------------------------------------------------------- mekan (dunya: metre, duvar y=0)
def wcube(name, x0, x1, y0, y1, za, zb, m, bevel=.004):
    return cube(name, x0, x1, y0, y1, za, zb, m, bevel, parent=None)

oda = [wcube('duvar', -2, 2, 0, .1, -1.6, 1.6, DUVAR, 0),
       wcube('zemin', -2, 2, -3, 0, -1.32, -1.3, AHSAP),
       wcube('supurgelik', -2, 2, -.015, 0, -1.3, -1.2, BEYAZ),
       wcube('konsol', -.62, .62, -.30, -.012, -.60, -.555, AHSAP),
       wcube('ayak1', -.58, -.55, -.27, -.04, -1.3, -.6, PLA2), wcube('ayak2', .55, .58, -.27, -.04, -1.3, -.6, PLA2)]
z = -.555
for i, (c, t) in enumerate((((.28, .05, .03), .032), ((.04, .07, .1), .026), ((.5, .45, .35), .022))):
    off = random.uniform(-.012, .012)
    oda.append(wcube(f'kitap{i}', .27 + off, .50 + off, -.23, -.06, z, z + t, mat(f'kitap{i}', c, .6), .002)); z += t
vazo = mat('seramik', (.55, .52, .47), .25)
oda += [cyl('vazo', (-.42, -.15, -.482), .045, .145, vazo, r2=.028, bevel=.01, parent=None),
        cyl('vazo_agiz', (-.42, -.15, -.40), .028, .022, vazo, r2=.033, bevel=.004, parent=None)]
for i in range(9):
    a_ = random.uniform(-.6, .6); b_ = random.uniform(-.35, .35); L = random.uniform(.12, .24)
    top = (-.42 + math.sin(a_) * L, -.15 + math.sin(b_) * L, -.39 + math.cos(a_) * L)
    cu = bpy.data.curves.new(f'dal{i}', 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = .0013
    s = cu.splines.new('BEZIER'); s.bezier_points.add(1)
    for p, q in zip(s.bezier_points, ((-.42, -.15, -.40), top)):
        p.co = q; p.handle_left_type = p.handle_right_type = 'AUTO'
    cu.materials.append(mat(f'sap{i}', (.12, .09, .05), .8)); oda.append(link(bpy.data.objects.new(f'dal{i}', cu)))
    bud = cyl(f'basak{i}', (0, 0, 0), .009, .045, mat(f'basak{i}', (.55, .42, .24), .9), r2=.001, parent=None)
    bud.location = top; bud.rotation_euler = (-b_, a_, 0); oda.append(bud)

# ---------------------------------------------------------------- isiklar ve kamera
def area(name, loc, target, power, size, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, 'AREA'); l.size = size; l.energy = power; l.color = color
    o = link(bpy.data.objects.new(name, l)); o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return o

ISIK = [(area('o_pencere', (-1.7, -1.3, .8), (0, -.2, -.1), 1, 1.0, (1, .93, .84)), 24),
        (area('o_tavan', (.6, -1.4, 1.5), (0, -.3, -.2), 1, 1.4, (.9, .93, 1)), 9),
        (area('o_anahtar', (-.55, -1.0, .35), (0, -.4, 0), 1, .3, (1, .96, .9)), 4.5),
        (area('o_kenar', (.5, -.12, .35), (0, -.4, 0), 1, .15, (.8, .86, 1)), 2.5)]
gece = area('gece', (-1.5, -1.8, .9), (0, 0, -.45), .55, 1.5, (.55, .65, 1))
led = bpy.data.lights.new('led', 'AREA'); led.shape = 'DISK'; led.size = .002; led.color = (1, .016, .008)
ledo = link(bpy.data.objects.new('led', led))

cam = bpy.data.cameras.new('cam'); camo = link(bpy.data.objects.new('cam', cam)); sc.camera = camo
cam.sensor_fit = 'VERTICAL'; cam.sensor_height = 36; cam.dof.use_dof = True
sc.world = bpy.data.worlds.new('w'); sc.world.use_nodes = True
bg = sc.world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = (.012, .013, .017, 1)

# ---------------------------------------------------------------- zaman cizelgesi (tek plan)
def ease(f, a, b):
    t = min(1, max(0, (f - a) / (b - a))); return t * t * (3 - 2 * t)

def egri(keys, f):
    """[(kare, degerler...)] uzerinden asimsiz, kesintisiz (monoton Hermite) gecis"""
    k = np.array(keys, float); t, v = k[:, 0], k[:, 1:]
    d = np.diff(v, axis=0) / np.diff(t)[:, None]
    m = np.zeros_like(v)
    a, b = d[:-1], d[1:]
    m[1:-1] = np.where(a * b > 0, 2 * a * b / np.where(a + b == 0, 1, a + b), 0)
    i = int(np.clip(np.searchsorted(t, f, 'right') - 1, 0, len(t) - 2))
    H = t[i + 1] - t[i]; u = min(1, max(0, (f - t[i]) / H))
    return ((2 * u**3 - 3 * u**2 + 1) * v[i] + (u**3 - 2 * u**2 + u) * H * m[i]
            + (-2 * u**3 + 3 * u**2) * v[i + 1] + (u**3 - u**2) * H * m[i + 1])

P0 = (0, -.40, 0)
DUV = (0, -h / 2000, 0)                       # asili duran kutunun merkezi
# kare, merkez x y z, egim (90 = dik), donus
KUTU = [(0, *P0, 90, -35), (100, *P0, 90, 22), (152, 0, -.40, -.17, 0, -34), (322, 0, -.40, -.17, 0, -14),
        (362, *P0, 90, 156), (450, *P0, 90, 168), (484, *P0, 90, 286), (542, *P0, 90, 308),
        (604, 0, DUV[1] - .21, .028, 90, 360), (642, DUV[0], DUV[1], .008, 90, 360), (660, *DUV, 90, 360),
        (840, *DUV, 90, 360)]
# kare, hedef x y z, azimut (0 = tam onden), yukselis, uzaklik, odak uzakligi mm, diyafram
KAMERA = [(0, 0, -.40, -.004, 0, 17, .68, 85, 5.6), (100, 0, -.40, -.004, 0, 11, .62, 85, 5.6),
          (155, 0, -.40, .008, 0, 23, 1.62, 85, 11), (265, 0, -.40, .0, 0, 25, 1.55, 85, 11),
          (325, 0, -.40, -.112, 0, 33, .74, 85, 8), (364, 0, -.40, 0, 0, 14, .70, 85, 8),
          (450, 0, -.40, 0, 0, 12, .68, 85, 8), (488, .004, -.415, -.004, 4, 24, .66, 85, 5.6),
          (542, .004, -.415, -.004, 4, 15, .60, 85, 5.6), (596, 0, -.16, -.004, 50, 14, 1.12, 85, 8),
          (662, 0, -.06, -.012, 30, 8, 1.05, 80, 8), (712, 0, -.05, -.014, 22, 8, 1.0, 76, 8),
          (800, 0, 0, -.07, 0, 0, 2.20, 70, 16), (840, 0, 0, -.072, -6, 1, 2.30, 70, 16)]
# grup -> (ayrik konum kaymasi mm, yerine oturma araligi)
PATLA = {'usb': ((-55, -20, 55), 160, 182), 'anahtar': ((60, -25, 45), 168, 190), 'direnc': ((55, 0, 70), 176, 196),
         'ic_kablo': ((0, 0, 90), 190, 208), 'plaka': ((0, 0, 165), 214, 238),
         'vida': ((0, 0, 215), 238, 254), 'sag': ((68, 0, 170), 248, 272), 'sol': ((-68, 0, 170), 253, 277),
         'ust': ((0, 60, 170), 258, 282), 'alt': ((0, -60, 170), 263, 287), 'boru': ((0, 0, 215), 280, 298),
         'kablo': ((0, 0, 240), 292, 312), 'led': ((0, 0, 245), 296, 314),
         'baslik': ((0, 0, 268), 304, 320)}

def kare(f):
    for objs in G.values():
        for o in objs:
            o.location = (0, 0, 0); o.hide_render = False
    # parcalar once ayrilir, sonra sirayla yerine oturur
    for name, (off, a_, b_) in PATLA.items():
        k = ease(f, 108, 152) * (1 - ease(f, a_, b_))
        for o in G[name]:
            o.location = Vector(off) * k
    for name in ('kablo', 'ic_kablo'):
        for o in G[name]:
            o.hide_render = 105 < f < PATLA[name][1]
    # anahtara basilir
    bas = ease(f, 492, 497) * (1 - ease(f, 536, 541)) + ease(f, 708, 712)
    dugme.location = (-.9 * bas, 0, 0)

    cx, cy, cz, egim, donus = egri(KUTU, f)
    R = Euler((math.radians(egim), 0, math.radians(donus))).to_matrix()
    kutu.rotation_euler = (math.radians(egim), 0, math.radians(donus))
    kutu.location = Vector((cx, cy, cz)) - R @ Vector((0, 0, h * .0005))

    tx, ty, tz, az, el, dist, lens_, fstop = egri(KAMERA, f)
    a_, e = math.radians(az), math.radians(el)
    tgt = Vector((tx, ty, tz))
    pos = tgt + Vector((math.sin(a_) * math.cos(e), -math.cos(a_) * math.cos(e), math.sin(e))) * dist
    camo.location = pos
    camo.rotation_euler = (tgt - pos).to_track_quat('-Z', 'Y').to_euler()
    cam.lens = lens_
    cam.dof.focus_distance = (tgt - pos).length
    cam.dof.aperture_fstop = fstop

    s = ease(f, 548, 584)                                     # duvar vidasi gelir ve vidalanir
    vida.location = (0, -(1 - s) * .12, vy * .001)
    vida.rotation_euler = (math.pi / 2, 0, 0)
    for o in vida.children:
        o.hide_render = f < 548
        o.rotation_euler = (0, 0, s * 25)

    dim = ease(f, 664, 704)
    for l, p in ISIK:
        l.data.energy = p * (1 - dim) + 1e-4
    gece.hide_render = f < 664
    onizle = .05 * ease(f, 496, 506) * (1 - ease(f, 536, 544))
    son = 0 if f < 712 else (1 if f > 722 else (.7, .1, .9, .35, 1)[min(4, int((f - 712) // 2))])
    guc = onizle + son
    led.energy = 1.6 * guc
    ledo.hide_render = guc <= 0
    ledo.location = kutu.location + R @ (Vector((0, 0, h - .2)) * .001)
    ledo.rotation_euler = R.to_euler()
    DIE.node_tree.nodes['Principled BSDF'].inputs['Emission Strength'].default_value = 500 * onizle + 60 * son

sc.render.engine = 'CYCLES'
pr = bpy.context.preferences.addons['cycles'].preferences; pr.compute_device_type = 'OPTIX'; pr.get_devices()
for d in pr.devices:
    d.use = d.type == 'OPTIX'
sc.cycles.device = 'GPU'; sc.cycles.samples = int(os.environ.get('ORNEK', 64)); sc.cycles.use_denoising = True
sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = float(os.environ.get('ESIK', .04))
sc.cycles.denoiser = 'OPTIX'; sc.cycles.max_bounces = 12
sc.render.use_persistent_data = True
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
sc.view_settings.view_transform = 'Standard'
sc.render.image_settings.file_format = 'PNG'

def render(i, path):
    kare(i * ZAMAN / (NF - 1)); bpy.context.view_layer.update(); sc.render.filepath = path
    bpy.ops.render.render(write_still=True)

if args[0] == 'stills':
    sc.render.resolution_percentage = int(os.environ.get('YUZDE', 50))
    for f in map(int, args[1].split(',')):
        render(f, f'{KOK}/video/deneme/{f:04d}.png')
else:
    a_, b_ = (int(args[1]), int(args[2])) if len(args) > 2 else (0, NF)
    for f in range(a_, b_):
        p = f'{KOK}/video/kare/{f:04d}.png'
        if not os.path.exists(p):
            render(f, p + '.tmp.png'); os.replace(p + '.tmp.png', p)
