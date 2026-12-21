"""Embercut's offline renderer, run by Blender in a separate process.

    blender -b -noaudio --factory-startup --disable-autoexec --python-exit-code 1 \
        --python room_cycles.py -- room.json output.png width height samples
"""
from functools import lru_cache
from itertools import groupby
import json
from math import cos, radians, sin
import os
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room_data
import room_life
import room_coats
import room_models
import room_mantels
import room_rugs
import room_rug_fibres
from room_mesh import GENERATORS
import room_pillows
import room_throws
from room_curves import boundary, segments
from room_data import WOODS
import room_sky
from room_shading import material, outside, rgb, weather_light


def link(name, data, parent=None, location=(0, 0, 0), collection=None):
    obj = bpy.data.objects.new(name, data)
    (collection if collection is not None else bpy.context.scene.collection).objects.link(obj)
    obj.parent = parent
    obj.location = location
    return obj


def panel(vertices, surface, parent=None):
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(vertices, [], [list(range(len(vertices)))])
    mesh.materials.append(surface)
    mesh.update()
    return link(surface.name, mesh, parent)


@lru_cache(maxsize=None)
def primitive(shape, dims, bevel, taper, surface, quick, outline=()):
    """Instances of the same part share their complete, bevelled mesh."""
    w, d, h = dims
    blade = shape == 'leaf_blade'
    if blade or shape in GENERATORS or shape in ('drape', 'cushion', 'rug_cut'):
        mesh = bpy.data.meshes.new(shape)
        smooth = None
        if shape == 'rug_cut':
            vertices, faces = room_rugs.mesh(outline,dims,soft=True)
            smooth = [False]*len(faces)
        elif blade:
            vertices, faces, ribs = room_models.leaf_blade(dims, draft=quick)
        elif shape in GENERATORS:
            vertices, faces, *flags = GENERATORS[shape](shape, dims)
            if flags:
                smooth = flags[0]
        else:
            generate = room_models.drape if shape == 'drape' else room_models.cushion
            vertices, faces = generate(dims, draft=quick)
        mesh.from_pydata(vertices, [], faces)
        mesh.polygons.foreach_set('use_smooth', [True] * len(faces) if smooth is None else smooth)
        mesh.materials.append(surface)
        if blade:
            mesh.materials.append(material('leaf', '#779145'))
            mesh.polygons.foreach_set('material_index', ribs)
        mesh.update()
        return mesh
    bm = bmesh.new()
    if shape == 'box':
        bmesh.ops.create_cube(bm, size=1)
    elif shape == 'cylinder':
        sides = 10 if max(w, d) < .015 else 24 if max(w, d) < .08 else 48
        if max(w,d) >= .12:
            sides = 96 if max(w,d) >= .28 else 64
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=sides,
                              radius1=.5, radius2=.5 * taper, depth=1)
    else:
        high = surface.name.startswith('globe')
        # Silhouettes of near objects need more samples than little studs.
        segments = 96 if high else 64 if max(dims) >= .15 else 48 if max(dims) >= .055 else 24
        bmesh.ops.create_uvsphere(bm, u_segments=segments,
                                  v_segments=64 if high else segments//2, radius=.5)
    bmesh.ops.scale(bm, vec=Vector((w, d, h)), verts=list(bm.verts))
    bm.normal_update()
    if bevel > (.001 if quick else 1e-5):
        edges = [e for e in bm.edges if shape == 'box' or e.calc_face_angle() > 1.]
        segments = 6 if bevel > .01 else 3 if bevel > .001 else 1
        if quick:
            segments = min(segments, 2)
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=segments,
                        profile=.5, clamp_overlap=True, affect='EDGES')
    bm.normal_update()
    for f in bm.faces:
        # Smooth radiused edges while keeping cabinet faces planar.
        f.smooth = (shape == 'sphere' or
                    (shape == 'cylinder' and abs(f.normal.z) < .9999) or
                    (shape == 'box' and max(map(abs, f.normal)) < .9999))
    mesh = bpy.data.meshes.new(shape)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(surface)
    return mesh


