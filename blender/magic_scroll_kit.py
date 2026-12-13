"""MAGIC_SCROLL_KIT -- stylized collectible scrolls, Blender 4.2+/5.x.
Run in Blender Text Editor. Only tagged generated data is rebuilt.
Units: meters; body ~0.40m high; front -Y; centered collectible pivot.
main() returns 20 Empty roots; export a root and its mesh children.
The showcase uses linked mesh copies in its own scene, never the originals.
"""
import math
import random
from pathlib import Path
import bpy
import bmesh
from mathutils import Vector

TAG = 'magic_scroll_generator'
OWNER = 'magic_scroll_kit_v1'
CATEGORIES = ('FIRE','ICE','ARCANE','EARTH','NATURE','SHADOW','WIND','LIGHTNING','UTILITY')
SPECS = [
 ('Fireball','FIRE','fire','flame'), ('IceSpike','ICE','ice','spike'),
 ('ArcaneShield','ARCANE','arcane','shield'), ('EarthWall','EARTH','earth','wall'),
 ('EntanglingRoots','NATURE','nature','root'), ('Blink','UTILITY','blink','spiral'),
 ('ShadowBolt','SHADOW','shadow','bolt'), ('ChainLightning','LIGHTNING','lightning','lightning'),
 ('WindGust','WIND','wind','wind'), ('ExplosiveRune','FIRE','fire','explosion'),
 ('FrozenGround','ICE','ice','snow'), ('StonePillar','EARTH','stone','pillar'),
 ('ShadowWell','SHADOW','shadow','vortex'), ('FlameStep','FIRE','fire','step'),
 ('WildSeed','NATURE','nature','seed'), ('IcePrison','ICE','ice','snow'),
 ('ArcaneOrb','ARCANE','arcane','orb'), ('LinkedPortal','UTILITY','blink','portal'),
 ('ElementalMark','UTILITY','mark','mark'), ('Telekinesis','EARTH','earth','lift')]
COLORS = {
 'paper':(0.78,0.53,0.28),'paper_light':(0.95,0.74,0.43),
 'paper_shade':(0.51,0.28,0.105),'wood':(0.34,0.15,0.045),
 'burn':(0.16,0.045,0.024),'fire':(0.88,0.045,0.008),
 'fire_light':(1.0,0.42,0.012),'ice':(0.02,0.32,0.85),
 'ice_light':(0.12,0.81,1.0),'arcane':(0.38,0.035,0.78),
 'arcane_light':(0.78,0.22,1.0),'earth':(0.33,0.21,0.085),
 'earth_light':(0.57,0.39,0.17),'stone':(0.29,0.25,0.21),
 'stone_light':(0.55,0.47,0.36),'nature':(0.15,0.32,0.025),
 'nature_light':(0.44,0.67,0.07),'blink':(0.16,0.065,0.85),
 'blink_light':(0.40,0.40,1.0),'shadow':(0.12,0.014,0.21),
 'shadow_light':(0.40,0.035,0.60),'lightning':(0.96,0.55,0.018),
 'lightning_light':(1.0,0.89,0.18),'wind':(0.055,0.49,0.50),
 'wind_light':(0.35,0.90,0.88),'mark':(0.41,0.13,0.30),
 'mark_light':(0.77,0.37,0.57),'backdrop':(0.016,0.023,0.037),
 'label':(0.78,0.75,0.65),'gold':(0.80,0.43,0.10)}


# Shared tinted parchment keeps school color readable without painted textures.
for school,weight in {'fire':.10,'ice':.16,'arcane':.23,'earth':.035,
                      'stone':.04,'nature':.08,'blink':.19,'shadow':.46,
                      'lightning':.08,'wind':.13,'mark':.14}.items():
    COLORS['sheet_'+school]=tuple(a*(1-weight)+b*weight
                                for a,b in zip(COLORS['paper_light'],COLORS[school]))


def owned(block):
    return block.get(TAG) == OWNER


def mark(block):
    block[TAG] = OWNER
    return block


def collection(name, parent=None):
    block = bpy.data.collections.get(name)
    if block and not owned(block):
        raise RuntimeError('Collection name occupied by user data: ' + name)
    if block is None:
        block = mark(bpy.data.collections.new(name))
    if parent and block not in tuple(parent.children):
        parent.children.link(block)
    return block


