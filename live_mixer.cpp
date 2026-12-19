// A single persistent libavfilter graph for one playback session.
#include <cstdint>
extern "C" {
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libavutil/channel_layout.h>
#include <libavutil/frame.h>
}
#include <array>
#include <charconv>
#include <cstdio>
#include <cstring>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace {
constexpr int rate = 48000, block = 480, channels = 2;
constexpr int bands = 7, steps = 8, per_block = 4;
constexpr int frequency[bands] = {80, 200, 500, 1250, 3150, 8000, 14000};

void check(int status, const char* operation) {
    if (status >= 0) return;
    char reason[AV_ERROR_MAX_STRING_SIZE];
    av_strerror(status, reason, sizeof reason);
    throw std::runtime_error(std::string(operation) + ": " + reason);
}

// Use a decimal point even if Qt has switched the process locale.
std::string number(double value) {
    char text[48];
    auto result = std::to_chars(text, text + sizeof text, value, std::chars_format::general);
    return {text, result.ptr};
}

struct Band {
    AVFilterContext* filter;
    double current, target;
    int remaining = 0;

    void advance() {
        if (!remaining) return;
        current = remaining == 1 ? target : current + (target - current) / remaining;
        --remaining;
        check(avfilter_process_command(filter, "gain", number(current).c_str(), nullptr, 0, 0),
              "Adjust EQ");
    }
};

struct Source {
    AVFilterContext* input;
    std::array<Band, bands> eq;
    float level = 1;
    float target = 1;
};

struct Mixer {
    AVFilterGraph* graph = avfilter_graph_alloc();
    AVFrame* frame = av_frame_alloc();
    AVFilterContext* sink = nullptr;
    std::vector<Source> sources;
    int64_t pts = 0;

    ~Mixer() {
        av_frame_free(&frame);
        avfilter_graph_free(&graph);
    }

    AVFilterContext* add(const char* name, const std::string& options = {},
                         AVFilterContext* previous = nullptr) {
        const auto* filter = avfilter_get_by_name(name);
        if (!filter) throw std::runtime_error(std::string("Missing FFmpeg filter: ") + name);
        AVFilterContext* ctx = nullptr;
        check(avfilter_graph_create_filter(&ctx, filter, nullptr, options.c_str(), nullptr, graph), name);
        if (previous) check(avfilter_link(previous, 0, ctx, 0), name);
        return ctx;
    }

    void setup(int count, const double* gains, const int64_t* bounds) {
        if (!graph || !frame) throw std::bad_alloc();
        graph->nb_threads = 1;
        auto* sum = add("amix", "normalize=0:duration=first:inputs=" + std::to_string(count));
        sources.resize(count);
        for (int i = 0; i < count; ++i) {
            auto& source = sources[i];
            auto* previous = source.input = add("abuffer",
                "sample_rate=48000:channel_layout=stereo:sample_fmt=flt:time_base=1/48000");
            if (bounds && bounds[2*i] > 0)
                previous = add("afade", "t=in:ns=1:ss=" + std::to_string(bounds[2*i]-1), previous);
            // Same widths and precision as equalizer.filters. Keep flat bands in the
            // graph so enabling or bypassing EQ never interrupts the audio stream.
            for (int j = 0; j < bands; ++j) {
                const char* name = j == 0 ? "bass" : j == bands-1 ? "treble" : "equalizer";
                const char* width = j == 0 || j == bands-1 ? "0.7071" : "1.1";
                double gain = *gains++;
                previous = add(name, "f=" + std::to_string(frequency[j]) + ":t=q:w=" +
                               width + ":g=" + number(gain) + ":r=f64", previous);
                source.eq[j] = {previous, gain, gain};
            }
            ++gains; // The preamp follows the seven EQ gains. Apply it at playback.
            // A one-sample fade is a hard gate. Unlike atrim it keeps forwarding
            // silent frames so amix cannot stop or lose sync at a clip boundary.
            if (bounds) {
                int64_t end = bounds[2*i+1];
                previous = end ? add("afade", "t=out:ns=1:ss=" + std::to_string(end-1), previous)
                               : add("volume", "0", previous);
            }
            check(avfilter_link(previous, 0, sum, i), "Connect source");
        }
        auto* limiter = add("alimiter", "limit=0.96:level=0:latency=1", sum);
        auto* pcm = add("aformat", "sample_fmts=s16:channel_layouts=stereo:sample_rates=48000", limiter);
        sink = add("abuffersink", {}, pcm);
        check(avfilter_graph_config(graph, nullptr), "Configure live mixer");
    }

