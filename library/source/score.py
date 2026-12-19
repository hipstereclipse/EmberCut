"""32 original miniature scores written specifically for the Embercut library.

Each score uses local pulse units, often eighth notes. The melody shorthand
uses lowercase c..b for octave four, uppercase for octave five, underscores
for lower octaves and dots for rests. Integers are relative note lengths.
The conductor fits each phrase to its bar and varies timing and dynamics.
"""
import math
import random
import re

KEY={'c':0,'d':2,'e':4,'f':5,'g':7,'a':9,'b':11}
ALTER={'':0,'#':1,'b':-1}
INTERVALS={
    '':[0,4,7], 'm':[0,3,7], '5':[0,7,12], 'dim':[0,3,6],
    'sus2':[0,2,7], 'sus4':[0,5,7], '6':[0,4,7,9], 'm6':[0,3,7,9],
    'maj7':[0,4,7,11], 'maj9':[0,4,7,11,14], '7':[0,4,7,10],
    '9':[0,4,7,10,14], 'm7':[0,3,7,10], 'm9':[0,3,7,10,14],
    'add9':[0,4,7,14], 'madd9':[0,3,7,14], '7sus4':[0,5,7,10],
    'm7b5':[0,3,6,10], '7b9':[0,4,7,10,13], 'dim7':[0,3,6,9],
}
class Chord:
    def __init__(self,s):
        root,alt,color=re.fullmatch(r'([A-G])([#b]?)(.*)',s).groups()
        self.tonic=KEY[root.lower()]+ALTER[alt]+48
        self.notes=[self.tonic+p for p in INTERVALS[color]]
        self.bass=self.tonic-12
        if self.bass>=45:self.bass-=12
        self.name=s

    def voicing(self,low=51,count=None):
        pitches=sorted(set(low+(n-low)%12 for n in self.notes))
        while count and len(pitches)<count:
            pitches.append(pitches[len(pitches)-len(self.notes)]+12)
        return pitches[:count]

    def __getitem__(self,k):
        return self.notes[k%len(self.notes)]+12*(k//len(self.notes))

class Piece:
    def __init__(self,number,seconds,chords,meter=8,room=1.44,wet=1.,echo=0.,swing=0.,timing=.008,repeat=1):
        self.meter=meter
        self.chords=[Chord(ch) for ch in chords.split()]*repeat
        self.bars=len(self.chords)
        self.unit=seconds/(meter*self.bars)
        self.r=random.Random(918137+31*number)
        self.lines=[f'{seconds} {12349+1567*number} {room} {wet} {self.unit*1.5} {echo}']
        self.swing=swing
        self.timing=timing
        self.bar=0

    def run(self):
        for bar,chord in enumerate(self.chords):
            self.bar=bar
            self.c=chord
            self.next=self.chords[(bar+1)%self.bars]
            yield bar,chord

    def n(self,patch,t,d,pitch,level,pan=0.,wet=.68,delay=0.,jitter=True):
        if level<=.001:return
        r=self.r
        start=self.unit*(self.meter*self.bar+t+(self.swing if t%2==1 else 0))
        if jitter:start+=r.uniform(-self.timing,self.timing)
        level*=r.uniform(.92,1.056)
        pitch+=r.uniform(-.022,.022) if patch not in ('mono','square','pulse','saw','triangle') else 0
        self.lines.append(f'{patch} {start:.7f} {max(.018,d*self.unit):.6f} {pitch:.5f} {level:.6f} {pan:.3f} {wet:.3f} {delay:.3f}')

    def stack(self,patch,t,d,volume,low=52,pan=0.,width=.41,strum=.011,wet=.73,notes=None,delay=0.):
        if notes is None:notes=self.c.voicing(low)
        for k,n in enumerate(notes):
            self.n(patch,t+k*strum/self.unit,d,n,volume,pan+width*(2*k/(len(notes)-1)-1),wet,delay)

    def arp(self,patch,order,level,pan=-.26,hold=1.66,shift=0,offset=0,span=None,wet=.72,delay=0.):
        if span is None:span=self.meter
        step=span/len(order)
        for k,m in enumerate(order):
            if m is None:continue
            self.n(patch,offset+k*step,hold*step,self.c[m]+shift,
                   level*[1,.744,.88,.797][k%4],pan+.044*m,wet,delay)

    def bass(self,patch,pattern,level=.55,shift=0,wet=.18):
        for a in pattern:
            t,d,x,*v=a
            self.n(patch,t,d,self.c.bass+x+shift,level*(v[0] if v else 1),0.,wet)

    def tune(self,patch,phrase,level,pan=.07,transpose=0,gate=.87,wet=.92,delay=0.,first=0,slide=0):
        bars=phrase.strip().split('|')
        phrase=bars[(self.bar-first)%len(bars)].strip()
        notes=[]
        for token in phrase.split():
            depth,name,alt,d=re.fullmatch(r'([_^]*)([a-gA-G.])([#b]?)(\d*)',token).groups()
            length=int(d or 1)
            n=0 if name=='.' else (60 if name.islower() else 72)+KEY[name.lower()]+ALTER[alt]+transpose
            n+=12*(depth.count('^')-depth.count('_'))
            notes.append((n,length))
        size=self.meter/sum(d for _,d in notes)
        t=0
        for j,(n,d) in enumerate(notes):
            if n>0:
                weight=(1.06 if j==0 else 1.)*(1 if d>1 else .867)
                self.n(patch,t+slide,size*d*gate,n,level*weight,pan,wet,delay)
            t+=size*d

    def hit(self,p,t,level,pan=0.,length=None,pitch=None,wet=None):
        specs={
            'kick':(.124,32,.08),'snare':(.117,54,.45),'hat':(.047,95,.165),
            'clap':(.104,67,.42),'crash':(.71,92,.67),'tom':(.244,45,.56),
            'jingle':(.104,102,.52),'brush':(.169,73,.37),'ride':(.249,91,.39),
        }
        d,n,r=specs[p]
        self.n(p,t,(length or d)/self.unit,pitch or n,level,pan,wet if wet is not None else r)

    def drum(self,style,v=1,fill=False,extra=False):
        b=self.bar
        patterns={
            'indie':([0,3,4,6.5],[2,6],1,.054),
            'rock':([0,1.5,4,5],[2,6],1,.083),
            'lofi':([0,3.5,5],[2,6],1,.047),
            'wave':([0,4,5.5],[2,6],1,.076),
            'house':([0,2,4,6],[2,6],1,.115),
            'techno':([0,2,4,6],[2,6],.5,.066),
            'funk':([0,1.5,3.5,5,7],[2,6],.5,.049),
            'break':([0,1.5,3,5.5,6.5],[2,5,7],.5,.045),
            'dub':([0,3,5.5],[4],1,.097),
            'chip':([0,4,6],[2,6],1,.036),
        }
        kicks,snares,step,hat=patterns[style]
        electro=style in ('wave','house','techno','dub','lofi')
        for j,t in enumerate(kicks):
            if fill and t>5:continue
            if style=='funk' and j==2 and b%2:continue
            self.hit('kick',t,v*(1.42 if j==0 else 1.19),length=.153 if electro else .106,pitch=31 if electro else 34)
        for j,t in enumerate(snares):
            self.hit('clap' if electro else 'snare',t,v*(.78 if electro else .93),-.073)
            if extra:self.hit('snare',t+.043,.39*v,.183,.088,58)
        for j in range(round(8/step)):
            t=j*step
            level=(.254 if int(t)%2 else .152)*(.57 if t%1 else 1.)
            self.hit('hat',t,v*level,-.327,hat*(1.53 if t%2==1 else .68))
        if b%2:self.hit('kick',7.5,.46*v)
        if fill:
            for k,t in enumerate((5,5.5,6.5,7,7.5)):
                self.hit('tom' if k>=2 else 'snare',t,v*(.57+.07*k),-.35+.14*k,.12,57-3*k)
        if extra and b%8==0:self.hit('crash',0,.43*v,.43)

    def finish(self):
        return '\n'.join(self.lines)+'\n'


def score(number,seconds):
    def piece(*a,**kw):return Piece(number,seconds,*a,**kw)
    if number==0:
        # A celesta waltz. Horns enter on the bridge, then the bells answer.
        s=piece('G D Em Bm C G Am D G D Em Bm C G Am D7 C G Em Bm Am G D7 G',6,room=2.14,wet=1.21)
        theme='b2 D3 b|a3 f# e d|g2 b e2 g|f#3 d2 .|e g C2 b a|b2 g d2 b|C2 b a2 e|f#3 a2 .'
        bridge='E2 D C2 g|b D G3 D|E2 b g2 e|f# a b3 d|e2 a C2 b|D3 b3|a f# e d e f#|g4 .2'
        for i,c in s.run():
            v=.89+.18*math.sin(i*.56)
            s.bass('upright',[(0,1.69,0),(4,1.26,7,.54)],.407*v,12)
            for t in (2,4):s.stack('felt',t,1.13,.245*v,55,-.08)
            if i>=8:s.stack('bow',0,5.3,.106,49,width=.73)
            s.tune('celesta',theme if i<16 else bridge,.54*v)
            if 8<=i<16:s.tune('flute',theme,.214,-.27,-12)
            if i%4==0:s.n('chime',0,4,c[3]+12,.145,.43)
            for t in (0,2,4):s.hit('jingle',t,.202 if t==0 else .122,.384)
    elif number==1:
        s=piece('Dadd9 A D G Bm A G Asus4 Bm F#m G D Em7 G A7 D',room=3.38,wet=1.74,echo=.29)
        theme='a3 f# e2 d2|e3 a2 .3|f#2 a D3 E|D4 b2 a2|b3 f# d2 f#2|a3 e c#2 e2|g2 b a2 g e2|d3 e3 .2'
        bridge='f#2 b D3 b a|c#3 f# a2 .2|b3 a g2 e2|f#6 .2|e2 g b3 a g|D2 b g2 .3|a2 e c#2 d e2|d5 .3'
        for i,c in s.run():
            s.stack('pad',0,7.1,.167,48,width=.68)
            s.n('bow',0,6.18,c.bass,.198,-.116)
            s.arp('harp',[0,2,3,4,5,4,3,1],.212,-.51,2.67)
            s.tune('chime',theme if i<8 else bridge,.446,.152,0,.89,1.12,.45)
            if i in (2,6,10,14):s.n('celesta',5,3,c[3]+12,.26,.532,1.,.78)
    elif number==2:
        s=piece('Em D G Bm C D Em D G D Em C Am Em B7 Em C G Am Em D C B7 Em',6,room=1.78,wet=1.18,timing=.006)
        reel='g b E2 D b|a2 f# d e f#|g2 b D b g|f# d f# b2 .|e g C2 b g|a f# d e f# a|b2 E D b g|a3 f#2 .'
        turn='b D G2 F# E|D3 a2 f#|g b E2 D b|C b g e2 .|a C E C b a|g b E b g e|f# a b d# f# d#|e3 g2 .'
        tail='C E G E D C|b2 g D b g|a C E2 C a|g e b g e2|f# a D2 a f#|g C E2 C g|f# a b d# f# a|g e e3 .'
        for i,c in s.run():
            s.arp('lute',[0,2,3,1,3,2],.329,-.49,1.27)
            s.bass('bow',[(0,2.36,0),(3,1.87,7,.79)],.363,0)
            s.tune('flute',(reel,turn,tail)[i//8],.515,.063,12,.836)
            if i>=8:s.tune('lute',turn if i<16 else tail,.257,.37,0)
            for t in (0,3):s.hit('tom',t,.48 if t==0 else .33,-.091,.159,38)
            for t in (1,2,4,5):s.hit('jingle',t,.118,.48,.057)
    elif number==3:
        s=piece('Dm C Bb C Dm F C Dm Gm Dm Bb F Gm Dm A Dm',room=2.46,wet=1.34)
        call='d2 a a d2 f2|g e c2 g2 .2|f2 d f g2 f d|e3 g c2 .2|a2 d a2 d f a|C3 a f2 c2|e g c g e2 d e|d5 .3'
        reply='g2 bb a g2 d .|f2 a D3 a .|bb2 f d2 f g2|a4 f2 .2|d g bb2 a g d2|a2 f d a2 f2|e2 c# e a2 g e|d6 .2'
        for i,c in s.run():
            s.bass('bow',[(0,3.38,0),(4,3.48,7,.79)],.443)
            s.arp('lute',[0,2,1,2,3,2,1,2],.327,.25,1.12)
            s.tune('reed' if i<8 else 'horn',call if i<8 else reply,.537,-.174,0,.846)
            s.n('horn',0,6.17,c[0],.223,.24)
            for t in (0,3,4,6):s.hit('tom',t,.643 if t%4==0 else .31,-.16,.15,40 if t%4==0 else 47)
            if i%4==3:
                for t in (6.5,7,7.5):s.hit('snare',t,.29,.24,.061)
    elif number==4:
        s=piece('Dm9 G9 Cmaj9 A7 Dm9 G7 Em7 A7 Fmaj7 Fm6 Em7 A7 Dm9 G9 Cmaj7 A7',room=1.11,swing=.247,timing=.012)
        theme='. a C E3 D a|b2 a f2 g a b|D3 b g2 e2|.2 g e c#2 e2|a2 E F2 E C a|b f g b D2 .2|g b D3 b a g|e2 c#2 .4'
        turn='a3 C E2 a2|ab2 C D3 C .|b2 g e d2 b2|c# e g a C#2 .2|D2 a f2 d e f|g b D f2 e d2|e4 g3 .|g2 e c#2 .3'
        for i,c in s.run():
            s.tune('vibes',theme if i<8 else turn,.59,.194,0,.83)
            for t in ([0,3,6.5] if i%2==0 else [1,4,7]):
                s.stack('keys',t,1.38,.265,55,-.283,.31,.012,.49,c.voicing(55)[-4:])
            approach=s.next.bass-c.bass-1
            s.bass('upright',[(0,1.67,0),(2,1.53,c[1]-c[0]),(4,1.62,7),(6,1.64,approach,.76)],.604)
            for t in (0,2,3,4,6,7):s.hit('ride',t,.18 if t%2==0 else .091,-.55,.182)
            for t in (2,6):s.hit('brush',t,.271,.26)
            s.hit('kick',0,.459)
    elif number==5:
        s=piece('Fmaj7 C Am7 G Em7 F C G Am Em F C Dm Am G C',room=2.41,wet=1.52,timing=.013)
        letter='a3 g e2 c2|g2 e c2 _g c2|e2 a b C3 a|b4 g2 .2|e2 g b2 a g2|a3 e d2 c2|e2 g C2 b g2|d5 .3'
        close='a2 C E4 D|b2 g e2 d e2|c2 f a3 g e|g3 e c2 .2|d3 f a2 g f|e2 c _a2 c e2|d g b D2 b d2|c6 .2'
        for i,c in s.run():
            s.n('felt',0,6.48,c.bass,.49,-.233,1.06)
            s.arp('felt',[0,2,3,4,5,4,3,2] if i%2==0 else [0,2,4,3,5,4,2,1],.255,-.433,2.29,wet=1.)
            s.tune('piano',letter if i<8 else close,.45+.076*math.sin(i*.91),.194,12,.958,1.043)
            if i in (3,7,11,15):s.n('piano',4,2.97,c[2],.201,.397)
    elif number==6:
        s=piece('Dsus2 Aadd9 Bm7 Gmaj7 Dadd9 Asus4 Gmaj7 Em7',room=4.93,wet=1.76,echo=.477,timing=.059)
        line='e4 a3 .|b2 a e4 .|f#3 d2 a2 .|b3 . d2 .2|a2 d e3 .2|e4 d2 .2|g2 b d2 .3|e4 .4'
        for i,c in s.run():
            s.stack('pad',0,7.64,.229,49,width=.77,wet=1.07)
            s.n('pad',0,6.91,c.bass,.311,-.03,1.02)
            s.tune('vibes',line,.319,.13,12,.899,1.19,.65)
            s.arp('harp',[0,2,3,None,4,None,3,None],.202,-.58,2.18,wet=1.1,delay=.57)
    elif number==7:
        s=piece('C G Am F C Em F G Am F C G Dm F G C',room=1.45,wet=1.06)
        orchard='e g C2 g e d c|d2 b g d2 .2|e2 c e a2 C b|a3 g f2 e d|c2 e g2 e g2|b2 g e2 .3|a C D C a2 f2|g4 .4'
        end='e3 a C2 b a|f2 c f a2 g f|e2 g C3 g2|d2 g b2 a2 .|a f d f a2 c2|f2 a C3 b a|b2 g d2 b g2|e3 c3 .2'
        for i,c in s.run():
            s.arp('nylon',[0,2,3,1,2,4,3,2] if i%2==0 else [0,2,1,3,2,1,4,2],.379,-.46,1.61)
            s.tune('steel',orchard if i<8 else end,.446,.291)
            s.bass('upright',[(0,3,0),(4,2.53,7,.64)],.41)
            if i>=4:
                for t in (2,5,6):s.stack('nylon',t,.72,.149,56,.336,.21,.023)
                for t in (1,3,5,7):s.hit('hat',t,.147,-.32,.065)
    elif number==8:
        s=piece('D A Bm G D A G A Bm G D A G D Em A',repeat=2,timing=.004,echo=.24)
        hook='f# a D3 a b2|c#2 e a2 c# e a|b2 a f# d2 f#2|g3 b2 a g .|a f# e f#2 a D2|E2 c# a2 e2 .|b2 g d e2 g2|a4 .4'
        high='D2 b f#2 b D2|b a g D2 b g2|a3 f#2 e d2|c# e a b c#2 .2|g2 b D2 b g a|f#2 a d2 f#2 .|e g b2 g e2 d|c# e a3 .3'
        for i,c in s.run():
            chorus=i%16>=8
            s.drum('indie',.92 if chorus else .776,fill=i%8==7,extra=i>=8)
            s.bass('ebass',[(0,1.66,0),(2,1.28,0),(3.5,.45,12),(4,1.84,0),(6,1.59,7)],.647)
            for t in [0,1.5,3,4,5.5,7]:
                s.stack('steel',t,.952,.237,49,-.414,.163,.014,.36)
            s.tune('keys' if i<16 else 'steel',high if chorus else hook,.476,.16,12 if i>=16 else 0,.89,.62,.6)
            if chorus:s.stack('organ',0,7.42,.139,54,.254,.55)
            if i>=16:s.arp('keys',[0,2,3,4],.243,.16,1.41)
    elif number==9:
        s=piece('E5 E5 G5 A5 E5 D5 A5 B5 C5 D5 E5 E5 G5 A5 D5 B5',repeat=2,room=.78,wet=.63,timing=.005)
        riff='e2 e g a2 g .|b2 a g e2 .2|g2 b D2 b g2|a4 g2 .2|e2 b a g2 e .|f# a D2 e2 f#2|a2 e2 g e d2|b2 f# d#2 .3'
        high='C3 b a g e2|d2 f# a2 D2 .|E2 D b a2 g2|e4 .4|g a b D2 b2 .|a b C2 D2 E2|D2 a f# a2 g f#|b2 a f# d#3 .'
        for i,c in s.run():
            s.drum('rock',1.21,fill=i%8==7,extra=True)
            s.bass('ebass',[(j,.86,12 if j==7 and i%2 else 0,.93 if j%2==0 else .71) for j in range(8)],.672)
            for pan in (-.676,.69):
                for t,d in ([(0,2.64),(3,.62),(4,2.26),(6.5,1.09)] if i%16>=8 else [(0,.68),(1,.57),(2,.76),(3.5,1.27),(5,.74),(6,1.6)]):
                    s.stack('drive',t,d,.319,pan=pan,width=.037,strum=.007,wet=.274,notes=[c.bass+12,c.bass+19])
            s.tune('drive',riff if i%16<8 else high,.568,-.064,0,.834,.52)
            if i>=24:s.tune('organ',high,.167,.284,12,.724)
    elif number==10:
        s=piece('Fm9 Bb9 Ebmaj9 Abmaj7 Dm7b5 G7 Cm9 C7 Fm9 Bb7 Gm7 C7 Fm7 Bb9 Ebmaj7 C7',room=1.35,wet=.94,echo=.31,swing=.172,timing=.013)
        melody='. ab C Eb2 C ab2|f2 d f ab2 .2|g3 f eb2 bb2|C2 g eb2 .3|d f ab C2 ab f2|b d f3 .3|g2 eb d c2 g2|e3 g2 .3'
        reply='c2 f ab2 g f2|bb3 ab f2 d .|g2 f d bb2 a g|e2 g c2 .3|ab2 c eb f2 g ab|f2 d c2 .3|eb2 g bb3 g2|e2 .4 g e'
        for i,c in s.run():
            s.drum('lofi',.716,extra=i>=8)
            s.bass('upright',[(0,3.48,0),(4,1.28,7,.67),(5.5,1.87,0,.847)],.594)
            for t in (0,3.5,6):
                s.stack('keys',t,2.27 if t==0 else 1.07,.239,51,-.224,.333,.025,.69)
            s.tune('vibes' if i<8 else 'felt',melody if i<8 else reply,.352,.254,0,.691,.77,.59)
    elif number==11:
        s=piece('F#m D A E F#m D Bm E A E F#m D Bm D C#m E',repeat=2,room=1.95,wet=1.21,echo=.372,timing=.0017)
        night='c#2 f# g# a2 c#2|d3 f# a2 .2|e2 a C#2 b a2|g#4 .4|a2 c# f#2 g# a2|D2 a f#2 d2 e|f#2 b d2 f# a2|g#3 e2 .3'
        sky='C#3 b a2 e2|b2 e g#2 .3|a2 C# E2 C#2 a|f#4 d2 .2|d2 f# b3 a2|f# a D2 C# a2 .|g#2 e c#3 .2|b3 g# e2 .2'
        for i,c in s.run():
            s.drum('wave',.934,fill=i%16==15,extra=i%16>=8)
            s.bass('mono',[(k,.762,12 if k in (2,5,7) else 0,.69 if k%2 else 1) for k in range(8)],.567)
            s.stack('pad',0,7.82,.242,52,width=.73,wet=1.27)
            s.arp('saw',[0,2,3,4,5,4,3,2],.133,-.54,.58,12,wet=.47,delay=.78)
            s.tune('saw' if i<16 else 'pulse',night if i%16<8 else sky,.309,.12,0,.903,.914,.81)
            if i>=24:s.tune('triangle',sky,.167,-.24,12,.762)
    elif number==12:
        s=piece('Am9 Em7 Fmaj7 Dm9 Am9 Em7 Fmaj7 G6 Am7 Cmaj7 Dm9 Em7 Fmaj7 Dm7 Em7 G6',repeat=2,echo=.274,timing=.0013,room=1.12)
        phrase='a2 C E3 .2|b2 g e2 .3|a C E2 a2 g2|f2 e d3 .2|e2 g b C2 .2|b2 g2 .4|a C2 b a2 g2|e2 d2 .4'
        lift='a2 g e g2 a2|C2 g e2 d2 .|d f a C2 d2 .|e2 g b3 .2|a2 c f2 a C2|D2 C a f2 .2|g2 b D3 b2|a2 g e d2 .2'
        for i,c in s.run():
            if i not in (16,17,18,19):s.drum('house',1.01,extra=i>=20)
            s.bass('mono',[(.67,.95,0),(2.75,.8,12),(3.56,.37,7),(4.71,.94,0),(6.75,.85,7)],.548)
            for t in (1,3.5,5,7):
                s.stack('keys',t,.867,.238,51,-.076,.45,.003,.437,delay=.4)
            if i%16>=8:s.stack('pad',0,7.39,.142,53,width=.614)
            if i%16>=4:s.tune('mallet',lift if i%16>=8 else phrase,.38,.213,12,.67,.58,.891)
    elif number==13:
        s=piece('D5 D5 D5 Eb5 D5 F5 C5 Eb5 D5 D5 Bb5 A5 D5 F5 C5 A5',repeat=2,echo=.4,timing=.00042,room=.815,wet=.81)
        for i,c in s.run():
            if i not in (14,15):s.drum('techno',1.1,extra=i>=16)
            s.bass('mono',[(.6,.51,0),(1.33,.47,0),(2.68,.86,12),(3.57,.32,0),(4.61,.81,0),(5.65,.34,7),(6.69,.87,0),(7.52,.412,12)],.548)
            motif=[0,None,2,1,None,3,None,1,2,None,4,None,2,1,None,0] if i%4<3 else [3,2,None,0,2,None,1,None,3,None,2,3,4,2,1,None]
            s.arp('saw' if i<16 else 'pulse',motif,.212,-.29,.48,12,wet=.47,delay=.87)
            if i%8>=4:
                for t in (1.5,4.5,7):s.stack('saw',t,.481,.169,59,.398,.186,.001,.531,delay=.78)
            if i%4==3:
                for k in range(4):s.hit('hat',6+.5*k,.187+.046*k,.56,.056)
    elif number==14:
        s=piece('Em C G D Am Em C D G D Em C Am C D Em',room=3.49,wet=1.43,echo=.174)
        crest='e3 g b3 a|g2 e d2 c3|d2 g b3 D2|a5 .3|a2 e c2 e g2|b3 g e2 .2|g2 C E3 D2|D4 a2 .2'
        far='b2 D G3 F# E|D2 a f#4 .|g b E3 D b2|C4 g3 .|e2 a C3 b a|g3 e d2 c2|d f# a D3 b a|b3 g e3 .'
        for i,c in s.run():
            a=.54+.48*math.sin(math.pi*(i+1)/17)
            s.stack('bow',0,7.71,.222*a,49,width=.78,wet=1.12)
            s.stack('pad',0,7.51,.137*a,61,width=.68)
            s.bass('bow',[(0,6.93,0)],.428*a)
            s.tune('horn' if i>=8 else 'felt',crest if i<8 else far,.417*a,.061,0,.96,1.13)
            s.arp('harp',[0,1,2,3,5,4,3,1],.241*a,-.62,2.09,wet=.97)
            if 4<=i<15:
                s.hit('tom',0,.764,.081,.48,34,1.12)
                s.hit('tom',5,.372,-.37,.28,44,.98)
            if i in (4,8,12):s.hit('crash',0,.294,.36,.809)
    elif number==15:
        s=piece('Cmadd9 Cmadd9 Abmaj7 Fm Gsus4 G7 Cm Cm Dbmaj7 Fm Cm G7 Ab G7 Cm G7',room=2.82,wet=1.54,echo=.321,timing=.0026)
        tension='g2 d eb2 .3|.3 c2 d eb2|c3 g2 .3|.2 ab c f2 eb2|d2 c2 .4|b3 g2 .3|g eb d2 c2 .2|.8'
        for i,c in s.run():
            s.bass('pad',[(0,7.99,0)],.603)
            s.arp('felt',[0,2,None,1,2,None,0,3],.27,-.48,1.12,wet=1.17,delay=.94)
            s.stack('bow',.5,6.9,.099 if i<8 else .184,57,width=.76,wet=1.12)
            if i<8:s.tune('celesta',tension,.241,.27,0,.81,1.28,.91)
            else:s.n('bow',1,5.54,c[1]+12,.239,.271,1.04)
            for t in (0,1.13):s.hit('kick',t,.59 if t==0 else .41,length=.109,pitch=30,wet=.681)
            if i%4==3:s.hit('tom',6,.509,-.26,.37,36,.83)
    elif number==16:
        s=piece('Dm Dm Bb C Dm F Gm A Bb Dm C Gm Bb C A A',repeat=2,room=2.16,wet=1.16,timing=.003)
        charge='d2 a f d2 a d|D4 .2 a2|bb2 f d2 f2 .|g2 e c g3 .|f2 a D3 a f|a C F2 C2 .2|g2 bb D3 bb g|e2 c# a3 .2'
        answer='f3 bb a2 g f|d2 a f2 d2 .|e2 g C4 .|bb3 g d2 .2|d2 f bb2 a f2|e g C2 D2 E2|a2 e c#2 e2 .|a5 .3'
        for i,c in s.run():
            order=[0,2,1,0,2,1,0,2] if i%2==0 else [0,1,2,0,1,2,3,2]
            s.arp('bow',order,.453,-.489,.699,0,wet=.617)
            s.arp('lute',order,.247,.183,.47,12)
            s.bass('mono',[(0,2.28,0),(3,1.73,0),(6,1.52,7)],.486)
            s.tune('horn',charge if i%16<8 else answer,.543,.127,0,.776,.914)
            if i>=16:s.stack('bow',0,7.35,.152,61,width=.679)
            for k,t in enumerate((0,3,4,6,7.5)):s.hit('tom',t,.79 if k%2==0 else .468,(-1)**k*.36,.191,34+k*3)
            if i>=8:
                for t in (2,6):s.hit('snare',t,.694,-.038,.097,56,.76)
            if i%8==0:s.hit('crash',0,.381,.421)
    elif number==17:
        s=piece('G D Em Bm C G Am D G Bm Em D C Am D G',repeat=2,room=2.11,wet=1.17,timing=.005)
        study='g b D b g D b g|f# a D a f# d e f#|g b E D C b a g|f# d f# a b2 .2|e g C E D C b a|b g d g b D g b|a C E C a g f# e|d f# a c b a g f#'
        answer='b D G F# E D C b|a f# d f# b a g f#|g b E D C b a g|f# a D E D a f# d|e g C D E C b g|a C E D C a g e|f# a D C b a g f#|g2 d b g3 .'
        for i,c in s.run():
            s.tune('bow' if i<16 else 'flute',study if i%16<8 else answer,.487,.217,0,.714)
            s.arp('lute',[0,2,1,2,3,2,1,2],.291,-.55,.931)
            s.bass('bow',[(0,1.76,0),(2,1.58,7),(4,1.69,12),(6,1.48,7)],.467)
            if i>=8:
                for t in (0,4):s.stack('organ',t,3.35,.118,49,-.179,.411)
    elif number==18:
        s=piece('Fmaj7 D7 Gm7 C9 Am7 D7 Gm7 C7 Bbmaj7 Bbm6 Am7 Dm7 Gm9 C7 F6 C7',room=1.04,wet=.82,timing=.009)
        cay='. c e g a2 g e|f#3 a d2 .2|g2 d f a2 bb2|g e d c2 .3|a2 g e g2 c2|a f# d2 .2 e f#|g2 bb a f2 d2|e4 .4'
        tide='d2 f a3 g2|f db bb2 g2 f2|e2 c a g2 .2|f2 a C3 a f|d g a bb2 a g f|e2 g c2 d e2|f3 c a2 .2|g e d c2 .3'
        for i,c in s.run():
            s.tune('flute',cay if i<8 else tide,.378,.217,0,.872)
            s.bass('upright',[(0,2.16,0),(3,.67,7,.631),(4,2.16,7),(7,.67,0,.624)],.587)
            for t in ([0,3,6] if i%2==0 else [1,4,7]):
                s.stack('nylon',t,1.35,.21,55,-.311,.218,.016,.46)
            for t in range(8):s.hit('hat',t,.104 if t%2 else .058,.44,.044)
            for t in (0,4):s.hit('kick',t,.46)
            for t in ([1,4,7] if i%2==0 else [2,5]):s.n('mallet',t,.38,78,.14,-.531,.29)
    elif number==19:
        s=piece('Dsus2 Bm Dsus2 G Dsus2 A5 G Dsus2 Bm Dsus2 G A5 G Bm A5 Dsus2',room=2.98,wet=1.61,echo=.319,timing=.018)
        silk='d2 e f#2 a2 .|b3 f# d2 .2|e f# a2 E2 D2|b4 a2 .2|d e f# a2 f#2 .|e2 a E3 .2|D b a2 d2 e2|d5 .3'
        wind='b2 D F#2 E D2|a2 f# e d2 .2|b D E D2 b a2|e3 a2 .3|d2 b a f#2 .2|f#2 a b D3 .|a2 e f# e2 .2|d4 .4'
        for i,c in s.run():
            s.tune('flute',silk if i<8 else wind,.443,-.086,0,.883,1.071,.37)
            s.arp('harp',[0,2,3,None,4,3,2,None],.296,-.54,2.173,wet=1.24)
            s.n('bow',0,7.29,c.bass+12,.261,.184,1.08)
            if i%2:s.n('chime',4,3.37,c[0]+12,.151,.517,1.216,.647)
            if 4<=i<14:
                for t in (0,5):s.hit('tom',t,.336,.276,.229,42,.991)
    elif number==20:
        s=piece('Em7 A9 Em7 A9 Gmaj7 F#m7 Bm7 B7 Am7 D9 Gmaj7 Cmaj7 F#m7 B7 Em7 B7',repeat=2,room=.94,wet=.61,swing=.074,timing=.0051)
        funk='. e g a2 b g e|c#2 e g c#2 b2|e2 . g a b2 g|e2 c#2 .4|g2 b D F#2 e d|c# e a c#2 .3|d2 f# b a2 f# d|d# f# a3 .3'
        brass='a c e2 g2 .2|f#2 a C2 a2 .|b d g2 d2 .2|e2 g b C2 .2|a e f#2 c#2 e2|f# a b d#2 .3|e2 b g e2 d e|f#2 d# .5'
        for i,c in s.run():
            s.drum('funk',.943,fill=i%16==15,extra=i%16>=8)
            s.bass('ebass',[(0,.91,0),(1.5,.49,12),(2.5,.516,7),(3.5,.86,0),(5,.63,12),(6.49,.541,7),(7.5,.36,12)],.891)
            for t in [1,2.5,4,5.5,7]:
                s.stack('steel',t,.296,.184,59,-.467,.26,.007,.227)
            s.tune('keys' if i%16<8 else 'horn',funk if i%16<8 else brass,.443,.114,0,.642)
            if i>=16:
                for t in (0,3,6.5):s.stack('organ',t,.569,.151,55,.417,.286,.005)
    elif number==21:
        s=piece('C Am F G C Em Dm G Am F G Em F Dm G G',repeat=2,room=.435,wet=.27,echo=.183,timing=0.)
        pixels='e g C D E2 D C|a2 e a C2 b a|f a C F E C a f|d2 b g b2 .2|C D E G E C g e|g2 b E2 D b g|f a D C a f d f|g3 b2 .3'
        jump='a C E A G E C a|f2 a C F3 E|D b g b D G F E|b2 g e2 b2 .|a C F E C a f a|d2 f a D2 C a|b g d g b D G D|g4 .4'
        for i,c in s.run():
            s.drum('chip',.617)
            s.bass('triangle',[(k,1.37,0 if k%4==0 else 7) for k in range(0,8,2)],.73)
            s.tune('pulse' if i<16 else 'square',pixels if i%16<8 else jump,.326,.16,0,.734,.12,.57)
            s.arp('triangle',[0,1,2,3,2,1,0,2]*2,.352,-.362,.917,12,wet=.111)
            if i>=24:s.tune('triangle',jump,.153,-.386,-12,.663)
    elif number==22:
        s=piece('A7 D7 A7 A7 D7 D7 A7 A7 E7 D7 A7 E7',meter=12,repeat=2,room=1.27,wet=.931,timing=.011)
        blues='.2 e g a3 c#2 a g e|d3 f#2 a c2 a2 .2|e g a2 C C#3 a2 g e|c#5 .7|d f# a C3 a2 f# d .2|c2 d f# a2 f#2 d2 .2|e g a C C#3 a2 e2 .|a5 .7|g# b D4 b2 g# e2 .|f# a C3 a2 f# d2 .2|e g a C C#3 a3 .2|g#3 b2 d2 b g#3 .'
        for i,c in s.run():
            s.tune('steel' if i<12 else 'keys',blues,.489,.194,0,.869)
            s.bass('upright',[(0,2.33,0),(3,2.31,4),(6,2.35,7),(9,2.46,9 if i%2==0 else 10)],.647)
            for t in (2,5,8,11):s.stack('keys' if i<12 else 'organ',t,1.346,.189,52,-.28,.227,.015)
            for t in (0,3,5,6,9,11):s.hit('ride',t,.202 if t%3==0 else .097,-.42,.224)
            for t in (3,9):s.hit('brush',t,.336,.237)
            for t in (0,6):s.hit('kick',t,.636)
    elif number==23:
        s=piece('Eadd9 Bsus4 C#m7 Amaj7 Esus2 Bsus4 Amaj7 Eadd9',room=5.31,wet=2.17,echo=.476,timing=.06)
        for i,c in s.run():
            s.n('pad',0,8.03,40,.298,-.08,1.)
            s.stack('pad',.2,7.92,.211,50,width=.78,wet=1.22)
            s.stack('bow',1.2,4.68,.084,62,width=.692,wet=1.43)
            s.n('chime',.51,4.54,c[2]+12,.117,.51,1.57,.92)
            s.n('vibes',4.56,2.71,c[1]+12,.208,-.374,1.54,.89)
            if i in (2,4,7):s.arp('harp',[0,None,2,3,None,4,None,None],.129,-.37,2.14,wet=1.72,delay=.64)
    elif number==24:
        s=piece('Bbmaj7 F6 C Dm7 Bbmaj7 F C C Am7 Bbmaj7 Dm7 C Bbmaj7 F C F',repeat=2,room=3.07,wet=1.55,echo=.39,timing=.005)
        dream='f2 a bb3 .2|a f c2 d2 .2|e3 g C3 g|a5 .3|d2 f a f2 d2|a3 g f2 .2|g2 C E3 D C|g5 .3'
        color='e2 a C2 a g2|f2 bb D3 C2|a2 f d2 f2 .|g2 e2 .4|d2 f bb2 a f2|c2 f a3 .2|g2 C D C2 e2|f5 .3'
        for i,c in s.run():
            if i<12 or i>=16:s.drum('wave',.62,extra=i>=24)
            s.bass('ebass',[(0,3.62,0),(4,3.03,7,.826)],.524)
            s.stack('pad',.11,7.87,.194,54,width=.776)
            s.arp('steel',[0,2,3,4,5,4,2,3],.207,-.463,2.67,0,delay=.79)
            s.tune('keys' if i<16 else 'bow',color if i%16>=8 else dream,.422,.134,0,.91,1.16,.74)
    elif number==25:
        s=piece('Bm9 Gmaj7 Dmaj7 A6 Bm9 Em9 F#m7 Gmaj7 Em9 F#m7 Gmaj7 Dmaj7 Bm7 A6 Em9 F#m7',echo=.428,swing=.102,room=1.87,wet=1.19)
        tune='. f# a C#3 b2|b2 g f# d2 .2|a4 f#2 e2|c#2 e2 .4|b2 a f#3 .2|e2 g b3 a f#|a2 c# e3 .2|g4 .4'
        for i,c in s.run():
            s.drum('dub',.882)
            s.bass('mono',[(0,2.77,0),(3.54,1.72,7),(6,1.72,0,.78)],.626)
            for t in (1,3,5,7):s.stack('keys',t,.821,.224,52,-.19,.4,.007,.62,delay=.58)
            if i<8:s.tune('reed',tune,.294,.14,0,.678,.786,.72)
            else:
                s.arp('mallet',[None,2,3,None,4,3,None,2],.392,-.294,1.09,12,delay=.826)
                s.stack('pad',0,7.67,.136,54,width=.63)
    elif number==26:
        s=piece('A D A E F#m D E A D A Bm E F#m D E A',meter=6,repeat=2,room=1.035,wet=.857,timing=.003)
        dance='a C# E C# a e|f# a D2 a f#|e a C# b a e|g# e b g#2 .|a C# F#2 E C#|D a f# a D f#|e g# b E b g#|a3 e2 .'
        reel='D E F# E D a|C# e a C# b a|b D F# D b f#|g# b E2 D b|a C# E F# E C#|D f# a D2 b|g# e b g# e g#|a4 .2'
        for i,c in s.run():
            s.tune('flute' if i<16 else 'bow',dance if i%16<8 else reel,.533,.102,0,.792)
            s.arp('lute',[0,2,3,1,3,2],.331,-.561,1.06)
            s.bass('upright',[(0,2.25,0),(3,2.18,7)],.574)
            for t in (0,3):s.hit('tom',t,.511,.063,.117,43)
            for t in (1,2,4,5):s.hit('jingle',t,.127,.423,.046)
            if i>=16:
                for t in (1,4):s.stack('steel',t,.716,.236,56,.398,.19,.016)
    elif number==27:
        s=piece('Cm Ab Eb Bb Fm Cm Gsus4 G Cm Eb Ab Bb Fm G Cm G',room=4.68,wet=2.04,timing=.019)
        organ='g3 eb d2 c2|eb4 c4|g2 bb C3 bb2|f6 .2|f3 g ab2 c2|g2 eb d2 c3|d2 g c2 d2 .|b4 .4'
        response='c2 eb g3 c2|g2 bb Eb4 .|C3 bb ab2 eb2|f3 d bb3 .|ab3 g f2 c2|b2 g d3 b2|c6 .2|d2 b g3 .2'
        for i,c in s.run():
            s.stack('organ',0,7.61,.226,49,width=.317,wet=1.146)
            s.n('organ',0,7.51,c.bass,.312,-.038,1.)
            s.tune('organ',organ if i<8 else response,.367,.062,0,.917,1.24)
            if i>=8:s.stack('pad',.18,7.28,.12,59,width=.66,wet=1.079)
    elif number==28:
        s=piece('Am G F E Dm Am F E Am C Dm G C F E Am',room=1.24,wet=.981,timing=.008)
        guitar='a b C E2 C b a|b g d g b2 .2|a c f a C2 a f|e g# b e3 .2|f a D F E D a f|e a C E2 C2 .|f g a C a2 f2|e g# b2 e2 .2'
        hand='a C E2 C a e2|g C E3 D C .|a f d f a D F D|b2 g d2 b2 .|g C E G E C g2|a f c f a2 .2|e g# b E2 g# b2|a4 e2 .2'
        for i,c in s.run():
            s.tune('nylon',guitar if i<8 else hand,.576,.251,0,.842)
            s.bass('upright',[(0,2.55,0),(3,1.22,7),(5,2.31,0)],.592)
            for t in (0,1.5,3,5,6.5):s.stack('nylon',t,.716,.241,52,-.331,.285,.018,.538)
            for t in (1,3,4.5,6):s.hit('clap',t,.267,-.287,.061)
            for t in (0,3,6):s.hit('tom',t,.379,.331,.096,47)
    elif number==29:
        s=piece('E F E Dm E F Dm E Am Dm F E Dm Am F E',room=2.38,wet=1.18,echo=.228,timing=.008)
        sun='e f g#2 b g# f e|f a C2 a f2 .|g# b E D C b g# f|d f a d2 .3|e g# b E2 b g#2|a f c f a C2 .|a d f a D2 C a|g#3 e3 .2'
        sand='a2 C E D C a2|f a D2 a f d2|c f a C2 a f2|e f g# b2 .3|a f d f a2 C a|e a C2 E2 C a|f a c f a2 g# f|e5 .3'
        for i,c in s.run():
            s.tune('lute' if i<8 else 'reed',sun if i<8 else sand,.49,.151,0,.828,.836,.521)
            s.arp('lute',[0,2,1,2,3,1,2,1],.311,-.487,1.19)
            s.n('bow',0,7.76,40,.291,.016)
            for k,t in enumerate((0,1,3,4,6,7)):s.hit('tom',t,.543 if t%4==0 else .234,-.18,.109,39 if k%2==0 else 57)
            for t in (2,5,7):s.hit('jingle',t,.156,.347,.063)
    elif number==30:
        s=piece('Eb Bb Cm Gm Ab Eb Fm Bb Cm Ab Gm Cm Fm Bb Eb Bb',meter=6,room=1.43,wet=1.14,echo=.174,timing=.017)
        clock='g bb Eb2 bb g|f2 d bb2 .|eb g C2 bb g|d2 g bb2 .|c eb ab2 g eb|g bb Eb2 bb g|f ab C2 ab f|d3 .3'
        bird='eb g C D Eb C|ab c eb g ab2|d g bb D2 bb|C3 g2 .|f ab C2 eb f|d f bb D2 f|g2 eb c eb2|d3 .3'
        for i,c in s.run():
            s.tune('celesta',clock if i<8 else bird,.406,.148,12,.756,1.093,.471)
            s.arp('mallet',[0,2,3,1,3,2],.253,-.483,1.71,12)
            if 7<i<15:s.stack('felt',0,5.89,.219,53,width=.593)
            for t in (0,2,4):s.hit('hat',t,.044,.41,.019)
    elif number==31:
        s=piece('Em G D C Em Bm C D Am C G D Em C D D',repeat=2,room=3.24,wet=1.47,echo=.387,timing=.005)
        water='e2 g b4 .|D2 b g4 .|a3 f# d3 .|g4 .4|b2 E D2 b g2|f#2 b d2 .3|e2 g C2 b g2|a5 .3'
        peak='a2 C E3 .2|g2 C E3 D C|D3 b g3 .|a4 .4|b D E4 .2|g2 C E2 D C g|a2 f# d2 a2 .|a6 .2'
        for i,c in s.run():
            s.arp('steel',[0,2,3,4,5,4,3,2],.273,-.593,2.16,0,wet=1.048,delay=.799)
            s.bass('ebass',[(0,3.52,0),(4,3.46,7,.796)],.607)
            s.tune('steel' if i<16 else 'bow',water if i%16<8 else peak,.48,.197,0,.924,1.137,.84)
            if i>=8:s.drum('indie',.742 if i<16 else 1.09,fill=i%8==7,extra=i>=16)
            if i>=16:
                for t in (0,4):s.stack('drive',t,3.81,.249,pan=.31,width=.28,notes=[c.bass+12,c.bass+19])
            if 22<=i<31:s.stack('bow',0,7.58,.159,55,width=.729)
    else: raise ValueError(number)
    return s.finish()
