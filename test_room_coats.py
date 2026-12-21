"""Bind-space surface and movement contracts shared with the Cycles process."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import unittest
import numpy as np

import room_fur
import room_life as life
import room_view


class CoatTests(unittest.TestCase):
    def test_deforming_follicles_and_eyes(self):
        for kind,info in life.MODELS.items():
            if not life.animal(kind):
                continue
            for draft in (True,False):
                with self.subTest(kind=kind,draft=draft):
                    color=info[-1]
                    obj=dict(kind=kind,action='still',color=color)
                    rest=life.mesh(obj,draft=draft)
                    v,faces,slots,palette=rest
                    names=np.asarray([m for _,m in palette])
                    source=life.SOURCES[kind]
                    if 'iris' in names:
                        uv=source.eye_coords(kind,color,draft)
                        self.assertEqual(uv.shape,(len(v),2))
                        self.assertTrue(np.isfinite(uv).all())
                        iris=faces[(names=='iris')[slots]]
                        if len(iris):
                            self.assertGreater(np.max(np.linalg.norm(uv[iris],axis=-1)),.85)
                            pupil=faces[(names=='pupil')[slots]]
                            self.assertGreater(np.max(np.linalg.norm(uv[pupil],axis=-1)),.16)
                            self.assertEqual(np.any((names=='cornea')[slots]),not draft)
                    if not np.isin(names,['fur','feather']).any():
                        continue
                    coat=room_fur.Coat(kind,color,draft,rest,limit=1100)
                    self.assertTrue(np.all(coat.radius>0))
                    self.assertTrue(np.isfinite(coat.profile).all())
                    np.testing.assert_allclose(coat.w.sum(1),1.,atol=1.e-6)
                    move=dict(obj,action=next(iter(life.ACTIONS[kind])))
                    posed=life.mesh(move,1.27,draft=draft)
                    self.assertTrue(np.array_equal(faces,posed[1]))
                    self.assertTrue(np.array_equal(slots,posed[2]))
                    self.assertEqual(palette,posed[3])
                    curves=coat.points(posed[0])
                    self.assertTrue(np.isfinite(curves).all())
                    self.assertGreaterEqual(curves[:,:,2].min(),0.)
                    # Advancing the clock must not resample the groom.
                    again=coat.points(life.mesh(move,7.27,draft=draft)[0])
                    np.testing.assert_allclose(curves,again,atol=1.e-6)
                    root=np.einsum('ij,ijk->ik',coat.w,posed[0][coat.anchor])
                    self.assertLess(np.median(np.linalg.norm(curves[:,0]-root,axis=1)),.0015)

    def test_coat_phase_and_viewer(self):
        for breed in ('fox','robin','siamese','cat','monarch'):
            kind='wildlife-'+breed
            obj=dict(kind=kind,color=life.MODELS[kind][-1])
            for fine in (False,True):
                with self.subTest(kind=kind,fine=fine):
                    a=room_view.living(obj,.71,fine)
                    b=room_view.living(dict(obj,phase=.71),0.,fine)
                    self.assertTrue(np.isfinite(a).all())
                    self.assertTrue(np.array_equal(a,b))
                    if breed in ('fox','robin','siamese') and room_view._renderer().optics:
                        self.assertTrue(np.any(a[:,14]==55))


if __name__=='__main__':
    unittest.main()