    void feed(Source& source, const char* data, int count, float target) {
        frame->format = AV_SAMPLE_FMT_FLT;
        frame->ch_layout = AV_CHANNEL_LAYOUT_STEREO;
        frame->sample_rate = rate;
        frame->nb_samples = count;
        frame->pts = pts;
        check(av_frame_get_buffer(frame, 0), "Allocate audio");
        // The graph owns its samples. No references into a Python buffer survive this call.
        std::memcpy(frame->data[0], data, count * channels * sizeof(float));
        if (source.level != 1 || target != 1) {
            auto* values = reinterpret_cast<float*>(frame->data[0]);
            float step = (target - source.level) / float(count);
            for (int n = 0; n < count; ++n) {
                float level = source.level + step * float(n + 1);
                values[2*n] *= level;
                values[2*n+1] *= level;
            }
        }
        source.level = target;
        check(av_buffersrc_add_frame(source.input, frame), "Feed audio");
    }

    int drain(char* output, int capacity) {
        int bytes = 0;
        for (;;) {
            int status = av_buffersink_get_frame(sink, frame);
            if (status == AVERROR(EAGAIN) || status == AVERROR_EOF) return bytes;
            check(status, "Read audio");
            int size = frame->nb_samples * channels * sizeof(int16_t);
            if (size > capacity - bytes) throw std::runtime_error("Unexpected live mixer output size");
            std::memcpy(output + bytes, frame->data[0], size);
            bytes += size;
            av_frame_unref(frame);
        }
    }

    int process(const char* input, const double* gains, int solo, char* output, int capacity) {
        if (!input) {
            for (auto& source : sources) check(av_buffersrc_close(source.input, pts, 0), "Flush audio");
            return drain(output, capacity);
        }
        // Subdivide only while changing EQ. Eight small updates span 20 ms.
        int chunk = block;
        for (int i = 0; i < int(sources.size()); ++i) {
            auto& source = sources[i];
            for (auto& band : source.eq) {
                if (*gains != band.target) {
                    band.target = *gains;
                    band.remaining = steps;
                }
                ++gains;
                if (band.remaining) chunk = block / per_block;
            }
            source.target = solo == -2 || solo == i ? float(*gains) : 0.f;
            ++gains;
            if (!pts) source.level = source.target;
        }
        int bytes = 0;
        for (int offset = 0; offset < block; offset += chunk) {
            for (int i = 0; i < int(sources.size()); ++i) {
                auto& source = sources[i];
                for (auto& band : source.eq) band.advance();
                const char* data = input + (i * block + offset) * channels * sizeof(float);
                // Solo and preamp changes ramp over 10 ms, even during EQ edits.
                float end = offset + chunk == block ? source.target :
                    source.level + (source.target - source.level) * float(chunk) / float(block - offset);
                feed(source, data, chunk, end);
            }
            pts += chunk;
            bytes += drain(output + bytes, capacity - bytes);
        }
        return bytes;
    }
};
} // namespace

extern "C" Mixer* ember_mix_open(int count, const double* gains, const int64_t* bounds, char* error) noexcept {
    try {
        auto mixer = std::make_unique<Mixer>();
        mixer->setup(count, gains, bounds);
        return mixer.release();
    } catch (const std::exception& ex) {
        std::snprintf(error, 512, "%s", ex.what());
        return nullptr;
    }
}

extern "C" int ember_mix_process(Mixer* mixer, const char* input, const double* gains, int solo,
                                  char* output, int capacity, char* error) noexcept {
    try {
        return mixer->process(input, gains, solo, output, capacity);
    } catch (const std::exception& ex) {
        std::snprintf(error, 512, "%s", ex.what());
        return -1;
    }
}

extern "C" void ember_mix_close(Mixer* mixer) noexcept {
    delete mixer;
}
