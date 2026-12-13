"""A reusable low-poly architecture library, inspired by wizard_tower.jpg.

Run in Blender's Text Editor. Dimensions are in meters (one Blender unit).
All fronts face -Y; all asset origins are centered at their base, Z=0.
Move an asset's Empty root to move all of its parts together.

Wall radius: 2 m; thickness: 0.24 m; story height: 3 m.
To assemble: stack wall roots in 3 m steps. Parent a door/frame to a door
wall root at (0, -2, 0), or a window to a window wall at (0, -2, 1).
The circular modules also serve as reusable round house/story sections.
Rerunning rebuilds this script's tagged assets inside WIZARD_KIT only.
"""

import math
import bpy
import bmesh
from mathutils import Vector

OWNER = 'codex_wizard_architecture_v1'
TAG = 'wizard_kit_generator'
RADIUS = 2.0
THICKNESS = 0.24
STORY_HEIGHT = 3.0
SIDES = 24


def owned(item):
    return item.get(TAG) == OWNER


def descendants(collection):
    result = {collection}
    for child in collection.children:
        result.update(descendants(child))
    return result


def prepare_collection():
    kit = bpy.data.collections.get('WIZARD_KIT')
    if kit is None:
        kit = bpy.data.collections.new('WIZARD_KIT')
    if kit not in tuple(bpy.context.scene.collection.children):
        bpy.context.scene.collection.children.link(kit)
    architecture = next((child for child in kit.children
                         if child.name == 'ARCHITECTURE' or
                         (owned(child) and child.get('role') == 'architecture')), None)
    if architecture is None:
        architecture = bpy.data.collections.new('ARCHITECTURE')
        kit.children.link(architecture)
        architecture[TAG] = OWNER
        architecture['role'] = 'architecture'

    # Only remove generated objects whose every collection is inside this kit.
    # Objects also linked outside the kit, or parented to outside objects, are
    # preserved rather than silently altering another user's scene content.
    inside = descendants(kit)
    candidates = {obj for obj in kit.all_objects
                  if owned(obj) and all(c in inside for c in obj.users_collection)}
    removable = set(candidates)
    while True:
        protected = {obj for obj in removable
                     if any(child not in removable for child in obj.children)}
        if not protected:
            break
        removable.difference_update(protected)
    if any(obj.parent is not None and obj.parent not in candidates for obj in candidates):
        raise RuntimeError('A generated asset is parented outside the kit. Unparent it before rebuilding.')
    if removable != candidates or any(owned(obj) and obj not in candidates
                                      for obj in kit.all_objects):
        raise RuntimeError('A generated asset is shared outside WIZARD_KIT or has '
                           'non-generated children. Unshare it before rebuilding.')
    for obj in list(removable):
        mesh = obj.data if obj.type == 'MESH' else None
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh is not None and mesh.users == 0:
            bpy.data.meshes.remove(mesh)
    return architecture


def material(name, color, metallic=0.0, emission=0.0):
    existing = next((mat for mat in bpy.data.materials
                     if owned(mat) and mat.get('palette_name') == name), None)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new('Wizard_' + name)
    mat[TAG] = OWNER
    mat['palette_name'] = name
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1.0)
    shader.inputs['Roughness'].default_value = 0.85
    shader.inputs['Metallic'].default_value = metallic
    if emission:
        shader.inputs['Emission Color'].default_value = (*color, 1.0)
        shader.inputs['Emission Strength'].default_value = emission
    return mat


def create_palette():
    return {
        'plaster': material('Cream_Plaster', (0.62, 0.53, 0.40)),
        'plaster_alt': material('Cream_Plaster_Shade', (0.58, 0.49, 0.37)),
        'wood': material('Warm_Timber', (0.29, 0.13, 0.055)),
        'wood_light': material('Golden_Wood', (0.42, 0.21, 0.085)),
        'stone': material('Warm_Gray_Stone', (0.36, 0.33, 0.29)),
        'stone_alt': material('Warm_Gray_Stone_Shade', (0.29, 0.28, 0.26)),
        'glass': material('Amber_Window', (1.0, 0.62, 0.12), emission=0.3),
        'iron': material('Dark_Iron', (0.12, 0.105, 0.09), metallic=0.5),
    }


