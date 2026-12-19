// Winter Hearth | original 192 s looping room recording, synthesized from scratch.
// Build with c++ -std=c++17 -O3 hearth.cpp -o hearth && ./hearth
// The optional first argument sets output gain in dB. No external samples.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <vector>
using namespace std;

namespace {
constexpr int hz = 48000, seconds = 192, frames = hz*seconds;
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
        double rush=skin.step(.69*edge+.49*fizz);
        if(i>=0) pos.add(bed,i,vol*(broad*flame+glow*flutter*rush));
    }
    rng=end;
}
void wind(double pan) {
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
        if(i>=0) pos.add(bed,i,.123*movement*muffled);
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
    double length=pow(1.68,3*size)*rng.logrange(.0011,.003);
    double polarity=rng.u()>.5 ? -1:1;
    Mode body(f,length*.72,rng.between(.36,.86));
    Mode trunk(f*rng.between(1.42,2.43),length*.55,rng.between(.29,.58));
    Mode splinter(rng.between(2450,5500),length*rng.between(.106,.34),rng.between(.22,.59));
    Mode grain(rng.between(4500,9000),length*rng.between(.07,.23),rng.between(.12,.38));
    Band jet(rng.between(2600,6600)*pow(.47,size),.78), bark(f*1.6,.95);
    double edge=rng.logrange(.35,.83);
    double attack=0, a=1-exp(-1/rng.between(2.,10.));
    double env=1, d=exp(-1/(length*hz*rng.between(.44,1.23)));
    double slope=1,s=exp(-1/(length*hz*.28));
    for(int j=0;j<6*length*hz;++j) {
        attack+=a*(1-attack);
        double x=.48*body.step()+.61*trunk.step()+splinter.step()+grain.step();
        double burst=(.21*env+.55*slope)*edge*jet.step(rng.bell())+.43*env*bark.step(rng.bell());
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
void coal() {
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
        if(rng.u()<.13) sizzle(i,pan,rng.logrange(.021,.12));
        i+=1+int(-log(1-rng.u())*hz/(12.6*intensity));
    }
    for(int i=0;i<frames;) {
        double t=double(i)/hz;
        double pan=rng.between(-.44,.43), intensity=activity(t);
        double size=rng.between(.28,.8);
        double amplitude=rng.logrange(.72,2.86);
        crack(i,pan,size,amplitude);
        int n=int(rng.u()*rng.u()*18);
        double length=rng.logrange(.006,.42);
        for(int j=0;j<n;++j) {
            int k=i+int(length*hz*rng.u()*rng.u());
            crack(k,pan+rng.between(-.055,.055),size*rng.between(.33,1.07),
                rng.between(.13,.71)*amplitude);
        }
        if(rng.u()<.13) sizzle(i,pan,rng.logrange(.071,.18));
        i+=1+int(-log(1-rng.u())*hz/(2.92*intensity));
    }
    for(int i=hz;i<frames;) {
        double t=double(i)/hz;
        double pan=rng.between(-.35,.38), size=rng.between(.71,1.);
        double amp=rng.between(2.3,3.68);
        crack(i,pan,size,amp);
        if(rng.u()<.57) crack(i+int(hz*rng.logrange(.00065,.084)),pan,size*.86,amp*.58);
        int n=int(rng.between(2,16));
        for(int j=0;j<n;++j) {
            int k=i+int(.49*hz*rng.u()*rng.u());
            crack(k,pan+rng.between(-.081,.081),rng.between(.18,.79),rng.logrange(.18,.61)*amp);
        }
        if(rng.u()<.48) sizzle(i,pan,rng.logrange(.089,.22));
        i+=int(hz*(.15-log(1-rng.u())/(.515*activity(t))));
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
void acoustic() {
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
            l+=e.gain*e.damp.step(.68*v.l+.32*v.r);
        }
        for(auto& e:eR) {
            auto v=bed[wrap(j-e.delay)];
            r+=e.gain*e.damp.step(.68*v.r+.32*v.l);
        }
        double z[8], sum=0;
        for(int k=0;k<8;++k) { z[k]=lines[k].read(); sum+=z[k]; }
        for(int k=0;k<8;++k) {
            double input=(k%2 ? l:r) * ((k%4<2) ? 1:-1);
            lines[k].put(.25*sum-z[k]+input);
        }
        l+=.111*(z[0]+z[2]-z[4]+z[6]);
        r+=.111*(z[1]-z[3]-z[5]-z[7]);
        double a=highL.step(lowL.step(l)), b=highR.step(lowR.step(r));
        if(i>=0) room[i]={float(a),float(b)};
    }
}
void report(const vector<Stereo>& track,const char* name) {
    double l=0,r=0,lr=0,pk=0;
    for(auto [a,b]:track) {
        l+=a*a; r+=b*b; lr+=a*b;
        pk=max({pk,abs(double(a)),abs(double(b))});
    }
    printf("%10s   RMS   %6.4f / %6.4f    peak %6.3f   L/R correlation %5.3f\n",
           name,sqrt(l/frames),sqrt(r/frames),pk,lr/sqrt(l*r));
}
void writewav(double gain) {
    FILE* f=fopen("hearth.wav","wb");
    if(!f) {perror("hearth.wav");exit(1);}
    auto bytes=[f](uint32_t x,int n) {for(int i=0;i<n;i++) putc((x>>(8*i))&255,f);};
    fputs("RIFF",f); bytes(36+frames*6,4); fputs("WAVEfmt ",f); bytes(16,4);
    bytes(1,2); bytes(2,2); bytes(hz,4); bytes(6*hz,4); bytes(6,2); bytes(24,2);
    fputs("data",f); bytes(frames*6,4);
    for(auto& sample:room) {
        // Soft knee acts only on the occasional coinciding pops.
        auto encode=[&](double x) {
            double y=abs(x*gain);
            if(y>.38) y=.38+.258*tanh((y-.38)/.258);
            bytes(int(round(copysign(y,x)*8388607.+rng.u()-rng.u())),3);
        };
        encode(sample.l); encode(sample.r);
    }
    fclose(f);
}
}
int main(int argc, char** argv) {
    turbulence(-.41,.505,.89);
    turbulence(.34,.5,1.16);
    turbulence(-.036,.777,1.);
    wind(-.82); wind(.76);
    coal();
    report(bed,"Fire"); report(sparks,"Embers");
    for(int i=0;i<frames;i++) {
        bed[i].l+=sparks[i].l; bed[i].r+=sparks[i].r;
    }
    acoustic(); report(room,"Hall");
    double gain=(argc>1 ? atof(argv[1]) : -22.6);
    // Begin in a naturally quiet passage, near zero in both channels.
    rotate(room.begin(),room.begin()+5113055,room.end());
    writewav(pow(10.,gain/20));
}