def cleanup():
    # Preflight EVERYTHING before deletion; preserve outside data and user edits.
    objects = {o for o in bpy.data.objects if owned(o)}
    for obj in objects:
        if any(not owned(c) for c in obj.users_collection):
            raise RuntimeError('Generated object shared outside kit: ' + obj.name)
        if any(child not in objects for child in obj.children):
            raise RuntimeError('User child on generated root: ' + obj.name)
        if obj.parent and obj.parent not in objects:
            raise RuntimeError('Generated object parented outside kit: ' + obj.name)
    for c in bpy.data.collections:
        if owned(c) and (any(not owned(o) for o in c.objects) or
                         any(not owned(child) for child in c.children)):
            raise RuntimeError('User data in generated collection: ' + c.name)
    for obj in list(objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for blocks in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
        for block in list(blocks):
            if owned(block) and block.users == 0:
                blocks.remove(block)


def palette():
    result = {}
    for key, rgb in COLORS.items():
        name = 'MSK_' + key
        mat = bpy.data.materials.get(name)
        if mat and not owned(mat):
            raise RuntimeError('Material name occupied: ' + name)
        if mat is None:
            mat = mark(bpy.data.materials.new(name))
            mat.diffuse_color = (*rgb,1)
            mat.use_nodes = True
            node = mat.node_tree.nodes.get('Principled BSDF')
            node.inputs['Base Color'].default_value = (*rgb,1)
            node.inputs['Roughness'].default_value = 0.8
            if key.endswith('_light') and not key.startswith(('paper','earth','stone','nature')):
                node.inputs['Emission Color'].default_value = (*rgb,1)
                node.inputs['Emission Strength'].default_value = 0.28
        result[key] = mat
    return result


class Geometry:
    """Small closed low-poly primitives batched into exportable meshes."""
    def __init__(self):
        self.verts, self.faces, self.ids, self.keys = [], [], [], []

    def face(self, points, color):
        if color not in self.keys:
            self.keys.append(color)
        start = len(self.verts)
        self.verts.extend(tuple(p) for p in points)
        self.faces.append(tuple(range(start, len(self.verts))))
        self.ids.append(self.keys.index(color))

    def prism(self, outline, color, front=-0.08, depth=0.008):
        a = [(x,front,z) for x,z in outline]
        b = [(x,front+depth,z) for x,z in outline]
        self.face(a, color)
        self.face(b[::-1], color)
        for i in range(len(a)):
            j = (i+1)%len(a)
            self.face([a[i],b[i],b[j],a[j]], color)

    def tube(self, points, radius, color, sides=5, radii=None):
        points = list(map(Vector,points))
        rings = []
        closed = (points[0]-points[-1]).length < 1e-8
        for i,p in enumerate(points):
            tangent = points[min(i+1,len(points)-1)] - points[max(0,i-1)]
            if closed and i in (0,len(points)-1):
                tangent = points[1]-points[-2]
            tangent.normalize()
            axis = Vector((0,1,0)) if abs(tangent.y)<0.9 else Vector((1,0,0))
            u = tangent.cross(axis).normalized()
            v = tangent.cross(u).normalized()
            r = radii[i] if radii else radius
            rings.append([p+r*(math.cos(j*2*math.pi/sides)*u+
                               math.sin(j*2*math.pi/sides)*v) for j in range(sides)])
        if not closed:
            self.face(rings[0][::-1],color)
            self.face(rings[-1],color)
        for a,b in zip(rings,rings[1:]):
            for j in range(sides):
                k=(j+1)%sides
                self.face([a[j],a[k],b[k],b[j]],color)

    def line(self, coords, color, radius=0.006, y=-0.079):
        self.tube([(x,y,z) for x,z in coords],radius,color)

    def ring(self, x,z,r,color,y=-0.08,segments=16,ratio=1.0):
        self.line([(x+r*math.cos(i*2*math.pi/segments),
                    z+r*ratio*math.sin(i*2*math.pi/segments))
                   for i in range(segments+1)],color,y=y)

    def crystal(self, base, tip, radius, color, sides=5):
        base,tip=Vector(base),Vector(tip)
        axis=(tip-base).normalized()
        u=axis.cross(Vector((0,1,0))).normalized()
        if u.length<0.1:
            u=axis.cross(Vector((1,0,0))).normalized()
        v=axis.cross(u).normalized()
        middle=base+(tip-base)*0.56
        ring=[middle+radius*(math.cos(i*2*math.pi/sides)*u+
                            math.sin(i*2*math.pi/sides)*v) for i in range(sides)]
        for i in range(sides):
            j=(i+1)%sides
            self.face([base,ring[j],ring[i]], color)
            self.face([ring[i],ring[j],tip], color+'_light' if i%2 else color)

    def rock(self, center, radius, color, seed=0):
        rng=random.Random(seed)
        c=Vector(center)
        ring=[c+Vector((math.cos(i*math.pi/3)*radius*rng.uniform(.8,1.15),
                         math.sin(i*math.pi/3)*radius*rng.uniform(.65,1.0),
                         rng.uniform(-.22,.22)*radius)) for i in range(6)]
        top=c+Vector((radius*.17,0,radius*.95))
        low=c-Vector((radius*.12,0,radius*.8))
        for i in range(6):
            j=(i+1)%6
            self.face([ring[i],ring[j],top],color+'_light' if i%3==0 else color)
            self.face([ring[j],ring[i],low],color)

    def leaf(self, start, tip, width, color='nature'):
        a,b=Vector(start),Vector(tip)
        mid=(a+b)*.5
        side=(b-a).cross(Vector((0,1,0))).normalized()*width
        crest=mid+Vector((0,-width*.35,0))
        left,right=mid+side,mid-side
        for p,q in ((a,left),(left,b),(b,right),(right,a)):
            self.face([p,q,crest],color+'_light')
            self.face([q,p,mid+Vector((0,width*.2,0))],color)

    def finish(self, name, root, coll, materials):
        mesh=mark(bpy.data.meshes.new(name+'_Mesh'))
        mesh.from_pydata(self.verts,[],self.faces)
        for key in self.keys:
            mesh.materials.append(materials[key])
        for face,index in zip(mesh.polygons,self.ids):
            face.material_index=index
        bm=bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=0.0000001)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj=mark(bpy.data.objects.new(name,mesh))
        coll.objects.link(obj)
        obj.parent=root
        return obj


