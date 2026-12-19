#include "cloth.hpp"
#include "plants.hpp"
#include <memory>
using namespace breeze;
int main(int argc,char* argv[]){
    if(argc!=3)return 1;
    Mesh m(argv[1]);
    bool gust=string(argv[2])=="gust";
    Renderer raster(m);
    unique_ptr<Cloth> cloth;
    unique_ptr<Plant> plant;
    if(m.plant)plant=make_unique<Plant>(m,gust);
    else cloth=make_unique<Cloth>(m,gust);
    float dx=0,dy=0,dz=0;
    for(int f=0;f<frames;f++){
        if(m.plant)plant->pose(f);else cloth->pose(f);
        for(const auto& v:m.vertices){
            Vec d=v.pos-v.base;
            dx=max(dx,fabsf(d.x));dy=max(dy,fabsf(d.y));dz=max(dz,fabsf(d.z));
        }
        raster.draw();
    }
    fprintf(stderr,"%s %s max displacement (px): %.2f %.2f %.2f\n",argv[1],argv[2],dx,dy,dz);
}
