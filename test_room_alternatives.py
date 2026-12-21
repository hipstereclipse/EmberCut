"""Coverage, ordering and repeatability of the room builder swap choices."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from copy import deepcopy
import unittest

import room_alternatives as swaps
import room_data as data
import room_models as models


class RoomAlternativesTest(unittest.TestCase):
    def test_every_model_has_distinct_reusable_choices(self):
        room = data.default_room(False)
        for kind in models.MODELS:
            obj = data.model(kind,3,0)
            original = deepcopy(obj)
            with self.subTest(kind=kind):
                choices = list(swaps.alternatives(obj))
                self.assertEqual(obj,original)
                self.assertGreaterEqual(len(choices),2)
                self.assertEqual(len({name for name,_,_ in choices}),len(choices))
                self.assertEqual(len({(k,repr(sorted(s.items()))) for _,k,s in choices}),len(choices))
                for name,k,settings in choices:
                    item = obj.copy() if k==kind else data.model(k,3,0)
                    item.update(settings)
                    data.place(room,item,3,0)
                    room['objects'] = [item]
                    data.validate(room)
                    offered = [label for label,_,_ in swaps.alternatives(item)]
                    self.assertNotIn(name,offered)
                    self.assertGreaterEqual(len(offered),2)

    def test_similar_models_take_priority(self):
        self.assertEqual(swaps.related('chair')[0],'diningchair')
        self.assertIn('loveseat',swaps.related('chair'))
        self.assertEqual(set(swaps.related('shelf')),set(models.SHELVES)-{'shelf'})
        self.assertEqual(set(swaps.related('door')),{'glassdoor','opening'})
        window = data.model('window',1,0)
        self.assertEqual([s['window_style'] for _,_,s in swaps.alternatives(window)],
                         list(models.WINDOW_STYLES[1:]))
        hearth = list(swaps.alternatives(data.model('fireplace',1,1)))
        self.assertEqual([s['hearth_style'] for _,_,s in hearth[:-1]],list(models.HEARTH_STYLES[1:]))
        self.assertEqual(hearth[-1][1],'stove')
        bird = data.model('wildlife-cardinal',1,1,action='still',
                          cues=[dict(state='crest',start=3.,duration=2.)])
        self.assertEqual(next(swaps.alternatives(bird))[1],'wildlife-jay')

    @unittest.skipUnless('rug' in models.DECOR,'No rug designs in this build')
    def test_rug_default_and_photo_tint(self):
        import room_rugs
        rug = data.model('rug',1,1)
        designs = {name:settings for name,_,settings in swaps.alternatives(rug)}
        self.assertNotIn('Atlas wool',designs)
        self.assertEqual(designs['Cochineal']['rug_pattern'],'Kilim')
        if getattr(room_rugs,'PHOTOS',{}):
            first,second = list(room_rugs.PHOTOS.values())[:2]
            self.assertEqual(designs[first]['color'],'#ffffff')
            rug.update(designs[first])
            rug['color'] = '#b8a881'
            designs = {name:settings for name,_,settings in swaps.alternatives(rug)}
            self.assertEqual(designs[second]['color'],rug['color'])
            self.assertNotIn(first,designs)


if __name__=='__main__':
    unittest.main()
