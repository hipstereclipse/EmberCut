"""Deforming mesh surfaces, fiber grooms and garden materials for Cycles."""
from functools import lru_cache

import bpy
import numpy as np

import room_life as life
from room_fur import Coat
from room_shading import Graph, material, rgb, tint


@lru_cache(None)
def finish(family, color):
    """Use bind coordinates so the surface grain follows the animal or leaf."""
    if family=='ceramic':
        return material(family,color)
    mat=bpy.data.materials.new(family.title())
    g=Graph(mat)
    bs=g.node('BsdfPrincipled')
    def set_value(k,val):
        g.set(bs,k,val)
    def attribute(k,port):
        return g.node('Attribute',attribute_name=k).outputs[port]
    p=attribute('bind','Vector')
    dye=tint(color)
    set_value('Base Color',dye)
    set_value('Roughness',.66)
    if family in ('fur','feather','fiber'):
        coat=attribute('pigment','Color')
        if family=='fiber':
            strand=g.node('HairInfo')
            band=g.ramp(strand.outputs['Intercept'],[(.0,tint('#c4c4c4')),(.62,tint('#ffffff')),
                                                       (.79,tint('#faf2ed')),(1.,tint('#d1cec8'))])
            bs=g.node('BsdfHairPrincipled')
            set_value('Color',g.mix(1.,coat,band,'MULTIPLY'))
            set_value('Roughness',.47)
            set_value('Radial Roughness',.59)
            set_value('IOR',1.48)
            set_value('Random Roughness',.14)
        else:
            # Fine directional fibers over broader changes of undercoat.
            strands=g.noise(g.vector('MULTIPLY',p,(1.,.29,.67)),760,3,.25)
            guard=g.noise(p,32,5,.26)
            texture=g.math('ADD',g.math('MULTIPLY_ADD',strands,1.11,.184),g.math('MULTIPLY',guard,.47))
            set_value('Base Color',g.mix(1.,coat,texture,'MULTIPLY'))
            set_value('Roughness',.62 if family=='feather' else .78)
            set_value('Specular IOR Level',.23)
            set_value('Sheen Weight',.14 if family=='fur' else .09)
            set_value('Sheen Roughness',.52)
            g.relief(bs,strands,.46,.00034)
    elif family=='wing':
        scales=g.noise(g.vector('MULTIPLY',p,(1.,.48,.7)),18600,2.5,.26)
        paint=g.mix(1.,attribute('pigment','Color'),g.math('MULTIPLY_ADD',scales,1.35,.298),'MULTIPLY')
        set_value('Base Color',paint)
        set_value('Roughness',.52)
        set_value('Sheen Weight',.16)
        set_value('Sheen Tint',dye)
        g.relief(bs,scales,.49,.000018)
        through=g.node('BsdfTranslucent',paint)
        bs=g.node('MixShader',.12,bs.outputs[0],through.outputs[0])
    elif family in ('leaf','petal','needle'):
        veins=g.noise(g.vector('MULTIPLY',p,(1.,.38,.61)),490,4,.36)
        moss=g.noise(p,50,4,.28)
        paint=g.mix(moss,tint(color,.50),tint(color,1.35))
        set_value('Base Color',paint)
        set_value('Roughness',g.math('MULTIPLY_ADD',veins,.25,.33))
        g.relief(bs,veins,.22,.00024)
        # Light scattered through the thin lamina, including backlit leaves.
        through=g.node('BsdfTranslucent',paint)
        bs=g.node('MixShader',.34 if family=='petal' else .235,bs.outputs[0],through.outputs[0])
    elif family=='bark':
        p=g.vector('MULTIPLY',p,(1.,1.,.174))
        ridges=g.noise(p,61.,4.5,.52)
        fine=g.noise(p,440,4)
        patina=g.ramp(ridges,[(.28,tint(color,.12)),(.44,tint(color,.52)),(.68,tint(color,1.43))])
        set_value('Base Color',g.mix(.34,patina,fine,'MULTIPLY'))
        set_value('Roughness',.85)
        g.relief(bs,g.math('MULTIPLY_ADD',fine,.21,ridges),.64,.009)
    elif family=='cornea':
        # A thin tear film reflects the actual scene over the separate iris.
        # A transparent lobe avoids double refraction through the open cap.
        reflection=g.node('BsdfAnisotropic',(1,1,1,1),.038)
        direct=g.node('BsdfTransparent')
        fresnel=g.node('Fresnel',1.376).outputs[0]
        bs=g.node('MixShader',fresnel,direct.outputs[0],reflection.outputs[0])
    elif family=='iris':
        # Stretch stromal fibres along radii, in deformed local eye coordinates.
        uv=attribute('eye_uv','Vector')
        radius=g.node('VectorMath',uv,operation='LENGTH').outputs['Value']
        radial=g.vector('NORMALIZE',uv)
        ray=g.noise(g.vector('ADD',radial,g.vector('MULTIPLY',uv,(.08,.08,0))),67,3,.18)
        crypt=g.noise(g.vector('ADD',radial,g.vector('MULTIPLY',uv,(.26,.26,0))),18,3,.37)
        grain=g.math('ADD',g.math('MULTIPLY',ray,.71),g.math('MULTIPLY',crypt,.29))
        shade=g.ramp(grain,[(.26,tint(color,.14)),(.46,tint(color,1.02)),
                           (.59,tint(color,2.23)),(.74,tint(color,4.16))])
        ring=g.ramp(g.math('MULTIPLY_ADD',crypt,.055,radius),
                    [(.41,tint(color,.15)),(.59,tint('#c9a676',1.1)),(.76,tint('#ffffff')),
                     (.915,tint('#fbefdc')),(.978,tint('#51545b')),(1.,tint('#25252a'))])
        set_value('Base Color',g.mix(1.,shade,ring,'MULTIPLY'))
        set_value('Specular IOR Level',.045)
        g.relief(bs,grain,.24,.000085)
    elif family=='pupil':
        set_value('Base Color',tint(color,.42))
        set_value('Specular IOR Level',0.)
    elif family in ('eye','nose','glint','beak','lip','lid','skin','compound','quill','hair'):
        glossy=family in ('eye','glint','compound')
        set_value('Roughness',.124 if glossy else .42)
        set_value('Coat Weight',.54 if glossy else .08)
        set_value('Coat Roughness',.094 if glossy else .28)
        if family=='glint':
            set_value('Emission Color',dye)
            set_value('Emission Strength',.75)
        elif family=='nose':
            cell=g.node('TexVoronoi',p,feature='DISTANCE_TO_EDGE')
            g.set(cell,'Scale',845 if color in ('#342526','#211b1b','#332724') else 1390)
            pore=g.ramp(cell.outputs['Distance'],[(0.,tint('#242221')),(.1,tint('#cecece')),(.31,tint('#ffffff'))])
            grain=g.noise(p,4760,2)
            vein=g.noise(p,133,3,.24)
            paint=g.mix(vein,tint(color,.19),tint(color,1.32))
            set_value('Base Color',g.mix(.76,paint,pore,'MULTIPLY'))
            set_value('Roughness',g.math('MULTIPLY_ADD',pore,.29,.249))
            set_value('Coat Weight',.14)
            g.relief(bs,g.mix(.23,pore,grain,'MULTIPLY'),.82,.00046)
        elif family in ('lip','lid','skin'):
            skin=family=='skin'
            pore=g.noise(p,1340,4,.16)
            set_value('Base Color',g.mix(g.noise(p,259,3),tint(color,.54),tint(color,1.25)))
            set_value('Roughness',.61 if skin else .28)
            set_value('Subsurface Weight',.135 if skin else .045)
            set_value('Subsurface Scale',.0012)
            g.relief(bs,pore,.28,.00014)
        elif family in ('beak','quill'):
            ridges=g.noise(g.vector('MULTIPLY',p,(1.,.19,.69)),1640,3,.15)
            set_value('Base Color',g.mix(ridges,tint(color,.42),tint(color,1.38)))
            g.relief(bs,ridges,.32,.00017)
        elif family=='hair':
            set_value('Specular IOR Level',.33)
            set_value('Sheen Weight',.14)
    g.node('OutputMaterial',bs.outputs[0])
    return mat