def paper_surface(z):
    return -.015 - .022*(z/.17)**2


def scroll_base(seed=0, school='earth', variant=0):
    """Reusable solid wavy sheet and hollow faceted upper/lower rolls."""
    g=Geometry()
    rng=random.Random(seed)
    rows=[]
    width=.133+(variant%3-1)*.005
    for i in range(9):
        z=-.173+i*.346/8
        bend=paper_surface(z)
        left=-width+rng.uniform(-.007,.005)
        right=width+rng.uniform(-.005,.007)
        if variant in (0,9,13) and i in (2,6):
            left+=.016
        rows.append([(left,bend,z),(0,bend-.004,z),(right,bend,z)])
    for a,b in zip(rows,rows[1:]):
        for j in range(2):
            g.face([a[j],a[j+1],b[j+1],b[j]],'sheet_'+school if 'sheet_'+school in COLORS else 'paper_light')
            g.face([(p[0],p[1]+.009,p[2]) for p in [b[j],b[j+1],a[j+1],a[j]]],'paper')
        for j in (0,2):
            p,q=a[j],b[j]
            g.face([p,q,(q[0],q[1]+.009,q[2]),(p[0],p[1]+.009,p[2])],'paper_shade')
    for row in (rows[0],rows[-1]):
        for p,q in zip(row,row[1:]):
            g.face([p,q,(q[0],q[1]+.009,q[2]),(p[0],p[1]+.009,p[2])],'paper')
    # Rolls: open annular ends, readable dark hollow and raised spiral lip.
    for zc in (-.174,.174):
        n=14
        def point(x,r,i):
            theta=i*2*math.pi/n
            return (x,-.006+r*math.cos(theta),zc+r*math.sin(theta))
        for i in range(n):
            j=(i+1)%n
            g.face([point(-.164,.047,i),point(.164,.047,i),
                    point(.164,.047,j),point(-.164,.047,j)],
                   'paper_light' if i%4 else 'paper')
            g.face([point(-.164,.016,j),point(.164,.016,j),
                    point(.164,.016,i),point(-.164,.016,i)],'paper_shade')
            for x in (-.164,.164):
                g.face([point(x,.016,i),point(x,.016,j),
                        point(x,.047,j),point(x,.047,i)],'paper')
        for x in (-.165,.165):
            spiral=[]
            for i in range(30):
                theta=i*math.pi*3.2/29
                r=.039-i*.024/29
                spiral.append((x,-.006+r*math.cos(theta),zc+r*math.sin(theta)))
            g.tube(spiral,.0024,'paper_shade',sides=4)
    # Bottom school band wrapped around the roll; geometric split ribbon.
    center=.035+(variant%3-1)*.015
    for i in range(14):
        a=i*math.pi*2/14
        b=(i+1)*math.pi*2/14
        def band(x,r,t):
            return (x,-.006+r*math.cos(t),-.174+r*math.sin(t))
        for r in (.049,.052):
            g.face([band(center-.019,r,a),band(center+.019,r,a),
                    band(center+.019,r,b),band(center-.019,r,b)],school)
        for x in (center-.019,center+.019):
            g.face([band(x,.049,a),band(x,.049,b),band(x,.052,b),band(x,.052,a)],school)
    g.prism([(center-.018,-.19),(center+.018,-.19),(center+.03,-.26),
             (center+.008,-.244),(center-.008,-.263)],school,front=-.045,depth=.005)
    return g


