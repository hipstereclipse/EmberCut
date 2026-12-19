// Embercut | original procedural stereo atmospheres.
// Build through render.py to select and master each preset.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <vector>
using namespace std;

namespace {
constexpr int hz = 48000, seconds = 64, frames = hz*seconds;
constexpr double pi = 3.141592653589793;
int wrap(int i) {return i<0 ? i+frames : i>=frames ? i-frames : i;}

struct Rand {
    uint64_t state=0x410d7165f23ab176ULL;
    double u() {
        state ^= state >> 12; state ^= state << 25; state ^= state >> 27;
        return ((state * 0x2545F4914F6CDD1DULL) >> 32) / 4294967296.;
    }
    double between(double a, double b) {return a+(b-a)*u();}
    double logrange(double a,double b) {return a*pow(b/a,u());}
    double bell() {return (u()+u()+u()-1.5)*2;}
} rng;

// C1 continuous random envelope through the loop point, evaluated in seconds.
struct Drift {
    vector<double> knots;
    double rate;
    Drift(double k) {
        int n=max(4,(int)round(k*seconds));
        for(int i=0;i<n;++i) knots.push_back(rng.bell());
        for(int i=0;i<3;++i) knots.push_back(knots[i]);
        rate=double(n)/seconds;
    }
    double operator()(double time) const {
        double x=time*rate;
        int i=int(x); x-=i;
        auto p=knots.data()+i;
        double a=p[1], b=p[2], c=(b-p[0])*.5, d=(p[3]-a)*.5;
        return a+x*(c+x*(3*(b-a)-2*c-d+x*(2*(a-b)+c+d)));
    }
};
Drift draft(.107), fire(.41), air(.72), energy(.076), gust(.048);
double activity(double t) {return clamp(.96+.27*energy(t)+.16*fire(t),.24,1.7);}

// Band-pass with unit power for an uncorrelated unit-variance input.
struct Band {
    double c1,c2,g,x1=0,x2=0,y1=0,y2=0;
    Band(double f, double q) {
        double omega=2*pi*f/hz, alpha=sin(omega)/(2*q);
        c1=2*cos(omega)/(1+alpha); c2=(alpha-1)/(1+alpha); g=sqrt(alpha/(1+alpha));
    }
    double step(double x) {
        double y=g*(x-x2)+c1*y1+c2*y2;
        x2=x1; x1=x; y2=y1; y1=y;
        return y;
    }
};
struct Low {
    double a, y=0;
    Low(double f) : a(1-exp(-2*pi*f/hz)) {}
    double step(double x) { return y+=a*(x-y); }
};
struct Stereo {float l=0,r=0;};
struct Position {
    double l,r;
    int dl,dr;
    Position(double pan) {
        dl=max(0,int(round(pan*29))); dr=max(0,int(round(-pan*29)));
        l=sqrt(1-pan*.67); r=sqrt(1+pan*.67);
    }
    void add(vector<Stereo>& wave, int i, double x) const {
        wave[wrap(i+dl)].l+=x*l; wave[wrap(i+dr)].r+=x*r;
    }
};
vector<Stereo> room(frames),bed(frames),sparks(frames);

void turbulence(double pan,double vol,double color) {
    Position pos(pan);
    Drift slow(.88), eddy(3.4), flicker(11.9), ripple(27.7);
    Band low(80*color,1.2), bass(167*color,1.09), chest(290*color,1.42),
         lowmid(518*color,1.0), mid(1010*color,1.35), upper(1920*color,1.5),
         airband(4200*color,1.2), fine(7900*color,1.72);
    Low core(630), core2(1280), skin(3220);
    // Paint the final second twice to initialize every filter state.
    auto seed=rng, end = rng;
    for(int i=-hz; i<frames; ++i) {
        if(i==frames-hz) {end=rng; rng=seed;}
        double t=double(wrap(i))/hz;
        double broad=clamp(.92+.084*fire(t)+.084*slow(t)+.079*eddy(t)+.062*energy(t),.54,1.55);
        double flutter=clamp(1+.14*flicker(t)+.086*ripple(t)+.116*eddy(t),.47,1.9);
        double glow=clamp(.91+.138*fire(t)+.133*slow(t)+.125*air(t),.37,1.6);
        double dark=.48*low.step(rng.bell())+.64*bass.step(rng.bell());
        double body=.43*chest.step(rng.bell())+.31*lowmid.step(rng.bell());
        double edge=.177*mid.step(rng.bell())+.103*upper.step(rng.bell());
        double fizz=.086*airband.step(rng.bell())+.043*fine.step(rng.bell());
        double flame=core2.step(core.step(dark+body*flutter));
        double rush=skin.step(.62*edge+.37*fizz);
        if(i>=0) pos.add(bed,i,vol*(broad*flame+glow*flutter*rush));
    }
    rng=end;
}
void wind(double pan, double distance) {
    Position pos(pan);
    Drift sweep(.198), breeze(.6);
    Band depth(60,1.4), air1(107,2.8), air2(rng.between(165,184),5.6),
         air3(rng.between(232,272),6.1), air4(400,1.12);
    Low wall(438);
    auto seed=rng, end = rng;
    for(int i=-hz; i<frames; ++i) {
        if(i==frames-hz) {end=rng; rng=seed;}
        double t=double(wrap(i))/hz;
        double movement=clamp(.77+.26*gust(t)+.2*draft(t)+.18*sweep(t)+.064*breeze(t),.074,1.8);
        double x=depth.step(rng.bell())+.85*air1.step(rng.bell())+movement*(
            .55*air2.step(rng.bell())+.43*air3.step(rng.bell())+.44*air4.step(rng.bell()));
        double muffled=wall.step(x);
        if(i>=0) pos.add(bed,i,distance*movement*muffled);
    }
    rng=end;
}

// Damped, non-harmonic resonators for each wood fracture. A thin layer
// of turbulent noise trails the impact, representing the jet of hot gas.
struct Mode {
    double a,b,y1,y2=0;
    Mode(double f, double decay, double amplitude) {
        double r=exp(-1/(hz*decay)), w=2*pi*f/hz;
        a=2*cos(w)*r; b=r*r;
        y1=amplitude*sin(w);
    }
    double step() { double y=a*y1-b*y2; y2=y1; y1=y; return y2; }
};
void crack(int start, double pan, double size, double scale) {
    Position pos(pan);
    double f=clamp(rng.between(1550,3200)*pow(2.,-3.05*size),163.,4150.);
    double length=pow(1.9,3*size)*rng.logrange(.0011,.003);
    double polarity=rng.u()>.5 ? -1:1;
    Mode body(f,length*.72,rng.between(.36,.86));
    Mode trunk(f*rng.between(1.42,2.43),length*.55,rng.between(.29,.58));
    Mode splinter(rng.between(2450,5500),length*rng.between(.106,.34),rng.between(.22,.59));
    Mode grain(rng.between(4500,9000),length*rng.between(.07,.23),rng.between(.12,.38));
    Band jet(rng.between(2600,6600)*pow(.47,size),.78), bark(f*1.6,.95);
    double edge=rng.logrange(.24,.69);
    double attack=0, a=1-exp(-1/rng.between(2.,10.));
    double env=1, d=exp(-1/(length*hz*rng.between(.44,1.23)));
    double slope=1,s=exp(-1/(length*hz*.28));
    for(int j=0;j<6*length*hz;++j) {
        attack+=a*(1-attack);
        double x=body.step()+trunk.step()+splinter.step()+grain.step();
        double burst=(.21*env+.55*slope)*edge*jet.step(rng.bell())+.265*env*bark.step(rng.bell());
        pos.add(sparks,start+j,polarity*scale*attack*(x+burst));
        env*=d; slope*=s;
    }
}
void sizzle(int start,double pan,double amp) {
    Position pos(pan);
    Band high(rng.between(3200,7600),rng.between(1.0,2.55));
    Band middle(rng.between(1300,2900),.87), low(620,.89);
    double t=rng.logrange(.038,.47), envelope=1, d=exp(-1/(hz*t)),attack=0;
    double a=1-exp(-1/(hz*t*rng.logrange(.063,.83)));
    Low rush(12);
    for(int j=0;j<t*hz*6;++j) {
        attack+=a*(1-attack);
        double x=.76*high.step(rng.bell())+.78*middle.step(rng.bell())+.38*low.step(rng.bell());
        double fl=clamp(1+7*rush.step(rng.bell()),.25,1.75);
        pos.add(sparks,start+j,amp*attack*envelope*x*fl);
        envelope*=d;
    }
}
void coal(double fine, double pops, double knocks, double fizz) {
    for(int i=0;i<frames;) {
        double t=double(i)/hz;
        double pan=rng.between(-.52,.5), intensity=activity(t);
        // Flurries of tiny fizzing embers.
        double amplitude=rng.logrange(.167,1.44);
        int n=1+int(rng.u()*rng.u()*17.);
        double length=rng.logrange(.006,.235);
        for(int j=0;j<n;++j) {
            int k=i+int(length*hz*rng.u()*rng.u());
            crack(k,pan+rng.between(-.053,.053),rng.between(.02,.51),rng.between(.32,1.07)*amplitude);
        }
        if(rng.u()<.13*fizz) sizzle(i,pan,rng.logrange(.021,.12));
        i+=1+int(-log(1-rng.u())*hz/(fine*intensity));
    }
    for(int i=0;i<frames;) {
        double t=double(i)/hz;
        double pan=rng.between(-.44,.43), intensity=activity(t);
        double size=rng.between(.28,.8);
        double amplitude=rng.logrange(.98,3.47);
        crack(i,pan,size,amplitude);
        int n=int(rng.u()*rng.u()*18);
        double length=rng.logrange(.006,.42);
        for(int j=0;j<n;++j) {
            int k=i+int(length*hz*rng.u()*rng.u());
            crack(k,pan+rng.between(-.055,.055),size*rng.between(.33,1.07),
                rng.between(.13,.71)*amplitude);
        }
        if(rng.u()<.13*fizz) sizzle(i,pan,rng.logrange(.071,.18));
        i+=1+int(-log(1-rng.u())*hz/(pops*intensity));
    }
    for(int i=hz;i<frames;) {
        double t=double(i)/hz;
        double pan=rng.between(-.35,.38), size=rng.between(.71,1.);
        double amp=rng.between(2.7,4.05);
        crack(i,pan,size,amp);
        if(rng.u()<.57) crack(i+int(hz*rng.logrange(.00065,.084)),pan,size*.86,amp*.58);
        int n=int(rng.between(2,16));
        for(int j=0;j<n;++j) {
            int k=i+int(.49*hz*rng.u()*rng.u());
            crack(k,pan+rng.between(-.081,.081),rng.between(.18,.79),rng.logrange(.18,.61)*amp);
        }
        if(rng.u()<.48*fizz) sizzle(i,pan,rng.logrange(.089,.22));
        i+=int(hz*(.15-log(1-rng.u())/(knocks*activity(t))));
    }
}
// Early stone reflections and a damped eight-line feedback delay network.
// Process the end first so the last tail crosses the loop boundary naturally.
struct Echo {
    int delay;
    double gain;
    Low damp;
    Echo(double ms,double g,double f) : delay(round(ms*.001*hz)),gain(g),damp(f) {}
};
struct Line {
    vector<double> data;
    unsigned k=0;
    Low damp{4550};
    double gain;
    Line(int samples) : data(samples), gain(pow(.001, samples/(hz*.81))) {}
    double read() {return damp.step(data[k])*gain;}
    void put(double x) {data[k]=x; k=(k+1)%data.size();}
};
struct Tone {
    // Butterworth high and low-pass pairs using the RBJ biquad design.
    double a,b,c,d,l=0,m=0;
    Tone(double f,bool high) {
        double w=2*pi*f/hz, q=cos(w), x=sin(w)/sqrt(2.);
        a=(1+(high?q:-q))/(2*(1+x)); b=(high?-2:2)*a;
        c=2*q/(1+x); d=(x-1)/(1+x);
    }
    double step(double in) {
        double y=a*in+l;
        l=b*in+c*y+m; m=a*in+d*y;
        return y;
    }
};
void acoustic(double ambience) {
    vector<Echo> eL={{4.6,.226,7400},{10.6,-.153,5600},{15.3,.13,4900},{21.7,.09,3600},
        {29.3,-.08,3500},{36.1,.064,4500},{42.8,.057,3200},{53.3,-.04,2400}};
    vector<Echo> eR={{5.2,.215,7300},{10.1,-.149,5400},{14.6,.135,5200},{22.1,.103,3400},
        {29.95,-.084,3700},{35.7,.056,4200},{43.1,.061,3400},{52.7,-.044,2600}};
    array<Line,8> lines={1201,1483,1789,1931,2179,2609,2897,3121};
    Tone highL(44,true), highR(44,true), lowL(12400,false), lowR(12400,false);
    for(int i=-hz*2; i<frames; ++i) {
        int j=wrap(i);
        double l=bed[j].l,r=bed[j].r;
        for(auto& e:eL) {
            auto v=bed[wrap(j-e.delay)];
            l+=ambience*e.gain*e.damp.step(.68*v.l+.32*v.r);
        }
        for(auto& e:eR) {
            auto v=bed[wrap(j-e.delay)];
            r+=ambience*e.gain*e.damp.step(.68*v.r+.32*v.l);
        }
        double z[8], sum=0;
        for(int k=0;k<8;++k) { z[k]=lines[k].read(); sum+=z[k]; }
        for(int k=0;k<8;++k) {
            double input=(k%2 ? l:r) * ((k%4<2) ? 1:-1);
            lines[k].put(.25*sum-z[k]+input);
        }
        l+=ambience*.111*(z[0]+z[2]-z[4]+z[6]);
        r+=ambience*.111*(z[1]-z[3]-z[5]-z[7]);
        double a=highL.step(lowL.step(l)), b=highR.step(lowR.step(r));
        if(i>=0) room[i]={float(a),float(b)};
    }
}
struct Fire {
    double pitch, width, fine, pops, knocks, fizz, woody, breeze, roomFactor, damping;
    void render() const {
        turbulence(-width,.51,pitch*.89);
        turbulence(width,.50,pitch*1.16);
        turbulence(-.036,.777,pitch);
        if(breeze>0) {wind(-.82,breeze); wind(.76,breeze);}
        coal(fine,pops,knocks,fizz);
        Low shadeL(damping), shadeR(damping);
        for(int i=-hz;i<frames;i++) {
            auto& x=bed[wrap(i)];
            auto s=sparks[wrap(i)];
            double l=shadeL.step(x.l+s.l*woody);
            double r=shadeR.step(x.r+s.r*woody);
            if(i>=0) x={float(l),float(r)};
        }
        acoustic(roomFactor);
    }
};
const Fire hearth[]={
    {1.,.414,8.4,2.92,.515,1.,1.,.154,1.24,17800},
    {1.26,.56,14.,4.9,.75,1.3,1.36,.0,.64,19500},
    {.85,.26,4.,.62,.045,.81,.58,.0,.67,6900},
    {1.48,.65,28.,1.89,.145,.65,1.34,.0,.35,20200},
    {.94,.75,7.,4.4,.90,.58,1.76,.0,.185,18200},
    {1.01,.34,6.4,1.48,.41,1.1,1.18,.50,1.,13000},
    {.72,.19,10.,4.13,.47,1.,1.05,.0,.42,1650},
    {1.27,.31,7.49,2.48,.18,1.43,1.,.016,.78,13200},
    {.69,.69,7.82,5.08,.73,1.54,.84,.078,1.07,11800},
    {1.21,.48,8.08,.34,.005,4.,.87,.038,1.02,9200},
};
// Several air currents with independent crosswinds and one shared wind field.
// The two resonances move gradually as pressure builds under the eaves.
struct Breeze {
    double frequency, focus, resonance, rustle, softness, speed, shelter;
    void current(double pan, double weight, double bend) const {
        Position pos(pan);
        Drift slow(.22*speed), variations(.54*speed), leaves(7.4*speed), branches(2.1*speed);
        Band depth(79*bend,1.1), core(160*bend,1.25), lowmid(330*bend,.85),
             whistleA(frequency*bend,focus), whistleB(frequency*bend*1.14,focus*1.13),
             whisp(820*bend,1.17), tail(2150*bend,1.43), fringe(4750*bend,1.58);
        Low cover(softness), cover2(softness*1.79);
        auto seed=rng, end=rng;
        for(int i=-hz; i<frames; i++) {
            if(i==frames-hz) {end=rng; rng=seed;}
            double t=double(wrap(i))/hz, f=slow(t), h=variations(t);
            double power=clamp(.84+.215*gust(t)+.154*draft(t)+.137*f+.062*h,.255,1.82);
            double blend=clamp(.38+.28*f+.13*h+.17*gust(t),0.,1.);
            double sky=.56*depth.step(rng.bell())+.72*core.step(rng.bell())+.46*lowmid.step(rng.bell());
            double note=whistleA.step(rng.bell())*(1-blend)+whistleB.step(rng.bell())*blend;
            double detailed=clamp(.91+.17*leaves(t)+.25*branches(t),.039,2.);
            double foliage=.4*whisp.step(rng.bell())+.23*tail.step(rng.bell())+.14*fringe.step(rng.bell());
            double sample=cover2.step(cover.step(weight*power*(sky+resonance*power*note+rustle*detailed*foliage)));
            if(i>=0) pos.add(bed,i,sample);
        }
        rng=end;
    }
    void render() const {
        current(-.76,.613,.883);
        current(.807,.625,1.11);
        current(.018,.798,1.);
        acoustic(shelter);
    }
};
const Breeze winds[]={
    {370,3.7,.20,.82,4000,.89,.09},
    {238,11,.71,.27,970,.83,1.17},
    {184,5.8,.42,.23,402,.66,1.25},
    {145,2.6,.37,.65,1860,1.38,.025},
    {561,1.9,.14,1.65,8600,2.5,.19},
    {114,2.2,.31,.27,868,.48,.04},
    {485,6.6,.51,.59,2650,1.55,.15},
    {750,2.2,.33,1.17,5200,.715,.13},
};
}
int main(int argc, char**argv) {
    if(argc!=2) return 2;
    int preset=atoi(argv[1]);
    if(preset<0 || preset>=18) return 2;
    rng.state^=(1ULL+preset)*0xa84ade67f43a5107ULL;
    draft=Drift(.107); fire=Drift(.41); air=Drift(.72); energy=Drift(.076); gust=Drift(.048);
    if(preset<10) hearth[preset].render();
    else winds[preset-10].render();
    // Choose a quiet zero crossing so starting transport causes no click.
    double best=1e9; int at=0;
    for(int i=hz; i<frames-hz; ++i) {
        double err=abs(room[i].l)+abs(room[i].r)+abs(room[i-1].l)+abs(room[i-1].r);
        if(err<best) {best=err; at=i;}
    }
    rotate(room.begin(),room.begin()+at,room.end());
    fwrite(room.data(),sizeof(Stereo),room.size(),stdout);
}