def _attr(mesh,name,kind,field,values):
    layer=mesh.attributes.new(name,kind,'POINT')
    layer.data.foreach_set(field,np.ascontiguousarray(values,np.float32).ravel())


class Groom:
    def __init__(self,obj,rest,vertices,pigment,group,link):
        coat=self.coat=Coat(obj['kind'],obj['color'],False,rest)
        hair=self.hair=bpy.data.hair_curves.new('Undercoat and guard hairs')
        count=len(coat.anchor)
        hair.add_curves([4]*count)
        radius=coat.radius[:,None]*np.array([.93,1.,.66,.042],np.float32)
        _attr(hair,'radius','FLOAT','value',radius)
        root_color=np.ones((count,4),np.float32)
        root_color[:,:3]=coat.pigment(pigment)
        _attr(hair,'pigment','FLOAT_COLOR','color',root_color.repeat(4,axis=0))
        hair.materials.append(finish('fiber','#ffffff'))
        self.pose(vertices)
        link('Coat',hair,group)

    def pose(self,vertices):
        self.hair.position_data.foreach_set('vector',self.coat.points(vertices).ravel())
        self.hair.update_tag()


class Actor:
    def __init__(self,obj,group,link,offset=0.):
        self.obj=obj
        self.offset=offset
        v,f,slots,palette=life.mesh(obj,offset,draft=False)
        mesh=self.mesh=bpy.data.meshes.new(obj['name'])
        mesh.from_pydata(v.tolist(),[],f.tolist())
        animal=life.animal(obj['kind'])
        rest=life.mesh(dict(obj,action='still',phase=0.,cues=[]),draft=False) if animal else None
        _attr(mesh,'bind','FLOAT_VECTOR','vector',rest[0] if animal else v)
        if animal:
            source=life.SOURCES[obj['kind']]
            if hasattr(source,'eye_coords'):
                uv=source.eye_coords(obj['kind'],obj['color'],False)
                _attr(mesh,'eye_uv','FLOAT_VECTOR','vector',np.column_stack((uv,np.zeros(len(uv)))))
            values=np.asarray([(*rgb(c),1.) for c,_ in palette],np.float32)
            pigment=life.pigment(len(v),f,values[slots])
            _attr(mesh,'pigment','FLOAT_COLOR','color',pigment)
        for color,family in palette:
            mesh.materials.append(finish(family,'#ffffff' if family in ('fur','feather') else color))
        mesh.polygons.foreach_set('material_index',slots)
        mesh.polygons.foreach_set('use_smooth',np.ones(len(f),np.bool_))
        mesh.update()
        link(obj['name'],mesh,group)
        self.groom=None
        if (animal and any(m in ('fur','feather') for _,m in palette)
                and 'add_curves' in bpy.types.Curves.bl_rna.functions):
            self.groom=Groom(obj,rest,v,pigment,group,link)

    def pose(self,seconds):
        v=life.mesh(self.obj,self.offset+seconds,draft=False)[0]
        self.mesh.vertices.foreach_set('co',v.ravel())
        self.mesh.update()
        if self.groom:
            self.groom.pose(v)


