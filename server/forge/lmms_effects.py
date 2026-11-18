"""Track effects shared by the Audio editor and LMMS.

An effect in a song: {"id", "type", "on", "wet", "params": {...}, "lmms"?: {"xml", "params0", "label"}}
  - LMMS built-ins keep LMMS's own name and settings (type "reverbsc" has size, color,
    input_gain, output_gain exactly as LMMS saves them), so they go both ways unchanged.
    js/audio/effects.js plays them in the browser.
  - chorus, compressor, distortion are the editor's own (LMMS 1.2 has no plain
    equivalent); LADSPA plugins LMMS projects use are approximated by them or by a
    built-in (approx: true), and keep their original XML so LMMS gets its own plugin back
    for as long as their settings are not changed here.
  - type "lmms" is a plugin the editor cannot play (a vocoder, a rotary speaker): kept
    for LMMS, silent in the browser, shown as such.
`wet` is LMMS's wet/dry knob (-1..1): out = dry * (1 - wet) + effect * wet.
New LADSPA mappings go in LADSPA below; new built-ins in BUILTIN (and effects.js).
"""
import copy
import xml.etree.ElementTree as ET

# type -> (LMMS plugin name, controls element, {setting: default})  (LMMS 1.2 source)
BUILTIN = {
    "reverbsc": ("reverbsc", "ReverbSCControls", {"input_gain": 0.0, "size": 0.89, "color": 10000.0, "output_gain": 0.0}),
    "delay": ("delay", "Delay", {"DelayTimeSamples": 0.5, "FeebackAmount": 0.0, "LfoFrequency": 2.0, "LfoAmount": 0.0, "OutGain": 0.0}),
    "flanger": ("flanger", "Flanger", {"DelayTimeSamples": 0.001, "LfoFrequency": 0.25, "LfoAmount": 0.0, "Feedback": 0.0,
                                       "WhiteNoise": 0.0, "Invert": 0.0}),
    "amplifier": ("amplifier", "AmplifierControls", {"volume": 100.0, "pan": 0.0, "left": 100.0, "right": 100.0}),
    "bassbooster": ("bassbooster", "bassboostercontrols", {"freq": 100.0, "gain": 1.0, "ratio": 2.0}),
    "dualfilter": ("dualfilter", "DualFilterControls", {"enabled1": 1.0, "filter1": 0.0, "cut1": 7000.0, "res1": 0.5, "gain1": 100.0,
                                                         "mix": 0.0, "enabled2": 0.0, "filter2": 0.0, "cut2": 7000.0, "res2": 0.5, "gain2": 100.0}),
    "eq": ("eq", "Eq", {"Inputgain": 0.0, "Outputgain": 0.0, "Lowshelfgain": 0.0, "LowShelffreq": 80.0, "Lowshelfactive": 0.0,
                        "Peak1gain": 0.0, "Peak1freq": 120.0, "Peak1bw": 0.3, "Peak1active": 0.0,
                        "Peak2gain": 0.0, "Peak2freq": 250.0, "Peak2bw": 0.3, "Peak2active": 0.0,
                        "Peak3gain": 0.0, "Peak3freq": 2000.0, "Peak3bw": 0.3, "Peak3active": 0.0,
                        "Peak4gain": 0.0, "Peak4freq": 4000.0, "Peak4bw": 0.3, "Peak4active": 0.0,
                        "HighShelfgain": 0.0, "Highshelffreq": 12000.0, "Highshelfactive": 0.0,
                        "HPfreq": 31.0, "HPactive": 0.0, "LPfreq": 18000.0, "LPactive": 0.0}),
}
OWN = {
    "chorus": {"rate": 0.8, "depth": 0.003, "delay": 0.015, "voices": 3.0},
    "compressor": {"threshold": -18.0, "ratio": 4.0, "attack": 0.01, "release": 0.2, "makeup": 3.0},
    "distortion": {"drive": 4.0, "tone": 6000.0},
}
PLUGIN_TO_TYPE = {v[0]: k for k, v in BUILTIN.items()}

# LADSPA (file, plugin) -> (our type, extra params): approximations, original kept for LMMS
LADSPA = {
    ("cmt", "canyon_delay"): ("delay", {"DelayTimeSamples": 0.3, "FeebackAmount": 0.35}),
    ("tap_echo.so", "tap_stereo_echo"): ("delay", {"DelayTimeSamples": 0.25, "FeebackAmount": 0.3}),
    ("calf", "VintageDelay"): ("delay", {"DelayTimeSamples": 0.3, "FeebackAmount": 0.4}),
    ("revdelay_1605", "revdelay"): ("delay", {"DelayTimeSamples": 0.4, "FeebackAmount": 0.3}),
    ("calf", "Reverb"): ("reverbsc", {"size": 0.85}),
    ("caps", "Plate2x2"): ("reverbsc", {"size": 0.8, "color": 8000.0}),
    ("caps.so", "Plate2x2"): ("reverbsc", {"size": 0.8, "color": 8000.0}),
    ("cmt", "freeverb3"): ("reverbsc", {"size": 0.85}),
    ("tap_reverb", "tap_reverb"): ("reverbsc", {"size": 0.88}),
    ("multivoice_chorus_1201", "multivoiceChorus"): ("chorus", {}),
    ("calf", "MultiChorus"): ("chorus", {}),
    ("caps", "ChorusI"): ("chorus", {"voices": 1.0}),
    ("caps", "ChorusII"): ("chorus", {"voices": 2.0}),
    ("dj_flanger_1438", "djFlanger"): ("flanger", {"DelayTimeSamples": 0.003, "LfoFrequency": 0.5, "LfoAmount": 0.002, "Feedback": 0.4}),
    ("flanger_1191", "flanger"): ("flanger", {"DelayTimeSamples": 0.003, "LfoFrequency": 0.3, "LfoAmount": 0.002, "Feedback": 0.4}),
    ("retro_flange_1208", "retroFlange"): ("flanger", {"DelayTimeSamples": 0.002, "LfoFrequency": 0.5, "LfoAmount": 0.0015, "Feedback": 0.3}),
    ("giant_flange_1437", "giantFlange"): ("flanger", {"DelayTimeSamples": 0.01, "LfoFrequency": 0.1, "LfoAmount": 0.0025, "Feedback": 0.5}),
    ("satan_maximiser_1408", "satanMaximiser"): ("compressor", {"threshold": -12.0, "ratio": 10.0, "makeup": 6.0}),
    ("dyson_compress_1403", "dysonCompress"): ("compressor", {}),
    ("caps", "Eq"): ("eq", {}),
    ("caps", "Eq2x2"): ("eq", {}),
    ("butterworth_1902", "butthigh_iir"): ("dualfilter", {"filter1": 1.0, "cut1": 200.0}),
}


