"""One-shot editing sounds. The source consists entirely of synthesis instructions."""
import numpy as np

R = 48000
TAU = np.pi * 2

def midi(n):
    return 440 * 2**((n-69)/12)

def axis(d):
    return np.arange(round(d*R))/R

def edges(t,rise,fall):
    end=t[-1]
    return (np.sin(np.minimum(1,t/rise)*(np.pi/2))*
            np.sin(np.minimum(1,(end-t)/fall)*(np.pi/2)))**2

def pulse(t,attack,life):
    return -np.expm1(-t/attack)*np.exp(-t/life)*np.minimum(1,(t[-1]-t)/.012)

class Effect:
    def __init__(self,i,seconds):
        self.seconds=seconds
        self.a=np.zeros((R*seconds,2),dtype=float)
        self.rng=np.random.default_rng(587323+61837*i)
        self.rand=self.rng.uniform

    def mix(self,time,y,pan=0,level=1):
        k=max(0,round(R*time))
        n=min(len(self.a)-k,len(y))
        if n<=0:return
        if np.isscalar(pan):p=pan
        elif isinstance(pan,tuple):p=np.linspace(pan[0],pan[1],len(y))[:n]
        else:p=pan[:n]
        self.a[k:k+n,0]+=level*np.sqrt(1-p)*y[:n]
        self.a[k:k+n,1]+=level*np.sqrt(1+p)*y[:n]

    def band(self,t,lo,hi):
        n=len(t)
        z=np.fft.rfft(self.rng.standard_normal(n))
        f=np.fft.rfftfreq(n,1/R)
        z*=1/np.sqrt((1+(lo/np.maximum(f,1))**4)*(1+(f/hi)**6))
        z[0]=0
        y=np.fft.irfft(z,n)
        return y/(np.std(y)+1e-10)

    def burst(self,start,life,lo,hi,gain,pan=0,att=.0012):
        t=axis(max(life*5,.018))
        self.mix(start,self.band(t,lo,hi)*pulse(t,att,life),pan,gain)

    def ring(self,start,f,life,gain,pan=0,modes=((1,1),(2,.19),(3,.058)),att=.0025):
        t=axis(min(max(life*6.2,.025),self.seconds))
        a=0.
        for j,(ratio,level) in enumerate(modes):
            if f*ratio<17200:
                a+=level*np.sin(f*ratio*TAU*t)*np.exp(-t*(j*.43)/life)
        self.mix(start,a*pulse(t,att,life),pan,gain)

    def pitch(self,start,d,f0,f1,gain,pan=0,bend=1,att=.015,release=.1,warmth=.15):
        t=axis(d)
        ph=TAU*np.cumsum(f0*(f1/f0)**((t/d)**bend))/R
        y=np.sin(ph)+warmth*np.sin(2*ph)+.37*warmth*np.sin(3*ph)
        self.mix(start,y*edges(t,att,release),pan,gain)

    def rush(self,start,d,pan,peak=.5,base=180,gain=1,sharp=1):
        t=axis(d)
        u=t/d
        w=np.where(u<peak,(u/peak),((1-u)/(1-peak)))
        x=np.zeros(len(t))
        for j,(lo,hi) in enumerate(((.39,1.8),(1.3,5.7),(4.6,14.1),(12.1,36.))):
            f=self.band(t,base*lo,base*hi)
            x+=f*(w**(sharp*(1+j*.75)))*(.834**j)
        self.mix(start,x*edges(t,.017,.026),pan,gain)

    def space(self,life,level):
        # Sparse early taps and a diffusing tail, with no circular carryover.
        raw=self.a.copy()
        for ch in range(2):
            t=axis(life)
            ir=self.band(t,124,5420)*np.exp(-6.6*t/life)*edges(t,.014,.12)
            ir*=level/np.sqrt(np.dot(ir,ir))
            ir[round((.014+.005*ch)*R)]+=level*.48
            ir[round((.034-.007*ch)*R)]-=level*.37
            n=2**int(np.ceil(np.log2(len(raw)+len(t))))
            wet=np.fft.irfft(np.fft.rfft(ir,n)*np.fft.rfft(raw[:,ch]*.73+raw[:,1-ch]*.27,n),n)
            self.a[:,ch]+=wet[:len(raw)]

    def transition(self,i):
        if i==0:
            self.rush(.007,.539,(-.97,.97),.436,313,1.,1.29)
            self.rush(.08,.316,(-.46,.61),.61,133,.63,1.3)
            self.space(.29,.195)
        elif i==1:
            self.rush(.008,1.423,(.97,-.97),.49,529,.463,.626)
            self.rush(.097,1.514,(-.49,.32),.485,964,.285,.795)
            self.space(.42,.31)
        elif i==2:
            self.rush(.007,.371,(-1,.81),.396,337,.721,1.189)
            self.rush(.242,.533,(.99,-.94),.467,228,.937,.89)
            self.pitch(.244,.424,291,104,.231,(.69,-.32),.78,.087,.214)
        elif i==3:
            self.rush(.003,.583,(.737,-.631),.45,426,.657,1.179)
            self.burst(.263,.054,3710,11600,.541,.12)
            for j,f in enumerate([1174.66,1765,2112,3245,4771,5843]):
                self.ring(.266+.0017*j,f,.257,.413/(1+.46*j),.37-.14*j,modes=[(1,1),(1.006,.43)])
            self.space(1.1,.35)
        elif i==4:
            self.rush(.004,1.344,(-.81,.038),.967,173,1.1,1.849)
            self.rush(.221,1.126,(.78,-.036),.96,424,.51,2.371)
            self.pitch(.117,1.211,83,453,.439,0,1.8,1.169,.035)
            self.burst(1.329,.043,40,251,.972)
        elif i==5:
            self.rush(.005,.338,(-.96,.91),.672,470,.71,1.839)
            self.burst(.221,.009,495,8620,2.81,.14,.00021)
            self.burst(.233,.054,123,672,.983,-.07)
            self.pitch(.206,.236,1385,167,.973,(.03,.69),.39,.008,.171)
            self.space(.381,.31)
        elif i==6:
            t=axis(2.57)
            p=np.tanh((t-1.22)*2.17)
            ph=TAU*np.cumsum(89-31*p)/R
            body=sum(np.sin(ph*k)/k**.831 for k in range(1,11))
            self.mix(.005,body*edges(t,.55,.67)/(1+6*(t-1.21)**2),p*.91,1.)
            self.rush(.017,2.592,(-.93,.93),.473,95,1.,1.264)
            self.rush(.271,2.37,(-.62,.8),.477,264,.47,.857)
        elif i==7:
            dt=.016
            for j in range(23):
                n=self.rng.integers(21,192)
                d=self.rand(.012,.053)
                t=axis(d)
                y=self.rng.uniform(-1,1,len(t)//n+1)
                self.mix(dt,np.repeat(y,n)[:len(t)]*edges(t,.0014,.0031),
                         self.rand(-.89,.89),self.rand(.225,1.07))
                dt+=d*self.rand(.54,1.36)
            for j in range(4):
                self.pitch(.025+j*.174,.061,813*1.27**j,138,.26,-.68+.43*j,.79,.002,.012)
        elif i==8:
            t=axis(1.449)
            factor=np.maximum(.019,1-np.clip((t-.087)/1.19,0,1)**.61)
            ph=TAU*np.cumsum(factor)/R
            for f,p in zip((98,146.83,233.08,293.66,392),[-.07,.06,-.43,.38,.51]):
                y=sum(np.sin(ph*f*k)/k**1.31 for k in range(1,8))
                self.mix(.01,y*edges(t,.027,.59),p,1.)
            self.burst(.006,.407,810,4810,.118,.481)
        elif i==9:
            t=axis(1.695)
            rate=51+76*np.sin(np.pi*t/1.695)
            ph=TAU*np.cumsum(rate)/R
            x=np.sin(ph)*.61+.27*np.sin(ph*7)+.163*np.sin(ph*13)
            self.mix(.019,x*(.531+.469*np.sin(.092*ph)**2)*edges(t,.23,.31),(.53,-.508))
            self.rush(.01,1.789,(-.431,.39),.618,296,.33,.34)
            self.burst(1.73,.016,670,5440,.79,.066)
            self.ring(1.745,287,.052,.81,-.143)

    def build(self,i):
        if i==10:
            for k in range(17):
                t=(k/17)**.714*3.33
                f=midi(57+(0,2,4,7,9)[k%5]+12*(k//5))
                self.ring(.002+t,f,.469,.22+.034*k,.72*np.sin(k*.847),
                          [(1,1),(1.006,.21),(3.991,.141)],.058)
            self.rush(.007,3.438,(.44,-.41),.901,646,.313,.793)
            self.space(1.77,.52)
        elif i==11:
            t=axis(5.491)
            for j in range(7):
                phase=(t/5.56+j/7)%1
                hz=36*2**(phase*6)
                osc=np.sin(TAU*np.cumsum(hz)/R)*np.sin(np.pi*phase)**2
                self.mix(.006,osc*edges(t,4.92,.176),.64*np.cos(j*2.46),.64)
            self.rush(.014,5.509,(-.49,.52),.967,145,.71,2.442)
            self.rush(.473,5.047,(.44,-.521),.957,751,.21,2.195)
            self.space(.47,.193)
        elif i==12:
            self.ring(.18,midi(76),.743,.73,.15,[(1,1),(1.002,.42),(2.684,.43),(4.015,.211)])
            self.ring(.021,midi(69),.854,.51,-.27)
            self.space(1.98,.691)
            self.a=self.a[::-1].copy()
            self.burst(2.941,.009,901,7410,.199)
        elif i==13:
            for k in range(42):
                t=.013+3.28*(1-(1-k/42)**1.88)
                p=(-1)**k*.261
                self.ring(t,153+k,.051,.191+.013*k,p,[(1,1),(1.568,.48)],.0017)
                self.burst(t,.061,970,9120,.087+.011*k,p,.00071)
            self.ring(3.34,72,.166,1.16,.12)
            self.burst(3.347,.137,2700,13600,.87)
            self.space(.58,.33)
        elif i==14:
            for t in (.004,1.004,2.004):
                self.ring(t,908,.108,.714,.02,[(1,1),(2,.069)],.007)
                self.ring(t,454,.027,.449,-.06)
            for k,f in enumerate([1108.73,1479.98,2217.46]):
                self.ring(3.004+k*.006,f,.195,.514,.36*(k-1))
        elif i==15:
            for ratio,p in ((1,-.37),(1.497,.067),(2.004,.47)):
                self.pitch(.031,3.473,47*ratio,182*ratio,.423,p,1.77,3.36,.094,.58)
            self.rush(.004,3.552,(-.56,.371),.948,93,.83,2.46)
            self.rush(.318,3.171,(.61,-.472),.951,297,.347,1.43)
            self.pitch(3.372,1.524,158,34,.868,0,.324,.012,1.33,.312)
            self.burst(3.411,.223,72,270,.691)
            self.space(.843,.269)

    def impact(self,i):
        if i==16:
            t=axis(2.823)
            ph=TAU*np.cumsum(35+83*np.exp(-t/.156)+30*np.exp(-t/1.01))/R
            x=np.sin(ph)+.238*np.sin(2*ph)+.043*np.sin(3*ph)
            self.mix(.005,x*pulse(t,.003,.863),0)
            self.burst(.008,.16,53,419,.38,.159)
            self.burst(.012,.016,383,2960,.523,-.06)
        elif i==17:
            self.ring(.005,137,.069,.741,-.059,[(1,1),(1.473,.38),(2.05,.15)],.009)
            self.burst(.003,.082,89,376,.877,.038,.017)
            self.burst(.011,.099,261,1457,.164,.41,.026)
        elif i==18:
            self.pitch(.012,.398,204,46,.84,0,.286,.003,.366,.42)
            self.burst(.005,.012,874,8310,1.18,-.126)
            self.burst(.011,.043,175,1210,.87,.21)
            self.burst(.036,.118,69,228,.58,-.173)
            self.space(.45,.38)
        elif i==19:
            self.ring(.007,419,.365,.753,-.16,[(1,1),(1.963,.57),(2.818,.88),(5.65,.31),(9.03,.28)])
            self.ring(.008,992,.543,.724,.19,[(1,1),(1.027,.78),(2.976,.49),(6.731,.39)])
            self.burst(.004,.016,437,10610,1.16,.062)
            self.burst(.006,.07,183,604,.861,-.129)
            self.space(1.267,.459)
        elif i==20:
            self.ring(.003,711,.048,.991,.096,[(1,1),(2.233,.437),(4.451,.24)],.00054)
            self.ring(.01,368,.057,.563,-.172,[(1,1),(1.932,.26)])
            self.burst(.003,.009,867,6160,.572,-.017,.0003)
            self.space(.328,.23)
        elif i==21:
            for k,(ratio,life) in enumerate([(1,1.64),(1.037,1.47),(1.553,.96),(2.173,1.42),
                                            (3.142,.897),(3.221,.947),(5.092,.694),(7.31,.597)]):
                self.ring(.004,103*ratio,life,.84/(1+.29*k),np.sin(k*1.72)*.371,
                          [(1,1),(1.008,.369),(2.57,.13)],.011+.006*k)
            self.burst(.002,.104,72,528,.738,.12,.008)
            self.burst(.047,.343,370,4130,.117,-.09,.192)
            self.space(2.431,.63)
        elif i==22:
            self.ring(.004,1396.91,.701,.895,.041,
                      [(1,1),(1.003,.341),(2.733,.231),(5.12,.079)],.00148)
            self.burst(.003,.006,3211,11430,.333,-.07)
            self.space(1.017,.427)
        elif i==23:
            for t in (.013,.224,.467,.674,.909,1.137,1.376):
                for _ in range(15):
                    f=self.rand(2740,8890)
                    self.ring(t+self.rand(.0,.079),f,self.rand(.037,.126),self.rand(.14,.56),
                              self.rand(-.741,.741),[(1,1),(1.028,.319)],.001)
                self.burst(t,.044,3300,14900,.547,self.rand(-.321,.321))
            self.space(.615,.322)

    def ui(self,i):
        if i==24:
            self.pitch(.005,.091,939,566,.504,.035,.387,.003,.078)
            self.ring(.005,477,.022,.692,-.04)
        elif i==25:
            self.ring(.006,414,.038,.579,-.159,[(1,1),(1.772,.436)])
            self.burst(.007,.007,1640,7110,.407,-.07)
            self.ring(.083,828,.05,.564,.16)
            self.burst(.082,.005,2010,7050,.24,.088)
        elif i==26:
            for f,t,p in ((783.99,.006,-.13),(1046.50,.132,.14)):
                self.ring(t,f,.176,.824,p,[(1,1),(2,.127),(4.11,.062)],.009)
            self.space(.279,.225)
        elif i==27:
            for j,n in enumerate((76,72,67)):
                self.ring(.01+.236*j,midi(n),.318,.62+.061*j,.28-.28*j,[(1,1),(1.003,.236),(3.13,.092)],.026)
            self.space(.616,.383)
        elif i==28:
            for j,(n,d) in enumerate(((64,.071),(71,.092),(76,.178))):
                self.ring(.005+.103*j,midi(n),d,.741,.18*(j-1),[(1,1),(2,.116)],.004)
            self.ring(.211,midi(68),.139,.298,-.189)
        elif i==29:
            for j,f in enumerate((369.99,311.13)):
                self.pitch(.007+j*.21,.189,f,f*.972,.63,-.09+.19*j,.79,.019,.066,.327)
                self.burst(.008+j*.21,.021,355,1487,.069)
        elif i==30:
            for t,n,p in [(0,62,-.13),(.146,69,.161),(.29,73,-.21),(.512,78,.181),(.519,74,-.162)]:
                self.ring(t+.006,midi(n),.24+t*.119,.73,p,[(1,1),(1.005,.323),(2,.19),(4.19,.07)],.011)
            self.space(.487,.34)
        elif i==31:
            for k,n in enumerate((72,76,79,84,88,91)):
                t=axis(.127)
                z=sum(np.sin(TAU*midi(n)*h*t)/h for h in range(1,11,2))
                self.mix(.007+.114*k,z*pulse(t,.00097,.052),-.33+k*.146,.619)
            self.ring(.702,midi(96),.18,.621,.131)
            self.ring(.793,midi(91),.169,.48,-.135)
        elif i==32:
            self.pitch(.006,.197,822,326,.695,(.16,-.139),.844,.016,.13,.069)
            self.burst(.005,.042,410,1985,.061)
        elif i==33:
            self.ring(.006,1760,.039,.613,-.127,[(1,1),(2,.083)])
            self.ring(.141,1760,.063,.583,.127,[(1,1),(2,.046)])
            self.burst(.009,.009,1740,6560,.13)
            self.burst(.144,.009,1740,6560,.09)

    def foley(self,i):
        u=self.rand
        def latch(t,f,volume,pan):
            self.ring(t,f,.026,volume,pan,[(1,1),(2.117,.471),(4.31,.318)],.000514)
            self.burst(t,.014,911,7510,.677*volume,pan,.000428)
        if i==34:
            latch(.008,619,.71,-.17)
            self.ring(.021,203,.053,.61,.137)
            for k in range(5):latch(.044+.0053*k,1743-k*197,.42,.217-k*.08)
            self.burst(.042,.069,447,3160,.43,.162)
            latch(.193,513,.855,.136)
            self.burst(.198,.037,175,1686,.71,-.175)
            self.space(.31,.213)
        elif i==35:
            self.rush(.004,.461,(.81,-.741),.43,767,.417,.771)
            self.burst(.038,.119,1807,9410,.39,.418,.031)
            for k in range(16):self.burst(u(.11,.54),u(.008,.021),1090,6430,u(.12,.479),u(-.591,.461))
            self.burst(.513,.039,613,3330,.717,-.448)
            self.burst(.519,.059,124,361,.817,-.347)
        elif i==36:
            t=.012
            while t<1.582:
                d=u(.036,.173)
                v=u(.41,.93)
                pan=t*.384-.311
                self.burst(t,d*.52,1910,u(3521,6442),v,pan,d*.316)
                self.burst(t,d*.26,531,1940,v*.38,pan)
                self.ring(t,728,d*.24,v*.13,pan)
                t+=d*u(.953,1.54)
        elif i==37:
            latch(.008,576,.481,-.424)
            t=.069
            while t<.628:
                speed=.591+.73*np.sin(np.pi*(t-.069)/.559)
                self.burst(t,.0041,1440,7110,.469,1.21*t-.44,.00056)
                self.ring(t,507*speed,.007,.463,t*1.21-.44)
                t+=u(.0073,.0092)/speed
            latch(.659,694,.683,.427)
        elif i==38:
            self.ring(.003,503,.021,.981,-.019,[(1,1),(1.783,.579),(3.441,.414)],.00033)
            self.burst(.003,.012,353,9320,1.22,.016,.000247)
            self.burst(.008,.023,139,879,.87,-.117,.00081)
            self.space(.532,.447)
        elif i==39:
            latch(.009,611,.714,.27)
            self.burst(.021,.114,237,2311,.273,.32,.044)
            latch(.174,343,.79,.264)
            self.ring(.202,128,.093,.889,.147)
            self.burst(.511,.181,374,2669,.318,.18,.074)
            for j in range(9):latch(.556+u(0,.214),u(311,677),.181,.179)
            latch(.803,458,.852,.23)
            self.burst(.82,.21,64,227,.413,.121)
            self.space(.737,.396)
        elif i==40:
            for j,t in enumerate((.006,.523,1.021,1.563,2.117)):
                p=-.49+.247*j+(-1)**j*.063
                v=(.643,.824,1.,.847,.583)[j]
                self.burst(t,.043,89,551,v*.81,p,.005)
                self.ring(t,u(114,131),.069,v*.711,p)
                self.burst(t+.066,.047,433,3430,v*.348,p,.011)
                self.burst(t+.171,.067,834,4160,v*.177,p,.048)
            self.space(.694,.306)
        elif i==41:
            for k in range(34):
                t=.003+u(0,.493)**1.23
                f=self.rng.choice([1643,1947,2410,2790,3177])*u(.982,1.017)
                self.ring(t,f,u(.049,.239),u(.124,.397),u(-.381,.531),[(1,1),(1.513,.59),(2.651,.29)])
            self.burst(.141,.029,374,4610,.48,.23)
            self.burst(.146,.075,87,419,.531,.117)
            self.space(.416,.269)
        elif i==42:
            self.rush(.007,.236,(-.44,.41),.476,843,.529,1.)
            self.burst(.161,.079,924,9500,.49,.27)
            self.burst(.183,.249,101,1042,.624,.211,.063)
            self.burst(.267,.44,1250,7810,.113,.234,.12)
            for _ in range(16):
                self.burst(.194+u(0,.941)**2,u(.002,.008),1120,8830,u(.117,.463),u(.016,.31))
        elif i==43:
            self.burst(.006,.013,874,5600,.427,-.026)
            self.pitch(.011,.114,587,1480,.826,0,.67,.003,.098,.17)
            self.pitch(.063,.155,463,824,.291,.137,.562,.014,.121)
            self.space(.629,.411)
        elif i==44:
            for _ in range(33):
                t=u(.007,1.471)
                f=2**u(8.21,10.98)*(1+.46*t)
                self.pitch(t,u(.034,.149),f,f*u(1.591,2.31),u(.182,.757),u(-.78,.78),.754,.007,.086)
            self.burst(.008,.306,744,4190,.116,-.05,.065)
        elif i==45:
            for t,p in ((.009,-.247),(.421,.24)):
                self.burst(t,.058,3420,12700,.467,p,.038)
                self.burst(t+.029,.039,931,6370,.365,p)
                latch(t+.106,1648,.557,p)
                self.ring(t+.11,3758,.058,.263,p+.013)
        elif i==46:
            for pass_n in range(2):
                for k in range(30):
                    dt=k/30
                    t=.014+pass_n*.627+.382*dt**.837+u(-.004,.004)
                    p=(-1)**k*.286
                    self.ring(t,242+510*dt,.019,u(.23,.54),p,[(1,1),(2.466,.43)])
                    self.burst(t,.008,937,5130,.414,p)
                self.burst(.437+pass_n*.627,.068,205,1321,.691,-.09)
            self.burst(1.436,.036,163,511,.824,-.07)
        elif i==47:
            latch(.006,792,.818,-.031)
            self.ring(.009,193,.034,.576,.013)
            latch(.043,512,1.,.061)
            self.space(.275,.186)

    def sting(self,i):
        if i==48:
            for k,n in enumerate((50,57,62,66,69,76,78)):
                start=(.008,.28,.447,.706,.915,1.095,1.604)[k]
                self.ring(start,midi(n),.74-.029*k,.71,-.49+.14*k,
                          [(1,1),(1.003,.43),(2,.25),(3,.169),(4,.09)],.021)
            self.rush(.501,1.137,(-.44,.45),.721,871,.061)
            self.space(1.54,.56)
        elif i==49:
            for k,n in enumerate((35,42,47,50,53,60)):
                self.ring(.011+.0018*k,midi(n),.739,.78,np.sin(k*1.72)*.47,
                          [(1,1),(1.004,.37),(2,.35),(3,.214),(4,.11)],.006)
            self.burst(.007,.088,66,254,.82)
            self.ring(.624,midi(72),.631,.337,.356,[(1,1),(1.007,.79),(2.87,.36)],.094)
            self.space(2.235,.651)
        elif i==50:
            for t,ns in ((.007,[41,57,60,69]),(.424,[43,55,59,67]),(.929,[48,55,60,64,72])):
                for j,n in enumerate(ns):
                    overtones=[(1,1),(.999,.39),(2.001,.64),(3.003,.384),(4.005,.174),(5.009,.117)]
                    self.ring(t+.012*j,midi(n),.563+.094*t,.741,-.35+.17*j,overtones,.007)
            self.space(1.49,.513)
        elif i==51:
            for j,n in enumerate((93,88,84,81,76,72,69,64,60,57,52,48)):
                self.ring(.007+.075*j+.0021*j*j,midi(n),.327,.74,.58-.106*j,
                          [(1,1),(2,.31),(3,.19),(4,.081)],.003)
            self.space(1.074,.41)
        elif i==52:
            for j,n in enumerate((59,66,71,75,78,83)):
                t=axis(.311)
                f=midi(n)
                y=sum(np.sin(TAU*f*k*t)/k**1.31 for k in (1,3,5))
                self.mix(.007+.158*j,y*edges(t,.024,.162),(-1)**j*.251,.717)
            self.pitch(.705,1.541,110,123.47,.419,0,.114,.176,1.023,.28)
            self.ring(.981,987.76,.394,.51,.22,[(1,1),(2,.183),(4.021,.13)])
            self.space(.85,.451)
        elif i==53:
            for t,ns in ((.01,[36,55,60,64,67]),(.367,[43,53,59,62,67]),(.916,[36,55,60,64,72])):
                for j,n in enumerate(ns):
                    f=midi(n)
                    z=axis(.419 if t<.9 else 1.204)
                    y=sum(np.sin(TAU*f*k*z)/k**1.17 for k in range(1,12))
                    self.mix(t+j*.007,y*edges(z,.033,.184 if t<.9 else .714),.174*(j-2),.416)
                self.burst(t,.047,530,6600,.387)
                self.pitch(t,.293,131,46,1.23,0,.313,.008,.248)
            self.burst(.931,.468,4061,14000,.389,.27)
            self.space(1.436,.472)

    def render(self,i):
        if i<10:self.transition(i)
        elif i<16:self.build(i)
        elif i<24:self.impact(i)
        elif i<34:self.ui(i)
        elif i<48:self.foley(i)
        elif i<54:self.sting(i)
        else:raise IndexError(i)
        # Keep the initial transient precise. Bring tails down to zero so
        # the clip can end on a clean edit point, even over a quiet bed.
        t=axis(self.seconds)
        self.a*=edges(t,.0017,min(.239,self.seconds*.151))[:,None]
        return self.a.astype(np.float32)

def render_effect(i,seconds):
    return Effect(i,seconds).render(i)