def flame(g,x,z,size=.07,direction=0):
    outline=[(-.35,-.4),(-.55,-.05),(-.35,.35),(-.16,.09),
             (.08,.85),(.47,1.10),(.32,.42),(.47,.13),(.32,-.3),(0,-.46)]
    cs,sn=math.cos(direction),math.sin(direction)
    points=[(x+size*(a*cs-b*sn),z+size*(a*sn+b*cs)) for a,b in outline]
    g.prism(points,'fire',front=-.083,depth=.018)
    g.prism([(x-size*.13,z-size*.2),(x+size*.19,z-size*.16),
             (x+size*.12,z+size*.36),(x-size*.08,z+size*.15)],
             'fire_light',front=-.088,depth=.004)


def spiral(g,color,r=.07,y=-.085,turns=1.7,reverse=False):
    path=[]
    for i in range(35):
        t=i/34
        a=t*2*math.pi*turns*(-1 if reverse else 1)
        radius=.008+r*t
        path.append((radius*math.cos(a),y,radius*math.sin(a)))
    g.tube(path,.006,color,sides=5)


def rune(kind,school):
    g=Geometry()
    c=school
    if kind in ('flame','step'):
        flame(g,0,-.015,.105,-.7 if kind=='step' else 0)
    elif kind=='spike':
        for x,tip in ((-.035,.03),(0,.10),(.035,.03)):
            g.prism([(x-.014,-.06),(x-.018,tip-.02),(x,tip),
                     (x+.018,tip-.02),(x+.012,-.04)],c)
            g.line([(x,-.05),(x,tip-.015)],'ice_light',.0028,y=-.084)
    elif kind=='shield':
        shape=[(-.070,.055),(0,.09),(.070,.055),(.055,-.035),(0,-.092),(-.055,-.035),(-.070,.055)]
        g.line(shape,c,.009)
        g.line([(x*.62,z*.62) for x,z in shape],c+'_light',.0055)
        g.line([(0,.043),(0,-.048)],c,.008)
    elif kind in ('wall','pillar'):
        if kind=='wall':
            outlines=[(-.043,-.029,.033),(.028,-.027,.03),(0,.034,.038)]
            for x,z,r in outlines:
                g.prism([(x-r,z-r*.5),(x-r*.8,z+r*.5),(x,z+r),
                         (x+r,z+r*.3),(x+r*.7,z-r*.7)],c)
        else:
            g.prism([(-.05,-.075),(.05,-.075),(.038,.045),(.015,.09),(-.021,.07),(-.033,.027)],c)
            g.line([(-.006,-.058),(-.008,.025),(.008,.06)],c+'_light',.0038,y=-.085)
    elif kind=='root':
        g.line([(0,-.085),(0,.055),(-.028,.085)],c,.009)
        for s in (-1,1):
            g.line([(0,-.025),(s*.055,.014),(s*.07,.052)],c,.007)
            g.line([(0,-.055),(s*.034,-.065),(s*.06,-.093)],c,.005)
        g.ring(0,.014,.035,c+'_light',segments=6)
    elif kind in ('spiral','vortex'):
        spiral(g,c,r=.071,reverse=kind=='vortex')
        if kind=='vortex':
            g.rock((0,-.09,0),.018,'shadow',13)
    elif kind in ('bolt','lightning'):
        points=([(-.008,.10),(-.058,.012),(-.022,.003),(-.04,-.10),
                 (.064,.018),(.018,.009),(.051,.10)] if kind=='lightning' else
                [(0,.10),(-.05,.01),(-.018,-.014),(0,-.10),
                 (.018,-.014),(.05,.01)])
        g.prism(points,c)
        if kind=='bolt':
            g.prism([(0,.048),(-.011,.005),(0,-.028),(.014,.009)],c+'_light',front=-.09)
    elif kind=='wind':
        spiral(g,c,r=.048,turns=1.1)
        g.line([(-.087,.04),(-.037,.055),(.029,.085),(.071,.073)],c,.007)
        g.line([(-.095,-.016),(-.04,-.016),(-.01,.015)],c,.007)
        g.line([(-.068,-.055),(-.025,-.073),(.035,-.053),(.07,-.03)],c,.007)
    elif kind=='explosion':
        pts=[]
        for i in range(12):
            a=i*2*math.pi/12
            r=.083 if i%2==0 else .045
            pts.append((r*math.cos(a),r*math.sin(a)))
        g.line(pts+[pts[0]],c,.007)
        g.prism([(0,.034),(.025,0),(0,-.033),(-.025,0)],c)
    elif kind=='snow':
        for i in range(6):
            a=i*math.pi/3
            u=Vector((math.cos(a),math.sin(a)))
            v=Vector((-u.y,u.x))
            g.line([(0,0),tuple(u*.082)],c,.0065)
            for side in (-1,1):
                g.line([tuple(u*.05),tuple(u*.07+v*.023*side)],c,.0045)
        g.rock((0,-.088,0),.015,'ice',3)
    elif kind=='seed':
        g.ring(-.008,-.035,.025,c,segments=10,ratio=1.3)
        g.line([(0,-.019),(.012,.013),(.009,.061)],c,.006)
        g.leaf((.008,-.085,.034),(.059,-.085,.076),.017)
        g.leaf((.01,-.085,.02),(-.056,-.085,.065),.018)
    elif kind=='orb':
        g.ring(0,0,.076,c)
        g.ring(0,0,.049,c+'_light',segments=14)
        g.rock((0,-.10,0),.032,'arcane',9)
    elif kind=='portal':
        g.ring(-.036,.005,.037,c,ratio=1.8)
        g.ring(.038,-.005,.037,c+'_light',ratio=1.8)
        g.line([(-.034,-.005),(.035,.012)],c,.007,y=-.095)
    elif kind=='mark':
        g.ring(0,0,.047,c,segments=12)
        for i in range(8):
            a=i*math.pi/4
            u=Vector((math.cos(a),math.sin(a)))
            v=Vector((-u.y,u.x))
            g.prism([tuple(u*.046-v*.014),tuple(u*.078),tuple(u*.046+v*.014)],c)
        g.rock((0,-.084,0),.015,'mark',0)
    elif kind=='lift':
        for s in (-1,1):
            g.line([(s*.038,.059),(s*.06,.026),(s*.043,-.03),(s*.02,-.055)],c,.010)
        g.line([(-.04,-.081),(0,-.066),(.04,-.081)],c,.007)
        g.rock((0,-.09,.034),.024,'earth',16)
    # Embossed symbols follow the sheet bend, just above its front surface.
    g.verts=[(x,paper_surface(z)-.014+(y+.08),z) for x,y,z in g.verts]
    return g