class MeshBuilder:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.material_ids = []

    def face(self, points, material_id=0):
        start = len(self.vertices)
        self.vertices.extend(points)
        self.faces.append(tuple(range(start, len(self.vertices))))
        self.material_ids.append(material_id)

    def prism(self, polygon, front=-0.16, back=0.0, material_id=0):
        # Polygon coordinates are (X, Z), counterclockwise from the front.
        near = [(x, front, z) for x, z in polygon]
        far = [(x, back, z) for x, z in polygon]
        self.face(near, material_id)
        self.face(list(reversed(far)), material_id)
        for i in range(len(polygon)):
            j = (i + 1) % len(polygon)
            self.face([near[i], far[i], far[j], near[j]], material_id)

    def box(self, xmin, xmax, zmin, zmax, front=-0.16, back=0.0, material_id=0):
        self.prism([(xmin, zmin), (xmax, zmin), (xmax, zmax), (xmin, zmax)],
                   front, back, material_id)

    def finish(self, name, root, collection, materials):
        mesh = bpy.data.meshes.new(name + '_Mesh')
        mesh.from_pydata(self.vertices, [], self.faces)
        for mat in materials:
            mesh.materials.append(mat)
        for polygon, material_id in zip(mesh.polygons, self.material_ids):
            polygon.material_index = material_id
        # Weld seams, recalculate outward normals, and bake export triangles.
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.000001)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        obj.parent = root
        obj[TAG] = OWNER
        for polygon in mesh.polygons:
            polygon.use_smooth = False
        return obj


def asset_root(name, position, collection, description):
    root = bpy.data.objects.new(name, None)
    collection.objects.link(root)
    root.location = position
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.22
    root[TAG] = OWNER
    root['description'] = description
    root['units'] = 'meters; 1 Blender unit = 1 meter'
    root['front'] = '-Y'
    return root


def arch_outline(width, height, bottom=0.0, steps=8):
    radius = width / 2.0
    spring = bottom + height - radius
    return [(-radius, bottom), (radius, bottom)] + [
        (radius * math.cos(math.pi * i / steps),
         spring + radius * math.sin(math.pi * i / steps))
        for i in range(steps + 1)
    ]


def wall_module(name, position, collection, palette, opening=None):
    root = asset_root(name, position, collection,
                      'Circular wall: 4 m diameter, 3 m high, 0.24 m thick.')
    root['stack_height'] = STORY_HEIGHT
    root['radius'] = RADIUS
    builder = MeshBuilder()
    angles = [-math.pi + 2 * math.pi * i / SIDES for i in range(SIDES + 1)]
    if opening:
        width, sill, height = opening
        half = width / 2
        spring = sill + height - half
        edge = math.asin(half / RADIUS)
        angles += [math.asin(half * math.cos(math.pi * i / 8) / RADIUS)
                   for i in range(9)]
        root['opening_width'] = width
        root['opening_height'] = height
        root['insert_location'] = [0.0, -RADIUS, sill]
    else:
        sill, spring, edge = 0.0, 0.0, -1.0
    angles = sorted(set(round(angle, 10) for angle in angles))

    def point(radius, angle, z):
        return (radius * math.sin(angle), -radius * math.cos(angle), z)

    def roof(angle):
        if opening and abs(abs(angle) - edge) < 1e-8:
            return spring
        if opening and abs(angle) <= edge + 1e-8:
            x = RADIUS * math.sin(angle)
            return spring + math.sqrt(max(0.0, half * half - x * x))
        return spring

    def vertical(a, b, low_a, low_b, high_a, high_b, material_id):
        if max(high_a - low_a, high_b - low_b) < 1e-8:
            return
        for radius in (RADIUS, RADIUS - THICKNESS):
            builder.face([point(radius, a, low_a), point(radius, b, low_b),
                          point(radius, b, high_b), point(radius, a, high_a)], material_id)

    def horizontal(a, b, za, zb):
        builder.face([point(RADIUS, a, za), point(RADIUS - THICKNESS, a, za),
                      point(RADIUS - THICKNESS, b, zb), point(RADIUS, b, zb)])

    for i, (a, b) in enumerate(zip(angles, angles[1:])):
        gap = opening is not None and abs((a + b) / 2) < edge
        shade = 1 if i % 5 == 0 else 0
        if not opening:
            vertical(a, b, 0, 0, STORY_HEIGHT, STORY_HEIGHT, shade)
            horizontal(a, b, 0, 0)
        else:
            ra, rb = roof(a), roof(b)
            vertical(a, b, 0, 0, sill, sill, shade)
            if not gap:
                vertical(a, b, sill, sill, ra, rb, shade)
            vertical(a, b, ra, rb, STORY_HEIGHT, STORY_HEIGHT, shade)
            if sill > 0 or not gap:
                horizontal(a, b, 0, 0)
            if gap:
                if sill > 0:
                    horizontal(a, b, sill, sill)
                horizontal(a, b, ra, rb)
        horizontal(a, b, STORY_HEIGHT, STORY_HEIGHT)
    if opening:
        for angle in (-edge, edge):
            builder.face([point(RADIUS, angle, sill),
                          point(RADIUS - THICKNESS, angle, sill),
                          point(RADIUS - THICKNESS, angle, spring),
                          point(RADIUS, angle, spring)])
    builder.finish(name + '_Wall', root, collection,
                   [palette['plaster'], palette['plaster_alt']])
    return root


