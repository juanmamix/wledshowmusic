import json, sys
import numpy as np, librosa

y, sr = librosa.load("song.wav", sr=22050, mono=True)
dur = len(y) / sr
hop = 512
tempo, beats = librosa.beat.beat_track(y=y, sr=sr, hop_length=hop)
beat_t = librosa.frames_to_time(beats, sr=sr, hop_length=hop)

S = np.abs(librosa.stft(y, n_fft=2048, hop_length=hop))
f = librosa.fft_frequencies(sr=sr, n_fft=2048)
t = librosa.frames_to_time(np.arange(S.shape[1]), sr=sr, hop_length=hop)
bands = {"sub": (20, 60), "bass": (60, 250), "mid": (250, 2000), "high": (2000, 11000)}
E = {k: S[(f >= a) & (f < b)].sum(0) for k, (a, b) in bands.items()}
rms = librosa.feature.rms(y=y, hop_length=hop)[0]

# energy per second (normalized), to see structure
def per_sec(x):
    n = int(dur)
    out = [float(x[(t >= s) & (t < s + 1)].mean()) for s in range(n)]
    m = max(out)
    return [round(v / m, 2) for v in out]

# structural segmentation on chroma+mfcc
mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=hop, n_mfcc=13)
chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
feat = np.vstack([librosa.util.normalize(mfcc, axis=1), chroma])
sync = librosa.util.sync(feat, beats)
bounds = librosa.segment.agglomerative(sync, 12)
bound_t = [float(beat_t[min(b, len(beat_t) - 1)]) for b in bounds]

res = {
    "duration": dur, "tempo": float(np.atleast_1d(tempo)[0]), "n_beats": len(beat_t),
    "first_beats": [round(x, 2) for x in beat_t[:8]],
    "segments": [round(x, 1) for x in bound_t],
    "rms_per_sec": per_sec(rms),
    **{f"{k}_per_sec": per_sec(v) for k, v in E.items()},
}
json.dump(res, open("mix_analysis.json", "w"))
print("tempo", res["tempo"], "beats", res["n_beats"], "first", res["first_beats"])
print("segments", res["segments"])
for s in range(int(dur)):
    bar = lambda k: "#" * int(res[f"{k}_per_sec"][s] * 10)
    print(f"{s//60}:{s%60:02d} rms {res['rms_per_sec'][s]:.2f} sub {bar('sub'):10} bass {bar('bass'):10} mid {bar('mid'):10} hi {bar('high'):10}")
