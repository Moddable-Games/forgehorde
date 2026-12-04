"""Inside Blender (run.py starts it with --background): a dense generated mesh made clean.

    Blender -b --factory-startup --python-exit-code 1 -P blender_clean.py -- <settings.json>

settings: {"input": glb, "outdir": dir, "faces": n, "method": "quads"|"triangles",
           "texture": px, "normals": bool, "device": "gpu"|"cpu"}

1. The GLB's meshes joined into one: the original (high).
2. A copy rebuilt with fewer faces (low): QuadriFlow (the method after Instant Meshes, built into
   Blender) for even quads that follow the shape, or a collapse decimate for triangles that keep
   the outline exactly. The copy is welded first (glTF splits vertices along UV seams). When
   QuadriFlow refuses a surface (more than two faces on an edge, flipped faces), it is closed by
   voxel remesh and tried again; if that fails too, triangles.
3. The low mesh unwrapped (Smart UV Project).
4. The original's colour baked onto the low mesh's texture (Cycles, selected to active: every
   texel looks back at the original along the normal), and with normals on, the original's
   surface detail as a tangent-space normal map.
5. clean.glb (base colour, and the normal map), stats.json and preview.png: the original, the
   clean mesh with its baked texture, and its wireframe.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

S = json.loads(Path(sys.argv[sys.argv.index("--") + 1]).read_text())
OUT = Path(S["outdir"])


def say(line):
    print(line, file=sys.stderr, flush=True)


def faces_of(obj):
    return len(obj.data.polygons)


def only(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def diagonal(obj):
    corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    lo = Vector([min(c[i] for c in corners) for i in range(3)])
    hi = Vector([max(c[i] for c in corners) for i in range(3)])
    return (hi - lo).length, lo, hi


# ---- 1. the original, as one mesh ------------------------------------------------------------

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=S["input"])
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not meshes:
    sys.exit("the GLB has no meshes")
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if len(meshes) > 1:
    bpy.ops.object.join()
high = bpy.context.view_layer.objects.active
high.name = "original"
for o in list(bpy.context.scene.objects):   # empties and cameras from the importer
    if o is not high:
        bpy.data.objects.remove(o, do_unlink=True)
before = faces_of(high)
size, lo, hi = diagonal(high)
say(f"original: {before:,} faces, {len(high.data.vertices):,} vertices, {len(high.data.materials)} materials")

# ---- 2. fewer faces --------------------------------------------------------------------------

target = int(S["faces"])
low = high.copy()
low.data = high.data.copy()
low.name = "clean"
bpy.context.scene.collection.objects.link(low)
low.data.materials.clear()
only(low)


remeshed_by = []
# glTF stores vertices split along UV seams and hard edges, so the imported surface is cut apart
# along them: weld it back first (the importer's custom normals go too: they belong to the old
# vertices)
bpy.ops.mesh.customdata_custom_splitnormals_clear()
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.remove_doubles(threshold=size * 1e-5)
bpy.ops.mesh.delete_loose()
bpy.ops.mesh.normals_make_consistent(inside=False)
bpy.ops.object.mode_set(mode="OBJECT")


def quadriflow():
    """QuadriFlow on `low`, True if it ran. Blender's check before it refuses any edge shorter
    than 0.0001 units (an absolute length), so a small model is scaled up to about 10 units for
    it and back down afterwards."""
    k = 10.0 / size
    low.scale = (k, k, k)
    only(low)
    bpy.ops.object.transform_apply(scale=True)
    result = bpy.ops.object.quadriflow_remesh(target_faces=target, use_mesh_symmetry=False,
                                              use_preserve_sharp=True, use_preserve_boundary=True,
                                              smooth_normals=False, seed=0)
    low.scale = (1 / k, 1 / k, 1 / k)
    bpy.ops.object.transform_apply(scale=True)
    return "FINISHED" in result and faces_of(low) > 0


def voxel_surface():
    """A closed copy of the surface (voxel remesh, about 150 cells across), for meshes with
    holes, loose parts or faces crossing each other, which QuadriFlow refuses."""
    voxel = size / 150
    mod = low.modifiers.new("closed", "REMESH")
    mod.mode = "VOXEL"
    mod.voxel_size = voxel
    only(low)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=voxel * 0.01)   # the voxel surface repeats vertices where cells meet
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    say(f"closed surface: {faces_of(low):,} faces")


def decimate():
    ratio = min(1.0, target / max(1, faces_of(low)))
    say(f"collapse decimate to {ratio:.3f} of the faces...")
    if ratio < 0.15:
        say(f"warning: {target:,} faces is under 15% of the original's {faces_of(low):,}; busy models tear at this "
            f"cut (tested: 6% mangled a 48k-face kiosk, 25% kept it): try {int(faces_of(low) * 0.25):,}")
    mod = low.modifiers.new("decimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    only(low)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    remeshed_by.append("collapse decimate")


if S["method"] == "quads":
    say(f"QuadriFlow to about {target:,} faces...")
    if quadriflow():
        remeshed_by.append("QuadriFlow")
    else:
        say("QuadriFlow refused the surface as it is (holes, loose parts or crossing faces): closing it first")
        voxel_surface()
        remeshed_by.append("voxel remesh")
        if quadriflow():
            remeshed_by.append("QuadriFlow")
        else:
            say("QuadriFlow refused the closed surface too: triangles instead")
            decimate()
else:
    decimate()
after = faces_of(low)
quads = sum(1 for p in low.data.polygons if len(p.vertices) == 4)
say(f"clean mesh: {after:,} faces ({quads / max(1, after):.0%} quads)")
bpy.ops.object.shade_smooth()

# ---- 3. unwrap -------------------------------------------------------------------------------

bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004, area_weight=0.0, scale_to_bounds=True)
bpy.ops.object.mode_set(mode="OBJECT")

# ---- 4. bake ---------------------------------------------------------------------------------

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 16
scene.cycles.device = "CPU"
if S.get("device") == "gpu":
    prefs = bpy.context.preferences.addons["cycles"].preferences
    try:
        prefs.compute_device_type = "METAL"
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        scene.cycles.device = "GPU"
    except Exception as e:   # no Metal: the CPU bakes it
        say(f"GPU bake not available ({e}); baking on the CPU")
px = int(S["texture"])
material = bpy.data.materials.new("clean")
material.use_nodes = True
nodes, links = material.node_tree.nodes, material.node_tree.links
bsdf = nodes["Principled BSDF"]
low.data.materials.append(material)


def bake_into(name, colourspace, kind, **opts):
    image = bpy.data.images.new(name, px, px, alpha=False, float_buffer=False)
    image.colorspace_settings.name = colourspace
    node = nodes.new("ShaderNodeTexImage")
    node.image = image
    for n in nodes:
        n.select = False
    node.select = True
    nodes.active = node
    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    say(f"baking {name} ({px} px)...")
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=size * 0.01,
                        max_ray_distance=size * 0.03, margin=8, **opts)
    return node


def show_input(name):
    """Every material of the original sends its Principled `name` input straight out as light,
    so an emission bake records that value whatever the surface is (a diffuse-colour bake gives
    black on metallic surfaces). Returns a function that puts the materials back."""
    undo = []
    for mat in high.data.materials:
        if not mat or not mat.use_nodes:
            continue
        tree = mat.node_tree
        out = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL" and n.is_active_output), None)
        bsdf = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if not out or not bsdf:
            continue
        was = out.inputs["Surface"].links[0].from_socket if out.inputs["Surface"].links else None
        emit = tree.nodes.new("ShaderNodeEmission")
        source = bsdf.inputs[name]
        if source.links:
            tree.links.new(source.links[0].from_socket, emit.inputs["Color"])
        else:
            v = source.default_value
            emit.inputs["Color"].default_value = (v[0], v[1], v[2], 1) if hasattr(v, "__len__") else (v, v, v, 1)
        tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
        undo.append((tree, emit, out, was))

    def restore():
        for tree, emit, out, was in undo:
            tree.nodes.remove(emit)
            if was:
                tree.links.new(was, out.inputs["Surface"])
    return restore


restore = show_input("Base Color")
colour = bake_into("basecolor", "sRGB", "EMIT")
restore()
links.new(colour.outputs["Color"], bsdf.inputs["Base Color"])
normal = None
if S.get("normals"):
    normal = bake_into("normal", "Non-Color", "NORMAL", normal_space="TANGENT")
    mapping = nodes.new("ShaderNodeNormalMap")
    links.new(normal.outputs["Color"], mapping.inputs["Color"])
    links.new(mapping.outputs["Normal"], bsdf.inputs["Normal"])
bsdf.inputs["Roughness"].default_value = 0.8
nodes.active = colour   # the texture Workbench shows in the preview
for node in (colour, normal):
    if node:
        node.image.filepath_raw = str(OUT / f"{node.image.name}.png")
        node.image.file_format = "PNG"
        node.image.save()

# ---- 5. results ------------------------------------------------------------------------------

only(low)
bpy.ops.export_scene.gltf(filepath=str(OUT / "clean.glb"), export_format="GLB", use_selection=True,
                          export_image_format="AUTO", export_apply=True)


def preview():
    """original | clean, textured | clean, wireframe: Workbench, the camera on the front-right."""
    scene.render.engine = "BLENDER_WORKBENCH"
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.color_type = "TEXTURE"
    scene.render.resolution_x, scene.render.resolution_y = 768, 768
    scene.render.film_transparent = False
    scene.world = scene.world or bpy.data.worlds.new("world")
    centre = (lo + hi) / 2
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    scene.collection.objects.link(cam)
    cam.data.lens = 50
    direction = Vector((0.9, -1.4, 0.6)).normalized()
    cam.location = centre + direction * size * 1.6
    cam.rotation_euler = (centre - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    wire = low.copy()
    wire.data = low.data.copy()
    scene.collection.objects.link(wire)
    mod = wire.modifiers.new("wire", "WIREFRAME")
    mod.thickness = size * 0.0015
    mod.use_replace = True
    dark = bpy.data.materials.new("wire")
    dark.diffuse_color = (0.05, 0.05, 0.06, 1)
    wire.data.materials.clear()
    wire.data.materials.append(dark)
    grey = low.copy()
    grey.data = low.data.copy()
    scene.collection.objects.link(grey)
    shot = []
    for name, show in (("original", [high]), ("clean", [low]), ("wire", [grey, wire])):
        for o in (high, low, wire, grey):
            o.hide_render = o not in show
        if name == "wire":
            shading.color_type = "MATERIAL"
            grey.data.materials.clear()
            pale = bpy.data.materials.new("pale")
            pale.diffuse_color = (0.85, 0.85, 0.85, 1)
            grey.data.materials.append(pale)
        path = OUT / f".preview-{name}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        shot.append(path)
    return shot


try:
    shots = [str(p) for p in preview()]
except Exception as e:   # the preview is a convenience; the mesh is the result
    say(f"no preview: {e}")
    shots = []

(OUT / ".blender.json").write_text(json.dumps({
    "faces_before": before, "faces_after": after, "quad_share": round(quads / max(1, after), 3),
    "vertices_after": len(low.data.vertices), "remeshed_by": remeshed_by, "texture_px": px,
    "normal_map": bool(normal), "uv_islands_method": "Smart UV Project", "shots": shots}))
say("done")