def arched_window(position, collection, palette):
    root = asset_root('Window_Arched_01', position, collection,
                      '1.0 m wide, 1.4 m high; amber pane, timber frame and mullions.')
    pane = MeshBuilder()
    pane.prism(arch_outline(0.80, 1.20, bottom=0.10), front=-0.065, back=-0.02)
    pane.finish('Window_Arched_01_Pane', root, collection, [palette['glass']])
    frame = MeshBuilder()
    # The ring has a real open center, filled by a separate amber pane.
    outer = arch_outline(1.0, 1.4)
    inner = arch_outline(0.80, 1.20, bottom=0.10)
    for i in range(len(outer)):
        j = (i + 1) % len(outer)
        frame.prism([outer[i], outer[j], inner[j], inner[i]], front=-0.13, back=0.03)
    frame.box(-0.035, 0.035, 0.10, 1.30, front=-0.10, back=-0.06)
    frame.box(-0.40, 0.40, 0.54, 0.60, front=-0.10, back=-0.06)
    frame.box(-0.40, 0.40, 0.89, 0.95, front=-0.10, back=-0.06)
    frame.box(-0.58, 0.58, 0.0, 0.10, front=-0.22, back=0.04)
    frame.finish('Window_Arched_01_Timber', root, collection, [palette['wood_light']])
    return root


def arched_door(position, collection, palette):
    root = asset_root('Door_Arched_01', position, collection,
                      '1.2 m wide, 2.3 m high; separate planks and iron handle.')
    planks = MeshBuilder()
    half, spring = 0.60, 1.70
    for i in range(6):
        left = -half + i * 0.20 + 0.006
        right = left + 0.188
        top = [(right + (left - right) * j / 4,
                spring + math.sqrt(max(0, half ** 2 -
                       (right + (left - right) * j / 4) ** 2))) for j in range(5)]
        planks.prism([(left, 0.0), (right, 0.0)] + top,
                     front=-0.10, back=0.04, material_id=i % 2)
    planks.finish('Door_Arched_01_Planks', root, collection,
                  [palette['wood_light'], palette['wood']])
    iron = MeshBuilder()
    for z in (0.45, 1.35):
        iron.box(-0.53, -0.15, z, z + 0.065, front=-0.13, back=-0.105)
    iron.box(0.29, 0.38, 0.92, 1.08, front=-0.15, back=-0.105)
    # An eight-sided ring handle keeps the hardware deliberately low-poly.
    for i in range(8):
        a, b = 2 * math.pi * i / 8, 2 * math.pi * (i + 1) / 8
        iron.prism([(0.335 + r * math.cos(t), 0.97 + r * math.sin(t))
                    for r, t in ((0.09, a), (0.09, b), (0.055, b), (0.055, a))],
                   front=-0.20, back=-0.16)
    iron.finish('Door_Arched_01_Iron', root, collection, [palette['iron']])
    return root


def stone_door_frame(position, collection, palette):
    root = asset_root('Door_Frame_Stone_01', position, collection,
                      'Fits the door wall opening; 1.28 m clear width, 2.36 m clear height.')
    builder = MeshBuilder()
    inner, outer, spring = 0.64, 0.90, 1.72
    for side in (-1, 1):
        for i in range(4):
            x0, x1 = sorted((side * inner, side * outer))
            builder.box(x0, x1, i * spring / 4 + (0.006 if i else 0.0),
                        (i + 1) * spring / 4 - 0.006,
                        front=-0.24, back=0.06, material_id=i % 2)
    for i in range(7):
        a = math.pi * i / 7 + 0.006
        b = math.pi * (i + 1) / 7 - 0.006
        polygon = [(r * math.cos(t), spring + r * math.sin(t))
                   for r, t in ((inner, a), (outer, a), (outer, b), (inner, b))]
        builder.prism(polygon, front=-0.24, back=0.06, material_id=i % 2)
    builder.finish('Door_Frame_Stone_01_Blocks', root, collection,
                   [palette['stone'], palette['stone_alt']])
    return root


