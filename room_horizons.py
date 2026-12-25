"""Separate the sky from Embercut's built-in landscapes for the room camera.

The profiles are guides in half-resolution artwork coordinates. Refine each
against the source pixels to follow small crags and keep fine details in front
of the sky. These masks are independent of the camera, weather and time.
"""
import numpy as np
from PySide6.QtGui import QImage


# Coordinates relative to the original 1672 by 941 plates at half scale.
_PROFILES = {
    'highlands': (
        (0,64),(13,62),(23,58),(45,50),(70,50),(96,45),(118,42),(138,36),(159,37),
        (199,45),(210,42),(234,46),(278,55),(303,56),(324,50),(335,45),(370,41),
        (409,29),(446,20),(454,17),(488,20),(532,15),(560,22),(583,19),
        (599,20),(610,18),(630,25),(660,24),(717,19),(737,21),(749,19),
        (765,23),(794,23),(811,19),(836,17)),
    'bellagio': (
        (0,1),(18,7),(55,13),(72,30),(86,26),(100,32),(133,52),(160,45),
        (181,24),(216,33),(238,32),(267,19),(286,10),(309,20),(331,27),
        (362,40),(396,50),(427,58),(475,54),(501,60),(530,74),(572,91),
        (588,86),(603,76),(630,75),(641,78),(657,76),(695,93),(716,100),
        (780,100),(808,98),(836,89)),
    'dunes': (
        (0,71),(46,80),(74,79),(115,83),(136,76),(157,79),(181,85),(206,89),
        (224,87),(256,76),(311,68),(333,73),(370,75),(389,70),(417,68),
        (455,55),(482,50),(531,44),(566,56),(588,57),(618,67),(668,73),
        (724,80),(756,85),(781,88),(804,85),(836,79)),
    'lagoon': (
        (0,241),(96,241),(190,228),(212,231),(244,227),(256,229),(260,225),
        (277,223),(296,217),(304,223),(325,226),(345,225),(365,230),(376,225),
        (394,224),(428,212),(444,214),(456,204),(467,198),(474,186),(492,193),
        (500,193),(502,183),(511,183),(526,174),(539,178),(546,184),(555,197),
        (572,207),(575,212),(610,219),(633,227),(665,224),(677,214),(726,217),
        (739,222),(776,231),(795,232),(836,239)),
    'fjord': (
        (0,264),(16,266),(45,275),(58,268),(78,265),(96,266),(109,275),
        (134,279),(153,273),(180,273),(200,270),(216,274),(236,273),(258,276),
        (268,273),(279,276),(300,275),(323,277),(341,267),(350,269),(370,257),
        (388,262),(399,260),(415,267),(425,263),(451,266),(460,262),(478,270),
        (487,261),(496,263),(509,256),(516,261),(524,253),(541,260),(550,257),
        (557,260),(568,256),(597,255),(616,249),(626,245),(642,253),(654,260),
        (681,262),(712,254),(726,246),(745,242),(754,241),(779,245),(806,254),(836,257)),
    'tarn': (
        (0,210),(20,215),(63,238),(85,238),(117,228),(151,221),(179,226),
        (205,235),(224,231),(253,225),(274,217),(288,215),(307,204),(330,201),
        (371,188),(388,198),(400,192),(415,197),(445,183),(473,173),(483,166),
        (502,165),(511,157),(525,158),(543,147),(570,154),(588,156),(605,164),
        (636,143),(653,130),(667,119),(678,110),(691,116),(704,131),(720,143),
        (740,151),(756,157),(786,173),(810,181),(836,188)),
    'skerries': (
        (0,313),(26,308),(71,302),(80,295),(112,283),(147,285),(160,281),
        (194,279),(275,280),(303,275),(324,275),(327,271),(347,270),(348,264),
        (358,257),(359,248),(363,248),(364,255),(392,256),(393,250),(397,250),
        (398,257),(405,263),(412,265),(413,234),(415,232),(416,219),(420,215),
        (422,210),(425,215),(429,219),(430,232),(432,236),(433,269),(465,273),
        (488,271),(555,280),(578,284),(611,283),(664,290),(693,292),(711,289),
        (739,293),(762,287),(791,286),(810,288),(836,286)),
    'arches': (
        (101,-6),(118,22),(146,34),(167,47),(192,75),(206,98),(246,111),
        (271,124),(307,134),(349,157),(375,164),(401,181),(457,207),(479,224),
        (496,247),(530,257),(546,274),(561,280),(577,295),(590,324),(596,343),
        (607,344),(614,338),(622,338),(630,343),(642,340),(645,332),(652,330),
        (704,329),(714,335),(806,332),(836,333)),
}


