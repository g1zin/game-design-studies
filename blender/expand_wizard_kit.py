"""Expand WIZARD_KIT, preserving existing architecture and its materials.
Run in Blender; keep wizard_kit.py beside this file. Units are meters.
Move Empty roots to assemble. Front is -Y. Pivot/snap properties document
interfaces. Only tagged expansion assets are rebuilt on rerun.
"""
import math
import random
import runpy
from pathlib import Path
import bpy
from mathutils import Vector

def load_base_library():
    # Blender Text Editor can give __file__ a virtual path inside a .blend.
    # Search real script folders relative to both the text and the saved scene.
    folders = []
    text_path = globals().get('__file__')
    if text_path:
        folders.extend(list(Path(text_path).resolve().parents)[:3])
    if bpy.data.filepath:
        folders.extend(list(Path(bpy.data.filepath).resolve().parents)[:2])
    folders.append(Path.cwd())
    checked = set()
    for folder in folders:
        for candidate in (folder / 'wizard_kit.py', folder / 'scripts' / 'wizard_kit.py'):
            if candidate in checked:
                continue
            checked.add(candidate)
            if candidate.is_file():
                return runpy.run_path(str(candidate))

    # Embedded companion texts keep a saved library usable without disk scripts.
    companion = bpy.data.texts.get('wizard_kit.py')
    if companion is not None:
        namespace = {'__name__': 'wizard_kit_helpers', '__file__': 'wizard_kit.py'}
        exec(compile(companion.as_string(), 'wizard_kit.py', 'exec'), namespace)
        return namespace
    raise FileNotFoundError(
        'Cannot find wizard_kit.py. Keep it in the scripts folder beside the '
        'expansion, or open wizard_kit.py in Blender Text Editor as well.'
    )


BASE = load_base_library()
TAG = BASE['TAG']
OWNER = 'codex_wizard_expansion_v1'
CATEGORIES = ('ARCHITECTURE', 'ROOFS', 'WOOD', 'STONE', 'NATURE', 'PROPS', 'TERRAIN')
ASSETS, COLLECTIONS, PALETTE = [], {}, {}


def kit_collections():
    kit = bpy.data.collections.get('WIZARD_KIT')
    if kit is None:
        kit = bpy.data.collections.new('WIZARD_KIT')
    if kit not in tuple(bpy.context.scene.collection.children):
        bpy.context.scene.collection.children.link(kit)
    for name in CATEGORIES:
        collection = next((c for c in kit.children if c.name == name or c.get('wizard_category') == name), None)
        if collection is None:
            collection = bpy.data.collections.new(name)
            kit.children.link(collection)
        collection['wizard_category'] = name
        COLLECTIONS[name] = collection
    return kit


def object_tree(root):
    result = [root]
    for child in root.children:
        result.extend(object_tree(child))
    return result


def preflight_and_cleanup(kit):
    inside = BASE['descendants'](kit)
    generated = {obj for obj in bpy.data.objects if obj.get(TAG) == OWNER}
    # Validate before deleting. Shared objects and custom children are protected.
    for obj in generated:
        if not obj.users_collection or any(c not in inside for c in obj.users_collection):
            raise RuntimeError('Expansion asset shared outside WIZARD_KIT: ' + obj.name)
        if obj.parent and obj.parent not in generated:
            raise RuntimeError('Expansion asset has a foreign parent: ' + obj.name)
        if any(child not in generated for child in obj.children):
            raise RuntimeError('Expansion asset has custom children: ' + obj.name)
    for asset in kit.all_objects:
        if asset.type == 'EMPTY' and asset.get(TAG) == BASE['OWNER']:
            for obj in object_tree(asset):
                if any(c not in inside for c in obj.users_collection):
                    raise RuntimeError('Original asset shared outside kit: ' + obj.name)
            if asset.parent and asset.parent not in tuple(kit.all_objects):
                raise RuntimeError('Original root has an outside parent: ' + asset.name)
    for obj in list(generated):
        data, kind = obj.data, obj.type
        bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and data.users == 0:
            if kind == 'MESH':
                bpy.data.meshes.remove(data)
            elif kind == 'FONT':
                bpy.data.curves.remove(data)


def root(name, category, description, pivot='base', snap=None):
    obj = BASE['asset_root'](name, (0, 0, 0), COLLECTIONS[category], description)
    obj[TAG] = OWNER
    obj['asset_id'], obj['category'], obj['pivot'] = name, category, pivot
    if snap is not None:
        obj['snap_location'] = list(snap)
    ASSETS.append(obj)
    return obj


