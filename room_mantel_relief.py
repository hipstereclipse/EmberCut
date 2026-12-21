"""Shared closed relief meshes and part records for the 3D mantel builders."""


def panel(rows, back, smooth=False):
    """Close a grid of relief carving with a planar back and squared returns."""
    n, m = len(rows[0]), len(rows)
    v = [p for row in rows for p in row]
    offset = len(v)
    v.extend((x,back,z) for x,y,z in v[:offset])
    f, flags = [], []
    for j in range(m-1):
        for i in range(n-1):
            k = j*n+i
            face = k,k+1,k+n+1,k+n
            f.extend((face,tuple(p+offset for p in face[::-1])))
            flags.extend((smooth,False))
    rim = [*range(n-1), *(j*n+n-1 for j in range(m-1)),
           *range(offset-1,(m-1)*n,-1), *(j*n for j in range(m-1,0,-1))]
    for a,b in zip(rim,rim[1:]+rim[:1]):
        f.append((b,a,a+offset,b+offset))
        flags.append(False)
    return v,f,flags


def part(m,shape,pos,size,color,material,rot=(0,0,0)):
    m.items.append((shape,pos,size,color,material,rot,0.,1.))


def shade(color,factor):
    return '#' + bytes(min(255,round(v*factor)) for v in bytes.fromhex(color[1:])).hex()
