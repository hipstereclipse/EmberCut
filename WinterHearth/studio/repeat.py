"""Grow this particular 192s master into a fast-start 12 hour MP4.
The MP4 index is expanded once. The actual media uses filesystem clones.
All clones are local to one file. Copying the MP4 normally works anywhere.
"""
import fcntl
import os
import struct
from pathlib import Path

times=225
align=lambda n:(n+4095)&-4096
big=lambda n:struct.pack(">I",n)
def num(s,i=0):
    return struct.unpack_from(">I",s,i)[0]

def blocks(b):
    i=0
    while i<len(b):
        size=num(b,i)
        assert 8<=size<=len(b)-i
        yield b[i+4:i+8],b[i+8:i+size]
        i+=size

def box(tag,content):
    return big(len(content)+8)+tag+content

def tables(b,at):
    chunks=samples=None
    for tag,d in blocks(b):
        if tag==b'stco': chunks=num(d,4)
        if tag==b'stsz': samples=num(d,8)
    for tag,d in blocks(b):
        if tag in (b'trak',b'edts',b'mdia',b'minf',b'stbl'):
            d=b''.join(tables(d,at))
        elif tag in (b'mvhd',b'mdhd',b'tkhd',b'elst',b'sbgp'):
            assert d[0]==0
            offset={b'tkhd':20,b'elst':8,b'sbgp':12}.get(tag,16)
            if tag==b'elst': assert num(d,4)==1
            if tag==b'sbgp': assert num(d,8)==1
            d=d[:offset]+big(num(d,offset)*times)+d[offset+4:]
        elif tag==b'stco':
            tag=b'co64'
            offsets=struct.unpack('>'+str(chunks)+'I',d[8:])
            d=d[:4]+big(chunks*times)+b''.join(
                struct.pack('>'+str(chunks)+'Q',*(at+v-origin+j*stride for v in offsets))
                for j in range(times))
        elif tag in (b'stss',b'stsc'):
            count=num(d,4)
            step,delta=(4,samples) if tag==b'stss' else (12,chunks)
            parts=[(num(d,q),d[q+4:q+step]) for q in range(8,len(d),step)]
            d=d[:4]+big(count*times)+b''.join(big(v+j*delta)+suffix for j in range(times) for v,suffix in parts)
        elif tag==b'stsz':
            assert num(d,4)==0
            d=d[:8]+big(samples*times)+d[12:]*times
        elif tag in (b'stts',b'ctts'):
            d=d[:4]+big(num(d,4)*times)+d[8:]*times
        yield box(tag,d)

def index(at):
    return ftyp+box(b'moov',b''.join(tables(moov,at)))

base=Path(__file__).resolve().parents[1]
target=base/'Winter-Hearth-12h.mp4'
assert not target.exists()
with (base/'Winter-Hearth-Loop.mp4').open('rb') as source:
    while True:
        head=source.read(8)
        n,tag=struct.unpack('>I4s',head)
        if tag==b'mdat':
            origin=source.tell()
            payload=n-8
            stride=align(payload)
            break
        data=source.read(n-8)
        if tag==b'ftyp': ftyp=head+data
        if tag==b'moov': moov=data
    start=align(len(index(0))+24)
    meta=index(start)
    with target.with_suffix('.partial').open('x+b') as f:
        f.write(meta+box(b'free',bytes(start-24-len(meta))))
        f.write(struct.pack('>I4sQ',1,b'mdat',stride*times+16))
        assert f.tell()==start
        for pos in range(0,payload,2**20):
            f.write(source.read(min(2**20,payload-pos)))
        f.write(bytes(stride-payload))
        f.flush()
        os.fsync(f.fileno())
        for i in range(1,times):
            fcntl.ioctl(f,0x4020940d,struct.pack("qQQQ",f.fileno(),start,stride,start+i*stride))
        os.fsync(f.fileno())
        assert os.fstat(f.fileno()).st_size==start+stride*times
    target.with_suffix('.partial').rename(target)