class Builder(BASE['MeshBuilder']):
    def finish(self, name, asset, materials):
        obj = super().finish(name, asset, COLLECTIONS[asset['category']], materials)
        obj[TAG] = OWNER
        # Closed shells must have outward orientation for engine backface culling.
        import bmesh
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        if all(edge.is_manifold for edge in bm.edges) and bm.calc_volume(signed=True) < 0:
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
            bm.to_mesh(obj.data)
            obj.data.update()
        bm.free()
        return obj

    def loft(self, levels, sides=12, material_id=0, caps=True, closed=False, phase=0.0):
        # Each level is (radius, Z, center X, center Y); zero radius is a tip.
        rings = []
        for radius, z, cx, cy in levels:
            rings.append([(cx, cy, z)] if radius < 1e-8 else [
                (cx + radius * math.cos(phase + math.tau * i / sides),
                 cy + radius * math.sin(phase + math.tau * i / sides), z) for i in range(sides)])
        pairs = list(zip(rings, rings[1:]))
        if closed:
            pairs.append((rings[-1], rings[0]))
        for a, b in pairs:
            if len(a) == len(b) == 1:
                continue
            for i in range(sides):
                j = (i + 1) % sides
                points = [a[0], b[j], b[i]] if len(a) == 1 else [a[i], a[j], b[0]] if len(b) == 1 else [a[i], a[j], b[j], b[i]]
                self.face(points, material_id)
        if caps and not closed:
            if len(rings[0]) > 1:
                self.face(list(reversed(rings[0])), material_id)
            if len(rings[-1]) > 1:
                self.face(rings[-1], material_id)

    def sphere(self, center, radii, material_id=0, seed=None):
        import bmesh
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0)
        for face in bm.faces:
            points = []
            for vertex in face.verts:
                co = vertex.co
                noise = 1.0 if seed is None else 1 + 0.10 * math.sin(co.x * 11.3 + co.y * 17.1 + co.z * 9.7 + seed)
                points.append(tuple(center[i] + co[i] * radii[i] * noise for i in range(3)))
            self.face(points, material_id)
        bm.free()

    def beam(self, start, end, width=0.20, material_id=0):
        a, b = Vector(start), Vector(end)
        axis = (b - a).normalized()
        ref = Vector((0, 1, 0)) if abs(axis.y) < 0.95 else Vector((1, 0, 0))
        u, v = axis.cross(ref).normalized(), None
        v = axis.cross(u).normalized()
        h, s = width / 2, width * 0.34
        profile = [(-s, -h), (s, -h), (h, -s), (h, s), (s, h), (-s, h), (-h, s), (-h, -s)]
        near = [tuple(a + u * x + v * y) for x, y in profile]
        far = [tuple(b + u * x + v * y) for x, y in profile]
        self.face(list(reversed(near)), material_id)
        self.face(far, material_id)
        for i in range(8):
            j = (i + 1) % 8
            self.face([near[i], near[j], far[j], far[i]], material_id)

    def tube(self, start, end, radius, sides=10, material_id=0):
        a, b = Vector(start), Vector(end)
        axis = (b - a).normalized()
        ref = Vector((0, 1, 0)) if abs(axis.y) < 0.95 else Vector((1, 0, 0))
        u = axis.cross(ref).normalized()
        v = axis.cross(u).normalized()
        near = [tuple(a + radius * (u * math.cos(math.tau * i / sides) + v * math.sin(math.tau * i / sides))) for i in range(sides)]
        far = [tuple(Vector(p) + b - a) for p in near]
        self.face(list(reversed(near)), material_id)
        self.face(far, material_id)
        for i in range(sides):
            j = (i + 1) % sides
            self.face([near[i], near[j], far[j], far[i]], material_id)

    def ground(self):
        low = min(v[2] for v in self.vertices)
        self.vertices = [(x, y, z - low) for x, y, z in self.vertices]


def finish(builder, asset, keys, suffix='Mesh'):
    return builder.finish(asset.name + '_' + suffix, asset, [PALETTE[key] for key in keys])


def create_palette():
    PALETTE.update(BASE['create_palette']())
    colors = {
        'roof': ('Muted_Violet_Roof', (0.115, 0.085, 0.17)),
        'roof_alt': ('Muted_Violet_Roof_Light', (0.20, 0.145, 0.22)),
        'pine': ('Pine_Deep_Green', (0.105, 0.245, 0.055)),
        'pine_light': ('Pine_Olive_Green', (0.26, 0.39, 0.065)),
        'leaf': ('Leaf_Moss_Green', (0.20, 0.33, 0.055)),
        'grass': ('Meadow_Olive', (0.34, 0.46, 0.075)),
        'grass_alt': ('Meadow_Olive_Shade', (0.26, 0.37, 0.06)),
        'soil': ('Earth_Ochre', (0.37, 0.19, 0.075)),
        'soil_dark': ('Earth_Dark', (0.22, 0.10, 0.045)),
        'red': ('Mushroom_Coral', (0.70, 0.135, 0.085)),
        'red_alt': ('Mushroom_Rust', (0.52, 0.115, 0.055)),
        'cream': ('Mushroom_Cream', (0.76, 0.64, 0.43)),
        'gold': ('Telescope_Ochre_Brass', (0.59, 0.34, 0.085)),
        'lens': ('Telescope_Pale_Lens', (0.48, 0.69, 0.66)),
        'cauldron': ('Cauldron_Violet', (0.105, 0.065, 0.17)),
        'potion': ('Potion_Lime', (0.25, 0.72, 0.055)),
        'smoke': ('Smoke_Warm_Cream', (0.70, 0.64, 0.52)),
    }
    for key, (name, color) in colors.items():
        PALETTE[key] = BASE['material'](name, color, metallic=0.25 if key == 'gold' else 0.0,
                                      emission=0.35 if key == 'potion' else 0.0)


