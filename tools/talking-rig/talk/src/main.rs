//! catchlight-talk bake <voice.f32> <sample rate> <fps> [fitted|formants]
//!     A mono voice (raw little-endian f32 samples) heard by Catchlight's own lip sync, one frame
//!     at a time; prints JSON {fps, seconds, latency, frames, level, visemes: {name: [weight per
//!     frame]}}. The weights trail the voice by `latency` seconds: a clip shows them that much
//!     earlier.
//! catchlight-talk write <in.clm> <clips.json> <out.clm>
//!     Adds the clips in clips.json (a JSON list in the shape `catchlight-cli extension get <clm>
//!     catchlight.animations` prints) to the model's `catchlight.animations`, replacing a clip of
//!     the same name. catchlight-cli's `extension set` refuses catchlight's own keys, so the
//!     official extension crate writes them.
//! catchlight-talk parts <in.clm>
//!     Every node (id, name, kind, texture, z order, parent) as JSON.
//! catchlight-talk light <in.clm> <spec.json> <out.clm>
//!     Lights that speak, for a face without a human mouth: see parts.rs.
//! catchlight-talk texture <in.clm> <tex id> <out>
//!     Saves one texture's stored image.
mod parts;

use catchlight_core::Model;
use catchlight_extension_animations::{Animations, Clip};
use catchlight_extension_expressions::{LipSync, ShapeReader};
use serde_json::{Map, Value, json};
use std::error::Error;

const USAGE: &str = "usage: catchlight-talk bake <voice.f32> <rate> <fps> [fitted|formants]\n       catchlight-talk write <in.clm> <clips.json> <out.clm>\n       catchlight-talk parts <in.clm>\n       catchlight-talk light <in.clm> <spec.json> <out.clm>\n       catchlight-talk texture <in.clm> <tex id> <out>\n       catchlight-talk mesh <in.clm> <node id>";

fn bake(path: &str, rate: u32, fps: f32, reader: ShapeReader) -> Result<Value, Box<dyn Error>> {
    let bytes = std::fs::read(path)?;
    let samples: Vec<f32> = bytes
        .chunks_exact(4)
        .map(|c| f32::from_le_bytes([c[0], c[1], c[2], c[3]]))
        .collect();
    let latency = LipSync::latency(rate);
    let step = rate as f32 / fps;
    // run on past the voice by the latency, so its last sounds still reach the mouth
    let frames = (samples.len() as f32 / step).ceil() as usize + (latency * fps).ceil() as usize + 2;
    let mut sync = LipSync::with_reader(rate, reader);
    let mut level = Vec::with_capacity(frames);
    let mut visemes: Map<String, Value> = Map::new();
    let mut weights: Vec<(String, Vec<f32>)> = Vec::new();
    for f in 0..frames {
        let (a, b) = ((f as f32 * step).round() as usize, ((f + 1) as f32 * step).round() as usize);
        let chunk: Vec<f32> = (a..b).map(|i| samples.get(i).copied().unwrap_or(0.0)).collect();
        sync.push(&chunk);
        level.push(sync.level());
        for (name, w) in sync.visemes() {
            match weights.iter_mut().find(|(n, _)| n == name) {
                Some((_, v)) => v.push(w),
                None => weights.push((name.to_string(), {
                    let mut v = vec![0.0; f];
                    v.push(w);
                    v
                })),
            }
        }
    }
    for (name, v) in weights {
        visemes.insert(name, json!(v));
    }
    Ok(json!({
        "fps": fps,
        "seconds": samples.len() as f32 / rate as f32,
        "latency": latency,
        "frames": frames,
        "level": level,
        "visemes": visemes,
    }))
}

fn write(input: &str, clips: &str, output: &str) -> Result<(), Box<dyn Error>> {
    let mut model = Model::from_clm_bytes(&std::fs::read(input)?)?;
    let clips: Vec<Clip> = serde_json::from_str(&std::fs::read_to_string(clips)?)?;
    let animations = model.extension_or_default::<Animations>()?;
    for clip in clips {
        let name = clip.name.clone();
        let replaced = animations.insert(clip).is_some();
        println!("{} clip {name:?}", if replaced { "replaced" } else { "added" });
    }
    std::fs::write(output, model.to_clm_bytes()?)?;
    Ok(())
}

fn main() -> Result<(), Box<dyn Error>> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        ["bake", path, rate, fps, rest @ ..] => {
            let reader = match rest.first().copied() {
                None | Some("fitted") => ShapeReader::Fitted,
                Some("formants") => ShapeReader::Formants,
                Some(other) => return Err(format!("unknown reader {other:?}").into()),
            };
            println!("{}", bake(path, rate.parse()?, fps.parse()?, reader)?);
            Ok(())
        }
        ["write", input, clips, output] => write(input, clips, output),
        ["parts", input] => {
            println!("{}", parts::parts(input)?);
            Ok(())
        }
        ["texture", input, id, output] => parts::texture(input, id, output),
        ["mesh", input, id] => {
            println!("{}", parts::mesh(input, id)?);
            Ok(())
        }
        ["light", input, spec, output] => {
            println!("{}", parts::light(input, spec, output)?);
            Ok(())
        }
        _ => Err(USAGE.into()),
    }
}
