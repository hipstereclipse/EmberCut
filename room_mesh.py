"""Shared procedural parts used by both the placement view and Cycles.

Each generator returns local vertices in metres and indexed faces, optionally
followed by a smooth-shading flag per face. The draft uses either triangles or
quads throughout a given mesh so it can be projected in one vectorized pass.
"""
import room_armor
import room_detail
import room_furnishings
import room_seasonal
import room_shelf_mesh
import room_table_mesh
import room_tabletop
import room_wall

GENERATORS = {
    shape: module.mesh
    for module in (room_armor, room_detail, room_furnishings, room_seasonal, room_shelf_mesh,
                   room_table_mesh, room_tabletop, room_wall)
    for shape in module.SHAPES
}
