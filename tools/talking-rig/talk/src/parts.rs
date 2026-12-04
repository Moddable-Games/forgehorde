//! A rig's parts, and lights that speak.
//!
//! `parts` lists every node (id, name, kind, texture, z order, parent) so a tool can find a part
//! by name, such as the face, instead of guessing texture ids.
//!
//! `light` gives a face whose mouth is not a human mouth (a mask's LED grille, a visor bar, a
//! speaker, a beak) something to speak with. Each overlay is a copy of a base part (the face):
//! the same mesh and the same deform bindings, so it turns and tilts with the head, drawing its
//! own picture on top of the base. Its opacity follows a new param (0 = hidden, 1 = shown), and
//! visemes set those params (`catchlight-cli viseme set`), so the player's lip sync and our clips
//! light the overlays the way they would open a mouth.
use catchlight_core::formats::clm::{TextureAlpha, TextureEncoding};
use catchlight_core::{
    BindingKey, BindingTarget, Model, ModelNodeKind, ModelParam, ModelTexture, Name, NodeId,
    ParamId, ScalarTarget, SeededHex,
};
use serde_json::{Value, json};
use std::error::Error;

fn kind_name(kind: &ModelNodeKind) -> &'static str {
    match kind {
        ModelNodeKind::Group => "group",
        ModelNodeKind::Part(_) => "part",
        ModelNodeKind::Composite(_) => "composite",
        ModelNodeKind::MeshGroup(_) => "mesh group",
        ModelNodeKind::MotionResponse(_) => "motion response",
    }
}

/// Every node in drawing-tree order, as JSON.
pub fn parts(input: &str) -> Result<Value, Box<dyn Error>> {
    let model = Model::from_clm_bytes(&std::fs::read(input)?)?;
    let nodes: Vec<Value> = model
        .nodes_in_order()
        .iter()
        .filter_map(|id| {
            let node = model.node(id)?;
            let texture = match &node.kind {
                ModelNodeKind::Part(p) => p.albedo().map(|t| t.as_str().to_owned()),
                _ => None,
            };
            Some(json!({
                "id": id.as_str(),
                "name": node.properties.name.as_str(),
                "kind": kind_name(&node.kind),
                "texture": texture,
                "z": node.properties.z_order,
                "parent": node.parent().map(|p| p.as_str().to_owned()),
            }))
        })
        .collect();
    Ok(json!({ "nodes": nodes }))
}