def adopt_originals(kit):
    # Only missing originals are created. Existing meshes and materials survive.
    definitions = [
        ('Wall_Circular_Plain_01', 'ARCHITECTURE', lambda: BASE['wall_module']('Wall_Circular_Plain_01', (0, 0, 0), COLLECTIONS['ARCHITECTURE'], PALETTE)),
        ('Wall_Circular_Window_01', 'ARCHITECTURE', lambda: BASE['wall_module']('Wall_Circular_Window_01', (0, 0, 0), COLLECTIONS['ARCHITECTURE'], PALETTE, (1.10, 1.0, 1.45))),
        ('Wall_Circular_Door_01', 'ARCHITECTURE', lambda: BASE['wall_module']('Wall_Circular_Door_01', (0, 0, 0), COLLECTIONS['ARCHITECTURE'], PALETTE, (1.28, 0.0, 2.36))),
        ('Window_Arched_01', 'ARCHITECTURE', lambda: BASE['arched_window']((0, 0, 0), COLLECTIONS['ARCHITECTURE'], PALETTE)),
        ('Door_Arched_01', 'ARCHITECTURE', lambda: BASE['arched_door']((0, 0, 0), COLLECTIONS['ARCHITECTURE'], PALETTE)),
        ('Door_Frame_Stone_01', 'ARCHITECTURE', lambda: BASE['stone_door_frame']((0, 0, 0), COLLECTIONS['ARCHITECTURE'], PALETTE)),
        ('Beam_Vertical_01', 'WOOD', lambda: BASE['wooden_beam']('Beam_Vertical_01', (0, 0, 0), (0, 0, 0), (0, 0, 3), COLLECTIONS['WOOD'], PALETTE)),
        ('Beam_Horizontal_01', 'WOOD', lambda: BASE['wooden_beam']('Beam_Horizontal_01', (0, 0, 0), (-1.5, 0, 0.12), (1.5, 0, 0.12), COLLECTIONS['WOOD'], PALETTE)),
        ('Beam_Diagonal_01', 'WOOD', lambda: BASE['wooden_beam']('Beam_Diagonal_01', (0, 0, 0), (-1, 0, 0.12), (1, 0, 2.72), COLLECTIONS['WOOD'], PALETTE)),
    ]
    polygons = [
        ('Wall_Stone_Wide_01', [(-0.32, 0.04), (-0.25, 0), (0.28, 0), (0.34, 0.05), (0.32, 0.25), (0.24, 0.30), (-0.28, 0.28), (-0.34, 0.22)]),
        ('Wall_Stone_Tall_01', [(-0.16, 0.05), (-0.10, 0), (0.13, 0), (0.18, 0.07), (0.16, 0.46), (0.11, 0.52), (-0.12, 0.49), (-0.18, 0.42)]),
        ('Wall_Stone_Irregular_01', [(-0.25, 0.08), (-0.13, 0), (0.17, 0.02), (0.28, 0.13), (0.23, 0.34), (0.04, 0.40), (-0.21, 0.32), (-0.29, 0.19)]),
    ]
    for name, polygon in polygons:
        definitions.append((name, 'STONE', lambda n=name, p=polygon: BASE['decorative_stone'](n, (0, 0, 0), p, COLLECTIONS['STONE'], PALETTE)))
    for name, category, factory in definitions:
        asset = next((obj for obj in kit.all_objects if obj.type == 'EMPTY' and (obj.name == name or obj.get('asset_id') == name)), None)
        if asset is None:
            asset = factory()
        asset['asset_id'], asset['category'] = name, category
        asset['pivot'], asset['reused_original'] = 'base; wall accents have back plane Y=0', True
        for obj in object_tree(asset):
            target = COLLECTIONS[category]
            if target not in tuple(obj.users_collection):
                target.objects.link(obj)
            for old in list(obj.users_collection):
                if old != target:
                    old.objects.unlink(obj)
        ASSETS.append(asset)


def annular_asset(name, category, inner, outer, height, key, angle=360, description=''):
    asset = root(name, category, description or 'Faceted circular trim; radius 2 m interface.')
    builder = Builder()
    segments = max(1, round(24 * angle / 360))
    def p(radius, index, z):
        a = -math.pi / 2 + math.radians(angle) * index / segments
        return (radius * math.cos(a), radius * math.sin(a), z)
    for i in range(segments):
        j = i + 1
        builder.face([p(outer, i, 0), p(outer, j, 0), p(outer, j, height), p(outer, i, height)])
        builder.face([p(inner, i, height), p(inner, j, height), p(inner, j, 0), p(inner, i, 0)])
        for z in (0, height):
            builder.face([p(inner, i, z), p(outer, i, z), p(outer, j, z), p(inner, j, z)])
    if angle < 360:
        for i in (0, segments):
            builder.face([p(inner, i, 0), p(outer, i, 0), p(outer, i, height), p(inner, i, height)])
    finish(builder, asset, [key])
    asset['radius_interface'], asset['sector_degrees'] = 2.0, angle
    return asset


