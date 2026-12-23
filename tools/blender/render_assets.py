# SPDX-License-Identifier: GPL-3.0-or-later
"""Render picture sets for lessons. Runs inside Blender:

    blender -b --factory-startup --python-exit-code 1 -P render_assets.py -- job.json

The lesson scenes place, light and move these pictures, so each one is
rendered once and reused in every lesson and language.
"""

import json
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def reset(size, samples, transparent=True, ambient=0.0, ambient_color=(0.6, 0.7, 1.0), denoise=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    render = scene.render
    render.engine = "CYCLES"
    render.resolution_x, render.resolution_y = size
    render.resolution_percentage = 100
    render.film_transparent = transparent
    render.image_settings.file_format = "PNG"
    render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = not transparent or denoise
    scene.cycles.max_bounces = 4
    scene.view_settings.view_transform = "Standard"
    use_graphics_card(scene)
    world = bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    background.inputs["Color"].default_value = (*ambient_color, 1)
    background.inputs["Strength"].default_value = ambient
    return scene


def use_graphics_card(scene):
    preferences = bpy.context.preferences.addons.get("cycles")
    if preferences is None:
        return
    preferences = preferences.preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            preferences.compute_device_type = kind
            preferences.get_devices()
        except TypeError:
            continue
        cards = [device for device in preferences.devices if device.type == kind]
        if cards:
            for device in preferences.devices:
                device.use = device.type == kind
            scene.cycles.device = "GPU"
            return


def link(data, name, location=(0, 0, 0)):
    item = bpy.data.objects.new(name, data)
    item.location = location
    bpy.context.scene.collection.objects.link(item)
    return item


def aim(item, target=(0, 0, 0)):
    item.rotation_euler = (Vector(target) - item.location).to_track_quat("-Z", "Y").to_euler()


def camera(location, target=(0, 0, 0), lens=50):
    data = bpy.data.cameras.new("camera")
    data.lens = lens
    item = link(data, "camera", location)
    aim(item, target)
    bpy.context.scene.camera = item
    return item


def sunlight(direction, strength, color=(1.0, 0.96, 0.9), spread=0.5):
    """Light arriving from `direction` (a vector pointing towards the Sun)."""
    data = bpy.data.lights.new("sun", "SUN")
    data.energy, data.color, data.angle = strength, color, math.radians(spread)
    item = link(data, "sun", Vector(direction) * 10)
    aim(item)
    return item


def material(name, color, roughness=0.7, glow=None, strength=0.0):
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    shader = result.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Specular IOR Level"].default_value = 0.2
    if glow:
        shader.inputs["Emission Color"].default_value = (*glow, 1)
        shader.inputs["Emission Strength"].default_value = strength
    return result


def save(path):
    bpy.context.scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


# --- picture sets -----------------------------------------------------------


def box(name, size, location, skin, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    item = bpy.context.object
    item.name = name
    item.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        item.modifiers.new("bevel", "BEVEL").width = bevel
    item.data.materials.append(skin)
    return item


def prism(name, width, depth, height, location, skin):
    """A roof: a triangle pushed along its depth."""
    w, d = width / 2, depth / 2
    points = [(-w, -d, 0), (w, -d, 0), (0, -d, height), (-w, d, 0), (w, d, 0), (0, d, height)]
    faces = [(0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (1, 4, 5, 2), (0, 3, 4, 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.materials.append(skin)
    return link(mesh, name, location)


def town(job, out):
    """A small town under moonlight. The sky is left empty for the stars."""
    reset(
        (job["size"], job["size"] * 9 // 16),
        job["samples"],
        ambient=0.16,
        ambient_color=(0.16, 0.24, 0.55),
        denoise=True,
    )
    chance = random.Random(8)
    walls = [
        material(f"wall{i}", c, 0.9)
        for i, c in enumerate([(0.32, 0.30, 0.36), (0.42, 0.34, 0.30), (0.24, 0.30, 0.38), (0.36, 0.36, 0.32)])
    ]
    roofs = [material(f"roof{i}", c, 0.8) for i, c in enumerate([(0.16, 0.08, 0.08), (0.09, 0.10, 0.17), (0.18, 0.12, 0.07)])]
    window = material("window", (1, 0.7, 0.3), glow=(1.0, 0.58, 0.20), strength=1.15)
    unlit = material("unlit", (0.03, 0.04, 0.07), 0.3)
    leaves = material("leaves", (0.05, 0.12, 0.08), 1.0)
    trunk = material("trunk", (0.10, 0.06, 0.04), 1.0)
    grass = material("grass", (0.05, 0.09, 0.08), 1.0)
    hill = material("hill", (0.05, 0.07, 0.12), 1.0)
    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 30, 0))
    bpy.context.object.data.materials.append(grass)
    for x, y, wide, high in ((-22, 48, 26, 6.5), (8, 55, 34, 8.0), (32, 46, 24, 5.5)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, location=(x, y, 0))
        mound = bpy.context.object
        mound.scale = (wide, 8, high)
        bpy.ops.object.shade_smooth()
        mound.data.materials.append(hill)
    for row, y in enumerate((9.0, 13.5, 18.5)):
        x = -17.0 - row * 3
        while x < 17 + row * 3:
            wide, deep, high = chance.uniform(2.0, 2.9), 2.4, chance.uniform(1.5, 2.5) + row * 0.25
            skin = chance.choice(walls)
            place = y + chance.uniform(-0.5, 0.5)
            box("house", (wide, deep, high), (x, place, high / 2), skin)
            prism("roof", wide * 1.16, deep * 1.16, chance.uniform(0.8, 1.2), (x, place, high), chance.choice(roofs))
            for k in range(2):
                spot = (x + (k - 0.5) * wide * 0.46, place - deep / 2 - 0.02, high * 0.56)
                box("window", (0.42, 0.04, 0.55), spot, window if chance.random() < 0.62 else unlit, 0)
            if chance.random() < 0.5:
                box("chimney", (0.24, 0.24, 0.8), (x + wide * 0.28, place, high + 0.75), skin)
            x += wide + chance.uniform(0.35, 1.5)
    for _ in range(26):
        x, y = chance.uniform(-18, 18), chance.choice((6.9, 11.2, 16.0))
        tall = chance.uniform(0.9, 1.7)
        bpy.ops.mesh.primitive_cylinder_add(radius=0.07, depth=tall * 0.5, location=(x, y, tall * 0.25))
        bpy.context.object.data.materials.append(trunk)
        for level in range(3):
            bpy.ops.mesh.primitive_cone_add(
                vertices=24,
                radius1=tall * (0.42 - level * 0.09),
                depth=tall * 0.55,
                location=(x, y, tall * (0.55 + level * 0.28)),
            )
            bpy.ops.object.shade_smooth()
            bpy.context.object.data.materials.append(leaves)
    sunlight((0.45, -0.55, 0.75), 1.7, color=(0.62, 0.74, 1.0), spread=3)
    camera((0, -7.5, 4.2), target=(0, 14, 5.6), lens=32)
    save(out / "000.png")


def student(job, out):
    """A student in a dark room turning left while holding up a ball."""
    reset((job["size"], job["size"]), job["samples"], transparent=False, ambient=0.10, ambient_color=(0.18, 0.24, 0.55))
    skin = material("skin", (0.48, 0.27, 0.16), 0.6)
    hair = material("hair", (0.02, 0.015, 0.02), 0.5)
    shirt = material("shirt", (0.06, 0.34, 0.50), 0.8)
    trousers = material("trousers", (0.05, 0.06, 0.12), 0.9)
    white = material("ball", (0.92, 0.92, 0.90), 0.5)
    floor = material("floor", (0.17, 0.12, 0.10), 0.7)
    wall = material("wall", (0.16, 0.18, 0.28), 0.9)
    wood = material("wood", (0.22, 0.12, 0.06), 0.6)
    metal = material("metal", (0.35, 0.28, 0.16), 0.4)
    bulb = material("bulb", (1, 0.9, 0.7), glow=(1.0, 0.78, 0.45), strength=14)
    bpy.ops.mesh.primitive_plane_add(size=16)
    bpy.context.object.data.materials.append(floor)
    box("wall", (16, 0.1, 8), (0, 4.0, 4), wall, 0)
    box("rug", (3.6, 3.6, 0.03), (-0.9, 0, 0.015), material("rug", (0.20, 0.07, 0.12), 1.0), 0.01)
    # Lamp on a small table, on the right: it plays the part of the Sun.
    box("table", (1.0, 1.0, 0.08), (2.7, 0, 1.12), wood)
    for dx in (-0.4, 0.4):
        for dy in (-0.4, 0.4):
            box("leg", (0.07, 0.07, 1.1), (2.7 + dx, dy, 0.55), wood)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.05, depth=0.75, location=(2.7, 0, 1.53))
    bpy.context.object.data.materials.append(metal)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24, radius=0.24, location=(2.7, 0, 2.10))
    bpy.ops.object.shade_smooth()
    glow_ball = bpy.context.object
    glow_ball.data.materials.append(bulb)
    glow_ball.visible_shadow = False
    data = bpy.data.lights.new("lamp", "POINT")
    data.energy, data.color, data.shadow_soft_size = 190, (1.0, 0.80, 0.52), 0.2
    link(data, "lamp", (2.7, 0, 2.10))

    body = link(None, "body", (-0.9, 0, 0))

    def part(shape, skin_, location, scale=(1, 1, 1), rotation=(0, 0, 0), **options):
        getattr(bpy.ops.mesh, f"primitive_{shape}_add")(location=location, rotation=rotation, **options)
        item = bpy.context.object
        item.scale = scale
        bpy.ops.object.shade_smooth()
        item.data.materials.append(skin_)
        item.parent = body
        return item

    def limb(skin_, start, end, radius):
        a, b = Vector(start), Vector(end)
        turn = (b - a).to_track_quat("Z", "Y").to_euler()
        part("cylinder", skin_, (a + b) / 2, rotation=turn, radius=radius, depth=(b - a).length, vertices=32)
        for spot in (a, b):
            part("uv_sphere", skin_, spot, radius=radius, segments=32, ring_count=16)

    # The student faces +X, towards the lamp.
    for side in (-0.14, 0.14):
        limb(trousers, (0, side, 0.10), (0, side, 0.86), 0.115)
        part("uv_sphere", hair, (0.07, side, 0.07), (1.5, 0.9, 0.6), radius=0.12)
    limb(shirt, (0, 0, 0.92), (0, 0, 1.34), 0.235)
    limb(skin, (0, 0, 1.45), (0, 0, 1.62), 0.075)
    part("uv_sphere", skin, (0.02, 0, 1.80), (0.95, 0.88, 1.05), radius=0.215, segments=48, ring_count=24)
    part("uv_sphere", hair, (-0.035, 0, 1.86), (1.0, 0.98, 0.98), radius=0.222, segments=48, ring_count=24)
    part("uv_sphere", skin, (0.222, 0, 1.79), radius=0.032)
    for side in (-0.075, 0.075):
        part("uv_sphere", hair, (0.205, side, 1.835), radius=0.022)
    limb(shirt, (0, 0.24, 1.40), (0.05, 0.31, 1.12), 0.075)
    limb(skin, (0.05, 0.31, 1.12), (0.12, 0.27, 0.88), 0.055)
    limb(shirt, (0, -0.24, 1.42), (0.32, -0.18, 1.62), 0.075)
    limb(skin, (0.32, -0.18, 1.62), (0.66, -0.05, 2.02), 0.055)
    part("uv_sphere", skin, (0.68, -0.04, 2.05), radius=0.075)
    part("uv_sphere", white, (0.74, 0, 2.27), radius=0.19, segments=64, ring_count=32)

    camera((0.6, -7.6, 3.6), target=(0.72, 0, 1.28), lens=50)
    for degrees in job["frames"]:
        body.rotation_euler = (0, 0, math.radians(degrees))
        save(out / f"{degrees:03d}.png")


SETS = {f.__name__: f for f in (town, student)}


def main():
    job = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text(encoding="utf-8"))
    out = Path(job["out"])
    out.mkdir(parents=True, exist_ok=True)
    SETS[job["set"]](job, out)


main()
