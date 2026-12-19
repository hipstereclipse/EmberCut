"""Procedural environments. All noise, resonances, rhythms and calls are synthesized."""
import numpy as np

RATE, SECS = 48000, 64
N = RATE * SECS
TAU=2*np.pi

class Field:
    def __init__(self, number):
        self.rng=np.random.default_rng(39201+257*number)
        self.u=self.rng.uniform
        self.x=np.zeros((N,2),dtype=np.float32)
        self.time=np.arange(N,dtype=np.float32)/RATE

    def drift(self, rate):
        n=max(3,round(SECS*rate))
        values=self.rng.normal(size=n)
        t=self.time*(n/SECS)
        k=t.astype(int)
        t-=k
        return (values[k%n]+(values[(k+1)%n]-values[k%n])*t*t*(3-2*t)).astype(np.float32)

    def field(self, slope, lo, hi, gain, width=.78):
        # Slope is the power spectral exponent. Independent periodic Gaussian
        # spectra create decorrelated channels plus a common central source.
        f=np.arange(N//2+1,dtype=np.float32)/SECS
        f[0]=.001
        gain_curve=(f/600)**(slope*.5)/np.sqrt((1+(lo/f)**4)*(1+(f/hi)**6))
        gain_curve[0]=0
        def band():
            ph=self.rng.standard_normal((2,len(f)),dtype=np.float32)
            a=np.fft.irfft((ph[0]+1j*ph[1])*gain_curve)
            return (a/np.std(a)).astype(np.float32)
        mid,side=band(),band()
        self.x[:,0]+=(mid+width*side)*gain
        self.x[:,1]+=(mid-width*side)*gain

    def times(self,rate):
        n=self.rng.poisson(rate*SECS)
        return self.u(0,SECS,n)

    def add(self,t,sound,pan,gain):
        i=round(t*RATE)%N
        for ch,sign in [(0,-1),(1,1)]:
            k=(i+round(24*max(0,-sign*pan)))%N
            length=min(N-k,len(sound))
            g=gain*np.sqrt(1+sign*pan*.81)
            self.x[k:k+length,ch]+=sound[:length]*g
            if length<len(sound): self.x[:len(sound)-length,ch]+=sound[length:]*g

    def bell(self,t,f,decay,gain,pan,ratios,attack=.003):
        u=np.arange(round(decay*5.6*RATE))/RATE
        x=np.zeros_like(u)
        for i,(r,v) in enumerate(ratios):
            x+=v*np.sin(TAU*f*r*u)*np.exp(-u*(1+i*.46)/decay)
        self.add(t,(1-np.exp(-u/attack))*x*np.minimum(1,(u[-1]-u)/.003),pan,gain)

    def burst(self,t,length,gain,pan,f=1800,low=250):
        n=max(96,round(length*RATE))
        w=np.fft.rfftfreq(n,1/RATE)
        shape=(w/(w+low))**2/(1+(w/f)**3)
        a=np.fft.irfft(np.fft.rfft(self.rng.standard_normal(n))*shape,n)
        self.add(t,a/(np.std(a)+1e-10)*np.hanning(n),pan,gain)

    def drops(self,rate,center,length,gain,material='water'):
        u=self.u
        for t in self.times(rate):
            pan=u(-.96,.96)
            f=center*2**u(-1.,1.)
            v=gain*np.exp(u(-1.5,.42))
            k=length*u(.39,1.47)
            y=np.arange(max(48,int(k*RATE*4.8)))/RATE
            env=np.exp(-y/k)*(1-np.exp(-y/.00038))*np.minimum(1,(y[-1]-y)/.002)
            if material=='water':
                h=np.sin(TAU*f*y*(1+y/k*.064))+.25*np.sin(TAU*2.05*f*y)
                h+=self.rng.standard_normal(len(y))*.136
            elif material=='roof':
                h=np.sin(TAU*f*y)+.437*np.sin(TAU*1.521*f*y)+.19*np.sin(TAU*3.881*f*y)
                h+=self.rng.standard_normal(len(y))*.28
            else:
                a=self.rng.standard_normal(len(y))
                h=.45*np.sin(TAU*f*y)+.5*(a+np.roll(a,1))
            self.add(t,h*env,pan,v)

    def bird(self,rate,root,gain):
        u=self.u
        for t in self.times(rate):
            pan=u(-.88,.88)
            base=root*u(.72,1.44)
            timbre=int(u(0,4))
            dur=u(.11,.265)
            for j in range(self.rng.integers(2,7)):
                z=np.arange(round(RATE*dur))/RATE
                p=z/dur
                shape=[.98-.4*p,.59+.43*np.sin(np.pi*p),.73+.32*p,.81+.116*np.sin(8*np.pi*p)][timbre]
                f=base*shape*(1+.02*np.sin(81*z))*self.u(.92,1.1)
                a=TAU*np.cumsum(f)/RATE
                x=np.sin(a)+.165*np.sin(2*a)+.055*np.sin(3.01*a)
                x*=np.sin(np.pi*p)**1.32
                self.add(t,x,pan,gain*u(.53,1.01))
                t+=dur*u(1.04,1.71)

    def coast(self,lake=False):
        w=np.clip(.47+.17*self.drift(.39)+.14*self.drift(.86),.15,.86)
        waves=np.zeros(N,dtype=np.float32)
        for t in np.arange(0,SECS,2 if lake else 8):
            t+=self.u(-1.,1.)
            phase=((self.time-t)%SECS)/(1.0 if lake else 3.47)
            waves+=self.u(.76,1.24)*phase**1.93*np.exp(-2.23*phase)*4.15
        self.field(-1.55,99 if lake else 39,1200,w+.63*waves,.47)
        self.field(-.53,435,8600,(.078+.57*waves)*np.clip(.77+.18*self.drift(2.38),.31,1.48))
        if lake:self.drops(11,1470,.004,.43)

    def render(self,i):
        u=self.u
        drift=np.clip(.84+.17*self.drift(.21)+.083*self.drift(.64),.25,1.48)
        if i<7:
            ratio=[.83,.87,.55,.96,.76,1.01,.38][i]
            self.field(-1.57,48,2100,(1.21-ratio*.59)*drift,.51)
            self.field(-.52,352,9600,ratio*(.82+.18*drift))
            self.field(.0,3100,14800,ratio*.28*drift)
            self.drops([46,42,18,62,21,134,7][i],[1350,604,2150,1410,975,1520,1230][i],
                       [.007,.014,.004,.006,.012,.005,.022][i],[2.56,2.26,1.37,1.38,2.24,1.53,2.36][i],
                       ['glass','roof','glass','glass','glass','glass','water'][i])
            if i==3:
                for t in (6,27,47):
                    pan=u(-.64,.64)
                    self.burst(t,.94,1.35,pan,154,46)
                    self.burst(t+.16,3.67,1.59,pan,117,29)
                    for _ in range(8):self.burst(t+u(.18,4.16),u(1.3,4.35),u(.33,.93),u(-.78,.78),96,32)
            if i==4: self.bird(.073,1860,.64)
            if i==6:self.drops(2.1,845,.036,1.77)
        elif i<11:
            self.field(-1.05,66,2500,.48*drift,.49)
            self.field(-.67,640,8520,[.41,.68,.034,.56][i-7]*drift)
            self.drops([84,143,1.2,42][i-7],[1830,888,1400,1190][i-7],
                       [.004,.005,.014,.009][i-7],[1.27,1.66,2.24,1.78][i-7])
            self.drops([24,29,.24,16][i-7],[699,439,628,736][i-7],.014,1.62)
            if i==9:
                original=self.x.copy()
                for _ in range(106):
                    dt=u(.038,2.34)
                    self.x+=np.roll(original[:,::-1],round(dt*RATE),axis=0)*(.29*np.exp(-1.7*dt))
        elif i in (11,12): self.coast(i==12)
        elif i==13:
            self.field(-1.25,47,1880,.59+.36*drift,.49)
            self.field(-.39,280,13400,.68+.058*self.drift(2.13))
        elif i in (14,15,16,17,18,19,35):
            self.field(-1.4,52,1330,.51*drift,.53)
            self.field(-.76,750,7700,.156*drift)
            if i in (14,18,35):
                self.bird([.58,.18,.15][[14,18,35].index(i)],2050,1.13)
                self.bird(.22,3150,.48)
            if i in (15,16):
                for _ in range(9 if i==15 else 17):
                    pan=u(-.8,.8)
                    f=u(3340,5170) if i==15 else u(4950,7010)
                    for t in self.times(.134 if i==15 else .385):
                        duration=u(.34,.75) if i==15 else u(.72,1.74)
                        z=np.arange(round(RATE*duration))/RATE
                        trill=u(16,23) if i==15 else u(46,74)
                        a=np.sin(TAU*(f*z+.165*np.sin(TAU*trill*z)))
                        a*=np.sin(np.pi*trill*z)**4*np.sin(np.pi*z/duration)**2
                        self.add(t,a,pan,u(.26,.83) if i==15 else u(.075,.19))
            if i==17:
                for t in self.times(.76):
                    pan=u(-.82,.82)
                    f=u(166,412)
                    for k in range(int(u(1,5))):
                        z=np.arange(int(RATE*u(.17,.37)))/RATE
                        a=TAU*(f*z*(1-.42*z)+.088*np.sin(TAU*29*z))
                        a=(.55*np.sin(a)+.63*np.sin(2*a)+.47*np.sin(3*a)+.17*np.sin(5*a))
                        a*=np.hanning(len(z))*(.71+.29*np.sin(TAU*24*z))
                        self.add(t,a,pan,.89)
                        t+=u(.37,.53)
            if i==18:
                for t in (2.35,11.7,34.5,42.13,58.67):
                    pan=u(-.61,.61)
                    for k in range(int(u(7,16))):
                        self.bell(t,505*u(.98,1.05),.025,u(1.34,2.26),pan,[(1,.96),(1.66,.58),(4.31,.41)],.001)
                        t+=u(.054,.074)
            if i==19:
                for t in self.times(.245):
                    for _ in range(int(u(2,6))):
                        f=self.rng.choice([392,440,523.25,587.33,659.25,783.99])
                        self.bell(t,f,u(.78,1.49),u(.36,.84),u(-.72,.72),
                                  [(1,1),(1.002,.47),(2.734,.29),(5.421,.097)])
                        t+=u(.044,.61)
            if i==35:
                for t in (2.18,27.,49.3):
                    for g in (1,.57,.37):
                        self.bell(t,185,2.23,g,-.19,[(1,.71),(1.003,.45),(2,.62),(2.37,.24),(3.05,.29),(4.2,.16)],.041)
                        t+=.29
        elif i in (20,21,22):
            self.field(-1.57,56,2390,.409*drift,.53)
            if i==20:
                for t in np.arange(.26,SECS,1.):
                    for dt,f in ((0,785),(.5,611)):
                        self.bell(t+dt,f,.014,2.23,.173,[(1,.66),(1.79,.68),(3.83,.55)],.00053)
                        self.burst(t+dt,.012,.93,.175,3110)
            if i==21:
                for t in self.times(.47):
                    for _ in range(int(u(3,17))):
                        pan=u(-.46,.39)
                        self.bell(t,u(386,716),.012,u(1.32,2.43),pan,[(1,.96),(2.23,.51),(4.31,.35)],.00091)
                        self.burst(t,.023,1.44,pan,3640)
                        self.burst(t+.036,.018,.88,pan,2670)
                        t+=u(.062,.24)
            if i==22:
                for t in np.arange(3,SECS,6.4):
                    t+=u(-1.76,2.63)
                    self.burst(t,.31,.68,.34,6160,1380)
                    self.burst(t+.16,.41,.77,-.13,3950,515)
                    self.burst(t+.578,.083,.91,-.48,3280,284)
                    self.burst(t+.59,.18,.81,-.43,319,120)
        elif i in (23,24,25,26,27,33,34):
            if i==24:self.coast(True)
            else:
                self.field(-1.7,38,1360,.85+.15*drift,.42)
                self.field(-1.,476,4470,(.085 if i in (27,33) else .273)*drift)
            if i==23:
                for t in np.arange(.48,SECS,.8):
                    for d in (0,.194):
                        self.burst(t+d,.09,1.69,.17,296,91)
                        self.bell(t+d,94,.127,1.47,.13,[(1,.88),(1.48,.38),(2.71,.267)])
            if i==24:
                for t in (7.,34.,38.):
                    self.bell(t,99.5,1.28,1.31,-.24,[(1,.79),(2,.49),(3,.25),(4,.136)],.31)
                    self.bell(t+.19,148.,1.27,.69,-.184,[(1,.78),(2,.43),(3,.37)],.31)
            if i==25:
                for t in self.times(.38):
                    pan=self.rng.choice([-1.,1.])
                    duration=u(2.22,5.85)
                    self.burst(t,duration,.84,pan*.77,1700,390)
                    self.burst(t+duration*.23,duration,.86,pan*-.77,1180,272)
                    self.burst(t+.36,duration*.84,.96,.01,287,98)
            if i in (26,27,33,34):
                tt=self.time.astype(float)
                root={26:101.25,27:60.,33:48.,34:76.5}[i]
                for h,g in enumerate([.38,.168,.071,.039,.024],1):
                    a=np.sin(TAU*(root*tt*h+.032*np.sin(TAU*tt*.375)))
                    self.x+=a[:,None]*g
                if i==33:
                    for a in np.arange(.73,SECS,8.):
                        self.bell(a,731,.61,.337,.037,[(1,1),(1.011,.32),(2,.22)],.086)
                    self.field(-1.3,112,316,.52*drift,.93)
                if i==34:self.x*=(.94+.058*np.sin(TAU*tt*9.75))[:,None]
        else:
            slope,lo,hi=[(0,25,19900),(-1,32,18000),(-2,36,16800),(1,56,14500),(-.75,282,913)][i-28]
            self.field(slope,lo,hi,1.,.83)
        return self.x

def environment(i):
    return Field(i).render(i)
