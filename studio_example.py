"""An editable four-shot example with an exterior flight and a ground path."""
from uuid import uuid4
import flight
import nature
import scenery
import util


def project():
    room=scenery.BY_KEY['chalet'].clip()
    room['animation'].update(weather=1,intensity=.24)
    p=scenery.fireplace_project(room)
    p.update(width=1280,height=720,title='Beyond the glass',markers=[1.,4.,7.,8.,11.,16.],
             description='A visitor scans the mountains. A doe walks into a meadow at dusk. '
                         'Select the teal T1 objects to edit their flight and walking path.')
    for c in p['clips']:
        c['duration']=8.
        c['fade']=.5 if c['track'].startswith('A') else .18
    tag=p['clips'][0]['scene_id']
    p['clips'][1].update(volume=.78,spatial=dict(pan=-.25,distance=.6,room='Cabin'))
    fly=flight.example()['clips'][2]
    fly.update(x=.796,y=.348,w=.136,duration=8.,outside=True,outside_scene=tag)
    fly['flight'].update(delay=.4,duration=7.25,travel=.68,reflect=False)
    p['clips'].append(fly)
    hum=str(util.LIB/'ambience'/'distant-beacon.flac')
    p['clips'].append(dict(track='A2',name='Distant beacon',path=hum,start=.55,duration=7.4,
        fade=1.2,volume=.46,spatial=dict(distance=1.5,room='Courtyard'),scene_id=tag,
        keyframes=dict(pan=[dict(time=t,value=v,ease='Smooth') for t,v in ((0,-.14),(2,.48),(5,.48),(7,.98))])))
    meadow=scenery.BY_KEY['fireflies'].clip()
    meadow.update(start=8.,duration=12.,fade=.25,scene_id=uuid4().hex)
    p['clips'].append(meadow)
    woods=str(util.LIB/'ambience'/'orchard-at-dusk.flac')
    p['clips'].append(dict(track='A1',name='Orchard at dusk',path=woods,start=8.,duration=12.,
                           bed=True,fade=.7,volume=.65,scene_id=meadow['scene_id']))
    key='wildlife-deer'
    p['clips'].append(dict(track='T1',name='White-tailed doe',layer='prop',prop=key,path=str(nature.asset(key)),
        start=8.,duration=12.,x=.38,y=.69,w=.235,opacity=1.,exposure=.68,outside=True,
        outside_scene=meadow['scene_id'],program=nature.natural(key),animal_path=dict(
            start=0.,duration=11.75,pace=1.,smooth=True,finish='Fade away',aspect=16/9,
            points=[[-.12,.94,1.],[.30,.89,.89],[.52,.81,.69],[.558,.707,.40],[.574,.602,.07]])))
    p['media'].extend([hum,meadow['path'],woods])
    # A wide view reveals the ridge mask. The same subject vanishes behind
    # snow peaks and the foreground tree in the following shot hides the doe.
    from PySide6.QtGui import QImage
    import ridge
    def matte(name,polygon,ground=None):
        return dict(id=uuid4().hex,name=name,polygons=[polygon],holes=[],feather=1.6,enabled=True,ground=ground)
    tarn=scenery.BY_KEY['tarn'].clip()
    skyline=ridge.trace(QImage(tarn['path']))
    tarn.update(start=8.,duration=8.,fade=.18,scene_id=uuid4().hex,
                foreground_masks=[matte('Snow ridge',skyline)])
    passby=dict(fly,start=8.,duration=8.,outside_scene=tarn['scene_id'],x=.53,y=.347,w=.091,
                flight=dict(fly['flight'],motion='cruise',travel=1.12,mode='whole',detail=.55))
    pines=scenery.BY_KEY['larches'].clip()
    trunks=[[.078,0],[.078,.155],[.124,.17],[.116,.43],[.073,.585],
            [.054,.601],[.058,.618],[.125,.642],[.14,.56],[.161,.334],[.17,.184],[.22,.12],[.24,0]]
    pines.update(start=16.,duration=9.,fade=.18,scene_id=uuid4().hex,
                 foreground_masks=[matte('Near larch',trunks,.667)])
    forest=dict(p['clips'][-1],start=16.,duration=9.,outside_scene=pines['scene_id'],w=.20,
         name='Doe among the larches',exposure=.94,
         animal_path=dict(start=0.,duration=8.92,pace=1.,smooth=True,finish='Fade away',aspect=16/9,
                   points=[[-.11,.53,1.],[.14,.60,.91],[.33,.673,.70],[.50,.784,.52],[.606,.807,.18]]))
    breeze=str(util.LIB/'wind'/'willow-leaves.flac')
    p['clips'][5:]=[dict(c,start=c['start']+17.) for c in p['clips'][5:]]
    p['clips'][5:5]=[tarn,passby,dict(track='A1',name='Night air',path=breeze,start=8.,duration=8.,
                    volume=.35,fade=.7,scene_id=tarn['scene_id'],bed=True),
                    pines,forest,dict(track='A1',name='Forest',path=woods,start=16.,duration=9.,
                    volume=.52,fade=.5,scene_id=pines['scene_id'],bed=True)]
    p['media']+=[breeze,tarn['path'],pines['path']]
    p['markers']=[3.5,8.,12.,16.,18.,25.,31.]
    p['description']='A visitor crosses the mountain skyline. A doe walks behind a tree, then disappears into the meadow. Edit paths and depth masks on T1.'
    return util.validate_project(p)
