"""Anatomical coat guides shared by the native viewer and Cycles.

Lengths and diameters are in metres in the unscaled animal. All follicles,
directions, colour variations and guard lengths are sampled in the bind pose.
"""
import numpy as np
import room_life as life

_LENGTH=dict(cat=.014,siamese=.009,tuxedo=.012,persian=.039,mainecoon=.035,
             dog=.028,beagle=.010,corgi=.018,dachshund=.007,labrador=.014,
             fox=.022,rabbit=.012,squirrel=.009,deer=.016,stag=.019,
             owl=.011,snowy=.012,mallard=.005,hen=.005,robin=.0034,
             jay=.005,cardinal=.0045)
_LABELS=('body','head','ear','snout','eye','paw','tail','wing','legs')


def _unit(x):
    return x/np.maximum(1e-12,np.linalg.norm(x,axis=-1,keepdims=True))


def _dot(a,b):
    return np.einsum('ij,ij->i',a,b)


def _basis(points):
    a,b,c=points.transpose(1,0,2)
    u=_unit(b-a)
    n=_unit(np.cross(u,c-a))
    return u,np.cross(n,u),n


def _blend(values,anchor,weights):
    return np.einsum('ij,ijk->ik',weights,values[anchor])


def _surface(v,f):
    a,b,c=v[f].transpose(1,0,2)
    normal=np.cross(b-a,c-a)
    weighted=np.column_stack([np.bincount(f.ravel(),k.repeat(3),minlength=len(v)) for k in normal.T])
    return _unit(weighted).astype(np.float32),np.linalg.norm(normal,axis=1)


def _landmarks(v,faces,slots,palette):
    def points(material):
        ids=np.array([m==material for _,m in palette])[slots]
        return v[np.unique(faces[ids])]
    nose=points('nose')
    eyes=points('pupil')
    if not len(eyes): eyes=points('lid')
    if not len(eyes): eyes=points('eye')
    if not len(eyes):
        return None
    # Project onto the dominant axis; head yaw and skull size vary by breed.
    center=eyes.mean(0)
    axis=np.linalg.eigh(np.cov((eyes-center).T))[1][:,-1].astype(np.float32)
    first=(eyes-center)@axis>0
    if not first.any() or first.all(): return None
    a,b=eyes[first].mean(0),eyes[~first].mean(0)
    span=np.linalg.norm(a-b)
    if span<1e-6: return None
    tip=nose.mean(0) if len(nose) else center+span*np.array([0.,-.61,-.16],np.float32)
    return a,b,tip,span


