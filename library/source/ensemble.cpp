// Embercut | acoustic and electronic instruments for original scores.
// Input header: duration, seed, room time, reverb level, echo length and level.
// Then one event per line: patch, time, length, MIDI pitch, velocity, pan,
// reverb send, echo send. The renderer wraps tails and effects into the start.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <map>
#include <string>
#include <vector>
using namespace std;
constexpr int hz=48000, tableLen=16384;
constexpr double tau=6.283185307179586;
int frames;
double roomTime,reverb,delayTime,delayLevel;
uint64_t seed;
double rand01(){
    seed^=seed>>12; seed^=seed<<25; seed^=seed>>27;
    return ((seed*0x2545F4914F6CDD1DULL)>>32)/4294967296.;
}
double rnd(double a,double b) {return a+(b-a)*rand01();}
double noise(){return rand01()+rand01()-1;}
int wrap(int i) {while(i<0)i+=frames; while(i>=frames)i-=frames; return i;}
struct Stereo {
    float l=0,r=0;
    void add(double a, double b) {l+=a; r+=b;}
};
vector<Stereo> track, send, echo;
struct Low {
    double a, y=0;
    Low(double cutoff):a(1-exp(-tau*cutoff/hz)){}
    double step(double x){return y+=a*(x-y);}
};
struct Filter {
    double a,b,c,d,p=0,q=0;
    Filter(double f,double Q=0.7071,bool high=false) {
        double w=tau*f/hz, k=cos(w), l=sin(w)/(2*Q);
        a=(1+(high?k:-k))/(2*(1+l)); b=(high?-2:2)*a;
        c=2*k/(1+l); d=(l-1)/(1+l);
    }
    double step(double x) {
        double y=a*x+p;
        p=b*x+c*y+q; q=a*x+d*y;
        return y;
    }
};
struct Table {
    array<float,tableLen+1> x{};
    double read(double pos) const {
        int i=int(pos);
        double frac=pos-i;
        i&=(tableLen-1);
        return x[i]+frac*(x[i+1]-x[i]);
    }
} sineTable;
double tone(double phase){return sineTable.read(phase*tableLen);}
map<pair<string,int>,Table> bank;
const Table& getTable(const string& type,double freq){
    int count=min(48,int(16400/freq));
    auto key=make_pair(type,count);
    auto [it,fresh]=bank.try_emplace(key);
    auto& tab=it->second;
    if(!fresh) return tab;
    double sum=0;
    for(int k=1;k<=count;k++) {
        double f=freq*k, p=0, a=1./k;
        if(type=="bow"){
            a=pow(k,-1.04)*(.77+.47*exp(-pow((f-575)/220.,2))+.87*exp(-pow((f-2140)/710.,2)));
            p=.063*k;
        } else if(type=="pad"){
            a=pow(k,-1.7)*exp(-f/2600)*((k%2)?1:.57); p=.027*k*k;
        } else if(type=="reed"){
            a=(k%2 ? 1.:.28)*pow(k,-1.2)*exp(-f/4700);
        } else if(type=="flute"){
            a=(k==1 ? 1. : k==2 ? .236 : k==3 ? .107 : .17*pow(k,-1.6));
        } else if(type=="horn"){
            a=exp(-f/1680)*pow(k,-.565)*(.77+.4*sin(k*.91));
        } else if(type=="organ"){
            a=(k==1?1.:k==2?.61:k==3?.15:k==4?.25:k==6?.12:k==8?.056:0.);
        } else if(type=="square"){
            a=(k&1) ? 1./k : 0.;
        } else if(type=="pulse"){
            a=sin(.24*k*tau/2)/k;
        } else if(type=="triangle"){
            a=(k&1) ? (k%4==1?1.:-1.)/(k*k) : 0.;
        } else if(type=="mono"){
            a=pow(k,-1.4)*exp(-f/2800);
        } else if(type=="drive"){
            a=pow(k,-1.03)*sin(.207*k*tau)*exp(-f/4150);
        }
        if(a==0)continue;
        sum+=a*a;
        double a0=p*tableLen;
        for(int i=0;i<tableLen;i++) tab.x[i]+=a*sineTable.read(a0+i*k);
    }
    double gain=1/sqrt(max(1e-9,sum));
    for(int i=0;i<tableLen;i++) tab.x[i]*=gain;
    tab.x[tableLen]=tab.x[0]; return tab;
}
struct Event {
    string patch;
    double start,dur,note,vol,pan,wet,delay;
    int at,off;
    double f,l,r;
    void init(){
        at=wrap(round(start*hz)); off=max(1,int(dur*hz)); f=440*exp2((note-69)/12);
        l=vol*sqrt(1-pan); r=vol*sqrt(1+pan);
    }
    void add(int j,double x) const {
        int i=at+j; if(i>=frames)i-=frames;
        double a=l*x,b=r*x;
        track[i].add(a,b); send[i].add(a*wet,b*wet);
        if(delay>0)echo[i].add(a*delay,b*delay);
    }
};