def architecture():
    annular_asset('Wall_Circular_Low_01', 'ARCHITECTURE', 1.76, 2.0, 1.0, 'plaster')
    annular_asset('Wall_Curve_90_01', 'ARCHITECTURE', 1.76, 2.0, 3.0, 'plaster', 90,
                  '90 degree wall sector; four copies rotated 90 degrees form a story.')
    annular_asset('Foundation_Stone_Ring_01', 'ARCHITECTURE', 1.70, 2.12, 0.35, 'stone')
    asset = root('Floor_Circular_01', 'ARCHITECTURE', 'Circular floor slab, radius 2 m; top Z=0.', 'top surface')
    builder = Builder()
    builder.loft([(2.0, -0.16, 0, 0), (2.0, 0, 0, 0)], sides=24)
    finish(builder, asset, ['wood'])
    for timber in (False, True):
        asset = root('Wall_Panel_Timber_01' if timber else 'Wall_Panel_Straight_01', 'ARCHITECTURE',
                     '2 m wide, 3 m high, 0.24 m deep; front mounting plane Y=0.')
        builder = Builder()
        builder.box(-1, 1, 0, 3, front=0, back=0.24)
        finish(builder, asset, ['plaster'])
        if timber:
            wood = Builder()
            for x in (-0.90, 0.90):
                wood.beam((x, -0.06, 0), (x, -0.06, 3), 0.18)
            for z in (0.09, 2.91):
                wood.beam((-1, -0.06, z), (1, -0.06, z), 0.18)
            wood.beam((-0.80, -0.065, 2.80), (0.80, -0.065, 0.20), 0.16)
            finish(wood, asset, ['wood'], 'Timber')
    for name, scale, pointed in [('Window_Arched_Small_01', 0.70, False), ('Window_Gable_01', 1.0, True)]:
        asset = root(name, 'ARCHITECTURE', 'Warm window insert; front -Y, back mounting plane Y=0.')
        builder = Builder()
        if pointed:
            outside = [(-0.5, 0), (0.5, 0), (0.5, 0.85), (0, 1.40), (-0.5, 0.85)]
            inside = [(-0.39, 0.10), (0.39, 0.10), (0.39, 0.81), (0, 1.23), (-0.39, 0.81)]
        else:
            outside = BASE['arch_outline'](scale, 1.40 * scale)
            inside = BASE['arch_outline'](scale - 0.14, 1.40 * scale - 0.14, bottom=0.07)
        for i in range(len(outside)):
            j = (i + 1) % len(outside)
            builder.prism([outside[i], outside[j], inside[j], inside[i]], -0.13, 0.02)
        builder.box(-0.03, 0.03, 0.07, 1.22 * scale, -0.12, -0.075)
        builder.box(-0.39 * scale, 0.39 * scale, 0.53 * scale, 0.59 * scale, -0.12, -0.075)
        finish(builder, asset, ['wood_light'], 'Frame')
        pane = Builder()
        pane.prism(inside, -0.065, -0.01)
        finish(pane, asset, ['glass'], 'Pane')
    for name, key, thick in [('Window_Frame_Stone_01', 'stone', 0.16), ('Window_Frame_Wood_01', 'wood_light', 0.10)]:
        asset = root(name, 'ARCHITECTURE', 'Separate arch surround; 1.10 x 1.45 m clear opening.', 'opening sill')
        inner = BASE['arch_outline'](1.10, 1.45)
        outer = BASE['arch_outline'](1.10 + 2 * thick, 1.45 + 2 * thick, bottom=-thick)
        builder = Builder()
        for i in range(len(inner)):
            j = (i + 1) % len(inner)
            builder.prism([outer[i], outer[j], inner[j], inner[i]], -0.18, 0.035)
        finish(builder, asset, [key])
        asset['pivot'] = 'opening sill Z=0; surround extends below sill'


    asset = root('Dormer_Facade_01', 'ARCHITECTURE',
                 'Open gabled facade for Window_Gable_01; insert at local Z=0.10.',
                 'base; front mounting plane Y=0', snap=(0, 0, 0.10))
    outside = [(-0.68, 0), (0.68, 0), (0.68, 1.02), (0, 1.65), (-0.68, 1.02)]
    inside = [(-0.50, 0.10), (0.50, 0.10), (0.50, 0.95), (0, 1.50), (-0.50, 0.95)]
    builder = Builder()
    for i in range(5):
        j = (i + 1) % 5
        builder.prism([outside[i], outside[j], inside[j], inside[i]], 0, 0.22)
    finish(builder, asset, ['plaster'])
    trim = Builder()
    for i in (1, 2, 3, 4):
        j = (i + 1) % 5
        trim.beam((outside[i][0], -0.055, outside[i][1]),
                  (outside[j][0], -0.055, outside[j][1]), 0.10)
    finish(trim, asset, ['wood_light'], 'Trim')

def roofs():
    shapes = [
        ('Roof_Cone_01', [(2.45, 0, 0, 0), (2.45, 0.16, 0, 0), (1.30, 1.8, 0, 0), (0, 3.3, 0, 0)]),
        ('Roof_Wizard_Curved_01', [(2.45, 0, 0, 0), (2.38, 0.18, 0, 0), (1.40, 1.2, -0.06, 0),
                                    (0.72, 2.35, 0.02, 0), (0.38, 3.10, 0.24, 0),
                                    (0.22, 3.45, 0.58, 0), (0.12, 3.48, 0.94, 0), (0, 3.25, 1.12, 0)]),
    ]
    for name, levels in shapes:
        asset = root(name, 'ROOFS', 'Faceted roof shell, fits 4 m diameter walls; underside pivot Z=0.')
        builder = Builder()
        # Hollow roofs leave space for lofts and independent dormers.
        inner = [(r * 0.94, max(0.0, z - 0.10), x, y) for r, z, x, y in levels]
        builder.loft(levels + list(reversed(inner)), sides=16, caps=False, closed=True)
        finish(builder, asset, ['roof'])
        asset['wall_radius'] = 2.0
    annular_asset('Roof_Eave_Ring_01', 'ROOFS', 1.98, 2.80, 0.18, 'roof_alt')
    annular_asset('Roof_Eave_90_01', 'ROOFS', 1.98, 2.80, 0.18, 'roof_alt', 90)
    for name, width, depth, height in [('Roof_Gable_01', 3.0, 3.0, 1.65), ('Roof_Dormer_01', 1.45, 0.90, 0.90)]:
        asset = root(name, 'ROOFS', 'Separate pitched shell; ridge along Y, front -Y; underside Z=0.')
        builder = Builder()
        builder.prism([(-width / 2, 0), (0, height), (width / 2, 0),
                       (width / 2 - 0.14, 0), (0, height - 0.16), (-width / 2 + 0.14, 0)], -depth / 2, depth / 2)
        finish(builder, asset, ['roof'])
    asset = root('Roof_Ridge_Cap_01', 'ROOFS', 'Short independent pitched ridge cap, length 1 m.')
    builder = Builder()
    builder.prism([(-0.22, 0), (0, 0.16), (0.22, 0), (0.15, 0), (0, 0.09), (-0.15, 0)], -0.5, 0.5)
    finish(builder, asset, ['roof_alt'])


def wood():
    annular_asset('Timber_Band_Ring_01', 'WOOD', 1.94, 2.16, 0.26, 'wood_light')
    annular_asset('Timber_Band_90_01', 'WOOD', 1.94, 2.16, 0.26, 'wood_light', 90)
    for name, start, end, width in [
        ('Beam_Short_01', (-0.5, 0, 0.11), (0.5, 0, 0.11), 0.22),
        ('Beam_Long_01', (-2, 0, 0.12), (2, 0, 0.12), 0.24),
        ('Beam_Post_Thick_01', (0, 0, 0), (0, 0, 3), 0.34),
        ('Beam_Brace_Short_01', (-0.45, 0, 0.15), (0.45, 0, 1.2), 0.20),
    ]:
        asset = root(name, 'WOOD', 'Chamfered modular timber with baked geometry and unit scale.')
        builder = Builder()
        builder.beam(start, end, width)
        builder.ground()
        finish(builder, asset, ['wood'])
    asset = root('Timber_Corbel_01', 'WOOD', 'Triangular bracket beneath floor rings; back fixing plane Y=0.')
    builder = Builder()
    builder.prism([(-0.14, 0), (0.14, 0), (0.26, 0.80), (-0.26, 0.80)], -0.48, 0)
    finish(builder, asset, ['wood'])
    asset = root('Wood_Plank_01', 'WOOD', 'Loose 2 m board; thickness 0.09 m.')
    builder = Builder()
    builder.box(-1, 1, 0, 0.09, -0.16, 0.16)
    finish(builder, asset, ['wood_light'])
    asset = root('Window_Sill_Wood_01', 'WOOD', 'Separate projecting window ledge, width 1.3 m.')
    builder = Builder()
    builder.box(-0.65, 0.65, 0, 0.12, -0.32, 0)
    finish(builder, asset, ['wood_light'])


