"""Millwork, tier clearances and deterministic shelf contents."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
from collections import Counter
from math import cos, hypot, radians, sin
import unittest

import numpy as np

import room_models as models
import room_shelf_mesh as meshes
import room_shelving as shelving


def extents(part):
    shape, pos, size, _, _, angles, _, taper = part
    a,b,c = map(radians,angles)
    u,v,w = sin(a),sin(b),sin(c)
    i,j,k = cos(a),cos(b),cos(c)
    rotation = ((j*k, u*v*k-i*w, i*v*k+u*w),
                (j*w, u*v*w+i*k, i*v*w-u*k), (-v,u*j,i*j))
    for origin, row in zip(pos,rotation):
        x,y,z = (s*t/2 for s,t in zip(size,row))
        if shape == 'cylinder':
            r = hypot(x,y)
            yield origin+min(-z-r,z-r*taper),origin+max(-z+r,z+r*taper)
        else:
            r = hypot(x,y,z) if shape == 'sphere' else abs(x)+abs(y)+abs(z)
            yield origin-r,origin+r


def pieces(kind, count=6, rows=(), seed=0, detail=True, empty=(), stocked=True):
    m = models._Model(detail)
    shelving.build(m,kind,'#b08b6c',count,stocked,empty,rows,seed)
    return tuple(m.items)


class ShelfTests(unittest.TestCase):
    def test_saved_library_keeps_its_original_arrangement(self):
        m = models._Model(True)
        models._library(m,'#b08b6c',6,True,(2,))
        self.assertEqual(pieces('shelf',empty=(2,)),tuple(m.items))
        self.assertEqual(pieces('shelf',rows=('books','books','empty')),tuple(m.items))

    def test_exchangeable_frames_and_mounts(self):
        self.assertGreaterEqual(len(shelving.MODELS),5)
        self.assertEqual(len({pieces(k,stocked=False) for k in shelving.MODELS}), len(shelving.MODELS))
        for kind,(_,_,w,d,h,_) in shelving.MODELS.items():
            for count in (1,6,24):
                with self.subTest(kind=kind,count=count):
                    frame = pieces(kind,count,stocked=False)
                    self.assertEqual(frame,pieces(kind,count,rows=('empty',)*count))
                    self.assertEqual(frame,pieces(kind,count,empty=tuple(range(count))))
                    for part in frame:
                        for (lo,hi),(a,b) in zip(extents(part),((-w/2,w/2),(-d/2,d/2),(0,h))):
                            self.assertGreaterEqual(lo,a-.0001)
                            self.assertLessEqual(hi,b+.0001)
                    for level in models.shelf_levels(count):
                        self.assertTrue(any(p[2][0] >= 1.2 and p[2][1] > .3
                                            and abs(p[1][2]+p[2][2]/2-level)<1e-6 for p in frame))

    def test_decor_is_contained_by_the_usable_bays(self):
        for detail in (False,True):
            for count in (1,6,7,24):
                levels = models.shelf_levels(count)
                frame = pieces('barrister',count,stocked=False,detail=detail)
                clearance = (levels[1]-.036*min(1.,6/count) if count>1 else 2.18)
                for style in shelving.ARRANGEMENTS:
                    if style == 'empty':
                        continue
                    with self.subTest(detail=detail,count=count,style=style):
                        row = (style,)+('empty',)*(count-1)
                        full = pieces('barrister',count,row,seed=27,detail=detail)
                        contents = full[len(frame):]
                        self.assertTrue(contents)
                        for p in contents:
                            (x0,x1),(y0,y1),(z0,z1) = extents(p)
                            self.assertTrue(.02<x0<x1<.6 or -.6<x0<x1<-.02, p)
                            self.assertTrue(-.158<y0<y1<.158, p)
                            self.assertTrue(levels[0]-.0001<=z0<z1<clearance, p)

    def test_books_match_in_draft_and_cycles_and_rest_on_their_edges(self):
        rows = ('books','tomes','folios','books','books','tomes')
        for kind in models.SHELVES:
            for seed in (0,17):
                with self.subTest(kind=kind,seed=seed):
                    draft = pieces(kind,rows=rows,seed=seed,detail=False)
                    final = pieces(kind,rows=rows,seed=seed)
                    books = [p for p in draft if p[0] in meshes.SHAPES and p[0]!='shelf_lancet']
                    self.assertEqual(books,[p for p in final if p[0] in meshes.SHAPES and p[0]!='shelf_lancet'])
                    covers = [p for p in books if p[0].endswith('hardcover')]
                    pages = [p for p in books if p[0].endswith('shelf_pages')]
                    self.assertTrue(covers)
                    self.assertEqual(len(covers),len(pages))
                    for case,paper in zip(covers,pages):
                        self.assertEqual((case[1:3],case[5]),(paper[1:3],paper[5]))
                        self.assertEqual(paper[4],'paper')
                        if case[0]=='hardcover':
                            z = tuple(extents(case))[2][0]
                            self.assertAlmostEqual(z,min(models.shelf_levels(6),key=lambda a:abs(z-a)))

    def test_swept_solids_are_closed_and_fit_their_declared_size(self):
        rows = ('tomes','folios','alchemy','ceramics','plants','books')
        sizes = {shape:size for shape,_,size,*_ in pieces('gothic',rows=rows,seed=6)}
        for shape in ('shelf_lancet','hardcover','shelf_pages','folio_hardcover',
                      'folio_shelf_pages','shelf_flask','shelf_bowl','shelf_vase'):
            size = sizes[shape]
            for draft in (True,False):
                with self.subTest(shape=shape,draft=draft):
                    vertices,faces,*flags = meshes.mesh(shape,size,draft)
                    if flags:
                        self.assertEqual(len(faces),len(flags[0]))
                    edges = Counter((a,b) for q in faces for a,b in zip(q,q[1:]+q[:1]))
                    self.assertTrue(all(n==1 and edges[b,a]==1 for (a,b),n in edges.items()))
                    xyz = np.asarray(vertices)
                    self.assertTrue(np.all(abs(xyz)<=np.asarray(size)/2+1e-8))
                    a,b,c,d = xyz[np.asarray(faces)].transpose(1,0,2)
                    first,second = np.cross(b-a,c-a),np.cross(c-a,d-a)
                    self.assertTrue(np.all(np.sum(first*second,axis=1)>0))
                    self.assertGreater(np.sum(a*(first+second)),0)

    def test_variation_is_repeatable_and_local_to_a_tier(self):
        rows = tuple(shelving.ARRANGEMENTS)
        n = len(rows)
        a = pieces('openrack',n,rows,11)
        self.assertEqual(a,pieces('openrack',n,rows,11))
        self.assertNotEqual(a,pieces('openrack',n,rows,12))
        for i,style in enumerate(rows):
            with self.subTest(style=style):
                cleared = pieces('openrack',n,rows,11,empty=(i,))
                custom = rows[:i]+('empty',)+rows[i+1:]
                self.assertEqual(cleared,pieces('openrack',n,custom,11))
                self.assertTrue(set(cleared).issubset(set(a)))
        with self.assertRaises(ValueError):
            pieces('gothic',rows=('unknown',))


if __name__ == '__main__':
    unittest.main()
