#include "weather.hpp"
using namespace glass;
namespace {
volatile sig_atomic_t cancelled=0;
#ifndef _WIN32
void stop(int){cancelled=1;}
#endif
void check(){if(cancelled)throw runtime_error("Cancelled");}
int number(const string& value,int limit){
    if(value.empty()||value.size()>3||value.find_first_not_of("0123456789")!=string::npos||stoi(value)>limit)
        throw runtime_error("Expected an integer between 0 and "+to_string(limit));
    return stoi(value);
}
// A built aurora: 30 comma-separated numbers, as northern::Palette documents.
vector<float> palette(const string& value){
    if(value.empty()||value.size()>400||value.find_first_not_of("0123456789.,")!=string::npos)
        throw runtime_error("Expected an aurora palette");
    vector<float> result;
    stringstream in(value);
    string item;
    while(getline(in,item,',')){
        if(item.empty())throw runtime_error("Expected an aurora palette");
        result.push_back(stof(item));
    }
    northern::Palette check;
    if(result.size()!=northern::Palette::values||!northern::Palette::decode(result.data(),check))
        throw runtime_error("Invalid aurora palette");
    return result;
}
float decimal(const string& value,float low,float high){
    if(value.empty()||value.size()>16||value.find_first_not_of("-0123456789.")!=string::npos)
        throw runtime_error("Expected a numeric framing value");
    size_t end;
    float result=stof(value,&end);
    if(end!=value.size()||result<low||result>high)throw runtime_error("Invalid view framing");
    return result;
}
}
#ifdef _WIN32
int wmain(int argc,wchar_t** args){
#else
int main(int argc,char** args){
    signal(SIGTERM,stop);signal(SIGINT,stop);signal(SIGPIPE,SIG_IGN);
#endif
    try{
#ifdef _WIN32
        supervise();
#endif
        Args argv;
        for(int i=0;i<argc;i++)argv.push_back(fs::path(args[i]).u8string());
        const bool still=argc>=7&&argv[argc-1]=="--still";
        int count=argc-int(still);
        Framing viewFrame;
        if(count>=10&&argv[count-4]=="--framing"){
            count-=4;
            viewFrame={decimal(argv[count+1],1,4),decimal(argv[count+2],-1,1),decimal(argv[count+3],-1,1)};
        }
        vector<float> colors;
        if(count>=11&&argv[count-2]=="--palette"){
            colors=palette(argv[count-1]);
            count-=2;
        }
        if(count!=6 && !(count==9 && argv[6]=="--aurora"))throw runtime_error(
            "Usage: compose room.png|cabin.png BACKGROUND|- none|rain|snow|fog|blizzard|storm 0..100 OUTPUT [--aurora 0..3 0..100 [--palette 30 VALUES]] [--framing ZOOM X Y] [--still]");
        const int aurora=count==9?number(argv[7],colors.empty()?3:255):0;
        const float brightness=count==9?number(argv[8],100)*.01f:0;
        fs::path foreground=fs::absolute(args[1]),bg=fs::absolute(args[2]),outputFile=fs::absolute(args[5]);
        string stem=lower(foreground.stem().u8string());
        if(stem!="cabin"&&stem!="room")throw runtime_error("Select the cabin.png or room.png foreground");
        const bool original=argv[2]=="-";
        if(!fs::is_regular_file(foreground)||(!original&&!fs::is_regular_file(bg)))
            throw runtime_error("Could not open foreground or view");
        if(fs::exists(outputFile)&&(fs::equivalent(outputFile,foreground)||(!original&&fs::equivalent(outputFile,bg))))
            throw runtime_error("Output would overwrite a source");
        string weather=argv[3];
        vector<string> names={"none","snow","rain","blizzard","fog","storm"};
        if(find(names.begin(),names.end(),weather)==names.end())throw runtime_error("Unknown weather");
        const float intensity=number(argv[4],100)*.01f;
        Gate g=stem=="cabin"?Gate{984,20,880,752,true}:Gate{1080,0,600,690,false};
        const int frames=still?1:N;
        const string ext=lower(bg.extension().u8string());
        bool picture=ext==".png"||ext==".jpg"||ext==".jpeg"||ext==".bmp"||ext==".webp"||ext==".avif";
        Destination dest(outputFile);
        Media indoors,view,encoder;
        indoors.start(source(foreground,"scale=1920:1080:flags=lanczos",1,false));
        if(!original)view.start(source(bg,framing(bg,g,picture||still,viewFrame),picture?1:frames,!picture&&!still));
        encoder.start(output(dest.temp.u8string(),still),true);
        Buffer room(W*H),outside(g.w*g.h);
        Atmosphere atmosphere(g,weather,intensity,original);
        indoors.transfer(room);indoors.finish();
        Buffer frame(room);
        for(int i=0;i<frames;i++){
            check();
            if(!original&&(!picture||!i))view.transfer(outside);
            atmosphere.compose(room,outside,frame,float(i)/N,aurora,brightness,colors.empty()?nullptr:colors.data());
            encoder.transfer(frame,true);
            if(!still&&(i==0||(i+1)%12==0))fprintf(stderr,"frame=%d\n",i+1);
        }
        view.finish();encoder.finish();check();dest.save();
    }catch(const exception& e){
        fprintf(stderr,"Window composer: %s\n",e.what());
        return cancelled?130:1;
    }
    return 0;
}