def wooden_beam(name, position, start, end, collection, palette):
    root = asset_root(name, position, collection,
                      'Reusable chamfered timber; local front -Y; thickness 0.24 m.')
    start, end = Vector(start), Vector(end)
    axis = (end - start).normalized()
    u = Vector((0, 1, 0))
    v = axis.cross(u).normalized()
    profile = [(-0.08, -0.12), (0.08, -0.12), (0.12, -0.08), (0.12, 0.08),
               (0.08, 0.12), (-0.08, 0.12), (-0.12, 0.08), (-0.12, -0.08)]
    near = [tuple(start + u * a + v * b) for a, b in profile]
    far = [tuple(end + u * a + v * b) for a, b in profile]
    builder = MeshBuilder()
    builder.face(near)
    builder.face(list(reversed(far)))
    for i in range(8):
        j = (i + 1) % 8
        builder.face([near[i], near[j], far[j], far[i]], i % 2)
    base_z = min(vertex[2] for vertex in builder.vertices)
    builder.vertices = [(x, y, z - base_z) for x, y, z in builder.vertices]
    builder.finish(name + '_Timber', root, collection, [palette['wood'], palette['wood_light']])
    root['beam_length'] = (end - start).length
    return root


def decorative_stone(name, position, polygon, collection, palette):
    root = asset_root(name, position, collection,
                      'Shallow faceted masonry accent; back plane Y=0 for wall mounting.')
    builder = MeshBuilder()
    builder.prism(polygon, front=-0.13, back=0.0)
    builder.finish(name + '_Stone', root, collection, [palette['stone']])
    return root


def main():
    collection = prepare_collection()
    palette = create_palette()
    wall_module('Wall_Circular_Plain_01', (0, 0, 0), collection, palette)
    wall_module('Wall_Circular_Window_01', (5.5, 0, 0), collection, palette,
                opening=(1.10, 1.0, 1.45))
    wall_module('Wall_Circular_Door_01', (11, 0, 0), collection, palette,
                opening=(1.28, 0.0, 2.36))
    arched_window((0, 6, 0), collection, palette)
    arched_door((2.6, 6, 0), collection, palette)
    stone_door_frame((5.4, 6, 0), collection, palette)
    wooden_beam('Beam_Vertical_01', (8, 6, 0), (0, 0, 0), (0, 0, 3), collection, palette)
    wooden_beam('Beam_Horizontal_01', (11, 6, 0), (-1.5, 0, 0.12),
                (1.5, 0, 0.12), collection, palette)
    wooden_beam('Beam_Diagonal_01', (0, 10, 0), (-1, 0, 0.12),
                (1, 0, 2.72), collection, palette)
    decorative_stone('Wall_Stone_Wide_01', (3, 10, 0),
                     [(-0.32, 0.04), (-0.25, 0), (0.28, 0), (0.34, 0.05),
                      (0.32, 0.25), (0.24, 0.30), (-0.28, 0.28), (-0.34, 0.22)],
                     collection, palette)
    decorative_stone('Wall_Stone_Tall_01', (5.4, 10, 0),
                     [(-0.16, 0.05), (-0.10, 0), (0.13, 0), (0.18, 0.07),
                      (0.16, 0.46), (0.11, 0.52), (-0.12, 0.49), (-0.18, 0.42)],
                     collection, palette)
    decorative_stone('Wall_Stone_Irregular_01', (8, 10, 0),
                     [(-0.25, 0.08), (-0.13, 0), (0.17, 0.02), (0.28, 0.13),
                      (0.23, 0.34), (0.04, 0.40), (-0.21, 0.32), (-0.29, 0.19)],
                     collection, palette)
    print('WIZARD_KIT: created 12 modular architecture assets. '
          'Move the Empty roots to assemble; front direction is -Y.')


if __name__ == '__main__':
    main()


