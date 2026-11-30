"""Drums to notes for the To notes tool: Basic Pitch hears pitch, so a drum stem gets
its own pass. Each hit is found in the band its drum lives in (kick under 150 Hz,
snare body and crack 180 Hz to 4 kHz, hats over 6 kHz), so a kick and a hat on the
same beat are both kept. Hits become General MIDI drum notes (kick 36, snare 38,
closed hat 42) with velocity from the band's loudness, and one clean hit of each
drum (the loudest with the other bands quiet) is cut from the stem as a one-shot
sample, so the notes can be played with the track's own drums. The tempo comes
from librosa's beat tracker on the same stem.
"""
import numpy as np
import librosa
import soundfile as sf
from scipy.signal import butter, sosfiltfilt

SR = 44100
HOP = 256
DRUMS = {   # name: (GM pitch, band in Hz, one-shot length in s, min gap between hits in s)
    "kick": (36, (30, 150), 0.45, 0.09),
    "snare": (38, (180, 4000), 0.35, 0.09),
    "hat": (42, (6000, 16000), 0.12, 0.05),
}


def _band(y, lo, hi):
    sos = butter(4, [lo, min(hi, SR / 2 - 100)], btype="band", fs=SR, output="sos")
    return sosfiltfilt(sos, y)


def _hits(env, gap, sensitivity):
    """Peaks of a band's onset strength over its own adaptive threshold."""
    peaks = librosa.util.peak_pick(env, pre_max=3, post_max=3, pre_avg=12, post_avg=12,
                                   delta=sensitivity * float(env.max() or 1), wait=max(1, int(gap * SR / HOP)))
    return peaks


def transcribe(path, outdir, sensitivity=0.07):
    """notes (seconds) and the files written; tempo estimate in BPM."""
    stereo, sr = librosa.load(path, sr=SR, mono=False)
    y = librosa.to_mono(stereo) if stereo.ndim > 1 else stereo
    tempo = float(np.atleast_1d(librosa.beat.beat_track(y=y, sr=SR, hop_length=HOP)[0])[0])
    bands = {name: _band(y, *spec[1]) for name, spec in DRUMS.items()}
    rms = {name: librosa.feature.rms(y=b, frame_length=1024, hop_length=HOP)[0] for name, b in bands.items()}
    notes, files, cuts = [], [], {}
    for name, (pitch, _, cut_s, gap) in DRUMS.items():
        env = librosa.onset.onset_strength(y=bands[name], sr=SR, hop_length=HOP)
        peaks = _hits(env, gap, sensitivity)
        loud = rms[name]
        top = float(np.percentile(loud, 99.5) or 1)
        for f in peaks:
            level = float(loud[min(len(loud) - 1, f + 2)])
            if level < 0.08 * top:      # bleed from another drum, not a hit
                continue
            t = float(librosa.frames_to_time(f, sr=SR, hop_length=HOP))
            notes.append({"start": round(t, 3), "end": round(t + min(cut_s, 0.25), 3), "pitch": pitch,
                          "name": name, "velocity": round(min(1.0, 0.35 + 0.65 * level / top), 2)})
            # how alone this hit is: its band's level against the other bands' at the same moment
            others = max(float(rms[o][min(len(rms[o]) - 1, f + 2)]) / (float(np.percentile(rms[o], 99.5)) or 1)
                         for o in DRUMS if o != name)
            score = level / top - others
            if score > cuts.get(name, (None, -9))[1]:
                cuts[name] = (t, score)
    for name, (t, _) in cuts.items():
        cut_s = DRUMS[name][2]
        a = max(0, int((t - 0.005) * SR))
        b = min(stereo.shape[-1], a + int(cut_s * SR))
        clip = (stereo[..., a:b] if stereo.ndim > 1 else stereo[a:b]).copy()
        n = clip.shape[-1]
        fade = np.ones(n)
        k = min(n, int(0.04 * SR))
        fade[n - k:] = np.linspace(1, 0, k)       # fade the tail so the cut never clicks
        clip = clip * fade
        peak = float(np.abs(clip).max() or 1)
        sf.write(str(outdir / f"{name}.wav"), (clip / peak * 0.9).T, SR, subtype="PCM_16")
        files.append(f"{name}.wav")
    notes.sort(key=lambda n: (n["start"], n["pitch"]))
    return notes, files, round(tempo, 1)