@lru_cache(maxsize=None)
def glb_meshes(path):
    """Import a validated embedded GLB once. Bake hierarchy and bind pose.

    Discard cameras, animation and light data. Linked copies of these evaluated
    meshes can then be scaled to match the planner's exact bounding boxes.
    """
    before = set(bpy.data.objects)
    result = bpy.ops.import_scene.gltf(filepath=path, import_pack_images=True)
    if 'FINISHED' not in result:
        raise ValueError(f'Could not import {Path(path).name}')
    imported = set(bpy.data.objects) - before
    graph = bpy.context.evaluated_depsgraph_get()
    meshes, bounds = [], []
    for obj in imported:
        if obj.type == 'MESH' and obj.data.polygons:
            current = obj.evaluated_get(graph)
            mesh = bpy.data.meshes.new_from_object(current, depsgraph=graph)
            mesh.transform(current.matrix_world)
            if current.matrix_world.to_3x3().determinant() < 0:
                mesh.flip_normals()
            meshes.append(mesh)
            bounds.extend(current.matrix_world @ Vector(c) for c in current.bound_box)
    for obj in imported:
        bpy.data.objects.remove(obj, do_unlink=True)
    if not meshes:
        raise ValueError(f'No renderable surfaces in {Path(path).name}')
    low, high = (Vector(fn(v) for v in zip(*bounds)) for fn in (min, max))
    origin = (low + high) / 2
    origin.z = low.z
    for mesh in meshes:
        mesh.transform(Matrix.Translation(-origin))
    return meshes, tuple(max(.0001, n) for n in high - low)


def reshape(group, item, height):
    """Deform in the model's common frame, retaining part-local axes and UVs."""
    taper, lean = item.get('taper', 0.), item.get('lean', 0.)
    if not (taper or lean):
        return
    import numpy as np

    lean /= group.scale.x
    for part in group.children:
        if part.type == 'LIGHT':
            t = part.location.z / height
            part.location.x = part.location.x * (1 + taper*t) + lean*t
            part.location.y *= 1 + taper*t
        elif part.type == 'MESH':
            mesh = part.data.copy()
            part.data = mesh
            vertices = np.empty((len(mesh.vertices), 3), np.float32)
            mesh.vertices.foreach_get('co', vertices.ravel())
            rot = np.asarray(part.rotation_euler.to_matrix(), np.float32)
            origin = np.asarray(part.location, np.float32)
            coords = vertices @ rot.T + origin
            t = coords[:, 2] / height
            coords[:, :2] *= (1 + taper*t)[:, None]
            coords[:, 0] += lean*t
            vertices[:] = (coords - origin) @ rot
            mesh.vertices.foreach_set('co', vertices.ravel())
            mesh.update()


def add_throw(kind, options, parent, collection=None, source=None):
    if options['throw'] == 'None':
        return
    vertices, faces, slots = room_throws.mesh(options['throw'],options['drape'],detail=True,kind=kind)
    if source:
        import numpy as np
        import room_throw_fit
        meshes, dims = source
        triangles = []
        for mesh in meshes:
            points = np.empty((len(mesh.vertices),3),np.float32)
            mesh.vertices.foreach_get('co',points.ravel())
            mesh.calc_loop_triangles()
            indices = np.empty((len(mesh.loop_triangles),3),np.int32)
            mesh.loop_triangles.foreach_get('vertices',indices.ravel())
            triangles.append((points/dims)[indices])
        fitted = room_throw_fit.fit(vertices,np.concatenate(triangles),options['drape'],options['sofa_front'])
        vertices = (fitted*dims).tolist()
    cloth = bpy.data.meshes.new('Throw')
    cloth.from_pydata(vertices, [], faces)
    for tint in room_throws.palette(options):
        cloth.materials.append(material('weave', tint))
    cloth.polygons.foreach_set('material_index', slots)
    cloth.polygons.foreach_set('use_smooth', [True]*len(faces))
    cloth.update()
    blanket = link('Throw', cloth, parent, collection=collection)
    blanket.modifiers.new('Wool thickness', 'SOLIDIFY').thickness = .004


