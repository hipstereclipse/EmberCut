"""Sky presets, optical controls and transformations in a local east/north/up frame.

Earth presets use mean rates. Positions are art-directed starting directions,
not ephemerides for a particular date. Times in the renderer are shot seconds.
"""
from math import atan2, cos, degrees, hypot, radians, sin, tau
from typing import NamedTuple


class Sky(NamedTuple):
    day: bool
    zenith: str
    horizon: str
    # Color and apparent distance in multiples of the reference distance.
    bodies: tuple
    variant: int = 0


ORIGINAL = 'Original'
SKIES = {
    ORIGINAL: None,
    'Earth day': Sky(True, '#2360b5','#f5e4c7', (('#fff6e3',1.),)),
    'Golden hour': Sky(True, '#36579e','#ff9754', (('#ffcf79',.42),)),
    'Twin suns': Sky(True, '#3b2983','#fa8966', (('#ffab65',.106),('#97e6ff',.25))),
    'Triple suns': Sky(True, '#165665','#98f6e2', (('#fcf2ce',.17),('#ff9564',.33),('#8cb3ff',.48))),
    'Red giant': Sky(True, '#410f3f','#f84929', (('#ff542a',.035),)),
    'Earth night': Sky(False, '#040c21','#45618a', (('#ffefd4',1.),)),
    'Violet nebula': Sky(False, '#100932','#753457', (('#c4e6ff',.28),),1),
    'Ringed planet': Sky(False, '#030525','#23758d', (('#f9ce86',.053),),2),
    'Binary moons': Sky(False, '#04122b','#486bd9', (('#87e7ff',.12),('#ffa484',.25)),3),
}
# Approximate group centres in right ascension (hours) and declination (degrees).
STAR_VIEWS = {
    'Orion': (5.60,-1.2), 'Big Dipper': (12.4,55.), 'Cassiopeia': (1.,60.),
    'Summer Triangle': (19.65,30.), 'Southern Cross': (12.55,-60.),
}
DEFAULTS = {'sky_speed':120.,'sky_azimuth':180.,'sky_elevation':18.,'sky_north':0.,
            'sky_latitude':40.,'sidereal_time':5.55,'star_light':1.,'moon_phase':.43,
            'sky_offset':0.}
# Coordinates and clock rate can be stored even with the original sky selected.
RANGES = {'sky_speed':(0,3600),'sky_azimuth':(0,360),'sky_elevation':(-90,90),
          'sky_north':(0,360),'sky_latitude':(-90,90),'sidereal_time':(0,24),
          'star_light':(0,4),'moon_phase':(0,1),'sky_offset':(-24,86400)}
# Each shot can reframe the background without changing the room lens.
FRAMING = {'sky_zoom':(.4,4),'sky_x':(-2,2),'sky_y':(-2,2)}
SIDEREAL_DAY = 86164.0905
SOLAR_DAY = 86400.
LUNAR_DAY = 1/(1/SIDEREAL_DAY-1/(27.322*SOLAR_DAY))


def preset(room):
    return SKIES[room.get('sky',ORIGINAL)]


def moving(room):
    return bool(preset(room) and room.get('sky_speed',DEFAULTS['sky_speed']))


def value(room,key):
    return room.get(key,DEFAULTS[key])


def framed(camera):
    return camera.get('sky_zoom',1) != 1 or bool(camera.get('sky_x') or camera.get('sky_y'))


def _target(room,dimensions=(16,9)):
    """Aim a little above the centre of the current shot."""
    shot = room['cameras'][room['active']]
    if framed(shot):
        from room_view import Projection
        from room_outside import sky_ray
        view = Projection(room,'camera',*dimensions)
        x,y,z = sky_ray(room,view,0,-.2)
        lift = 0
    else:
        x,y,z = (shot['t'+k]-shot[k] for k in 'xyz')
        lift = min(10,230/shot['lens'])
    az = degrees(atan2(x,y))%360
    el = degrees(atan2(z,hypot(x,y)))
    return round(az,2),round(min(85,max(4,el+lift)),2)


def find_stars(room,name,dimensions=(16,9)):
    """Place the selected group on the meridian at this camera's elevation."""
    hours,dec = STAR_VIEWS[name]
    az,el = _target(room,dimensions)
    # Altitude at upper transit is 90° minus the latitude/declination gap.
    lat = dec-(90-el) if dec>0 else dec+(90-el)
    room.update(sky_latitude=lat,sidereal_time=hours,sky_offset=0.,
                sky_north=az if dec>0 else (az+180)%360)


def select(room,key,dimensions=(16,9)):
    room['sky'] = key
    if key==ORIGINAL:
        return
    # A new preset supplies its own palette and distances.
    for field in ('sky_count','sky_zenith','sky_horizon','sky_offset',
                  *(f'sky_{key}{i}' for key in ('color','distance') for i in range(3))):
        room.pop(field,None)
    room['sky_azimuth'],room['sky_elevation'] = _target(room,dimensions)


