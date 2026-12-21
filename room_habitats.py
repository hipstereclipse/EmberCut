"""Furnished examples showing near and distant animated meshes in one space."""


def _hearth(p):
    p.footprint(6.6,5.5,3.22)
    p.add('door',6.6,1.1)
    p.add('window',0.,3.55,w=3.22,h=2.51,z=.36)
    p.add('curtains',.19,3.55,90,h=3.04,z=.018)
    fire=p.add('fireplace',3.37,5.11)
    p.add('art',3.37,5.45,z=1.67,h=1.01,w=1.36)
    p.books('fluted',5.44,5.28,'Classic library',h=2.89,w=1.76)
    p.add('rug',2.93,3.01,w=3.43,d=2.71)
    p.add('chair',1.83,3.46,68,z=.018)
    p.add('lamp',1.36,4.51)
    p.add('sofa',5.58,3.13,-75,drape='Right arm',pillows='Linen')
    table=p.add('side',1.66,2.43,z=.018)
    p.style()
    p.room.update(ambient=.65,sun=1.04,azimuth=170,altitude=19,daylight=.77,exposure=.27,
                  warmth=.82,wall='#5b625a')
    p.on(table,'books',angle=16)
    p.on(fire,'candle',.68,-.11,h=.238)
    p.on(fire,'candle',.51,.045,h=.37)
    p.on(fire,'vase',-.66,color='#87816b')
    p.add('botany-fern',4.70,4.48)
    p.add('wildlife-cat',3.25,3.87,-51,z=.018,action='ear-flick',
          cues=[dict(state='nestle',start=0,duration=6), dict(state='tail-flick',start=6,duration=6)])
    p.camera('The warmest spot',(3.46,2.54,.26),(3.19,3.76,.16),51,aperture=8)
    p.camera('Copper and linen',(2.55,.64,1.12),(3.44,4.63,1.03),25)
    p.camera('Behind the armchair',(2.39,2.69,.54),(3.24,3.87,.21),54,aperture=5.6)


def _porch(p):
    p.footprint(6.4,5.45,3.28)
    p.add('opening',3.14,5.45,w=4.55,h=2.83)
    p.add('door',6.4,1.28)
    p.add('window',0,2.89,w=3.02,h=2.24,z=.57)
    p.add('rug',3.82,2.87,w=2.79,d=2.98)
    p.add('sofa',1.58,2.92,81)
    p.add('lamp',.91,1.41)
    p.add('chair',5.24,3.64,-64)
    tea=p.add('lowtable',3.17,3.11,-11,z=.018)
    p.style()
    p.on(tea,'books',.31,angle=14)
    p.on(tea,'botany-bonsai',-.31,season='summer',action='rustle')
    p.add('botany-lemon',5.74,4.95,season='summer')
    p.add('botany-fern',.69,5.03,angle=56)
    p.room.update(azimuth=46,altitude=35,sun=.96,daylight=1.02,exposure=.21,warmth=.48)


def _fox(p):
    _porch(p)
    p.add('botany-maple',1.81,7.06,12,season='autumn',phase=1.67)
    p.add('botany-birch',5.55,8.87,-35,season='autumn',phase=4.2)
    p.add('wildlife-fox',3.14,6.50,52,action='listen',
          cues=[dict(state='sniff',start=0,duration=6), dict(state='rest',start=6,duration=6)])
    p.camera('Listening in the grass',(3.01,4.6,.32),(3.25,6.32,.205),59,aperture=5.6)
    p.camera('Tea on the porch',(3.65,.9,1.14),(3.11,4.76,.87),24)
    p.camera('Red leaves',(4.92,4.79,.98),(2.83,6.84,.47),56,aperture=5.6)


def _doe(p):
    _porch(p)
    p.add('botany-birch',5.19,7.16,30,season='spring',phase=.41)
    p.add('botany-cherry',1.22,8.59,season='spring',phase=2.7)
    p.add('wildlife-deer',3.29,7.74,-61,action='graze',
          cues=[dict(state='lift',start=0,duration=6), dict(state='ear-flick',start=6,duration=6)])
    p.room.update(warmth=.61,sun=1.24,azimuth=28,altitude=23,exposure=.11)
    p.camera('Morning visitor',(3.21,4.63,.85),(3.24,7.78,.71),32,aperture=5.6)
    p.camera('Blossom season',(4.27,1.21,1.44),(3.18,6.3,1.06),27)
    p.camera('At the threshold',(1.82,5.22,1.21),(2.71,7.44,1.02),58,aperture=8)


def _dog(p):
    p.footprint(6.35,5.16,3.02)
    p.add('door',0,1.02)
    p.add('glassdoor',3.21,5.16,w=2.73,h=2.71)
    p.add('window',6.35,3.08,w=3.35,h=2.42,z=.35)
    p.add('rug',3.99,2.89,w=3.21,d=3.27)
    p.add('loveseat',1.66,3.04,85,drape='Left arm')
    p.add('lamp',1.03,4.46)
    coffee=p.add('endtable',2.41,1.87,z=.018)
    p.add('chair',5.09,3.2,-71,z=.018)
    p.add('art',.04,3.07,90,z=1.29)
    p.style()
    p.room.update(azimuth=21,altitude=26,sun=1.26,daylight=1.13,ambient=.89,exposure=.18,warmth=.54)
    p.on(coffee,'books',angle=9)
    p.add('wildlife-dog',3.48,3.08,47,z=.018,action='dream',
          cues=[dict(state='tail',start=0,duration=6), dict(state='breathe',start=6,duration=6)])
    p.add('botany-lemon',5.37,4.66,season='summer')
    p.add('botany-lavender',1.37,4.73,season='summer')
    p.camera('Sunny patch',(3.46,1.25,.54),(3.53,2.94,.205),49,aperture=8)
    p.camera('French doors',(2.83,.47,1.31),(3.45,3.72,.84),23)
    p.camera('Golden hour',(4.33,1.98,.32),(3.72,2.73,.16),52,aperture=8)


def catalog(Scene):
    group='Pets & wildlife'
    return dict(
        tabby=Scene('The warmest spot',group,'Ginger tabby on a wool rug beside the hearth','library',_hearth,'larches'),
        foxhide=Scene('Under the maple',group,'A red fox listening just beyond the open doors','harvest',_fox,'redwoods'),
        sunny=Scene('Sunday snooze',group,'Golden retriever dreaming in a sunny reading room','coastal',_dog,'garden'),
        orchard=Scene('Orchard at first light',group,'A grazing doe, spring birch and flowering cherry','nordic',_doe,'redwoods'))
