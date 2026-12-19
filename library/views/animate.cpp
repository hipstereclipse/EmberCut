// Offline plate compositor. One complete cycle is 384 frames at 24 fps.
#include "peaks.hpp"
#include "aurora.hpp"
#include "dawn.hpp"
#include "rose.hpp"

int main(int argc,char**argv){
    if(argc<2)return 1;
    std::string scene=argv[1];
    void (*prepare)()=nullptr;
    void (*render)(float)=nullptr;
    if(scene=="peaks"){prepare=peaks::prepare;render=peaks::frame;}
    if(scene=="aurora"){prepare=aurora::prepare;render=aurora::frame;}
    if(scene=="dawn"){prepare=dawn::prepare;render=dawn::frame;}
    if(scene=="rose"){prepare=rose::prepare;render=rose::frame;}
    if(!prepare)return 1;
    sky::readPlate(); prepare();
    int start=argc>2?atoi(argv[2]):0;
    int count=argc>3?atoi(argv[3]):sky::N;
    for(int i=start;i<start+count;i++){
        render(float(i%sky::N)/sky::N);
        sky::output();
    }
}