/// Adds the lights in `spec` (JSON: {"base"?: node id, "lights": [{"base"?, "param"?, "name", "image", "keys"?}]};
/// a light's own base wins over the spec's; a light without a param is always shown)
/// over the base part and writes the model to `output`; prints what it added.
pub fn light(input: &str, spec: &str, output: &str) -> Result<Value, Box<dyn Error>> {
    let mut model = Model::from_clm_bytes(&std::fs::read(input)?)?;
    let spec: Value = serde_json::from_str(&std::fs::read_to_string(spec)?)?;
    let mut hex = SeededHex::new(0x5eec);
    let mut added = Vec::new();
    let mut placed: std::collections::HashMap<String, usize> = Default::default();
    for light in spec["lights"].as_array().ok_or("spec needs lights")? {
        // each light lies over its own base part (the face, or the scarf a mask is drawn on)
        let base_name = light["base"].as_str().or(spec["base"].as_str()).ok_or("a light needs a base node id")?;
        let base = NodeId::new(base_name)?;
        let parent = model
            .node(&base)
            .ok_or_else(|| format!("no node {:?}", base.as_str()))?
            .parent()
            .cloned()
            .ok_or("the base part has no parent")?;
        let image = std::fs::read(light["image"].as_str().ok_or("a light needs an image")?)?;

        // A copy of the base: its mesh and deform bindings, so it moves with the part.
        let copy = model.duplicate_subtree(&base, &mut hex)?;
        let texture = ModelTexture {
            encoding: TextureEncoding::Png,
            alpha: TextureAlpha::Straight,
            data: image.into(),
        };
        model.add_texture(&copy, texture, &mut hex)?;
        // Drawn just after the base (and after the lights before it on that base).
        let siblings = model.node(&parent).map(|p| p.children().to_vec()).unwrap_or_default();
        let at = siblings.iter().position(|n| n == &base).ok_or("base not under its parent")?;
        let n = placed.entry(base_name.to_owned()).or_insert(0);
        model.reorder(&copy, at + 1 + *n)?;
        *n += 1;

        // No param: always shown (a picture restoring what the layers lost).
        let Some(param_name) = light["param"].as_str() else {
            added.push(json!({ "node": copy.as_str(), "base": base_name, "param": null }));
            continue;
        };
        let param = ParamId::new(param_name)?;
        let name = Name::new(light["name"].as_str().unwrap_or(param.as_str()))?;
        if model.param(&param).is_none() {
            model.add_param_with_id(param.clone(), ModelParam::new(name, 0.0, 1.0, 0.0))?;
        }
        // Opacity at param values: [[param value, opacity], ...]; by default hidden at 0, shown at 1.
        // A closed-eye picture follows the rig's own eye_left_open the other way: [[0, 1], [1, 0]].
        let keys: Vec<(f32, f32)> = match light["keys"].as_array() {
            Some(list) => list
                .iter()
                .map(|k| (k[0].as_f64().unwrap_or(0.0) as f32, k[1].as_f64().unwrap_or(0.0) as f32))
                .collect(),
            None => vec![(0.0, 0.0), (1.0, 1.0)],
        };
        let key = BindingKey::new(param.clone(), copy.clone(), BindingTarget::Scalar(ScalarTarget::Opacity));
        model.add_binding_with_positions(&key, vec![keys.iter().map(|k| k.0).collect()])?;
        for (cell, (_, opacity)) in keys.iter().enumerate() {
            model.set_binding_key(&key, [cell as u32, 0], *opacity)?;
        }
        added.push(json!({ "node": copy.as_str(), "base": base_name, "param": param.as_str() }));
    }
    std::fs::write(output, model.to_clm_bytes()?)?;
    Ok(json!({ "lights": added }))
}

/// Saves one texture's stored image (PNG or TGA bytes, as kept in the model) to `output`.
pub fn texture(input: &str, id: &str, output: &str) -> Result<(), Box<dyn Error>> {
    let model = Model::from_clm_bytes(&std::fs::read(input)?)?;
    let id = catchlight_core::TexId::new(id)?;
    let texture = model.texture(&id).ok_or_else(|| format!("no texture {:?}", id.as_str()))?;
    std::fs::write(output, &texture.data[..])?;
    Ok(())
}

/// One part's mesh as JSON: vertices and uvs (flat [x, y, ...]), origin, its own transform and
/// those of its parents (innermost first), and its texture's size: enough to work out where a
/// texture pixel lands on the picture.
pub fn mesh(input: &str, id: &str) -> Result<Value, Box<dyn Error>> {
    let model = Model::from_clm_bytes(&std::fs::read(input)?)?;
    let node_id = NodeId::new(id)?;
    let node = model.node(&node_id).ok_or_else(|| format!("no node {id:?}"))?;
    let mesh = node.mesh().ok_or("that node has no mesh")?;
    let mut chain = Vec::new();
    let mut at = Some(node_id.clone());
    while let Some(n) = at {
        let nd = model.node(&n).ok_or("broken parent chain")?;
        chain.push(json!({ "id": n.as_str(), "transform": format!("{:?}", nd.properties.transform) }));
        at = nd.parent().cloned();
    }
    let size = match &node.kind {
        // a PNG's width and height sit at bytes 16-24 of its header
        ModelNodeKind::Part(p) => p.albedo().and_then(|t| model.texture(t)).and_then(|t| {
            let d = &t.data[..];
            (d.len() > 24 && &d[1..4] == b"PNG").then(|| {
                [u32::from_be_bytes([d[16], d[17], d[18], d[19]]), u32::from_be_bytes([d[20], d[21], d[22], d[23]])]
            })
        }),
        _ => None,
    };
    Ok(json!({ "verts": mesh.verts, "uvs": mesh.uvs, "origin": mesh.origin, "chain": chain, "texture_size": size }))
}