def stone():
    for name, width, height, depth in [
        ('Stone_Block_Small_01', 0.45, 0.28, 0.30), ('Stone_Block_Large_01', 0.85, 0.42, 0.45),
        ('Stone_Corner_01', 0.50, 0.50, 0.50), ('Stone_Step_01', 1.35, 0.18, 0.65),
        ('Door_Threshold_01', 1.35, 0.10, 0.38),
    ]:
        asset = root(name, 'STONE', 'Chamfered reusable masonry; base pivot Z=0.')
        builder = Builder()
        w, h, bevel = width / 2, height, min(0.055, height / 4)
        builder.prism([(-w + bevel, 0), (w - bevel, 0), (w, bevel), (w, h - bevel),
                       (w - bevel, h), (-w + bevel, h), (-w, h - bevel), (-w, bevel)], -depth / 2, depth / 2)
        finish(builder, asset, ['stone'])
    asset = root('Stone_Arch_Wedge_01', 'STONE', 'Individual wedge block for manually assembled arches.')
    builder = Builder()
    builder.prism([(-0.10, 0), (0.10, 0), (0.17, 0.34), (-0.17, 0.34)], -0.18, 0.18)
    finish(builder, asset, ['stone_alt'])
    for i, (rx, ry, height) in enumerate([(0.30, 0.24, 0.09), (0.40, 0.28, 0.12), (0.25, 0.36, 0.08)], 1):
        asset = root(f'Path_Stone_{i:02d}', 'STONE', 'Low irregular stepping stone; base pivot.')
        builder, rng = Builder(), random.Random(100 + i)
        outline = [(rx * (1 + rng.uniform(-0.12, 0.12)) * math.cos(j * math.pi / 3),
                    ry * (1 + rng.uniform(-0.12, 0.12)) * math.sin(j * math.pi / 3)) for j in range(6)]
        bottom, top = [(x, y, 0) for x, y in outline], [(x * 0.90, y * 0.90, height) for x, y in outline]
        builder.face(list(reversed(bottom)))
        builder.face(top)
        for j in range(6):
            k = (j + 1) % 6
            builder.face([bottom[j], bottom[k], top[k], top[j]])
        finish(builder, asset, ['stone' if i != 2 else 'stone_alt'])


def pine(name, height, width, tiers, lean=0.0, key='pine'):
    asset = root(name, 'NATURE', 'Layered angular evergreen; trunk and canopy are separate meshes.')
    trunk = Builder()
    trunk.loft([(width * 0.095, 0, 0, 0), (width * 0.065, height * 0.65, lean * 0.50, 0)], sides=6)
    finish(trunk, asset, ['wood'], 'Trunk')
    canopy = Builder()
    for tier in range(tiers):
        base = height * (0.18 + tier * 0.19)
        tier_height = height * (0.44 if tier < tiers - 1 else (1.0 - base / height))
        radius, x = width * 0.5 * (1 - 0.22 * tier), lean * base / height
        canopy.loft([(radius, base, x, 0), (radius * 0.83, base + tier_height * 0.22, x, 0),
                     (0, base + tier_height, lean * (base + tier_height) / height, 0)], sides=7, phase=(tier % 2) * 0.08)
    finish(canopy, asset, [key], 'Foliage')
    return asset


def mushroom_piece(builder, x, y, height, radius, red_id=0, stem_id=1, spots=True):
    stalk = height * 0.62
    builder.loft([(radius * 0.18, 0, x, y), (radius * 0.12, stalk, x + radius * 0.10, y)], sides=6, material_id=stem_id)
    builder.loft([(0, stalk - height * 0.035, x, y), (radius, stalk, x, y),
                  (radius * 0.94, stalk + height * 0.13, x, y),
                  (radius * 0.56, stalk + height * 0.33, x, y), (0, height, x, y)],
                 sides=10, material_id=red_id, caps=False)
    if spots:
        # A few cream facets carry the motif, without dense sculpted detail.
        for angle in (0.35, 2.4, 4.2):
            cx, cy = x + radius * 0.48 * math.cos(angle), y + radius * 0.48 * math.sin(angle)
            builder.sphere((cx, cy, stalk + height * 0.34), (radius * 0.13, radius * 0.13, height * 0.045), stem_id)


