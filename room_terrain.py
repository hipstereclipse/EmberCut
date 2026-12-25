"""Relight a fixed landscape once for each sky palette, before camera projection."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


# Cast of the source illuminant, followed by the approximate far and near
# limits of aerial perspective in normalized image rows and its peak strength.
_PROFILES = {
    'gulfmosque': ((1.,.91,.88), .48,.73,.13),
    'cairomoon': ((.76,.84,1.), .43,.76,.15),
    'medinasunset': ((1.,.78,.66), .25,.55,.36),
    'omanidawn': ((1.,.92,.76), .13,.58,.52),
    'redseaharbor': ((1.,.94,.85), .34,.66,.14),
    'damascus': ((1.,.86,.86), .13,.36,.08),
    'larches':   ((1.,.98,.94), .14,.64,.67),
    'highlands': ((1.,.93,.82), .13,.64,.78),
    'garden':    ((1.,1.,1.),   .03,.46,.12),
    'lagoon':    ((1.,1.,1.),   .39,.59,.22),
    'fjord':     ((.68,.84,1.), .54,.67,.19),
    'snowwood':  ((.69,.84,1.), .09,.62,.25),
    'tarn':      ((.79,.86,1.), .20,.63,.12),
    'midtown':   ((1.,.90,.78), .29,.76,.14),
    'bellagio':  ((.92,.97,1.), .17,.62,.75),
    'redwoods':  ((1.,1.,.98),  .08,.57,.27),
    'skerries':  ((1.,.98,.95), .58,.77,.12),
    'arches':    ((1.,.86,.77), .62,.86,.13),
    'dunes':     ((1.,.79,.70), .16,.59,.66),
}


def _ease(x):
    x=np.clip(x,0,1)
    return x*x*(3-2*x)


def _air(mask):
    """Local proportion of open sky. Keep the high-resolution silhouette intact."""
    h,w=mask.shape
    im=QImage(mask.data,w,h,w,QImage.Format_Grayscale8)
    thumb=im.scaled(48,27,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    blur=thumb.scaled(w,h,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
    return np.frombuffer(blur.constBits(),np.uint8).reshape(h,-1)[:,:w].copy()


def _water(stem,u,v):
    # The same shorelines as the wave animation in scenes.hpp. Watch for the
    # triangular outcrops on the near side of the lake and the Norwegian inlet.
    shores={'gulfmosque':.70,'redseaharbor':.66,'tarn':.60,'fjord':.636,'bellagio':.636,'skerries':.72,'lagoon':.522}
    shoreline=shores.get(stem)
    if shoreline is None:
        return None
    depth=(v-shoreline)/(1-shoreline)
    weight=_ease(depth*11)
    if stem=='lagoon':
        # Turquoise runs up to the distant island. Start the transition a
        # little farther out so a strip of noon sea cannot survive at dusk.
        weight=_ease((v-.485)*32)
    elif stem=='tarn':
        weight=weight*_ease((u-1.44*(v-.695))*33)
    elif stem=='fjord':
        shore=np.maximum(.035,1.99*(v-.702))+.235*_ease((.70-v)*40)
        weight=weight*_ease((u-shore)*33)*_ease((.78+.22*u-v)*32)
    amount={'gulfmosque':.43,'redseaharbor':.50,'lagoon':.62,'skerries':.46,'fjord':.54,'bellagio':.24,'tarn':.32}[stem]
    return weight*amount*(1-.46*_ease(depth))


def match(stem,image,mask,palette):
    """Pack matched RGB and sky coverage for the native bilinear sampler.

    Nothing here depends on time or the direction of the camera. Use the
    atmospheric colors for broad illumination and keep texture in the plate.
    """
    day,zenith,horizon,key=palette
    white,far,near,haze=_PROFILES[stem]
    h,w=mask.shape
    pixels=np.frombuffer(image.constBits(),np.uint32).reshape(h,w)
    air=_air(mask)
    result=np.empty_like(pixels)
    u=(np.arange(w,dtype=np.float32)+.5)/w
    # Work in short bands to limit temporary storage in the preview worker.
    for start in range(0,h,96):
        rows=slice(start,min(start+96,h))
        v=((np.arange(start,rows.stop,dtype=np.float32)+.5)/h)[:,None]
        r,g,b=(((pixels[rows]>>n)&255).astype(np.float32)/255 for n in (16,8,0))
        if stem=='fjord':
            # Remove the original green aurora from the sea, including the
            # little pools between rocks. Warm cabin lights remain visible.
            aurora=np.maximum(0,g-.36*r-.64*b-.016)*_ease((v-.55)*36)
            r=np.maximum(0,r-.71*aurora)
            g=np.maximum(0,g-1.29*aurora)
            b=np.maximum(0,b-.31*aurora)
        lum=.25*r+.65*g+.10*b
        water=_water(stem,u,v)
        chroma=.89 if day else .48
        if stem=='lagoon':
            chroma=chroma*(1-.83*_ease((v-.455)*19)*_ease((.74-v)*5))
        elif stem=='fjord':
            chroma=chroma*(1-.86*_ease((v-.53)*16)*_ease((b-r+.04)*7))
        # Darken sunlit rock and foliage after dusk. Keep illuminated windows
        # and their warmer reflections separate from the ambient illumination.
        lamps=0
        if not day and stem in ('midtown','fjord','skerries','snowwood','gulfmosque','cairomoon','damascus'):
            lamps=_ease((lum-.31)*2.2)*_ease((r-b+.035)*8)
        visible=air[rows].astype(np.float32)/255
        coverage=mask[rows].astype(np.float32)/255
        depth=_ease((near-v)/(near-far))
        if stem=='arches':
            depth=_ease((v-.58)*9)*depth
        if stem in ('larches','bellagio'):
            # Preserve the darker, saturated trees that cross the distant hills.
            depth=depth*(1-.75*_ease((np.maximum(r,g)-b)*2.8))
        mist=(haze*depth*(.34+.66*lum)+.24*visible)*(.98-.86*lamps)
        # Invert the same vertical projection used by skySample in room_view.cpp.
        altitude=np.maximum(0,np.tan((.52-v)/.38)/2.9)
        transmission=np.exp(-altitude*(4.3 if day else 6.7))
        veil=(1-visible)*coverage*(.48+.39*haze)
        alpha=coverage*(1-veil)
        block=(alpha*255+.5).astype(np.uint32)<<24
        for c,(source,shift,z,hue,direct) in enumerate(zip((r,g,b),white,zenith,horizon,key)):
            # Treat the land as diffuse. Clouds, airborne moisture and the
            # water surface receive a larger fraction of the horizon color.
            sky=np.sqrt(z*z+(hue*hue-z*z)*transmission)
            if day:
                light=.21+.16*z+.35*hue+.28*direct
            else:
                light=.105+.16*z+.49*hue+.16*direct
                if stem in ('highlands','larches','bellagio','lagoon','dunes','redwoods','garden'):
                    light*=.68
                elif stem in ('tarn','fjord','snowwood'):
                    light*=1.21
            balance=shift if day else .5+.5*shift
            surface=lum+chroma*(source/balance-lum)
            color=surface*light
            if water is not None:
                reflection=(.62*hue+.38*z)*(.23+.68*lum)
                color+=(reflection-color)*water
            color+=(source-color)*lamps
            # Faint airlight on both sides of the skyline prevents a bright
            # cutout fringe. Fully covered terrain never samples a moving ray.
            airlight=sky*.66+hue*.34
            color+=(airlight-color)*mist
            color+=(airlight-color)*coverage**2
            block|=(np.clip(color,0,1)*255+.5).astype(np.uint32)<<(16-c*8)
        result[rows]=block
    return result