def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _setting(controls, name, default):
    """An LMMS setting: an attribute, or a child element with value= (automated or log scale)."""
    if controls is None:
        return default
    if name in controls.attrib:
        return _num(controls.get(name), default)
    child = controls.find(name)
    return _num(child.get("value"), default) if child is not None else default


def from_lmms(effect_el, uid):
    """One <effect> element as a song effect."""
    name = effect_el.get("name")
    base = {"id": uid(), "on": effect_el.get("on", "1") == "1", "wet": round(_num(effect_el.get("wet"), 1.0), 4)}
    raw = ET.tostring(effect_el, encoding="unicode")
    if name in PLUGIN_TO_TYPE:
        typ = PLUGIN_TO_TYPE[name]
        _, tag, defaults = BUILTIN[typ]
        controls = effect_el.find(tag)
        params = {k: round(_setting(controls, k, d), 6) for k, d in defaults.items()}
        return base | {"type": typ, "params": params, "lmms": {"xml": raw, "params0": dict(params), "label": name}}
    if name == "ladspaeffect":
        key = {a.get("name"): a.get("value") for a in effect_el.findall("key/attribute")}
        file, plugin = key.get("file", "?"), key.get("plugin", "?")
        label = f"{file} {plugin}"
        hit = LADSPA.get((file, plugin))
        if hit:
            typ, extra = hit
            params = {**(BUILTIN[typ][2] if typ in BUILTIN else OWN[typ]), **extra}
            return base | {"type": typ, "params": params, "approx": True,
                           "lmms": {"xml": raw, "params0": dict(params), "label": label}}
        return base | {"type": "lmms", "params": {}, "lmms": {"xml": raw, "params0": {}, "label": label}}
    return base | {"type": "lmms", "params": {}, "lmms": {"xml": raw, "params0": {}, "label": name or "effect"}}


def chain_from_lmms(fxchain):
    """(effects, chain on) from an <fxchain> (None: no effects)."""
    import uuid
    if fxchain is None:
        return [], True
    uid = lambda: uuid.uuid4().hex[:8]   # noqa: E731
    return [from_lmms(e, uid) for e in fxchain.findall("effect")], fxchain.get("enabled", "1") == "1"


def _changed(fx):
    p0 = (fx.get("lmms") or {}).get("params0")
    if p0 is None:
        return True
    p = fx.get("params") or {}
    return any(abs(_num(p.get(k)) - _num(v)) > 1e-6 for k, v in p0.items()) or set(p) != set(p0)


def to_lmms(fx, warnings, track_name):
    """One song effect as an <effect> element, or None (with a warning) when LMMS 1.2 has no
    way to play it."""
    raw = (fx.get("lmms") or {}).get("xml")
    if raw and not _changed(fx):
        el = ET.fromstring(raw)
    elif fx["type"] in BUILTIN:
        plugin, tag, defaults = BUILTIN[fx["type"]]
        el = ET.Element("effect", {"name": plugin, "autoquit": "1", "autoquit_numerator": "4", "autoquit_denominator": "4",
                                   "autoquit_syncmode": "0", "gate": "0"})
        if raw:   # changed here: keep any automated knobs' ids (they are child elements)
            old = ET.fromstring(raw).find(tag)
        else:
            old = None
        controls = ET.SubElement(el, tag)
        for k, d in defaults.items():
            v = _num((fx.get("params") or {}).get(k), d)
            child = old.find(k) if old is not None else None
            if child is not None:
                c = copy.deepcopy(child)
                c.set("value", _fmt(v))
                controls.append(c)
            else:
                controls.set(k, _fmt(v))
        ET.SubElement(el, "key")
    elif raw:
        warnings.append(f"{track_name}: changes to {fx['lmms'].get('label')} only play in this editor; LMMS keeps its own settings")
        el = ET.fromstring(raw)
    else:
        warnings.append(f"{track_name}: the {fx['type']} effect has no LMMS 1.2 equivalent and is left out of the project")
        return None
    el.set("on", "1" if fx.get("on", True) else "0")
    el.set("wet", _fmt(_num(fx.get("wet"), 1.0)))
    return el


def chain_to_lmms(effects, on, warnings, track_name):
    fx = ET.Element("fxchain", {"enabled": "1" if on else "0"})
    for e in effects or []:
        el = to_lmms(e, warnings, track_name)
        if el is not None:
            fx.append(el)
    fx.set("numofeffects", str(len(fx)))
    return fx


def _fmt(v):
    return f"{v:.6g}"
