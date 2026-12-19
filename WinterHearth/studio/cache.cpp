#include "flame.h"
#include <filesystem>
int main(int argc,char**argv){
 if(argc<2)return 1;
 using namespace flame;
 string dir=string(argv[1])+"/";filesystem::create_directories(dir);
 int nf=argc>2?atoi(argv[2]):frames;
 #pragma omp parallel for schedule(dynamic,1)
 for(int i=0;i<nf;i++){
  string path=dir+to_string(i)+".bin";
  if(filesystem::exists(path))continue;
  Field start,end;
  start.make((i-.143f)/fps);end.make((i+.143f)/fps);
  vector<_Float16> data(fw*fh*3);
  for(int k=0;k<fw*fh;k++){
   Color c=(response(start.col[k])+response(end.col[k]))*.5f;
   data[k*3]=c.r;data[k*3+1]=c.g;data[k*3+2]=c.b;
  }
  FILE* f=fopen((path+".part").c_str(),"wb");
  if(!f || fwrite(data.data(),sizeof(_Float16),data.size(),f)!=data.size()||fclose(f))abort();
  filesystem::rename(path+".part",path);
  if(i%96==0)fprintf(stderr,"Frame %d / %d\n",i,nf);
 }
}
