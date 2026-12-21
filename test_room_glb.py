"""Self-contained GLB validation and bounded interactive placement meshes."""
import user_sandbox  # First: keeps tests out of the user's data, settings and temp folders.
import json
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

import room_data
import room_view


def sample():
    image = QImage(2, 1, QImage.Format_RGB32)
    image.setPixel(0,0,0xffcc3300)
    image.setPixel(1,0,0xff00cc33)
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    assert image.save(buf, 'PNG')
    payload = bytearray()
    views = []
    for part in (struct.pack('<12f', 0,0,0, 2,0,0, 0,1,.25, 2,1,.25),
                 struct.pack('<6H', 0,1,2, 1,2,3),
                 struct.pack('<8f', 0,0, 1,0, 0,1, 1,1), bytes(buf.data())):
        views.append(dict(buffer=0,byteOffset=len(payload),byteLength=len(part)))
        payload.extend(part)
    accessors = [dict(bufferView=i,type=kind,count=n,componentType=fmt)
                 for i,(kind,n,fmt) in enumerate((('VEC3',4,5126),('SCALAR',6,5123),('VEC2',4,5126)))]
    doc = dict(asset={'version':'2.0'}, buffers=[dict(byteLength=len(payload))], bufferViews=views,
               accessors=accessors, images=[dict(mimeType='image/png',bufferView=3)],
               textures=[dict(source=0)], materials=[dict(pbrMetallicRoughness={'baseColorTexture':{'index':0}})],
               meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,TEXCOORD_0=2),indices=1,material=0)])],
               nodes=[dict(scale=[1,2,3],children=[1]),dict(mesh=0)], scenes=[dict(nodes=[0])])
    return doc, payload


def write(path, doc, data):
    text = json.dumps(doc).encode()
    text += b' ' * (-len(text)%4)
    body = data + b'\0' * (-len(data)%4)
    size = 28+len(text)+len(body)
    path.write_bytes(struct.pack('<4sIII4s', b'glTF',2,size,len(text),b'JSON') + text
                     + struct.pack('<I4s',len(body),b'BIN\0') + body)


class GlbTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'Model.glb'
        self.addCleanup(room_view.glb_mesh.cache_clear)

    def test_transforms_texture_sampling_and_cache(self):
        write(self.path,*sample())
        obj = {'path':str(self.path)}
        mesh, dims = room_view.imported(obj)
        self.assertEqual(dims,(2,.75,2))
        self.assertIs(mesh, room_view.imported(obj)[0])
        np.testing.assert_allclose(mesh[:,9:12], [[204,51,0],[0,204,51]])
        np.testing.assert_allclose(mesh[:,:9].reshape(-1,3).min(axis=0), [-.5,-.5,0])

    def test_header_rejects_malformed_or_external_resources(self):
        doc, payload = sample()
        for invalid in ([], {**doc,'images':{}}, {**doc,'buffers':[None]},
                        {**doc,'images':[dict(uri='external.jpg')]},
                        {**doc,'buffers':[dict(byteLength=len(payload)+10)]},
                        {**doc,'bufferViews':[dict(buffer=0,byteOffset=len(payload),byteLength=4)]}):
            write(self.path,invalid,payload)
            with self.assertRaises(ValueError):
                room_data.glb_header(self.path)

    def test_accessor_cannot_span_adjacent_views(self):
        doc, payload = sample()
        doc['accessors'][0]['count'] = 6
        write(self.path,doc,payload)
        self.assertIsNone(room_view.imported({'path':str(self.path)}))

    def test_dense_proxy_keeps_surface_coverage(self):
        n = 300
        x,y = np.meshgrid(np.arange(n+1), np.arange(n+1))
        points = np.column_stack((x.ravel(),y.ravel(),np.zeros(x.size))).astype(np.float32) / n
        starts = np.arange(x.size).reshape(x.shape)[:-1,:-1].ravel()
        triangles = (starts[:,None] + np.array([0,1,n+1, 1,n+2,n+1])).reshape(-1,3)
        verts, source = room_view._cluster(points,triangles,48000)
        self.assertLessEqual(len(verts),48000)
        self.assertEqual(len(verts),len(source))
        cross = np.cross(verts[:,1]-verts[:,0],verts[:,2]-verts[:,0])
        self.assertGreater(cross[:,2].sum()/2, .95)


if __name__ == '__main__':
    unittest.main()
