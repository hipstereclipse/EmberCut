"""Compare the repeated AAC bitstream to PCM at ordinary and boundary frames."""
import subprocess as sp
from pathlib import Path
import numpy as np

here = Path(__file__).resolve().parent
n = 192 * 48000

def decode_pcm(path):
    data = sp.check_output([
        "ffmpeg", "-loglevel", "error",
        "-i", str(here / path), "-f", "f32le", "-",
    ])
    return np.frombuffer(data, "<f4").reshape(-1, 2)

def db(x):
    return 10 * np.log10(np.mean(x*x))

raw = decode_pcm("hearth.wav")
# Repeat packets first, then decode the joined stream. Restarting the decoder
# between cycles would clear the MDCT overlap buffer used by continuous AAC.
data = sp.check_output([
    "ffmpeg", "-loglevel", "error", "-stream_loop", "1",
    "-i", str(here / "hearth.m4a"), "-c:a", "copy", "-f", "adts", "-",
])
decoded = sp.check_output([
    "ffmpeg", "-loglevel", "error", "-f", "aac", "-i", "-", "-f", "f32le", "-",
], input=data)
aac = np.frombuffer(decoded, "<f4").reshape(-1, 2)
assert len(raw) == n and len(aac) == n*2
packets = sp.check_output([
    "ffprobe", "-v", "error", "-select_streams", "a", "-of", "csv=p=0",
    "-show_entries", "packet=pts,dts,duration", str(here / "hearth.m4a"),
]).splitlines()
assert len(packets) == 9000
for i, line in enumerate(packets):
    assert tuple(map(int, line.split(b','))) == (1024*i, 1024*i, 1024)

print("All 9,000 AAC packets are consecutive, beginning at zero.")
print("Repeated sample count", len(aac))
for r in [128, 1024, 48000, n//2]:
    segment = aac[n-r:n+r]
    expected = np.concatenate((raw[-r:], raw[:r]))
    snr = db(expected) - db(segment - expected)
    print(f"±{r} frames at join • PCM level {db(expected):.2f} dBFS • error {db(segment-expected):.2f} dBFS • SNR {snr:.2f} dB")
    assert snr > 24
print("Largest sample step at AAC join", np.abs(aac[n-1]-aac[n]).max())
print("PCM seam", raw[-1], raw[0])
print("AAC seam", aac[n-1], aac[n])