struct Partial {
    double a,b,y0,y1;
    Partial(double f,double sustain,double amp,double p=0) {
        double w=tau*f/hz,r=exp(-1/(hz*sustain));
        a=2*cos(w)*r; b=-r*r;
        y0=amp*sin(p); y1=amp*sin(p-w)/r;
    }
    double step(){double v=a*y0+b*y1;y1=y0;y0=v;return v;}
};
void struck(Event& e){
    auto p=e.patch;
    double f=e.f;
    vector<Partial> partials;
    double attack=.002,release=.13,level=1,clack=.08,voicing=clamp(e.vol,.08,1.);
    double body=pow(270/f,.34);
    auto add=[&](double ratio,double decay,double amp,double phase=0){
        if(ratio*f<17500) partials.emplace_back(ratio*f,decay,amp,phase);
    };
    if(p=="celesta" || p=="chime" || p=="vibes" || p=="mallet"){
        bool chime=p=="chime", warm=p=="vibes", woody=p=="mallet";
        double ring=(chime?3.:warm?1.8:woody?.204:1.06)*pow(body,.59);
        add(1.,ring,.92);
        add(1.0028,ring*.85,chime?.47:.14);
        add(woody?3.88:chime?2.003:3.997,ring*.45,woody?.37:.193);
        add(chime?2.701:woody?8.1:9.241,ring*.185,warm?.046:.131);
        add(chime?4.065:6.77,ring*.12,chime?.187:.049);
        if(chime){add(.502,ring*.65,.16);add(3.052,ring*.31,.098);}
        attack=woody?.0012:.0033; release=chime?.47:woody?.08:.265;
        level=woody?1.15:.72; clack=woody?.456:.107;
    } else if(p=="keys"){
        add(1,2.07*body,1.);
        add(1.0015,1.75*body,.29,.63);
        add(2.005,.67*body,.183);
        add(3.002,.3*body,.086);
        add(4.92,.144*body,.28*voicing);
        add(6.21,.098*body,.18*voicing);
        release=.147;attack=.004;level=.86;
    } else if(p=="piano" || p=="felt"){
        bool soft=p=="felt"; double b=.00013+.000082*pow(f/440.,1.16);
        for(int k=1;k<=14;++k){
            double ratio=k*sqrt(1+b*(k*k-1));
            double amp=pow(k,soft?-1.28:-.97)*sin(k*.443)*2.24*exp(-k*f/(soft?3250:5650));
            double life=body*2.51/(.86+.33*k);
            double phase=rnd(-.18,.18);
            add(ratio,life,amp*.56,phase);
            if(k<=6){
                add(ratio*.99907,life*1.04,amp*.235,phase+.11);
                add(ratio*1.00131,life*.88,amp*.214,phase-.127);
            }
        }
        attack=soft?.011:.0038;release=soft?.232:.143;level=soft?.895:.833;clack=soft?.149:.33;
    } else {
        bool guitar=p=="nylon",bass=p=="upright" || p=="ebass",harp=p=="harp",lute=p=="lute";
        double power=guitar?1.18:harp?1.46:bass?1.33:lute?.92:1.07;
        double decay=guitar?1.34:harp?1.94:bass?.76:lute?.697:1.78;
        double pick=rnd(.112,.177);
        for(int k=1;k<=18;k++){
            double life=decay*body/(.7+.36*k), ratio=k*sqrt(1+.000035*(k*k-1));
            double amp=sin(tau*pick*.5*k)*pow(k,-power)*2.3*exp(-k*f/(bass?1620:5900));
            if(p=="upright" && k==1) amp*=.74;
            if(p=="ebass" && k>1) amp*=.56;
            add(ratio,life,amp*(lute?.65:1.),.18);
            if(lute && k<=7)add(ratio*1.0038,life*.92,amp*.35,.314);
        }
        attack=harp?.0046:.0016;release=harp?.25:bass?.073:.099;
        level=bass?.88:.89; clack=bass?.176:harp?.086:.31;
    }
    int samples=e.off+int(release*hz*5.6);
    double fade=1, fall=exp(-1/(hz*release)), hit=1,h=exp(-1/(hz*.007));
    double rise=0, a=1-exp(-1/(hz*attack));
    Filter hammer(min(6900.,1200+2*f));
    double trem=rnd(3.45,4.72)/hz;
    for(int j=0;j<samples;++j){
        double v=0;
        for(auto& part:partials)v+=part.step();
        if(j>=e.off)fade*=fall;
        rise+=a*(1-rise);
        if(j<3000){v+=clack*hit*hammer.step(noise()); hit*=h;}
        if(p=="vibes" || p=="keys")v*=.932+.068*tone(trem*j);
        double end=min(1.,(samples-j)/128.);
        e.add(j,v*level*rise*fade*end);
    }
}
void sustained(Event& e){
    auto p=e.patch;
    bool wide=p=="bow"||p=="pad"||p=="saw"||p=="horn";
    bool solo=p=="flute"||p=="reed"||p=="horn";
    bool organic=solo||p=="bow";
    bool drive=p=="drive";
    bool bass=p=="mono";
    const auto& wave=getTable(p,e.f);
    double a=p=="bow"?.060:p=="pad"?.39:p=="horn"?.065:solo?.026:p=="saw"?.011:.003;
    double r=p=="bow"?.134:p=="pad"?.61:p=="horn"?.123:solo?.059:p=="saw"?.092:drive?.034:.017;
    double attack=min(e.dur*.48,a);
    int n=e.off+int(r*hz*5.4);
    double rel=exp(-1/(hz*r)), rise=1-exp(-1/(hz*attack)),amp=0;
    double ph=1+rand01(), ph2=1+rand01(), ph3=1+rand01();
    if(!wide)ph=1;
    double step=e.f/hz,mod=rnd(4.25,5.47)/hz,offset=1+rand01();
    double spread=p=="bow"?.00375:p=="saw"?.0043:.00281;
    double vibrate=organic?.0033:drive?.00157:.00025;
    double bend=1, fall=exp(-1/(hz*.038));
    double level=wide?.905:drive?.61:.81;
    Filter cab(3650,.92),mid(164,.73,true),breath(5400,.79);
    Low color(p=="bow"?3150:p=="pad"?2130:p=="saw"?4600:8500);
    for(int j=0;j<n;++j){
        if(j>=e.off)amp*=rel;
        else amp+=(1-amp)*rise;
        double pitch=step*(1+vibrate*tone(offset+j*mod)*(1-bend)-(organic?.011:.00047)*bend);
        ph+=pitch; bend*=fall;
        double val=wave.read(ph*tableLen);
        if(wide){
            ph2+=step*(1-spread+.0011*tone(offset+j*mod*.81));
            ph3+=step*(1+spread+.00138*tone(offset+j*mod*1.09));
            val=val*.73+wave.read(ph2*tableLen)*.43+wave.read(ph3*tableLen)*.44;
        }
        if(organic) val+=breath.step(noise())*(p=="flute"?.156:.073);
        if(drive) val=cab.step(tanh(3.09*mid.step(val)))*(1+.16*bend);
        if(bass) val*=.8+.42*bend;
        double swell=organic?.91+.092*tone(offset+j*.83/hz):1.;
        e.add(j,color.step(val)*amp*swell*level*min(1.,(n-j)/196.));
    }
}

