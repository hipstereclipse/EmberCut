#include "weather.hpp"
using namespace glass;
namespace {
volatile sig_atomic_t cancelled=0;
void stop(int){cancelled=1;}
void check(){if(cancelled)throw runtime_error("Cancelled");}
}
int main(int argc,char** argv){
    signal(SIGTERM,stop);signal(SIGINT,stop);signal(SIGPIPE,SIG_IGN);
    try{
        const bool still=argc==7&&string(argv[6])=="--still";
        if(argc!=6&&!still)throw runtime_error(
            "Usage: compose room.png|cabin.png BACKGROUND|- none|rain|snow|fog|blizzard|storm 0..100 OUTPUT [--still]");
        fs::path foreground=fs::absolute(argv[1]),bg=fs::absolute(argv[2]),outputFile=fs::absolute(argv[5]);
        string stem=lower(foreground.stem().string());
        if(stem!="cabin"&&stem!="room")throw runtime_error("Select the cabin.png or room.png foreground");
        const bool original=string(argv[2])=="-";
        if(!fs::is_regular_file(foreground)||(!original&&!fs::is_regular_file(bg)))
            throw runtime_error("Could not open foreground or view");
        if(fs::exists(outputFile)&&(fs::equivalent(outputFile,foreground)||(!original&&fs::equivalent(outputFile,bg))))
            throw runtime_error("Output would overwrite a source");
        string weather=argv[3];
        vector<string> names={"none","snow","rain","blizzard","fog","storm"};
        if(find(names.begin(),names.end(),weather)==names.end())throw runtime_error("Unknown weather");
        string value=argv[4];
        if(value.empty()||value.size()>3||value.find_first_not_of("0123456789")!=string::npos||stoi(value)>100)
            throw runtime_error("Intensity must be an integer between 0 and 100");
        Gate g=stem=="cabin"?Gate{984,20,880,752,true}:Gate{1080,0,600,690,false};
        const int frames=still?1:N;
        const string ext=lower(bg.extension().string());
        bool picture=ext==".png"||ext==".jpg"||ext==".jpeg"||ext==".bmp"||ext==".webp"||ext==".avif";
        Destination dest(outputFile);
        Media indoors,view,encoder;
        indoors.start(source(foreground,"scale=1920:1080:flags=lanczos",1,false));
        if(!original)view.start(source(bg,framing(bg,g,picture||still),picture?1:frames,!picture&&!still));
        encoder.start(output(dest.temp,still),true);
        Buffer room(W*H),outside(g.w*g.h);
        Atmosphere atmosphere(g,weather,stoi(value)*.01f,original);
        indoors.transfer(room);indoors.finish();
        Buffer frame(room);
        for(int i=0;i<frames;i++){
            check();
            if(!original&&(!picture||!i))view.transfer(outside);
            atmosphere.compose(room,outside,frame,float(i)/N);
            encoder.transfer(frame,true);
            if(!still&&(i==0||(i+1)%12==0))fprintf(stderr,"frame=%d\n",i+1);
        }
        view.finish();encoder.finish();check();dest.save();
    }catch(const exception& e){
        fprintf(stderr,"Window composer: %s\n",e.what());
        return cancelled?130:1;
    }
}
