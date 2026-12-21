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
#include <signal.h>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
// Legacy Windows pointer macros collide with the aurora layer parameters.
#undef far
#undef near
#else
#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace glass {
using namespace std;
namespace fs=std::filesystem;
constexpr int W=1920,H=1080,FPS=24,N=16*FPS;
struct RGB{unsigned char r,g,b;};
static_assert(sizeof(RGB)==3);
struct Gate{int left,top,w,h;bool cabin;};
using Args=vector<string>;
using Buffer=vector<RGB>;

#ifdef _WIN32
// Windows terminates the composer without running destructors on cancellation.
// Put it in a private job before spawning FFmpeg. Its non-inheritable job handle
// stays open until process exit, so closing the composer also stops all children.
void supervise(){
    HANDLE job=CreateJobObjectW(nullptr,nullptr);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if(!job || !SetInformationJobObject(job,JobObjectExtendedLimitInformation,&limits,sizeof(limits))
            || !AssignProcessToJobObject(job,GetCurrentProcess()))
        throw runtime_error("Could not create the window render job");
}
fs::path bundledFFmpeg(){
    wstring path(32768,L'\0');
    DWORD size=GetModuleFileNameW(nullptr,path.data(),DWORD(path.size()));
    if(!size||size>=path.size())throw runtime_error("Could not locate the window renderer");
    path.resize(size);
    return fs::path(path).parent_path().parent_path().parent_path()/L"windows"/L"bin"/L"ffmpeg.exe";
}
#endif

