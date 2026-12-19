#include "flame.h"
int main(){
 vector<Pixel> img(1672*941);png_image p={};p.version=PNG_IMAGE_VERSION;png_image_begin_read_from_file(&p,"hall.png");p.format=PNG_FORMAT_RGB;png_image_finish_read(&p,nullptr,img.data(),0,nullptr);
 #pragma omp parallel for
 for(int id=0;id<8;id++){
  float t=id*3.819;flame::Field field;field.make(t);vector<Pixel> out(485*400);
  for(int y=0;y<400;y++)for(int x=0;x<485;x++){
   Color c=img[(y+380)*1672+x];Color f=field.get(x,y+380);out[y*485+x]=pix(screen(c,flame::response(f)));
  }
  printf("%2i %6.0f\n",id,field.total);
  save(("/tmp/f"+to_string(id)+".png").c_str(),485,400,out.data());
 }
}