def bodies(room):
    spec = preset(room)
    defaults = spec.bodies+(('#a4dfff',.25),('#ff9252',.42))
    for i in range(room.get('sky_count',len(spec.bodies))):
        color,distance = defaults[i]
        yield room.get(f'sky_color{i}',color),room.get(f'sky_distance{i}',distance)


def validate(room,number,color):
    if room.get('sky',ORIGINAL) not in SKIES:
        raise ValueError('Unknown sky preset.')
    for key,(low,high) in RANGES.items():
        if key in room:
            number(room[key],low,high)
    if 'sky_count' in room:
        if type(room['sky_count']) is not int or not 1<=room['sky_count']<=3:
            raise ValueError('Choose one, two or three celestial bodies.')
    for i in range(3):
        if f'sky_distance{i}' in room:
            number(room[f'sky_distance{i}'],.025,10)
    for key in ('sky_zenith','sky_horizon','sky_color0','sky_color1','sky_color2'):
        if key in room:
            color(room[key])


def _rgb(color):
    return [(c/255)**2 for c in bytes.fromhex(color[1:])]


def palette(room):
    """Time-independent illuminants shared by scenery, windows and direct light."""
    spec=preset(room)
    if not spec:
        return None
    def rgb(color):
        return tuple(c/255 for c in bytes.fromhex(color[1:]))
    lights=[(rgb(color),1/distance) for color,distance in bodies(room)]
    total=sum(weight for _,weight in lights)
    key=tuple(sum(c[i]*weight for c,weight in lights)/total for i in range(3))
    return spec.day,rgb(room.get('sky_zenith',spec.zenith)),rgb(room.get('sky_horizon',spec.horizon)),key


def light_color(room,base,*,direct=False):
    """Let the user’s sky tint incoming light without replacing lamp or wall colors."""
    colors=palette(room)
    if not colors:
        return base
    day,zenith,horizon,key=colors
    if direct:
        tint=tuple(.72*k+.28*h for k,h in zip(key,horizon))
    else:
        tint=tuple(.42*z+.48*h+.10*k for z,h,k in zip(zenith,horizon,key))
    strength=.65 if day else .76
    scale=max(.08,max(tint))
    return tuple(min(1.,c*(1-strength)+strength*(t/scale)**1.6) for c,t in zip(base,tint))


def settings(room,elapsed):
    """Pack the world-to-equatorial matrix, a palette and up to three discs."""
    spec = preset(room)
    time = value(room,'sky_offset')*3600 + elapsed*value(room,'sky_speed')
    latitude = radians(value(room,'sky_latitude'))
    bearing = radians(value(room,'sky_north'))
    # The unit pole points north and up by the observer latitude. Azimuth
    # is clockwise from +Y (north), not the lighting panel's mathematical angle.
    east = (cos(bearing),-sin(bearing),0.)
    north = (sin(bearing),cos(bearing),0.)
    vertical = (0.,0.,1.)
    def combine(a,b,t):
        return tuple(cos(t)*u+sin(t)*v for u,v in zip(a,b))
    pole = combine(north,vertical,latitude)
    meridian = combine(vertical,north,-latitude)
    clock = tau*(value(room,'sidereal_time')/24+time/SIDEREAL_DAY)
    ra_x = combine(meridian,east,-clock)
    ra_y = combine(east,meridian,clock)
    discs = list(bodies(room))
    params = [int(spec.day),spec.variant,len(discs),value(room,'star_light'),
              *_rgb(room.get('sky_zenith',spec.zenith)),*_rgb(room.get('sky_horizon',spec.horizon)),
              *ra_x,*ra_y,*pole]
    # Rotate each starting direction around the same celestial pole. The
    # lunar disc falls behind the embedded star field as the night goes on.
    spin = -tau*time/(SOLAR_DAY if spec.day else LUNAR_DAY)
    phase = tau*(value(room,'moon_phase')+time/(29.53*SOLAR_DAY))
    params.extend((sin(phase),-cos(phase)))
    for i,(color,distance) in enumerate(discs):
        az = radians(value(room,'sky_azimuth')+(0,12,-10)[i])
        el = radians(value(room,'sky_elevation')+(0,5,8)[i])
        direction = (cos(el)*sin(az),cos(el)*cos(az),sin(el))
        x,y,z = direction
        a,b,c = pole
        axis = a*x+b*y+c*z
        tangent = (b*z-c*y,c*x-a*z,a*y-b*x)
        body = [e+axis*(1-cos(spin))*n for e,n in zip(combine(direction,tangent,spin),pole)]
        params.extend((*body,.00465/distance,*_rgb(color)))
    return params