def nature():
    pine('Pine_Tall_01', 3.8, 1.85, 3)
    pine('Pine_Slim_01', 3.0, 1.20, 3, 0.06)
    pine('Pine_Short_01', 2.15, 1.55, 2, key='pine_light')
    pine('Pine_Leaning_01', 3.25, 1.60, 3, 0.30)
    for i, (size, count) in enumerate([(0.65, 3), (0.95, 4)], 1):
        asset = root(f'Bush_{i:02d}', 'NATURE', 'Compact faceted shrub with overlapping foliage masses.')
        builder = Builder()
        for j in range(count):
            a = math.tau * j / count
            builder.sphere((math.cos(a) * size * 0.27, math.sin(a) * size * 0.24, size * 0.34),
                           (size * 0.37, size * 0.35, size * 0.40), j % 2, seed=j + 6)
        builder.ground()
        finish(builder, asset, ['leaf', 'pine_light'])
    asset = root('Plant_Leaves_01', 'NATURE', 'Six broad angular leaves; base pivot.')
    builder = Builder()
    for j in range(6):
        angle = j * math.pi / 3
        d = Vector((math.cos(angle), math.sin(angle), 0))
        side = Vector((-math.sin(angle), math.cos(angle), 0))
        base, tip = Vector((0, 0, 0)), d * 0.38 + Vector((0, 0, 0.34 + 0.09 * (j % 2)))
        mid = d * 0.20 + Vector((0, 0, 0.24))
        builder.face([tuple(base), tuple(mid + side * 0.085), tuple(tip)], j % 2)
        builder.face([tuple(base), tuple(tip), tuple(mid - side * 0.085)], j % 2)
    obj = finish(builder, asset, ['leaf', 'pine_light'])
    obj['two_sided_foliage'] = True
    for i, (count, height, spread) in enumerate([(5, 0.28, 0.12), (8, 0.42, 0.20), (11, 0.23, 0.30)], 1):
        asset = root(f'Grass_Tuft_{i:02d}', 'NATURE', 'Sparse triangular grass blades, not a dense hair system.')
        builder, rng = Builder(), random.Random(40 + i)
        for j in range(count):
            x, y = rng.uniform(-spread, spread), rng.uniform(-spread, spread)
            a, blade_height = rng.uniform(0, math.tau), height * rng.uniform(0.65, 1.15)
            dx, dy = math.cos(a), math.sin(a)
            w = 0.025 + rng.random() * 0.012
            base = Vector((x, y, 0))
            mid = Vector((x + dx * 0.045, y + dy * 0.045, blade_height * 0.55))
            side = Vector((-dy * w, dx * w, 0))
            tip = Vector((x + dx * 0.11, y + dy * 0.11, blade_height))
            builder.face([tuple(base - side), tuple(base + side), tuple(mid + side * 0.60), tuple(mid - side * 0.60)], j % 2)
            builder.face([tuple(mid - side * 0.60), tuple(mid + side * 0.60), tuple(tip)], j % 2)
        obj = finish(builder, asset, ['grass_alt', 'grass'])
        obj['two_sided_foliage'] = True
    for i, (height, radius, spotted) in enumerate([(0.65, 0.36, True), (0.40, 0.25, True), (0.27, 0.18, False)], 1):
        asset = root(f'Mushroom_{i:02d}', 'NATURE', 'Broad angular cap, cream stem and restrained spot detail.')
        builder = Builder()
        mushroom_piece(builder, 0, 0, height, radius, spots=spotted)
        finish(builder, asset, ['red' if i == 1 else 'red_alt' if i == 2 else 'cream', 'cream'])
    asset = root('Mushroom_Cluster_01', 'NATURE', 'Three small mushrooms with varied height; shared ground pivot.')
    builder = Builder()
    for x, y, h, r in [(-0.16, 0.02, 0.44, 0.23), (0.16, 0.08, 0.28, 0.16), (0, -0.17, 0.20, 0.12)]:
        mushroom_piece(builder, x, y, h, r)
    finish(builder, asset, ['red', 'cream'])
    for i, radii in enumerate([(0.35, 0.28, 0.20), (0.58, 0.42, 0.40), (0.35, 0.31, 0.70), (0.80, 0.50, 0.30)], 1):
        asset = root(f'Rock_{i:02d}', 'NATURE', 'Low-vertex irregular rock; varied silhouette, flat shading.')
        builder = Builder()
        builder.sphere((0, 0, 0), radii, seed=20 + i)
        builder.ground()
        finish(builder, asset, ['stone' if i % 2 else 'stone_alt'])
    asset = root('Pebble_Cluster_01', 'NATURE', 'Three tiny environmental stones on a shared ground pivot.')
    builder = Builder()
    for x, y, r in [(-0.20, 0, 0.10), (0.12, 0.12, 0.075), (0.16, -0.12, 0.13)]:
        builder.sphere((x, y, r * 0.55), (r, r * 0.80, r * 0.55), seed=3)
    builder.ground()
    finish(builder, asset, ['stone'])
    asset = root('Branch_Fallen_01', 'NATURE', 'Small fallen branch; an environmental extension of the timber motif.')
    builder = Builder()
    builder.beam((-0.40, 0, 0.07), (0.45, 0.08, 0.10), 0.10)
    builder.beam((0.03, 0.04, 0.10), (0.25, 0.30, 0.15), 0.06)
    builder.ground()
    finish(builder, asset, ['wood'])