// Use pipes and argv directly. No path, filter or file contents pass through a shell.
class Media {
#ifdef _WIN32
    HANDLE process=nullptr,fd=nullptr;
#else
    pid_t pid=-1;
    int fd=-1;
#endif
public:
    Media()=default;
    Media(const Media&)=delete;
    Media& operator=(const Media&)=delete;
    void start(const Args& options,bool encode=false){
        Args all={"ffmpeg","-nostdin","-hide_banner","-loglevel","error","-filter_threads","3"};
        all.insert(all.end(),options.begin(),options.end());
#ifdef _WIN32
        auto exe=bundledFFmpeg();
        // These are fixed options and regular file names. Quoted arguments
        // cannot contain embedded quotes or a trailing backslash.
        wstring cmd;
        for(const auto& arg:all){
            if(arg.find('"')!=string::npos || (!arg.empty() && arg.back()=='\\'))
                throw runtime_error("Invalid FFmpeg argument");
            cmd+=L"\""+fs::u8path(arg).wstring()+L"\" ";
        }
        SECURITY_ATTRIBUTES sa{sizeof(sa),nullptr,TRUE};
        HANDLE child=nullptr;
        if(!CreatePipe(encode?&child:&fd,encode?&fd:&child,&sa,0))
            throw runtime_error("Could not create FFmpeg pipe");
        STARTUPINFOW si{};
        si.cb=sizeof(si);
        si.dwFlags=STARTF_USESTDHANDLES;
        si.hStdInput=encode?child:GetStdHandle(STD_INPUT_HANDLE);
        si.hStdOutput=encode?GetStdHandle(STD_OUTPUT_HANDLE):child;
        si.hStdError=GetStdHandle(STD_ERROR_HANDLE);
        PROCESS_INFORMATION pi{};
        // No subsequent decoder may hold another pipe's parent end open.
        bool started=SetHandleInformation(fd,HANDLE_FLAG_INHERIT,0) &&
            CreateProcessW(exe.c_str(),cmd.data(),nullptr,nullptr,TRUE,CREATE_NO_WINDOW,
                           nullptr,nullptr,&si,&pi);
        CloseHandle(child);
        if(!started){
            CloseHandle(fd);fd=nullptr;
            throw runtime_error("Could not start windows/bin/ffmpeg.exe");
        }
        CloseHandle(pi.hThread);
        process=pi.hProcess;
#else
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
#endif
    }
    void transfer(Buffer& data,bool encode=false){
        auto p=reinterpret_cast<unsigned char*>(data.data());
        size_t bytes=data.size()*3;
        while(bytes){
#ifdef _WIN32
            DWORD n=0;
            if(encode)WriteFile(fd,p,DWORD(bytes),&n,nullptr);
            else ReadFile(fd,p,DWORD(bytes),&n,nullptr);
#else
            ssize_t n=encode?write(fd,p,bytes):read(fd,p,bytes);
            if(n<0&&errno==EINTR)continue;
#endif
            if(n<=0)throw runtime_error(encode?"FFmpeg stopped while encoding":"Unable to read a complete frame");
            p+=n;bytes-=n;
        }
    }
    bool stop(){
#ifdef _WIN32
        if(fd){CloseHandle(fd);fd=nullptr;}
        if(!process)return true;
        DWORD status=1;
        bool ok=WaitForSingleObject(process,INFINITE)==WAIT_OBJECT_0 &&
                GetExitCodeProcess(process,&status) && status==0;
        CloseHandle(process);process=nullptr;
        return ok;
#else
        if(fd>=0){close(fd);fd=-1;}
        if(pid<0)return true;
        int s=0;
        pid_t result;
        do{result=waitpid(pid,&s,0);}while(result<0&&errno==EINTR);
        pid=-1;
        return result>0&&WIFEXITED(s)&&WEXITSTATUS(s)==0;
#endif
    }
    void finish(){if(!stop())throw runtime_error("FFmpeg returned an error");}
    ~Media(){stop();}
};
class Destination {
    fs::path target;
public:
    fs::path temp;
    explicit Destination(const fs::path& p):target(p){
        if(fs::is_symlink(p)||(fs::exists(p)&&!fs::is_regular_file(p)))
            throw runtime_error("Expected a regular output file");
#ifdef _WIN32
        wchar_t file[MAX_PATH];
        if(!GetTempFileNameW(p.parent_path().c_str(),L"win",0,file))
            throw runtime_error("Could not create temporary window output");
        temp=file;
#else
        string path=(p.parent_path()/".window-XXXXXXXX").string();
        int fd=mkstemp(path.data());
        if(fd<0)throw runtime_error(strerror(errno));
        close(fd);
        temp=path;
#endif
    }
    void save(){fs::rename(temp,target);temp.clear();}
    ~Destination(){error_code ignored;if(!temp.empty())fs::remove(temp,ignored);}
};
string lower(string s){for(auto& c:s)c=char(tolower((unsigned char)c));return s;}
Args source(const fs::path& name,string vf,int frames,bool loop){
    Args a;
    if(loop)a.insert(a.end(),{"-stream_loop","-1"});
    a.insert(a.end(),{"-threads","3","-protocol_whitelist","file,pipe",
        "-i",name.u8string(),"-an","-sn","-dn","-vf",vf,"-frames:v",to_string(frames),
        "-pix_fmt","rgb24","-f","rawvideo","pipe:1"});
    return a;
}
struct Framing {float zoom=1,x=0,y=0;};
string framing(fs::path bg,Gate g,bool still,Framing view){
    // Crop to fill. Place the existing subjects in the glass instead of behind
    // a mullion or the armchair. Unknown images and clips are centre framed.
    string s=lower(bg.stem().u8string());
    int anchor=-1;
    if(s=="rose")anchor=g.cabin?383:478;
    else if(s=="aurora")anchor=g.cabin?407:464;
    else if(s=="dawn")anchor=g.cabin?29:17;
    else if(s=="peaks")anchor=g.cabin?297:373;
    string dims=to_string(g.w)+":"+to_string(g.h);
    string fps=still?"":"fps=24,";
    string x=anchor<0?"(iw-ow)/2":to_string(anchor);
    if(view.zoom!=1||view.x||view.y){
        // Crop from the native source before scaling to keep the detail in
        // close-ups. One gate pixel spans "unit" source pixels at 1x.
        string unit="min(iw/"+to_string(g.w)+",ih/"+to_string(g.h)+")";
        auto size=[&](int n){return "max(1,"+unit+"*"+to_string(n/view.zoom)+")";};
        // Zoom around the existing hand-picked center. Pan from there to
        // either edge, including the areas hidden by the original crop.
        if(anchor>=0){
            string width=to_string(g.w)+"*"+unit;
            x="min("+x+"*"+unit+",iw-"+width+")+("+width+"-ow)/2";
        }
        x="("+x+")*"+to_string(1-abs(view.x))+"+(iw-ow)*"+to_string(max(0.f,-view.x));
        return fps+"crop=w='"+size(g.w)+"':h='"+size(g.h)+"':x='"+x+
            "':y='(ih-oh)*"+to_string(.5f*(1-view.y))+"':exact=1,scale="+dims+":flags=lanczos,setsar=1";
    }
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
