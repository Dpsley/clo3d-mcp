"""Render a cloth-only, Z-up OBJ from export_for_game in Blender 5.x.

blender --background --factory-startup --python render_tee.py -- garment.obj proof.png
"""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

if not bpy.app.background:
    raise RuntimeError("Run as a background script")
args = sys.argv[sys.argv.index("--")+1:]
source, output = (Path(arg).resolve() for arg in args[:2])
if output.exists() or output.suffix.lower() != ".png":
    raise ValueError("Choose a new PNG file")

vertices, faces, panels = [], [], []
group = ""
with source.open(encoding="utf-8-sig") as file:
    for line in file:
        if line.startswith("v "):
            vertices.append(Vector(tuple(map(float, line.split()[1:4]))))
        if line.startswith("g "):
            group = line[2:].strip()
        if line.startswith("f "):
            faces.append([int(item.split("/")[0])-1 for item in line.split()[1:]])
            panels.append(group)
if set(panels) != {"Front", "Back", "Left sleeve", "Right sleeve", "Neck binding"}:
    raise ValueError("Use the five-piece tee from draft_tshirt without an avatar")
center = Vector([(min(v[i] for v in vertices)+max(v[i] for v in vertices))*.5 for i in range(3)])
vertices = [v-center for v in vertices]
scene = bpy.data.scenes.new("Studio")
scene.world = bpy.data.worlds.new("Softbox")
scene.world.color = (.28, .31, .35)
scene.render.engine = "CYCLES"
scene.cycles.samples = 18
scene.cycles.max_bounces = 4
scene.cycles.use_denoising = True
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -.82
scene.render.resolution_x = 1480
scene.render.resolution_y = 760
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.render.filepath = str(output)


def place(name, data, location):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    return obj


def light(name, location, energy, size, color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy, data.size, data.color = energy, size, color
    obj = place(name, data, location)
    obj.rotation_euler = (-obj.location).to_track_quat("-Z", "Y").to_euler()


def material(name, color, wire=False):
    data = bpy.data.materials.new(name)
    data.use_nodes = True
    nodes = data.node_tree.nodes
    link = data.node_tree.links.new
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = .83
    shader.inputs["Sheen Weight"].default_value = .13
    blend = nodes.new("ShaderNodeMixRGB")
    if wire:
        lines = nodes.new("ShaderNodeWireframe")
        lines.use_pixel_size = False
        lines.inputs["Size"].default_value = .00055
        blend.inputs[1].default_value = (*color, 1)
        blend.inputs[2].default_value = (.02, .10, .16, 1)
        link(lines.outputs["Fac"], blend.inputs[0])
    else:
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 420
        noise.inputs["Detail"].default_value = 2
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .3
        bump.inputs["Distance"].default_value = .00045
        link(noise.outputs["Fac"], bump.inputs["Height"])
        link(bump.outputs["Normal"], shader.inputs["Normal"])
        blend.inputs[1].default_value = (*[s*.67 for s in color], 1)
        blend.inputs[2].default_value = (*[s*1.35 for s in color], 1)
        link(noise.outputs["Fac"], blend.inputs[0])
    link(blend.outputs[0], shader.inputs["Base Color"])
    return data


for wire in [False, True]:
    name = "Simulation" if wire else "Cotton"
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    colors = [(.56, .68, .69), (.18, .38, .44)] if wire else [(.017, .114, .125), (.014, .042, .065)]
    for color in colors:
        mesh.materials.append(material(name, color, wire))
    for poly, panel in zip(mesh.polygons, panels):
        poly.material_index = int(panel == "Neck binding")
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=.00002)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    item = place(name, mesh, (.378 if wire else -.378, 0, 0))
    item.rotation_euler.z = -.37 if wire else .36
    if not wire:
        modifier = item.modifiers.new("Knit edges", "SUBSURF")
        modifier.render_levels = 2
    solid = item.modifiers.new("Fabric weight", "SOLIDIFY")
    solid.thickness = .00135
    solid.offset = -.6
light("Key", (-1.6, -1.6, 2.2), 175, 1.65, (1, .95, .88))
light("Fill", (2.1, -1.4, .45), 88, 1.7, (.81, .92, 1))
light("Edge", (.35, .9, 1.5), 185, 1.35, (1, .97, .87))
camera = place("Camera", bpy.data.cameras.new("Camera"), (0, -3, .46))
camera.rotation_euler = (-camera.location).to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = 1.49
scene.camera = camera
bpy.ops.render.render(write_still=True, scene=scene.name)