def _line(width, points):
    x,y = zip(*points)
    return np.interp((np.arange(width)+.5)*(836/width),x,y).astype(np.float32)


def _ridge(key, points, radius=6, *, vertical=False):
    """Trace a continuous edge through the strongest sky-to-land transitions."""
    h,w = key.shape
    scale = h/470.5
    guide = _line(w,points)*scale
    span = max(2,round(radius*scale))
    step = np.arange(-span-2,span+3)[:,None]
    row = np.rint(guide).astype(int)
    strip = key[np.clip(row+step,0,h-1),np.arange(w)]
    slope = (strip[:-4]+strip[1:-3]-strip[2:-2]-strip[3:-1])
    offset = step[2:-2]
    if vertical:
        # The lighthouse and chimneys have tall, perfectly vertical walls.
        score = slope/(1+(offset/span)**2)-np.abs(offset)*.8
        peak = row+np.argmax(score,axis=0)-span
    else:
        # A star or a snow patch may have higher contrast than a distant
        # ridgeline. Reward sustained edges over isolated bright pixels.
        contrast = np.maximum(slope,0)
        score = (40*contrast/(contrast+18)-10*(offset/span+.24)**2).T
        choices = np.empty_like(score,dtype=np.int32)
        step = offset.T-offset
        for i in range(1,w):
            jump = step + row[i]-row[i-1]
            paths = score[i-1,:,None] - (3*abs(jump)+jump*jump)
            choices[i] = paths.argmax(axis=0)
            score[i] += paths.max(axis=0)
        peak = np.empty(w,dtype=np.int32)
        peak[-1] = score[-1].argmax()
        for i in range(w-1,0,-1):
            peak[i-1] = choices[i,peak[i]]
        peak = row+peak-span
    return np.clip(peak.astype(np.float32)+.5-np.arange(h,dtype=np.float32)[:,None],0,1)


def _city(r,g,b,y):
    # The cool sky behind Manhattan warms towards street level. Follow its
    # colour down to the first roofs, preserving antennae and pin lights.
    tint = np.interp(y[:,0],(0,135,180,205,250),(12,13,10,4,-5)).astype(np.float32)[:,None]
    sky = np.minimum(np.minimum((b-47)/8,(b-g-tint+10)/6),(b-r+39)/16)
    # Follow each antenna down to its roof. A lamp can tint adjacent sky
    # pixels, so don't retain a halo in the air above the silhouette.
    roof = np.minimum.accumulate((sky>.15)&(y<253),axis=0)
    return np.maximum(np.clip(sky,0,1),np.roll(roof,-1,axis=0))*roof


def _matte(key,dark,light):
    """Recover sky mixed into thin branches in the camera's light space.

    At a partly covered edge the original sky is already in the artwork.
    Fade its residual light quadratically to avoid a pale double exposure
    when placing the same foreground against a much darker sky.
    """
    a = np.clip((key-dark)/(light-dark),0,1)
    return a*(2-a)


def _fade(distance):
    a = np.clip(distance,0,1)
    return a*a*(3-2*a)