def effects(index,school):
    g=Geometry()
    rng=random.Random(900+index)
    if index in (0,9,13):
        if index==0:
            for x,z,size,angle in [(-.19,-.06,.045,.1),(.186,.04,.041,-.2),(-.086,.228,.03,-.65)]:
                flame(g,x,z,size,angle)
        elif index==9:
            for i in range(7):
                a=i*math.pi*2/7
                x,z=.205*math.cos(a),.21*math.sin(a)
                g.crystal((x,-.075,z),(x+.013,-.08,z+.025),.009,'fire',4)
            g.line([(-.185,.19),(-.17,.237),(-.12,.245)],'fire_light',.004)
        else:
            for x,z in [(-.17,.08),(.18,.18),(.19,-.055),(-.08,-.237)]:
                flame(g,x,z,.042,-.9)
        for side in (-1,1):
            for z in (-.1,.09):
                x=side*.127
                g.prism([(x,z-.02),(x-side*.027,z-.005),(x-side*.005,z+.018)],'burn',front=-.049)
    elif index in (1,10,15):
        if index==1:
            crystals=[(-.15,-.11,-.224,.055,.024),(.148,-.09,.222,.061,.027),
                      (.156,.05,.207,.143,.022),(-.03,.213,-.045,.283,.016)]
        elif index==10:
            crystals=[(-.14,-.15,-.206,-.077,.025),(-.07,-.216,-.093,-.263,.021),
                      (.13,-.19,.195,-.139,.028),(.07,-.22,.105,-.266,.022)]
        else:
            crystals=[(-.16,-.20,-.211,.035,.034),(.17,-.20,.215,.068,.032),
                      (-.16,.03,-.21,.17,.024),(.17,.06,.197,.214,.025),
                      (-.04,.22,-.074,.29,.020),(.04,-.21,.071,-.285,.025)]
        for x,z,tx,tz,r in crystals:
            g.crystal((x,-.052,z),(tx,-.11,tz),r,'ice')
        if index in (10,15):
            g.prism([(-.17,-.209),(-.145,-.167),(-.09,-.187),(-.04,-.171),
                     (.02,-.193),(.12,-.17),(.17,-.21),(.07,-.237),(-.08,-.23)],
                    'ice_light',front=-.072,depth=.026)
    elif index in (2,5,16):
        for i in range(4 if index!=16 else 6):
            a=i*math.pi*2/(4 if index!=16 else 6)+.4
            x,z=.187*math.cos(a),.205*math.sin(a)
            g.crystal((x,-.065,z-.021),(x+.006,-.08,z+.024),.017,school)
        if index==5:
            for r,start,end in [(.215,.2,1.1),(.213,3.4,4.5)]:
                points=[(r*math.cos(a),-.073,r*math.sin(a))
                        for a in [start+(end-start)*i/8 for i in range(9)]]
                g.tube(points,.005,'blink_light')
        if index==16:
            for start in (.2,3.3):
                g.tube([(.18*math.cos(start+i*.12),-.09,.21*math.sin(start+i*.12))
                        for i in range(13)],.004,'arcane_light')
    elif index in (3,11,19):
        points=([(-.19,-.09,.043),(.195,.056,.044),(0,.243,.038),(-.06,.14,.022)] if index==3 else
                [(-.186,-.17,.034),(.19,-.12,.047),(-.075,.242,.027),(.175,.12,.021)] if index==11 else
                [(-.208,-.07,.052),(-.185,.235,.038),(.203,.083,.037),(.09,.26,.025),(.22,-.15,.02)])
        for j,(x,z,r) in enumerate(points):
            g.rock((x,-.07,z),r,school,j+index*10)
        if index==11:
            for x,h in [(-.02,.1),(.03,.07),(-.06,.056)]:
                g.prism([(x-.025,-.12),(x+.021,-.12),(x+.016,-.12+h),
                         (x-.004,-.106+h),(x-.025,-.122+h)],'stone',front=-.063,depth=.046)
        if index==19:
            for x,z in [(-.2,-.125),(.2,.029),(-.18,.19)]:
                g.line([(x-.02,z-.02),(x,z-.025),(x+.021,z-.018)],'mark_light',.0035,y=-.10)
    elif index in (4,14):
        if index==4:
            for s in (-1,1):
                points=[(s*.20,-.035,-.17),(s*.14,-.075,-.14),
                        (s*.105,-.08,-.06),(s*.145,-.074,.04),
                        (s*.155,-.072,.15),(s*.10,-.06,.23)]
                g.tube(points,.012,'nature',sides=5,radii=[.009,.015,.014,.012,.01,.004])
                g.tube([(s*.14,-.075,-.11),(s*.21,-.068,-.055),(s*.23,-.04,-.045)],.005,'wood')
            g.tube([(-.09,-.055,.23),(-.04,-.066,.24),(.04,-.071,.22),(.14,-.064,.20)],.009,'nature')
        else:
            for s in (-1,1):
                g.tube([(s*.12,-.055,-.17),(s*.18,-.045,-.025),(s*.18,-.02,.14)],.007,'wood')
        for j in range(8 if index==14 else 5):
            s=-1 if j%2 else 1
            z=-.17+(j//2)*.095
            x=s*(.15 if index==14 else .17)
            g.leaf((x,-.07,z),(x+s*.065,-.075,z+.046),.017 if index==14 else .013)
    elif index in (6,12):
        if index==6:
            for s in (-1,1):
                g.prism([(s*.17,-.13),(s*.22,-.054),(s*.18,-.067),
                         (s*.225,.052),(s*.16,.015)],'shadow',front=-.073,depth=.014)
            g.prism([(-.1,.23),(-.07,.278),(-.005,.26),(-.036,.242)],'shadow_light')
        else:
            for start in (0,math.pi):
                path=[(.19*(1-i*.012)*math.cos(start+i*.17),-.073,
                       .225*(1-i*.012)*math.sin(start+i*.17)) for i in range(14)]
                g.tube(path,.01,'shadow',radii=[.013-i*.0007 for i in range(14)])
            for i in range(6):
                a=i*math.pi/3
                x,z=.207*math.cos(a),.24*math.sin(a)
                g.crystal((x,-.075,z),(x*.83,-.095,z*.83),.01,'shadow',4)
    elif index==7:
        for s in (-1,1):
            points=[(s*.17,-.04),(s*.23,.04),(s*.205,.029),(s*.24,.115)]
            g.line(points,'lightning_light',.009)
        g.prism([(-.04,.21),(-.019,.243),(-.04,.24),(.025,.286),(.008,.247),(.029,.25)],'lightning_light')
    elif index==8:
        for j,(start,end) in enumerate([(-.9,2.0),(2.4,5.4)]):
            # Thick faceted air ribbons in front/behind to make actual volume.
            path=[]
            for i in range(22):
                a=start+(end-start)*i/21
                path.append((.211*math.cos(a),-.025+.06*math.sin(a),.132*math.sin(a)+(j-.5)*.09))
            g.tube(path,.009,'wind_light',sides=4,radii=[.003+.008*math.sin(math.pi*i/21) for i in range(22)])
        g.leaf((-.17,-.05,-.19),(-.225,-.05,-.23),.012,'wind')
    elif index==17:
        for start in (0,math.pi):
            path=[(.205*math.cos(start+i*math.pi/14),-.012+.057*math.sin(start+i*math.pi/14),
                   .14*math.sin(start+i*math.pi/14)) for i in range(15)]
            g.tube(path,.008,'blink_light',sides=4)
        for x,z in [(-.18,.18),(.19,-.17),(.22,.03),(-.21,-.07)]:
            g.crystal((x,-.063,z),(x*.94,-.08,z+.025),.011,'blink',4)
    elif index==18:
        flame(g,-.185,.1,.032)
        g.crystal((.18,-.06,.095),(.205,-.08,.17),.019,'ice')
        g.rock((-.18,-.06,-.13),.031,'earth',1)
        g.leaf((.15,-.05,-.13),(.21,-.065,-.09),.018)
        g.crystal((.01,-.055,.232),(.017,-.07,.276),.014,'arcane')
    # Sparse broad paper creases: geometry, not tiny texture noise.
    for i in range(3):
        x=(-1 if i%2 else 1)*.095
        z=-.095+i*.09
        g.prism([(x-.011,z-.003),(x+.012,z),(x+.002,z+.008)],
                'paper',front=paper_surface(z)-.006,depth=.002)
    return g


def root_object(name,coll):
    obj=mark(bpy.data.objects.new(name,None))
    coll.objects.link(obj)
    obj.empty_display_type='PLAIN_AXES'
    obj.empty_display_size=.035
    obj['pivot']='center of parchment; collectible rotation pivot'
    obj['front']='-Y'
    obj['units']='meters; parchment body approx 0.40m high'
    obj['asset_id']=name
    return obj


def make_scroll(index,coll,mats):
    skill,category,school,symbol=SPECS[index]
    name='Scroll_'+skill
    root=root_object(name,coll)
    root['category']=category
    root['ability']=skill
    root['generator_seed']=index
    for suffix,geometry in [('Body',scroll_base(index,school,index)),
                            ('Rune',rune(symbol,school)),('Magic',effects(index,school))]:
        geometry.finish(name+'_'+suffix,root,coll,mats)
    return root


def text_object(name,body,position,size,coll,mat):
    data=mark(bpy.data.curves.new(name+'_Font','FONT'))
    data.body=body
    data.align_x='CENTER'
    data.size=size
    data.materials.append(mat)
    obj=mark(bpy.data.objects.new(name,data))
    coll.objects.link(obj)
    obj.location=position
    obj.rotation_euler=(math.pi/2,0,0)
    obj.hide_select=True
    return obj


def build_showcase(assets,mats):
    scene=bpy.data.scenes.get('MAGIC_SCROLL_KIT_SHOWCASE')
    if scene and not owned(scene):
        raise RuntimeError('Scene name occupied by user data')
    if scene is None:
        scene=mark(bpy.data.scenes.new('MAGIC_SCROLL_KIT_SHOWCASE'))
    coll=collection('MAGIC_SCROLL_KIT_SHOWCASE',scene.collection)
    display=collection('MSK_DISPLAY',coll)
    stage=collection('MSK_PRESENTATION',coll)
    for i,asset in enumerate(assets):
        x=(i%5-2)*.72
        z=(3-i//5)*.76
        copy=root_object('Showcase_'+asset.name,display)
        copy['source_asset']=asset.name
        copy.location=(x,0,z)
        copy.rotation_euler[2]=-.33
        for source in asset.children:
            obj=mark(bpy.data.objects.new('Showcase_'+source.name,source.data))
            display.objects.link(obj)
            obj.parent=copy
        text_object('MSK_Label_'+str(i),f'{i+1:02d}  {SPECS[i][0]}',(x,-.085,z-.335),.032,stage,mats['label'])
    text_object('MSK_Title','MAGIC SCROLL KIT',(0,0,2.84),.125,stage,mats['gold'])
    text_object('MSK_Subtitle','20 SPELLS   /   LOW POLY   /   MODULAR',(0,0,2.69),.042,stage,mats['label'])
    backdrop=Geometry()
    backdrop.prism([(-2.15,-.55),(2.15,-.55),(2.15,3.10),(-2.15,3.10)],'backdrop',front=.19,depth=.02)
    backdrop.finish('MSK_Backdrop',None,stage,mats)
    camera_data=mark(bpy.data.cameras.new('MSK_Camera_Data'))
    camera=mark(bpy.data.objects.new('MSK_Camera',camera_data))
    stage.objects.link(camera)
    target=Vector((0,0,1.19))
    camera.location=target+Vector((.68,-9,.55))
    camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
    camera_data.type='ORTHO'
    camera_data.ortho_scale=4.32
    scene.camera=camera
    for name,pos,energy,size in [('Key',(-3,-4,6),420,4),('Fill',(3,-2,2),190,3),('Rim',(1,1,5),260,3)]:
        data=mark(bpy.data.lights.new('MSK_'+name+'_Data','AREA'))
        obj=mark(bpy.data.objects.new('MSK_'+name,data))
        stage.objects.link(obj)
        obj.location=pos
        obj.rotation_euler=(target-obj.location).to_track_quat('-Z','Y').to_euler()
        data.energy=energy
        data.shape='DISK'
        data.size=size
    world=bpy.data.worlds.get('MSK_World')
    if world is None:
        world=mark(bpy.data.worlds.new('MSK_World'))
        world.use_nodes=True
        world.node_tree.nodes['Background'].inputs['Color'].default_value=(.16,.19,.25,1)
        world.node_tree.nodes['Background'].inputs['Strength'].default_value=.38
    elif not owned(world):
        raise RuntimeError('World name occupied by user data')
    scene.world=world
    scene.render.engine='BLENDER_EEVEE'
    scene.render.resolution_x=2000
    scene.render.resolution_y=1700
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.view_settings.view_transform='AgX'
    scene.unit_settings.system='METRIC'
    return scene


def main():
    if bpy.context.mode!='OBJECT':
        raise RuntimeError('Switch to Object Mode before rebuilding')
    # Reserved namespaces are checked before mutating generated data.
    for name in ['MAGIC_SCROLL_KIT','MAGIC_SCROLL_KIT_SHOWCASE',
                 'MSK_BASE_TEMPLATE','MSK_DISPLAY','MSK_PRESENTATION']:
        c=bpy.data.collections.get(name)
        if c and not owned(c):
            raise RuntimeError('Reserved collection name occupied: '+name)
    for skill,_,_,_ in SPECS:
        for name in ['Scroll_'+skill,'Showcase_Scroll_'+skill]:
            o=bpy.data.objects.get(name)
            if o and not owned(o):
                raise RuntimeError('Asset name occupied: '+name)
    for key in COLORS:
        mat=bpy.data.materials.get('MSK_'+key)
        if mat and not owned(mat):
            raise RuntimeError('Reserved material name occupied: '+mat.name)
    for blocks,name in [(bpy.data.scenes,'MAGIC_SCROLL_KIT_SHOWCASE'),
                        (bpy.data.worlds,'MSK_World')]:
        block=blocks.get(name)
        if block and not owned(block):
            raise RuntimeError('Reserved name occupied: '+name)
    cleanup()
    library_scene=next((s for s in bpy.data.scenes if not owned(s)),None)
    if library_scene is None:
        library_scene=bpy.context.scene
    kit=collection('MAGIC_SCROLL_KIT',library_scene.collection)
    groups={}
    for key in CATEGORIES:
        group=next((c for c in kit.children if owned(c) and c.get('category')==key),None)
        if group is None:
            # Blender names are global: an existing WIZARD NATURE must survive.
            # The standalone library gets exact names; shared scenes get a suffix.
            group=mark(bpy.data.collections.new(key))
            group['category']=key
            kit.children.link(group)
        groups[key]=group
    template_collection=collection('MSK_BASE_TEMPLATE',kit)
    mats=palette()
    template=root_object('MSK_Scroll_Base',template_collection)
    template['role']='reusable neutral template, not a spell'
    scroll_base(seed=30,school='paper_shade',variant=2).finish('MSK_Scroll_Base_Body',template,template_collection,mats)
    library_offset=60 if any(not owned(o) for o in library_scene.objects) else 0
    template.location=(library_offset,-1,0)
    assets=[]
    for i,(_,category,_,_) in enumerate(SPECS):
        asset=make_scroll(i,groups[category],mats)
        asset.location=(library_offset+(i%5)*.72,0,(3-i//5)*.76)
        assets.append(asset)
    scene=build_showcase(assets,mats)
    if bpy.context.window:
        bpy.context.window.scene=scene
        for area in bpy.context.screen.areas:
            if area.type=='VIEW_3D':
                area.spaces.active.region_3d.view_perspective='CAMERA'
                area.spaces.active.shading.type='MATERIAL'
    print('MAGIC_SCROLL_KIT: 20 spell roots + reusable template; 9 categories; linked 5x4 showcase.')
    return assets


if __name__=='__main__':
    main()