def yard(extent,panel):
    surface=extent[0]
    if surface=='stone':
        mat=material('flagstone',life.PALETTE[surface])
    else:
        mat=bpy.data.materials.new('Garden')
        g=Graph(mat)
        p=g.node('TexCoord').outputs['Object']
        bs=g.node('BsdfPrincipled')
        a,b,c={'grass':('#303518','#687440','#96a858'),
               'leaves':('#432d23','#916535','#b87c35'),
               'snow':('#adb7c9','#dee6eb','#f9faff')}[surface]
        base=g.ramp(g.noise(p,1.35,6,.45),[(.28,tint(a)),(.54,tint(b)),(.76,tint(c))])
        speck=g.noise(p,78,4,.11)
        g.set(bs,'Base Color',g.mix(.34,base,speck,'MULTIPLY'))
        g.set(bs,'Roughness',.89)
        g.relief(bs,speck,.6,.017 if surface!='snow' else .004)
        g.node('OutputMaterial',bs.outputs[0])
    panel(life.ground_vertices(extent),mat)


def grass(room,extent,link):
    if extent[0] not in ('grass','leaves'):
        return
    margin(extent,link)
    anchors,outline=life.clearings(room)
    if not anchors:
        return
    v,f=life.meadow(anchors,outline)
    mesh=bpy.data.meshes.new('Bent meadow grass')
    mesh.vertices.add(len(v))
    mesh.vertices.foreach_set('co',v.ravel())
    mesh.loops.add(f.size)
    mesh.loops.foreach_set('vertex_index',f.ravel())
    mesh.polygons.add(len(f))
    mesh.polygons.foreach_set('loop_start',np.arange(0,f.size,3,dtype=np.int32))
    mesh.update(calc_edges=True)
    mat=bpy.data.materials.new('Grass')
    g=Graph(mat)
    palette=('#172313','#59612c','#b6bb64') if extent[0]=='grass' else ('#2b1b0c','#97632a','#ebbd62')
    factor=g.node('Attribute',attribute_name='blade').outputs['Fac']
    shade=g.ramp(factor,[(0.,tint(palette[0])),(.47,tint(palette[1])),(1.,tint(palette[2]))])
    intensity=np.random.default_rng(30).uniform(.44,1.26,(len(v)//5,1))
    _attr(mesh,'blade','FLOAT','value',intensity*np.array([[0.,0.,.5,.5,1.]]))
    bs=g.node('BsdfDiffuse',shade)
    back=g.node('BsdfTranslucent',shade)
    bs=g.node('MixShader',.27,bs.outputs[0],back.outputs[0])
    g.node('OutputMaterial',bs.outputs[0])
    mesh.materials.append(mat)
    link('Meadow',mesh)


def margin(extent,link):
    """Instance the leaf and stem mesh only, with its crown at soil level."""
    season='autumn' if extent[0]=='leaves' else 'summer'
    v,f,slots,palette=life.mesh(dict(kind='botany-fern',season=season,color='#524830'))
    selected=np.array([m=='leaf' for _,m in palette])[slots]
    mesh=bpy.data.meshes.new('Woodland ferns')
    mesh.from_pydata((v-[0,0,.231]).tolist(),[],f[selected].tolist())
    for color,family in palette:
        mesh.materials.append(finish('leaf',color))
    _attr(mesh,'bind','FLOAT_VECTOR','vector',v)
    mesh.polygons.foreach_set('material_index',slots[selected])
    mesh.polygons.foreach_set('use_smooth',np.ones(np.count_nonzero(selected),np.bool_))
    mesh.update()
    for i,(x,y,h) in enumerate(life.border(extent)):
        clump=link('Fern bank',mesh,location=(x,y,-.012))
        clump.scale=(h*2.93,h*2.85,h*2.31)
        clump.rotation_euler.z=i*2.399963