def props():
    asset = root('Telescope_01', 'PROPS', 'Faceted brass telescope with lens and mount; pairs with Tripod_01.', 'mount base')
    builder = Builder()
    axis, center = Vector((0.94, 0, 0.34)).normalized(), Vector((0, 0, 0.30))
    for a, b, radius, material_id in [(-0.62, -0.42, 0.12, 1), (-0.42, 0.25, 0.16, 0),
                                      (0.25, 0.60, 0.21, 0), (0.56, 0.65, 0.245, 1)]:
        builder.tube(center + axis * a, center + axis * b, radius, material_id=material_id)
    builder.box(-0.13, 0.13, 0, 0.22, -0.12, 0.12, material_id=1)
    finish(builder, asset, ['wood_light', 'gold'], 'Barrel')
    lens = Builder()
    lens.tube(center + axis * 0.651, center + axis * 0.658, 0.188)
    finish(lens, asset, ['lens'], 'Lens')
    asset = root('Tripod_01', 'PROPS', 'Three splayed timber legs; mounting point Z=1.2 m.', snap=(0, 0, 1.2))
    builder = Builder()
    for j in range(3):
        angle = math.tau * j / 3
        builder.beam((0.52 * math.cos(angle), 0.52 * math.sin(angle), 0.08), (0, 0, 1.16), 0.10)
    builder.loft([(0.17, 1.10, 0, 0), (0.17, 1.20, 0, 0)], sides=8)
    builder.ground()
    asset['snap_location'] = [0.0, 0.0, max(v[2] for v in builder.vertices)]
    finish(builder, asset, ['wood'])
    asset = root('Chimney_01', 'PROPS', 'Bent hollow stone shaft; cap and smoke are separate.', snap=(-0.16, 0, 1.4))
    builder = Builder()
    builder.loft([(0, 0, 0, 0), (0.34, 0, 0, 0), (0.30, 0.20, 0, 0),
                  (0.22, 0.40, -0.08, 0), (0.22, 1.4, -0.16, 0),
                  (0.14, 1.4, -0.16, 0), (0.14, 0.35, -0.06, 0), (0, 0.35, -0.06, 0)],
                 sides=4, phase=math.pi / 4, caps=False)
    finish(builder, asset, ['stone'])
    asset = root('Chimney_Cap_01', 'PROPS', 'Square stone rim with an open smoke aperture.')
    builder = Builder()
    builder.loft([(0.15, 0, 0, 0), (0.40, 0, 0, 0), (0.40, 0.22, 0, 0), (0.15, 0.22, 0, 0)],
                 sides=4, phase=math.pi / 4, caps=False, closed=True)
    finish(builder, asset, ['stone_alt'])
    asset = root('Cauldron_01', 'PROPS', 'Open thick-walled violet pot; separate liquid insert.', snap=(0, 0, 0.88))
    builder = Builder()
    builder.loft([(0, 0.16, 0, 0), (0.38, 0.16, 0, 0), (0.66, 0.36, 0, 0),
                  (0.68, 0.67, 0, 0), (0.52, 0.92, 0, 0), (0.55, 1.00, 0, 0),
                  (0.43, 1.00, 0, 0), (0.43, 0.90, 0, 0), (0.54, 0.64, 0, 0),
                  (0.52, 0.39, 0, 0), (0, 0.28, 0, 0)], sides=12, caps=False)
    for j in range(3):
        a = math.tau * j / 3
        x, y = 0.34 * math.cos(a), 0.34 * math.sin(a)
        builder.loft([(0.10, 0, x, y), (0.08, 0.25, x, y)], sides=5)
    finish(builder, asset, ['cauldron'])
    asset = root('Potion_Surface_01', 'PROPS', 'Lime liquid disc; radius 0.425 m; surface Z=0.', 'liquid surface')
    builder = Builder()
    builder.loft([(0.425, -0.03, 0, 0), (0.425, 0, 0, 0)], sides=12)
    finish(builder, asset, ['potion'])
    asset = root('Cauldron_Lid_01', 'PROPS', 'Optional reusable pot lid; underside pivot.')
    builder = Builder()
    builder.loft([(0.56, 0, 0, 0), (0.54, 0.06, 0, 0), (0.28, 0.15, 0, 0), (0.05, 0.16, 0, 0)], sides=12)
    builder.loft([(0.07, 0.16, 0, 0), (0.07, 0.25, 0, 0)], sides=6)
    finish(builder, asset, ['cauldron'])
    asset = root('Cauldron_Stand_01', 'PROPS', 'Optional iron support; placement surface Z=0.25 m.', snap=(0, 0, 0.25))
    builder = Builder()
    builder.loft([(0.48, 0.20, 0, 0), (0.48, 0.25, 0, 0), (0.36, 0.25, 0, 0), (0.36, 0.20, 0, 0)],
                 sides=10, caps=False, closed=True)
    for j in range(3):
        a = math.tau * j / 3
        builder.beam((0.45 * math.cos(a), 0.45 * math.sin(a), 0.035),
                     (0.40 * math.cos(a), 0.40 * math.sin(a), 0.23), 0.07)
    builder.ground()
    asset['snap_location'] = [0.0, 0.0, max(v[2] for v in builder.vertices)]
    finish(builder, asset, ['iron'])
    asset = root('Door_Ring_Handle_01', 'PROPS', 'Separate iron ring and mounting plate.', 'back plane Y=0')
    builder = Builder()
    builder.box(-0.055, 0.055, 0.13, 0.26, -0.04, 0)
    for j in range(8):
        a, b = math.tau * j / 8, math.tau * (j + 1) / 8
        builder.prism([(r * math.cos(t), 0.12 + r * math.sin(t))
                       for r, t in [(0.12, a), (0.12, b), (0.075, b), (0.075, a)]], -0.10, -0.065)
    finish(builder, asset, ['iron'])
    for i, radius in enumerate((0.12, 0.22, 0.34), 1):
        asset = root(f'Smoke_Puff_{i:02d}', 'PROPS', 'Warm faceted smoke piece for manual chains.', 'center')
        builder = Builder()
        builder.sphere((0, 0, 0), (radius, radius * 0.90, radius * 1.15), seed=i)
        finish(builder, asset, ['smoke'])
    asset = root('Smoke_Column_01', 'PROPS', 'Short stylized smoke segment; separate puffs extend it.')
    builder = Builder()
    for x, z, r in [(0, 0.13, 0.13), (0.08, 0.35, 0.16), (-0.02, 0.65, 0.21), (0.10, 1.0, 0.26)]:
        builder.sphere((x, 0, z), (r, r * 0.9, r * 1.15), seed=4)
    builder.ground()
    finish(builder, asset, ['smoke'])
    for i, radius in enumerate((0.10, 0.18), 1):
        asset = root(f'Magic_Bubble_{i:02d}', 'PROPS', 'Faceted lime potion bubble.', 'center')
        builder = Builder()
        builder.sphere((0, 0, 0), (radius, radius, radius))
        finish(builder, asset, ['potion'])
    asset = root('Magic_Amber_Orb_01', 'PROPS', 'Warm luminous facet derived from the glowing windows.', 'center')
    builder = Builder()
    builder.sphere((0, 0, 0), (0.16, 0.16, 0.16))
    finish(builder, asset, ['glass'])