def mask(stem,image):
    """Return 8-bit sky coverage. Opaque land and buildings have zero coverage."""
    if image.isNull() or image.format()!=QImage.Format_RGB32:
        raise ValueError('Expected an RGB32 landscape.')
    h,w = image.height(),image.width()
    rgb = np.frombuffer(image.constBits(),np.uint32).reshape(h,-1)[:,:w]
    r,g,b = (((rgb>>n)&255).astype(np.float32) for n in (16,8,0))
    y = ((np.arange(h,dtype=np.float32)+.5)*(470.5/h))[:,None]
    x = (np.arange(w,dtype=np.float32)+.5)*(836/w)
    if stem=='omanidawn':
        sky = _ridge(g,((0,16),(12,21),(34,14),(62,22),(92,36),(138,52),(166,51),
            (192,65),(224,75),(254,72),(283,91),(318,96),(347,104),(395,114),
            (444,124),(468,119),(500,128),(535,121),(551,88),(567,71),(595,65),
            (616,48),(655,59),(680,46),(722,34),(754,42),(780,26),(807,38),(836,32)))
    elif stem=='medinasunset':
        mountains = _ridge(r,((0,140),(42,146),(110,140),(175,146),(257,141),
            (332,129),(368,132),(422,121),(459,115),(503,116),(535,112),
            (578,119),(616,123),(660,117),(712,128),(760,128),(798,134),(836,129)))
        # Isolate the square tower, roof finial and palms against the sunset.
        tower_points = ((0,165),(205,165),(207,97),(227,93),(228,61),(249,46),
                         (251,7),(253,46),(275,61),(276,94),(299,100),(300,165),(836,165))
        sky = np.minimum(mountains,_ridge(r,tower_points,4,vertical=True))
        sky *= _matte(r,96,183)
    elif stem=='damascus':
        edge = _line(w,((0,0),(200,0),(268,61),(398,78),(475,130),(600,126),
                        (636,134),(641,83),(647,42),(655,82),(659,126),(740,102),(836,0)))
        sky = _matte(b,118,189)*_fade((edge+2-y)/3)
    elif stem=='redseaharbor':
        roof = ((0,235),(75,222),(110,221),(140,188),(182,158),(217,156),(218,190),
                (267,187),(283,198),(290,124),(295,109),(301,125),(305,191),(362,151),
                (406,150),(420,124),(490,136),(535,106),(558,111),(574,95),(602,86),
                (659,74),(680,78),(680,57),(725,52),(772,65),(785,51),(836,60))
        sky = _ridge(b-r*.6,roof,9,vertical=True)
        # Keep the dhow's mast and rigging in front of the sky.
        sky *= _matte(b,93,167)
    elif stem=='gulfmosque':
        # The sky is blue over the marble domes but salmon over the old town.
        roof = ((0,284),(85,278),(143,291),(193,280),(270,292),(323,281),(341,267),
                (361,280),(391,259),(414,259),(418,112),(425,76),(429,76),(435,111),
                (440,260),(469,258),(477,249),(490,250),(501,226),(512,226),(526,237),
                (534,218),(535,197),(546,178),(560,168),(574,164),(578,142),(582,164),
                (596,169),(611,179),(620,194),(624,218),(641,227),(653,220),(665,231),
                (669,250),(681,256),(685,110),(693,66),(698,95),(702,114),(706,257),
                (740,267),(762,252),(779,272),(836,277))
        sky = _ridge(np.where(x<320,g,b-r),roof,9,vertical=True)
        towers = (abs(x-427)<20)|(abs(x-694)<20)
        sky = np.where(towers & (y<251),_fade((b-r-14)/28),sky)
    elif stem=='cairomoon':
        roof = ((0,228),(42,211),(93,228),(112,226),(120,64),(130,12),(141,64),
                (150,220),(183,226),(199,115),(209,79),(221,118),(231,226),
                (248,226),(265,203),(295,184),(302,141),(308,183),(337,204),(354,225),
                (398,224),(491,225),(547,220),(558,183),(566,218),(578,200),(597,220),
                (668,230),(741,222),(836,223))
        sky = _ridge(b,roof,8,vertical=True)
        # Warm masonry against the cool twilight, including projecting balconies.
        towers = (abs(x-131)<36)|(abs(x-209)<28)|(abs(x-302)<6)
        sky = np.where(towers & (y<220),_fade((b-r-17)/22),sky)
    elif stem=='midtown':
        sky = _city(r,g,b,y)
    elif stem=='garden':
        # Protect the lantern and roof highlights under the maples.
        canopy = _line(w,((0,32),(114,45),(168,79),(199,68),(250,53),(425,62),(836,73)))
        sky = _matte(np.minimum(b,g),103,230)*_fade((canopy-y)/30)
    elif stem=='redwoods':
        # The sun shafts remain visible in the gaps between the trunks. Let
        # the mist pick up the sky colour gradually down through the canopy.
        # Reserve some scattered light even at the brightest openings, where
        # clearing all the mist would punch black holes into a night scene.
        haze = 108-.13*(b-110)
        sky = np.maximum(0,1-(haze/np.maximum(1,b))**2)*_fade((225-y)/170)
    elif stem=='snowwood':
        clearing = _fade((x-206)/154)*_fade((642-x)/130)
        sky = _matte(g,68,152)*clearing*_fade((157-y)/96)
    elif stem=='larches':
        # Blue behind the canopy, pale violet on the mountain face.
        ridge = _line(w,((0,132),(34,114),(66,119),(164,119),(202,111),(249,112),
                         (295,91),(310,90),(316,85),(324,80),(328,80),(335,85),
                         (344,82),(358,84),(373,88),(385,82),(391,79),(403,86),
                         (419,91),(437,86),(457,81),(478,86),(510,79),(522,71)))
        sky = _matte(b,80,223)*_matte(b-r,-46,13)*_fade((ridge+1.5-y)/2.5)
        peaks = ((520,71),(536,76),(547,64),(557,40),(571,32),(590,33),
                 (600,26),(618,29),(632,21),(650,17),(667,10),(683,14),(698,21),
                 (709,37),(723,27),(739,27),(754,51),(768,48),(786,58),
                 (802,56),(812,59),(820,72),(836,85))
        sky += _fade((x-511)/13)*(_ridge(g,peaks)-sky)
    elif stem=='arches':
        # A second sky opening beneath the span, with a distant mesa at its foot.
        sky = _ridge(np.where(np.arange(w)<w*.71,b-r,b),_PROFILES[stem])
        opening = ((97,290),(105,275),(121,246),(144,224),(166,214),(177,208),(242,204),
                   (308,215),(350,231),(381,254),(405,266),(443,303),(460,322),(476,355))
        floor = ((97,276),(148,290),(186,310),(235,322),(248,348),(340,344),
                 (391,337),(480,341))
        sky = np.maximum(sky,(1-_ridge(r-b,opening))*_ridge(b,floor))
    elif stem in _PROFILES:
        if stem in ('tarn','fjord'):
            # Snow can be brighter than the sky. Trace the lost blue or green
            # saturation at the skyline instead of relying on brightness.
            key = (b if stem=='tarn' else g)-r
        elif stem=='highlands':
            key = np.where(np.arange(w)<w*.16,b,g)
        else:
            key = {'lagoon':b,'dunes':g}.get(stem,r)
        sky = _ridge(key,_PROFILES[stem],vertical=stem=='skerries')
        if stem=='bellagio':
            foliage = _fade((123-x)/15)*_fade((_line(w,_PROFILES[stem])+12-y)/6)
            sky = np.maximum(sky,foliage*_matte(b,104,215))
        if stem=='lagoon':
            # Keep the warm trunk and individual green fronds across blue sky
            # and white clouds. The island summit itself disappears into mist.
            palm = np.minimum((b-110)/68,np.maximum((b-r-18)/26,(b-160)/41))
            trunk = _line(w,((0,258),(60,239),(115,202),(175,151),(219,105),(236,2)))
            palm = np.minimum(palm,np.maximum((b-r-18)/32,(y-trunk)/9))
            split = _line(w,((0,260),(147,260),(282,194),(390,252),(407,148),
                             (563,146),(579,0)))
            sky *= np.clip(np.maximum(palm,(y-split)/8),0,1)
    else:
        raise ValueError('Unknown landscape.')
    np.clip(sky,0,1,out=sky)
    # One light tent filter for subpixel edge coverage in close, long-lens views.
    sky[1:-1] = .125*sky[:-2]+.75*sky[1:-1]+.125*sky[2:]
    sky[:,1:-1] = .125*sky[:,:-2]+.75*sky[:,1:-1]+.125*sky[:,2:]
    return np.ascontiguousarray(np.rint(sky*255),dtype=np.uint8)