def model_parts(kind, color, power, shelves, stocked, spin, empty, rows, seed, finish, decor, quick,
                parent=None, collection=None):
    options = dict(decor)
    if kind == 'pillow':
        vertices, faces, slots = room_pillows.mesh(*options['cut'], draft=quick)
        cloth = bpy.data.meshes.new('Pillow')
        cloth.from_pydata(vertices, [], faces)
        for tint in room_pillows.palette(color,options['trim'])[:max(slots)+1]:
            cloth.materials.append(material(options.get('textile','weave'),tint))
        cloth.polygons.foreach_set('material_index', slots)
        cloth.polygons.foreach_set('use_smooth', [True]*len(faces))
        cloth.update()
        link('Pillow', cloth, parent, collection=collection)
        return
    if kind in room_throws.SOFAS:
        add_throw(kind, options, parent, collection)
    parts = room_models.parts(kind, color, detail=True, shelves=shelves,
                              stocked=stocked, spin=spin, empty=empty, rows=rows, seed=seed, decor=decor)
    for shape, loc, size, paint, family, rotation, bevel, taper in parts:
        if family == 'flame' and power == 0:
            continue
        if family == 'fabric' and (shape in ('cushion', 'drape') or max(size) > .55):
            family = 'weave'
        veneer = family if family in room_mantels.shelves.WOODS else ''
        if veneer:
            family = 'wood'
        axis = size.index(max(size)) if family == 'wood' else 0
        if kind=='fireplace' and family=='wood':
            axis = room_mantels.grain_axis(size)
        if family == 'paper' and shape != 'shelf_pages':
            axis = 2
        intensity = power if family in ('flame', 'shade') else 1.
        if family=='flame' and shape=='mantel_coal':
            surface = material('ember',paint,power=intensity)
        elif family == 'shade' and shape in ('fairy_light', 'lantern_glow'):
            surface = material(shape, paint, power=intensity)
        elif family == 'rug':
            surface = material(family, paint, rug=decor)
        elif family == 'wood' and finish != 'original' and not veneer:
            surface = material(family, WOODS[finish], axis, finish=finish)
        else:
            scan = room_mantels.scan(options.get('hearth_style'),veneer or family) if kind=='fireplace' else ''
            surface = material(family, paint, axis, intensity, scan=scan)
        mesh = primitive(shape, tuple(size), bevel, taper, surface, quick, options.get('rug_outline',()))
        part = link(shape, mesh, parent, loc, collection)
        if family == 'rug' and not quick:
            room_rug_fibres.add(size, options, surface, link, parent, loc, collection)
        part.rotation_euler = Euler(tuple(map(radians, rotation)))
        if family in ('flame', 'shade'):
            part.visible_shadow = False


@lru_cache(maxsize=None)
def prototype(*options):
    """A full wall of identical bookshelves needs only one set of books."""
    collection = bpy.data.collections.new(options[0])
    model_parts(*options, collection=collection)
    return collection