def terrain():
    for name, width, depth, polygon in [
        ('Terrain_Grass_Tile_01', 2.0, 2.0, None),
        ('Terrain_Grass_Corner_01', 2.0, 2.0, [(-1, -1), (1, -1), (1, 1)]),
        ('Terrain_Edge_Straight_01', 2.0, 0.8, None),
    ]:
        asset = root(name, 'TERRAIN', 'Grass Z=0, soil below; snap in 2 m increments.', 'top surface')
        outline = polygon or [(-width / 2, -depth / 2), (width / 2, -depth / 2),
                              (width / 2, depth / 2), (-width / 2, depth / 2)]
        builder = Builder()
        bottom = [(x, y, -0.50) for x, y in outline]
        rim, top = [(x, y, -0.12) for x, y in outline], [(x, y, 0) for x, y in outline]
        builder.face(list(reversed(bottom)), 2)
        builder.face(top, 0)
        for i in range(len(outline)):
            j = (i + 1) % len(outline)
            builder.face([bottom[i], bottom[j], rim[j], rim[i]], 2)
            builder.face([rim[i], rim[j], top[j], top[i]], 1)
        finish(builder, asset, ['grass', 'grass_alt', 'soil'])
        asset['grid_size'] = 2.0
    asset = root('Terrain_Grass_Patch_01', 'TERRAIN', 'Thin irregular grass overlay for natural transitions.', 'top surface')
    builder = Builder()
    builder.loft([(0.90, -0.03, 0, 0), (0.90, 0, 0, 0)], sides=7)
    finish(builder, asset, ['grass_alt'])
    # Earth and meadow are separate reusable modules, not a composed diorama.
    for i, (radius, depth) in enumerate([(3.6, 2.8), (2.1, 1.65)], 1):
        asset = root(f'Island_Earth_Base_{i:02d}', 'TERRAIN', 'Faceted tapered floating earth; top interface Z=0.', 'top interface')
        builder = Builder()
        builder.loft([(0, -depth, radius * 0.13, 0), (radius * 0.40, -depth * 0.67, radius * 0.04, 0),
                      (radius * 0.82, -depth * 0.29, -radius * 0.02, 0), (radius, -0.15, 0, 0),
                      (radius, 0, 0, 0)], sides=12)
        for j in range(len(builder.material_ids)):
            builder.material_ids[j] = int(j % 3 != 0)
        finish(builder, asset, ['soil', 'soil_dark'])
        asset['grass_cap_id'] = f'Island_Grass_Cap_{i:02d}'
        asset = root(f'Island_Grass_Cap_{i:02d}', 'TERRAIN', 'Polygonal meadow lid; underside Z=0, top Z=0.14.', 'underside interface')
        builder = Builder()
        builder.loft([(radius, 0, 0, 0), (radius, 0.14, 0, 0)], sides=12)
        for j in range(len(builder.material_ids) - 1):
            builder.material_ids[j] = 1
        finish(builder, asset, ['grass', 'grass_alt'])
        asset['earth_base_id'] = f'Island_Earth_Base_{i:02d}'
    asset = root('Terrain_Cliff_Facet_01', 'TERRAIN', 'Independent chunky soil/rock face for island edges and cliffs.')
    builder = Builder()
    builder.sphere((0, 0, 0), (0.70, 0.38, 1.0), seed=10)
    builder.ground()
    finish(builder, asset, ['soil_dark'])


def bounds(asset):
    bpy.context.view_layer.update()
    points = [obj.matrix_world @ Vector(corner) for obj in object_tree(asset)
              if obj.type == 'MESH' for corner in obj.bound_box]
    return (Vector(tuple(min(p[i] for p in points) for i in range(3))),
            Vector(tuple(max(p[i] for p in points) for i in range(3))))


def label(name, text, position, category, size):
    curve = bpy.data.curves.new(name + '_Font', 'FONT')
    curve.body, curve.size, curve.extrude = text, size, 0
    curve.materials.append(PALETTE['wood'])
    obj = bpy.data.objects.new(name, curve)
    COLLECTIONS[category].objects.link(obj)
    obj.location = position
    obj[TAG], obj['presentation_only'] = OWNER, True
    obj.hide_select = True
    return obj


def arrange_library():
    # Actual bounding boxes drive shelf spacing, including the large island parts.
    left, limit, gap, y = 10.0, 42.0, 1.4, 10.0
    for category in CATEGORIES:
        assets = [asset for asset in ASSETS if asset['category'] == category]
        label('_Category_' + category, category, (left, y - 1.25, 0.015), category, 0.65)
        x, row_depth = left, 0.0
        for asset in assets:
            asset.location = (0, 0, 0)
            low, high = bounds(asset)
            width, depth = high.x - low.x, high.y - low.y
            if x > left and x + width > limit:
                x, y, row_depth = left, y + row_depth + 2.0, 0.0
            asset.location = (x - low.x, y - low.y, -low.z)
            asset['display_location'], asset['library_version'] = list(asset.location), 2
            label('_Label_' + asset['asset_id'], asset['asset_id'], (x, y - 0.43, 0.012), category, 0.13)
            x += max(width, 0.45) + gap
            row_depth = max(row_depth, depth)
        y += row_depth + 4.0
    bpy.context.view_layer.update()


def main():
    ASSETS.clear()
    kit = kit_collections()
    preflight_and_cleanup(kit)
    create_palette()
    adopt_originals(kit)
    architecture()
    roofs()
    wood()
    stone()
    nature()
    props()
    terrain()
    arrange_library()
    kit['library_version'], kit['asset_count'] = 2, len(ASSETS)
    kit['reference'] = 'References/Low Poly Art/wizard_tower.jpg.jpg'
    kit['assembly_notes'] = 'Meters; front -Y; move Empty roots. Circular radius 2 m. Read pivot/snap properties.'
    print('WIZARD_KIT expanded:', len(ASSETS), 'assets; original architecture preserved.')
    return ASSETS


if __name__ == '__main__':
    main()



