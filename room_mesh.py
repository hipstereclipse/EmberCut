"""Shared procedural parts used by both the placement view and Cycles.

Each generator returns local vertices in metres and indexed faces, optionally
followed by a smooth-shading flag per face. The draft uses either triangles or
quads throughout a given mesh so it can be projected in one vectorized pass.
"""
import room_armor
import room_balconies
import room_chandelier
import room_detail
import room_carving
import room_evergreen
import room_halloween
import room_keepsakes
import room_tree
import room_furnishings
import room_rails
import room_rugs
import room_seasonal
import room_shelf_mesh
import room_stairs
import room_table_mesh
import room_tabletop
import room_wall
import room_life
import room_sofas
import room_mantels
import room_mantel_masonry
import room_mantel_moderne
import room_mantel_tile
import room_mantel_home
import room_mantel_ranch
import room_mantel_shelves

GENERATORS = {
    shape: module.mesh
    for module in (room_mantels, room_mantel_masonry, room_mantel_moderne, room_mantel_tile,
                   room_mantel_home, room_mantel_ranch, room_mantel_shelves,
                   room_sofas, room_carving, room_evergreen, room_halloween, room_keepsakes, room_tree,
                   room_armor, room_balconies, room_chandelier, room_detail, room_furnishings, room_rails,
                   room_seasonal, room_shelf_mesh, room_stairs, room_table_mesh, room_tabletop, room_wall)
    for shape in module.SHAPES
}
GENERATORS.update(dict.fromkeys(room_life.MODELS,room_life.part))
GENERATORS.update(dict.fromkeys(room_rugs.SHAPES,room_rugs.woven_mesh))