void percussion(Event& e){
    auto p=e.patch;
    bool kick=p=="kick",tom=p=="tom",snare=p=="snare",brush=p=="brush",hand=p=="clap";
    bool crash=p=="crash",ride=p=="ride",jing=p=="jingle";
    double sustain=e.dur, base=e.f;
    int n=max(80,int(sustain*hz*5.86));
    double du=1,att=0,env=1,decay=exp(-1/(sustain*hz)),dr=exp(-1/(.017*hz));
    double attack=1-exp(-1/(hz*(brush?.062:crash?.009:jing?.004:.00072)));
    double ph=0;
    Filter hi(kick?3250:tom?2500:snare?10500:brush?6500:14500);
    Filter cut(snare?1100:hand?750:brush?2300:crash?3470:5500,.77,true);
    vector<Partial> parts;
    if(ride||crash||jing) {
        int count=jing?12:20;
        for(int k=0;k<count;k++){
            double f=base*rnd(.935,4.8);
            if(jing)f=rnd(3900,11300);
            parts.emplace_back(f,rnd(.5,1.24)*sustain,.112*rnd(.54,1.07),rnd(0,tau));
        }
    }
    for(int i=0;i<n;++i){
        double x=0;
        if(kick || tom || snare){
            ph+=(base+(kick?143:tom?68:109)*du)/hz;
            double body=tone(ph);
            if(kick) x=1.02*body+.174*tone(2.015*ph)*du+.28*du*hi.step(noise());
            if(tom) x=.77*body+.285*tone(1.569*ph)+.25*du*hi.step(noise());
            if(snare) x=(.485*body+.214*tone(1.695*ph))*(.42+.58*du)+1.51*hi.step(cut.step(noise()));
        } else if(hand){
            double train=i<1900?.25+.74*(i%566<278):(i<2600?1.:.71);
            x=1.64*train*hi.step(cut.step(noise()));
        } else {
            for(auto& a:parts)x+=a.step();
            double metal=hi.step(cut.step(noise()));
            if(brush)x+=1.83*metal;
            else if(jing)x+=.657*metal;
            else x+=1.4*metal;
        }
        att+=(1-att)*attack;
        e.add(i,x*env*att*min(1.,(n-i)/128.));
        du*=dr;env*=decay;
    }
}