def furniture(item, room, actors, quick):
    kind, power = item['kind'], item['power']
    group = link(kind, None, location=(item['x'], item['y'], item['z']))
    group.rotation_euler.z = radians(item['angle'])
    if kind in room_life.MODELS:
        dims=room_models.local_dimensions(item)
        actor=room_coats.Actor(item,group,link,room.get('cue_offset',0.))
        if room_life.moving(item):
            actors.append(actor)
    elif kind == 'glb':
        meshes, dims = glb_meshes(item['path'])
        for mesh in meshes:
            link('Imported', mesh, group)
        if room_throws.sofa(item):
            add_throw(kind,dict(room_models.decor_options(item)),group,source=(meshes,dims))
    else:
        dims = room_models.local_dimensions(item)
        decor = room_models.decor_options(item)
        if kind == 'rug':
            scale = (item['w']/dims[0],item['d']/dims[1])
            decor += (('rug_scale',scale),)
        options = (kind, item['color'], power if kind in room_models.LIGHTS else 1.,
                   item.get('shelves', 0), item.get('stocked', True),
                   item.get('spin', 0), tuple(item.get('empty', ())),
                   tuple(item.get('rows', ())), item.get('seed', 0),
                   item.get('finish', 'original'), decor, quick)
        if item.get('taper') or item.get('lean'):
            model_parts(*options, parent=group)
        else:
            group.instance_type = 'COLLECTION'
            group.instance_collection = prototype(*options)
    group.scale = tuple(item[k] / n for k, n in zip('wdh', dims))
    if kind in room_models.LIGHTS and power and not (kind == 'tree' and item.get('lights') == 'Off'):
        loc, watts, color, radius = room_models.LIGHTS[kind]
        if kind == 'tree':
            # Trace local pools of light between the needles. Sample across
            # the whole string and share the fixture's total power.
            bulbs = [(pos, tint) for shape, pos, _, tint, *_ in
                     room_models.parts(kind, item['color'], detail=True, decor=decor)
                     if shape == 'fairy_light']
            points = bulbs[::max(1, len(bulbs)//26)]
            for pos, tint in points:
                glow = bpy.data.lights.new('String light', 'POINT')
                glow.energy = .75 * watts * power / len(points)
                glow.color = rgb(tint)
                glow.shadow_soft_size = .027 * min(group.scale)
                link('String light',glow,group,pos)
            if points:
                watts *= .25
            color = {'Ice blue':'#9ddcff', 'Candlelight':'#ffac54'}.get(item.get('lights'),color)
        light = bpy.data.lights.new(kind, 'POINT')
        light.energy = watts * power
        light.color = rgb(color)
        light.shadow_soft_size = radius * min(group.scale)
        link(kind, light, group, loc)
    reshape(group, item, dims[2])
    if kind in ('window', 'glassdoor', 'opening'):
        w, d, h = dims
        if kind != 'opening':
            wet = room.get('intensity', .6) if room.get('weather') in ('Rain', 'Storm', 'Hurricane') else 0.
            panel([(-w/2, d/2, 0), (w/2, d/2, 0), (w/2, d/2, h), (-w/2, d/2, h)],
                  material('glass', '#fafaff', power=power, wet=wet), group)
        if room['daylight'] and power:
            sky = bpy.data.lights.new('Window light', 'AREA')
            sky.shape = 'RECTANGLE'
            sky.size, sky.size_y = w * .97, h * .97
            sky.color = room_sky.light_color(room,(.71,.83,1.))
            # The glass attenuates both this emitter and direct sunlight.
            _, fill = weather_light(room)
            sky.energy = 18 * room['daylight'] * item['w'] * item['h'] * fill
            if kind == 'opening':
                sky.energy *= power
            emitter = link('Window light', sky, group, (0, d+.015, h/2))
            emitter.rotation_euler.x = radians(-90)


def walls(room):
    """Adjacent trims and shells meet on a shared mitre, including returns."""
    edges = segments(room)
    normals = [Vector((a[1]-b[1], b[0]-a[0])).normalized() for _, a, b in edges]
    joints = []
    for i, (_, point, _) in enumerate(edges):
        bisector = normals[i-1] + normals[i]
        # Clamp spikes at near-reversals. Both connected walls still share
        # the same point, even when the perfect mitre is impractically long.
        guide = bisector / max(.2, bisector.dot(normals[i]))
        joints.append((Vector(point), guide))
    joints.append(joints[0])
    start = 0
    for index, group in groupby(edges, key=lambda edge: edge[0]):
        end = start + len(list(group))
        wall(room, index, joints[start:end+1])
        start = end


def sweep(path, profile, surface):
    """Extrude a closed moulding profile along a wall or circular arc."""
    vertices = [(*(xy + direction * depth), z) for xy, direction in path for depth, z in profile]
    n = len(profile)
    faces = []
    for i in range(0, len(vertices)-n, n):
        for j in range(n):
            a, b = i+j, i+(j+1)%n
            faces.append((a, b, b+n, a+n))
    faces += [tuple(reversed(range(n))), tuple(range(len(vertices)-n, len(vertices)))]
    mesh = bpy.data.meshes.new(surface.name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(surface)
    if len(path) > 2:
        # Only smooth along the length, retaining crisp moulding details.
        for face in mesh.polygons:
            face.use_smooth = face.index < len(faces)-2
        for edge in mesh.edges:
            a, b = edge.vertices
            edge.use_edge_sharp = a%n == b%n
    mesh.update()
    link(surface.name, mesh)


def wall(room, index, path):
    """Sweep along one wall, cutting out every aperture, including transoms."""
    first, last = path[0][0], path[-1][0]
    tangent = (last - first).normalized()
    normal = Vector((-tangent.y, tangent.x))
    length, height = (last-first).length, room['height']
    plaster = material('plaster', room['wall'])
    trim = material('paint', '#eee8dc')
    holes, breaks = [], {0., length}
    for item in room['objects']:
        if item['kind'] not in room_data.OPENINGS or item['wall'] != index:
            continue
        centre = (Vector((item['x'], item['y'])) - first).dot(tangent)
        left, right = centre - item['w']/2, centre + item['w']/2
        holes.append((left, right, item['z'], item['z']+item['h']))
        breaks.update([left, right])

    def segment(left, right):
        # Curved walls have no apertures and keep their full series of joints.
        if left <= 1.e-6 and right >= length-1.e-6:
            return path
        return [path[0] if left <= 1.e-6 else (first + tangent*left, normal),
                path[-1] if right >= length-1.e-6 else (first + tangent*right, normal)]

    def board(left, right, bottom, top):
        if min(right-left, top-bottom) > 1.e-6:
            sweep(segment(left, right), [(0, bottom), (0, top), (-.16, top), (-.16, bottom)], plaster)

    vertices = sorted(breaks)
    for left, right in zip(vertices, vertices[1:]):
        column = sorted((z, top) for l, r, z, top in holes if l < right and r > left)
        bottom = 0
        for z, top in column:
            board(left, right, bottom, z)
            bottom = top
        board(left, right, bottom, height)
    for top_trim in (False, True):
        # Carry mouldings through segment boundaries, stopping only for
        # casings that actually meet the skirting or cornice.
        start = 0
        for left, right, z, top in sorted(holes) + [(length+.065, length, 0, height)]:
            if top_trim and top < height-.18 or not top_trim and z > .2:
                continue
            if left-.065 > start+1.e-6:
                if top_trim:
                    profile = [(0, height-.09), (.015, height-.09), (.018, height-.084),
                               (.018, height-.071), (.024, height-.068), (.026, height-.059),
                               (.041, height-.041), (.059, height-.032), (.067, height-.025),
                               (.067, height), (0, height)]
                else:
                    profile = [(0, 0), (.024, 0), (.024, .018), (.021, .022), (.014, .022),
                               (.014, .089), (.019, .091), (.019, .098), (.014, .102),
                               (.014, .107), (.010, .11), (0, .11)]
                sweep(segment(start, left-.065), profile, trim)
            start = right+.065


def build(room, quick=False):
    scene = bpy.context.scene
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    poly = boundary(room)
    floor = room['floor']
    panel([(x, y, 0) for x, y in poly], material(floor, room_data.FLOORS[floor]))
    panel([(x, y, room['height']) for x, y in reversed(poly)],
          material('ceiling', '#fff5e9', power=room['ambient']))
    walls(room)
    if extent:=room_life.ground(room):
        room_coats.yard(extent,panel)
        room_coats.grass(room,extent,link)
    actors=[]
    for item in room['objects']:
        furniture(item, room, actors, quick)
    scene.world = bpy.data.worlds.new('Landscape')
    outside(scene.world, room)
    if room['sun']:
        light = bpy.data.lights.new('Sun', 'SUN')
        light.angle = radians(1.2)
        sun_scale, _ = weather_light(room)
        light.energy = 5.8 * room['sun'] * sun_scale
        base = Vector((.71, .85, 1.)).lerp(Vector((1., .56, .24)), room['warmth'])
        light.color = room_sky.light_color(room,base,direct=True)
        az, alt = radians(room['azimuth']), radians(room['altitude'])
        direction = Vector((cos(az)*cos(alt), sin(az)*cos(alt), sin(alt)))
        sun = link('Sun', light)
        sun.rotation_euler = direction.to_track_quat('Z', 'Y').to_euler()
    scene.camera = link('Camera', bpy.data.cameras.new('Lens'))
    aim(scene,room['cameras'][room['active']])
    return actors


def aim(scene, shot):
    camera = scene.camera.data
    camera.sensor_fit = 'HORIZONTAL'
    camera.sensor_width = 36
    camera.lens = shot['lens']
    camera.clip_start = .005
    camera.clip_end = 500
    scene.camera.location = (shot['x'], shot['y'], shot['z'])
    camera.dof.use_dof = False
    target = Vector((shot['tx'], shot['ty'], shot['tz']))
    sight = target - scene.camera.location
    scene.camera.rotation_euler = sight.to_track_quat('-Z', 'Y').to_euler()
    if shot.get('aperture'):
        camera.dof.use_dof = True
        camera.dof.focus_distance = sight.length
        camera.dof.aperture_fstop = shot['aperture']
        camera.dof.aperture_blades = 9


def configure_device(cycles):
    """Probe only a requested backend. Never change saved Blender preferences."""
    backend = os.environ.get('EMBERCUT_CYCLES_DEVICE', 'CPU').strip().upper()
    if backend == 'CPU':
        return
    if backend in {'CUDA', 'OPTIX', 'HIP', 'METAL', 'ONEAPI'}:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        try:
            prefs.compute_device_type = backend
            devices = prefs.get_devices_for_type(backend)
            if any(device.type == backend for device in devices):
                for device in devices:
                    device.use = device.type == backend
                cycles.device = 'GPU'
                return
        except (TypeError, RuntimeError, ValueError):
            pass
    print(f'{backend} unavailable, rendering with CPU.', flush=True)


def render(source, output, width, height, samples, *extra):
    raw = json.loads(Path(source).read_text('utf-8'))
    # The host validated these layers and baked them into outside.png. Keep
    # their presence for the transparent film pass without importing Qt here.
    garden = raw.pop('garden', None)
    room = room_data.editable(raw, files=True)
    if garden:
        room['garden'] = garden
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    # Preserve true subpixel visibility, including imported models, glass,
    # foliage and depth of field, when compositing the moving background.
    scene.render.film_transparent = room_data.outdoor_plate(room)
    scene.render.image_settings.color_mode = 'RGBA' if scene.render.film_transparent else 'RGB'
    scene.render.image_settings.compression = 18
    scene.render.filepath = str(Path(output).resolve())
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.view_settings.exposure = room['exposure']
    cycles = scene.cycles
    configure_device(cycles)
    cycles.samples = int(samples)
    # The short passes keep Cycles lighting, materials and denoising. Spend
    # less time tessellating upholstery and tracing secondary reflections.
    quick = cycles.samples <= 4
    cycles.use_denoising = True
    cycles.use_adaptive_sampling = not quick
    cycles.adaptive_threshold = .035
    cycles.max_bounces = 4 if quick else 6
    cycles.diffuse_bounces = 2 if quick else 3
    cycles.glossy_bounces = 2 if quick else 3
    cycles.sample_clamp_indirect = 5
    cycles.caustics_reflective = False
    cycles.caustics_refractive = False
    scene.render.use_persistent_data = bool(extra)
    actors=build(room, quick)
    if extra and extra[0]=='--poses':
        # Keep materials, acceleration structures and the camera alive for
        # the shot. Publish only complete files to the downstream encoder.
        for i in range(int(extra[1])):
            if i:
                for actor in actors:
                    actor.pose(i/24.)
            render_view(cycles)
            os.replace(output,Path(output).with_name(f'pose-{i}.png'))
        return
    render_view(cycles)
    for n, index in enumerate(extra, start=1):
        aim(scene,room['cameras'][int(index)])
        scene.render.filepath = str(Path(output).resolve().with_name(f'shot-{n}.png'))
        render_view(cycles)


def render_view(cycles):
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError:
        if cycles.device != 'GPU':
            raise
        # E.g. a large imported model exhausted device memory.
        cycles.device = 'CPU'
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    render(*sys.argv[sys.argv.index('--') + 1:])