def _guides(kind,v,faces,slots,palette,source,color,draft,regions,normal):
    """Comb in anatomical directions and vary length and density separately."""
    breed=kind.split('-')[1]
    bird=any(m=='feather' for _,m in palette)
    long=breed in ('dog','mainecoon','persian','fox','corgi')
    head,ear,snout,eye,paw,tail,wing,legs=[regions==i for i in range(1,9)]
    facial=head|snout|eye
    direction=np.empty_like(v)
    direction[:,0]=normal[:,0]*.38
    direction[:,1]=.94-.35*np.abs(normal[:,0])
    direction[:,2]=-.41-.72*np.abs(normal[:,0])+.33*normal[:,2]
    size=np.ones(len(v),np.float32)
    size[paw|legs]=.39 if long else .55
    size[ear]=.38 if long else .58
    size[eye]=.25
    size[snout]=.26
    density=np.ones(len(v),np.float32)
    density[facial]=3.9
    density[ear|paw]=1.75
    density[eye|snout]=5.2
    # Suppress the hidden belly without losing the grounded outline of the fur.
    density[(v[:,2]<.001)&(normal[:,2]<-.35)]=.004
    direction[paw|legs]=(0.,-.27,-1.)
    floppy=breed in ('dog','beagle','dachshund','labrador')
    direction[ear]=(0.,.28,-1.) if floppy else (0.,.23,1.)
    if floppy:
        size[ear]=.55
    if bird:
        direction[wing|tail]=(0.,1.,-.21)
        size[wing|tail]=.48
        size[facial]=.59
    else:
        size[tail]=2.55 if breed=='squirrel' else 1.48 if long else 1.12
        ring=getattr(source,'tail_sides',lambda *args:0)(kind,color,draft)
        if ring and tail.sum()%ring==0 and tail.sum()>=ring*2:
            spine=v[tail].reshape(-1,ring,3).mean(1)
            tangent=_unit(np.gradient(spine,axis=0))
            direction[tail]=np.repeat(tangent,ring,axis=0)
        if breed=='dog':
            size[~(tail|facial|ear|paw)]*=1.22
    marks=_landmarks(v,faces,slots,palette)
    if marks:
        a,b,tip,span=marks
        center=(a+b)*.5
        delta=(v-tip)/span
        dist=np.linalg.norm(delta,axis=1)
        orbital=(v-np.where((((v-center)@(a-b))>0)[:,None],a,b))/span
        r=np.linalg.norm(orbital,axis=1)
        mask=facial&~eye
        # The face fans away from the bridge of the nose, curling around
        # the orbit. Hair behind the cheek turns back toward the neck.
        stream=_unit(delta)
        stream[:,1]+=.14
        stream[:,2]-=.87*np.clip((dist-.55)*1.34,0,1)
        stream+=_unit(orbital)*(.72*np.exp(-6.*r*r))[:,None]
        direction[facial]=stream[facial]
        size[mask]=np.minimum(size[mask],(.11 if long else .24)+
                              (.78 if long else .61)*np.clip((dist[mask]-.22)/1.14,0,1)**1.42)
        size[facial]*=np.clip(.17+(r[facial]-.14)*3.75,.17,1.)
        # Feathered brows, cheek ruffs and short velvet on the nasal bridge.
        if long:
            size[facial]*=1+.29*np.clip((np.abs(normal[facial,0])-.4)*1.8,0,1)
        size[facial]=np.minimum(size[facial],(.10+np.maximum(r[facial]-.18,0)*.78)*span/_LENGTH[breed])
        density[mask]*=1.+.54*np.exp(-dist[mask]**2)
        density[eye]=11.
        size[eye]=np.clip(.087+1.43*(r[eye]-.152),.062,.29)
        if breed in ('siamese','rabbit','squirrel'):
            size[eye]*=1.27
        if not bird:
            size[mask]*=1.-.32*np.exp(-3*(dist[mask]-.94)**2)
            size[ear]*=.8
    return direction,size,density


