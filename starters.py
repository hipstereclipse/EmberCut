"""Scene chooser metadata. Build fresh editable clips only on selection."""
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import util

if TYPE_CHECKING:
    from scenery import Scene


@dataclass(frozen=True)
class Starter:
    layered = False
    key: str
    name: str
    group: str
    poster: Path
    fireplace: bool
    keywords: str
    spec: 'Scene | None' = None

    def project(self):
        if self.spec:
            import scenery
            clip = self.spec.clip()
            if self.fireplace:
                return scenery.fireplace_project(clip)
        elif self.fireplace:
            from props import winter_scene
            return winter_scene(cabin=self.key == 'cabin')
        else:
            clip = dict(name=self.name, track='V1', start=0, duration=16,
                        path=str(util.LIB/'views'/(self.key+'.mp4')))
        project = util.baseproject(self.name)
        project.update(clips=[clip], media=[clip['path']])
        return project


_CLASSICS = (
    ('room', 'Winter chamber', 'Castles & fantasy', 'medieval castle Christmas pine'),
    ('cabin', 'Alpine cabin', 'Cabins & retreats', 'winter mountain lake oak'),
    ('aurora', 'Arctic lights', 'Night skies', 'aurora northern lights'),
    ('dawn', 'Forest at dawn', 'Forests', 'morning sunrise trees'),
    ('peaks', 'Moonlit Alps', 'Night skies', 'night mountains moon'),
    ('rose', 'Coastal sunset', 'Land & water', 'sea ocean coast'),
)


def originals(full: bool):
    rows = []
    for key, name, group, tags in _CLASSICS:
        fire = key in ('room', 'cabin')
        folder = util.LIB/('props' if fire else 'views')
        poster = folder/(key+'-preview.jpg')
        if not poster.is_file():
            poster = folder/(key+'.png')
        kind = 'fireplace hearth snow weather window candle cat' if fire else 'landscape loop'
        rows.append(Starter(key, name, group, poster, fire, f'{name} {group} {kind} {tags}'.casefold()))
    if full and (util.ROOT/'scenery.py').is_file():
        import scenery
        for spec in scenery.SCENES:
            poster = scenery.ART/'posters'/(spec.key+'.jpg')
            tags = [spec.name, spec.group, spec.keywords, spec.tub, spec.primary, spec.secondary, 'weather',
                    scenery.WEATHER[spec.weather]]
            if spec.windows:
                tags.append('window')
            if spec.fireplace:
                box = scenery.HEARTHS[spec.key]
                tags.extend(('fireplace hearth mantel', box.wood))
                if box.skew:
                    tags.append('angled perspective')
                if spec.group == 'Wide rooms':
                    tags.append('wide angle spacious distant open interior')
            rows.append(Starter(spec.key, spec.name, spec.group, poster if poster.is_file() else spec.path,
                                spec.fireplace, ' '.join(tags).casefold(), spec))
    return tuple(rows)


def catalog(full: bool):
    """Include the layered arrangements without allocating any project clips."""
    rows = originals(full)
    if full and (util.ROOT/'scenery.py').is_file():
        import scene_recipes
        rows += scene_recipes.catalog()
    return rows