// Damped, diffuse late field. The scattering matrix preserves energy, and
// circulation times are mutually prime to avoid periodic flutter echoes.
struct Ring {
    vector<float> samples;
    size_t k=0;
    double gain;
    Low air{5950};
    Ring(int n):samples(n),gain(exp(-6.91*n/(roomTime*hz))){}
    double read(){return gain*air.step(samples[k]);}
    void write(double x){samples[k]=x; k=(k+1)%samples.size();}
};
void mix(){
    if(delayLevel>0) {
        int dt=round(delayTime*hz);
        for(int k=1;k<=5;k++) {
            double gain=delayLevel*pow(.415,k-1);
            Low l(5280./k),r(5280./k);
            for(int t=-hz;t<frames;t++){
                auto v=echo[wrap(t-k*dt)];
                double a=l.step(k%2?v.r:v.l)*gain;
                double b=r.step(k%2?v.l:v.r)*gain;
                if(t>=0){track[t].add(a,b);send[t].add(a*.5,b*.5);}
            }
        }
    }
    array<Ring,12> lines={1151,1321,1471,1571,1787,1867,1913,2069,2267,2591,2801,2957};
    Filter hpL(30,.72,true),hpR(30,.72,true),wetL(172,.76,true),wetR(172,.76,true);
    Low lpL(12500),lpR(12500);
    for(int i=-int(hz*2.18*roomTime);i<frames;i++){
        const int w=wrap(i);
        auto a=send[wrap(i-637)],b=send[wrap(i-1201)],c=send[wrap(i-1543)];
        double l=.18*a.l+.123*b.r+.091*c.l;
        double r=.18*a.r+.123*b.l+.091*c.r;
        double sum=0,x[12];
        for(int k=0;k<12;k++){x[k]=lines[k].read();sum+=x[k];}
        for(int k=0;k<12;k++){
            double v=((k&1) ? a.r:a.l)*(k%4<2?1:-1);
            lines[k].write(v+sum/6-x[k]);
        }
        l+=.079*(x[0]-x[1]+x[3]-x[4]+x[6]+x[8]-x[9]+x[11]);
        r+=.079*(x[0]+x[1]-x[2]-x[5]+x[7]-x[8]-x[10]+x[11]);
        l=lpL.step(hpL.step(track[w].l+wetL.step(l)*reverb));
        r=lpR.step(hpR.step(track[w].r+wetR.step(r)*reverb));
        if(i>=0)track[w]={float(l),float(r)};
    }
}
int main(){
    int seconds;
    cin>>seconds>>seed>>roomTime>>reverb>>delayTime>>delayLevel;
    frames=seconds*hz;
    if(seconds<1||seconds>600||!seed)return 2;
    track.resize(frames);send.resize(frames);echo.resize(frames);
    for(int i=0;i<=tableLen;i++) sineTable.x[i]=sin(tau*i/tableLen);
    Event e;
    while(cin>>e.patch>>e.start>>e.dur>>e.note>>e.vol>>e.pan>>e.wet>>e.delay){
        e.init();
        if(e.dur<=0||e.dur>24||abs(e.pan)>1||e.note<20||e.note>118)return 3;
        auto p=e.patch;
        if(p=="piano"||p=="felt"||p=="keys"||p=="celesta"||p=="mallet"||p=="vibes"||
           p=="chime"||p=="harp"||p=="nylon"||p=="upright"||p=="ebass"||p=="lute"||p=="steel")
            struck(e);
        else if(p=="kick"||p=="tom"||p=="snare"||p=="clap"||p=="brush"||p=="hat"||
                p=="ride"||p=="crash"||p=="jingle")percussion(e);
        else sustained(e);
    }
    mix();
    fwrite(track.data(),sizeof(Stereo),track.size(),stdout);
}
