#pragma once

#include <array>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <stdexcept>
#include <string>
#include <vector>
#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#include <signal.h>

namespace glass {
using namespace std;
namespace fs=std::filesystem;
constexpr int W=1920,H=1080,FPS=24,N=16*FPS;
struct RGB{unsigned char r,g,b;};
static_assert(sizeof(RGB)==3);
struct Gate{int left,top,w,h;bool cabin;};
using Args=vector<string>;
using Buffer=vector<RGB>;

// Use pipes and argv directly. No path, filter or file contents pass through a shell.
class Media {
    pid_t pid=-1;
    int fd=-1;
public:
    Media()=default;
    Media(const Media&)=delete;
    Media& operator=(const Media&)=delete;
    void start(const Args& options,bool encode=false){
        Args all={"ffmpeg","-nostdin","-hide_banner","-loglevel","error","-filter_threads","3"};
        all.insert(all.end(),options.begin(),options.end());
        vector<char*> argv;
        for(auto& s:all)argv.push_back(s.data());
        argv.push_back(nullptr);
        int pipefd[2];
        if(pipe2(pipefd,O_CLOEXEC))throw runtime_error(strerror(errno));
        posix_spawn_file_actions_t action;
        posix_spawn_file_actions_init(&action);
        int child=pipefd[encode?0:1];
        fd=pipefd[encode?1:0];
        posix_spawn_file_actions_adddup2(&action,child,encode?STDIN_FILENO:STDOUT_FILENO);
        int rc=posix_spawnp(&pid,argv[0],&action,nullptr,argv.data(),environ);
        posix_spawn_file_actions_destroy(&action);
        close(child);
        if(rc){pid=-1;close(fd);fd=-1;throw runtime_error("Could not start FFmpeg: "+string(strerror(rc)));}
    }
    void transfer(Buffer& data,bool encode=false){
        auto p=reinterpret_cast<unsigned char*>(data.data());
        size_t bytes=data.size()*3;
        while(bytes){
            ssize_t n=encode?write(fd,p,bytes):read(fd,p,bytes);
            if(n<0&&errno==EINTR)continue;
            if(n<=0)throw runtime_error(encode?"FFmpeg stopped while encoding":"Unable to read a complete frame");
            p+=n;bytes-=n;
        }
    }
    bool stop(){
        if(fd>=0){close(fd);fd=-1;}
        if(pid<0)return true;
        int s=0;
        pid_t result;
        do{result=waitpid(pid,&s,0);}while(result<0&&errno==EINTR);
        pid=-1;
        return result>0&&WIFEXITED(s)&&WEXITSTATUS(s)==0;
    }
    void finish(){if(!stop())throw runtime_error("FFmpeg returned an error");}
    ~Media(){stop();}
};
class Destination {
    fs::path target;
public:
    string temp;
    explicit Destination(const fs::path& p):target(p){
        if(fs::is_symlink(p)||(fs::exists(p)&&!fs::is_regular_file(p)))
            throw runtime_error("Expected a regular output file");
        temp=(p.parent_path()/".window-XXXXXXXX").string();
        int fd=mkstemp(temp.data());
        if(fd<0)throw runtime_error(strerror(errno));
        close(fd);
    }
    void save(){fs::rename(temp,target);temp.clear();}
    ~Destination(){if(!temp.empty())unlink(temp.c_str());}
};
string lower(string s){for(auto& c:s)c=char(tolower((unsigned char)c));return s;}
Args source(const fs::path& name,string vf,int frames,bool loop){
    Args a;
    if(loop)a.insert(a.end(),{"-stream_loop","-1"});
    a.insert(a.end(),{"-threads","3","-protocol_whitelist","file,pipe",
        "-i",name.string(),"-an","-sn","-dn","-vf",vf,"-frames:v",to_string(frames),
        "-pix_fmt","rgb24","-f","rawvideo","pipe:1"});
    return a;
}
string framing(fs::path bg,Gate g,bool still){
    // Crop to fill. Place the existing subjects in the glass instead of behind
    // a mullion or the armchair. Unknown images and clips are centre framed.
    string s=lower(bg.stem().string()),x="(iw-ow)/2";
    if(s=="rose")x=g.cabin?"383":"478";
    else if(s=="aurora")x=g.cabin?"407":"464";
    else if(s=="dawn")x=g.cabin?"29":"17";
    else if(s=="peaks")x=g.cabin?"297":"373";
    string dims=to_string(g.w)+":"+to_string(g.h);
    string fps=still?"":"fps=24,";
    return fps+"scale="+dims+":force_original_aspect_ratio=increase:flags=lanczos,"
        "crop="+dims+":x="+x+":y=(ih-oh)/2,setsar=1";
}
Args output(const string& file,bool still){
    Args a={"-f","rawvideo","-pixel_format","rgb24","-video_size","1920x1080","-framerate","24",
        "-i","pipe:0","-an","-y"};
    if(still)a.insert(a.end(),{"-frames:v","1","-c:v","png","-compression_level","1","-f","image2","-update","1",file});
    else a.insert(a.end(),{"-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-color_primaries","bt709","-colorspace","bt709","-color_trc","bt709",
        "-c:v","libx264","-threads","6","-preset","veryfast","-crf","14",
        "-x264-params","aq-mode=3:qcomp=0.74:keyint=192:scenecut=0","-movflags","+faststart",
        "-video_track_timescale","48000","-f","mp4",file});
    return a;
}
}
