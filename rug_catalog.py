"""Shared, portable textile IDs for photographic floors and the 3D Room Builder."""
from pathlib import Path

ART = Path(__file__).resolve().parent / 'scenes' / 'rugs'
DESIGNS = {
    'tabriz': 'Tabriz · medallion',
    'atlas': 'Atlas · stripes',
    'sisal': 'Coastal braid',
    'savon': 'Savonnerie · floral',
    'indigo': 'Indigo kilim',
    'tartan': 'Highland tartan',
    'lattice': 'Beni Ourain · lattice',
    'scene_studio': 'Architect’s studio',
    'scene_executive': 'Art Deco office',
    'scene_tower': 'Astronomer’s tower',
    'scene_riad': 'Atlas garden riad',
    'scene_manor': 'Autumn château',
    'scene_tea': 'Bamboo retreat',
    'scene_nordic': 'Birch hideaway',
    'scene_brownstone': 'Brooklyn brownstone',
    'scene_boathouse': 'Cape Cod boathouse',
    'scene_captain': 'Captain’s quarters',
    'scene_piano': 'Central Park piano',
    'scene_parlor': 'Christmas Eve',
    'scene_noel': 'Christmas hearth',
    'scene_newsroom': 'City desk at midnight',
    'scene_cabin': 'Classic cabin',
    'scene_room': 'Classic room',
    'scene_ryokan': 'First snow in Kyoto',
    'scene_mariner': 'Fjord boathouse',
    'scene_fjordlodge': 'Fjord great room',
    'scene_chalet': 'Glacier chalet',
    'scene_atrium': 'Glasshouse lounge',
    'scene_longhall': 'Highland banquet hall',
    'scene_bedchamber': 'Highland castle',
    'scene_shire': 'Hillside burrow',
    'scene_desert': 'Joshua Tree',
    'scene_coast': 'Keeper’s cottage',
    'scene_loft': 'Manhattan loft',
    'scene_penthouse': 'Manhattan penthouse',
    'scene_aerie': 'Manhattan sky lounge',
    'scene_jardin': 'Marrakesh riad',
    'scene_snowbarn': 'Moonlit mountain barn',
    'scene_libraryhall': 'Oxford gallery',
    'scene_observatory': 'Prague attic',
    'scene_study': 'Rainy library',
    'scene_hacienda': 'Sonoran hacienda',
    'scene_elven': 'Woodland palace',
}


# The 3D editor builds these six finishes procedurally. Its flat swatches
# let photographic scenes use the same patterns without loading a 3D room.
WEAVES = {
    'weave_berber': 'Atlas wool',
    'weave_kilim': 'Cochineal',
    'weave_trellis': 'Indigo lattice',
    'weave_pinstripe': 'Coastal linen',
    'weave_border': 'Cypress',
    'weave_solid': 'Oatmeal',
}


def texture_path(design):
    if design not in DESIGNS and design not in WEAVES:
        raise ValueError('Unknown rug design.')
    return ART / (design + '.png')
