"""Run in Blender to build a modular, four-meter low-poly tree."""

import math
import bpy


def ensure_collection(name, parent):
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
    if collection not in tuple(parent.children):
        parent.children.link(collection)
    return collection


def create_material(name, color):
    # New materials avoid changing materials used by existing scene objects.
    material = bpy.data.materials.new(name)
    material.diffuse_color = color
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = color
    shader.inputs['Roughness'].default_value = 0.9
    return material


def create_mesh_object(name, vertices, faces, collection, material, root):
    mesh = bpy.data.meshes.new(name + '_Mesh')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.data.materials.append(material)
    obj.parent = root
    # Geometry is baked into mesh coordinates: unit scale, base-centered origins.
    for polygon in mesh.polygons:
        polygon.use_smooth = False
    return obj


def create_trunk(name, collection, material, root, height=1.9, sides=7):
    vertices = []
    for z, radius in ((0.0, 0.24), (height, 0.14)):
        for index in range(sides):
            angle = 2.0 * math.pi * index / sides
            vertices.append((radius * math.cos(angle), radius * math.sin(angle), z))
    faces = [tuple(reversed(range(sides))), tuple(range(sides, sides * 2))]
    for index in range(sides):
        next_index = (index + 1) % sides
        faces.append((index, next_index, next_index + sides, index + sides))
    return create_mesh_object(name, vertices, faces, collection, material, root)


def create_canopy_mass(name, center, radii, rotation, collection, material, root):
    # An eight-sided, triangulated ellipsoid creates a deliberately faceted crown.
    sides = 8
    vertices = [(center[0], center[1], center[2] + radii[2])]
    for ring in range(1, 4):
        latitude = math.pi * ring / 4
        for index in range(sides):
            angle = 2.0 * math.pi * index / sides
            x = radii[0] * math.sin(latitude) * math.cos(angle)
            y = radii[1] * math.sin(latitude) * math.sin(angle)
            vertices.append((
                center[0] + x * math.cos(rotation) - y * math.sin(rotation),
                center[1] + x * math.sin(rotation) + y * math.cos(rotation),
                center[2] + radii[2] * math.cos(latitude),
            ))
    bottom = len(vertices)
    vertices.append((center[0], center[1], center[2] - radii[2]))
    faces = []
    for index in range(sides):
        next_index = (index + 1) % sides
        faces.append((0, 1 + index, 1 + next_index))
        for ring in range(2):
            upper = 1 + ring * sides
            lower = upper + sides
            faces.extend([
                (upper + index, lower + index, lower + next_index),
                (upper + index, lower + next_index, upper + next_index),
            ])
        faces.append((bottom, 17 + next_index, 17 + index))
    return create_mesh_object(name, vertices, faces, collection, material, root)


def create_tree(name, collection, trunk_material, canopy_material, position=(0, 0, 0)):
    # The Empty groups separate meshes and serves as the export pivot at the base.
    root = bpy.data.objects.new(name, None)
    collection.objects.link(root)
    root.location = position
    root.empty_display_type = 'PLAIN_AXES'
    root.empty_display_size = 0.35
    create_trunk(name + '_Trunk', collection, trunk_material, root)

    masses = [
        ((-0.30, 0.00, 2.25), (0.95, 0.80, 0.80), 0.10),
        ((0.35, 0.08, 2.80), (0.85, 0.75, 0.85), 0.35),
        ((-0.12, -0.04, 3.30), (0.65, 0.60, 0.70), -0.15),
    ]
    for index, (center, radii, rotation) in enumerate(masses, start=1):
        create_canopy_mass(
            f'{name}_Canopy_{index:02d}', center, radii, rotation,
            collection, canopy_material, root,
        )
    return root


def main():
    forest = ensure_collection('FOREST_KIT', bpy.context.scene.collection)
    trees = ensure_collection('TREES', forest)
    trunk_material = create_material('Forest_Trunk_Brown', (0.24, 0.105, 0.045, 1.0))
    canopy_material = create_material('Forest_Canopy_Green', (0.12, 0.36, 0.075, 1.0))
    create_tree('Tree_01', trees, trunk_material, canopy_material)


if __name__ == '__main__':
    main()