class Coat:
    """A stable distribution of bent, tapered hairs bound to mesh triangles."""
    def __init__(self,kind,color,draft,rest,limit=None):
        v,f,slots,palette=rest
        source=life.SOURCES[kind]
        breed=kind.split('-')[1]
        labels=np.zeros(len(v),np.uint8)
        if hasattr(source,'groom_regions'):
            for name,ids in source.groom_regions(kind,color,draft).items():
                if name in _LABELS:labels[ids]=_LABELS.index(name)
        use=np.asarray([m in ('fur','feather') for _,m in palette])[slots]
        surface=f[use]
        normal,area=_surface(v,surface)
        guides,length,density=_guides(kind,v,f,slots,palette,source,color,draft,labels,normal)
        weights=area*density[surface].mean(1)
        count=limit or int(np.clip(area.sum()*656000,120000,410000))
        rng=np.random.default_rng(718)
        self.anchor=surface[rng.choice(len(area),count,p=weights/weights.sum())]
        self.w=rng.dirichlet([1.,1.,1.],count).astype(np.float32)
        self.profile=np.empty((count,6),np.float32)
        self.tone=np.empty((count,3),np.float32)
        self.radius=np.empty(count,np.float32)
        feather=any(m=='feather' for _,m in palette)
        for i in self.batches():
            idx,w=self.anchor[i],self.w[i]
            p=_blend(v,idx,w)
            n=_unit(_blend(normal,idx,w))
            guide=_blend(guides,idx,w)
            local=_dot(length[idx],w)
            x,y,z=p.T/(_LENGTH[breed]**.67)
            # Coherent deviations break the straight comb into small tufts.
            wave=np.sin(12*x+19*y-9*z+np.sin(23*z))
            locks=np.sin(49*x-29*y+42*z+1.2*wave)
            cross=np.cross(n,guide)
            guard=rng.random(len(idx))<(.13 if feather else .21)
            lift=np.clip(rng.normal(.28,.075,len(idx)),.12,.58)+.118*guard
            spread=.08 if feather else .135
            guide+=cross*(.23*wave+.12*locks)[:,None]
            guide+=rng.normal(0.,spread,guide.shape)
            tangent=_unit(guide-_dot(guide,n)[:,None]*n)
            size=np.clip(rng.lognormal(-.19,.262,len(idx)),.34,1.62)*_LENGTH[breed]*local
            size*=1+.48*guard+.076*wave+.064*locks
            if feather:lift*=.62
            # Press the strands that touch the floor, including curled tails.
            size=np.minimum(size,(np.maximum(0,p[:,2])+.0002)/np.maximum(.001,-tangent[:,2]-lift*n[:,2]))
            lay=tangent*size[:,None]
            u,b,h=_basis(v[idx])
            # Store displacement and arch in the deforming triangle frame.
            arch=n*(lift*size)[:,None]+np.cross(n,lay)*(.048*wave+.038*locks)[:,None]
            self.profile[i]=np.column_stack([_dot(vec,axis) for vec in (lay,arch) for axis in (u,b,h)])
            radius=np.clip(.0054*_LENGTH[breed],.000036,.000102)
            self.radius[i]=radius*np.clip(.69+local*.34,.66,1.18)*rng.uniform(.78,1.18,len(idx))*(1+.21*guard)
            value=np.clip(rng.lognormal(-.09,.39,len(idx)),.27,1.9)
            # Dark guard tips and pale silver ticking in wild coats.
            wild=breed in ('fox','rabbit','squirrel','stag','deer','mainecoon')
            value*=1+.09*wave+.07*locks
            pepper=rng.random(len(idx))
            value[guard&(pepper<(.44 if wild else .23))]*=.23
            self.tone[i]=value[:,None]
            self.tone[i,0]*=rng.uniform(.91,1.1,len(idx))
            self.tone[i,2]*=rng.uniform(.85,1.12,len(idx))
            self.tone[i,1]*=rng.uniform(.96,1.05,len(idx))
            if breed in ('fox','squirrel'):
                self.tone[i,0]*=.84
                self.tone[i,2]*=1.18
        self.tone=np.ascontiguousarray(self.tone)

    def batches(self):
        for start in range(0,len(self.anchor),49152):
            yield slice(start,start+49152)

    def pigment(self,base,preview=False):
        color=np.empty_like(self.tone)
        for i in self.batches():
            tone=self.tone[i]
            if preview:
                # Viewport colours are encoded sRGB. Cycles uses scene linear.
                tone=np.sqrt(.21+.81*tone)
            color[i]=_blend(base[:,:3],self.anchor[i],self.w[i])*tone
        return color

    def points(self,v,preview=False):
        points=np.empty((len(self.anchor),3 if preview else 4,3),np.float32)
        for i in self.batches():
            anchor=self.anchor[i]
            root=_blend(v,anchor,self.w[i])
            u,b,h=_basis(v[anchor])
            a,c,d,e,f,g=self.profile[i].T[:,:,None]
            lay=a*u+c*b+d*h
            arch=e*u+f*b+g*h
            if preview:
                # Tiny tapered wedges follow the same flow as the final curves.
                side=_unit(np.cross(arch,lay))*(self.radius[i]*3.15)[:,None]
                points[i,0]=root+side
                points[i,1]=root-side
            else:
                points[i,0]=root-arch*.058
                points[i,1]=root+lay*.24+arch*.59
                points[i,2]=root+lay*.62+arch*.95
            points[i,-1]=root+lay+arch*.87
        points[:,:,2]=np.maximum(.000005,points[:,:,2])
        return points
