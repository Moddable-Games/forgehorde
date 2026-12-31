"""A design page as a film: every layer becomes a clip of its own on its own track, in place, so
the Video editor's movement, keys, effects and exports (MP4, WebM, GIF) work on a design.

Layers are drawn once as pictures with room round them, so shadows and parts hanging over the
page's edge are still there when a layer slides in. They keep their blend mode. ISF effect layers
become effect clips and move by themselves. Each clip names the layer it came from ("layer") and
where it stood ("home"), so update() can bring in a changed design without losing the movement.
"""
import uuid

import numpy as np
import skia

from . import design_render, designs, films, licences, renders

LONGEST = 1920      # px: a larger page is drawn smaller (a film frame is at most this long)
SECONDS = 6


def _frame(page):
    """(width, height, scale x, scale y) of the film for a page: even numbers, for MP4."""
    w, h = float(page["width"]), float(page["height"])
    k = LONGEST / max(w, h) if page.get("print") else min(1.0, LONGEST / max(w, h))
    W, H = max(16, 2 * round(w * k / 2)), max(16, 2 * round(h * k / 2))
    return W, H, W / w, H / h


def _layer_picture(layer, frame):
    """(PNG bytes, x, y): the layer alone, cut to what it draws, and its centre in frame pixels
    from the frame's centre. None when it draws nothing."""
    W, H, kx, ky = frame
    mx, my = W // 2, H // 2   # room for what hangs over the edge
    surface = skia.Surface(W + 2 * mx, H + 2 * my)
    with surface as c:
        c.clear(skia.ColorTRANSPARENT)
        c.translate(mx, my)
        c.scale(kx, ky)
        design_render.draw_layer(c, layer | {"blend": "normal"})
    image = surface.makeImageSnapshot()
    alpha = image.toarray(colorType=skia.kRGBA_8888_ColorType)[..., 3]
    rows, cols = np.flatnonzero(alpha.any(axis=1)), np.flatnonzero(alpha.any(axis=0))
    if not len(rows):
        return None
    left, top, right, bottom = int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1
    cut = image.makeSubset(skia.IRect.MakeLTRB(left, top, right, bottom))
    return (bytes(cut.encodeToData(skia.kPNG, 100)),
            (left + right) / 2 - mx - W / 2, (top + bottom) / 2 - my - H / 2)


def _draw(doc, page, who):
    """The page's layers, drawn and kept as one Gallery job: (frame, [(layer, file, x, y)] bottom
    to top, job). An effect layer comes back without a picture."""
    frame = _frame(page)
    found, files = [], {}
    bg = page.get("background")
    layers = list(page.get("layers") or [])
    if isinstance(bg, dict) or (isinstance(bg, str) and len(bg) == 9):   # a gradient or see-through colour: a picture of its own
        layers.insert(0, {"id": "background", "type": "shape", "shape": "rect", "name": "Background", "fill": bg,
                          "x": 0, "y": 0, "w": page["width"], "h": page["height"]})
    for layer in layers:
        if layer.get("hidden"):
            continue
        if layer["type"] == "effect":
            found.append((layer, None, 0, 0))
            continue
        got = _layer_picture(layer, frame)
        if got:
            name = f"layer-{len(files) + 1:02d}.png"
            files[name] = got[0]
            found.append((layer, name, got[1], got[2]))
    if not found:
        raise ValueError("this page has no layers to animate")
    if len(found) > films.MAX_TRACKS:
        raise ValueError(f"{len(found)} layers, and a film holds {films.MAX_TRACKS} tracks: group some layers first")
    page_picture = design_render.raster(page, min(frame[2], frame[3]))
    sources = designs.sources(doc)
    kept = renders.keep("design-editor", f"{doc['name']}: layers for a film", "page.png", page_picture, None, None,
                        {"design": doc["id"], "rev": doc.get("rev"), "page": page["id"], "format": "film"},
                        {"design": doc["id"], "rev": doc.get("rev"), "page": page["id"], "sources": sources,
                         "items": ["page.png"],   # the layers are its parts in the Gallery
                         "licences": licences.report(sources)}, who, doc.get("set") or "Designs", files)
    return frame, found, kept["job"]


def _name(layer):
    words = layer.get("name") or layer.get("text") or layer.get("plugin", "").split("/")[-1] or layer["type"]
    return " ".join(str(words).split())[:60]


def _track(layer, file, x, y, job, seconds):
    clip = {"id": uuid.uuid4().hex[:8], "at": 0, "length": seconds, "layer": layer["id"]}
    if file is None:
        clip |= {"type": "effect", "plugin": layer["plugin"], "params": layer.get("params") or {}}
        at = {"x": 0, "y": 0, "scale": 1, "opacity": float(layer.get("opacity", 1)), "rotate": 0}
    else:
        clip |= {"type": "image", "src": f"job:{job}/{file}", "fit": "none", "home": [x, y]}
        if layer.get("blend", "normal") != "normal":
            clip["blend"] = layer["blend"]
        at = {"x": x, "y": y, "scale": 1, "opacity": 1, "rotate": 0}
    clip |= {"from": at, "to": dict(at), "ease": "linear"}
    return {"id": uuid.uuid4().hex[:8], "name": _name(layer), "kind": "visual", "hidden": False, "mute": False, "clips": [clip]}


def make(design_id, who, page=None, seconds=SECONDS):
    """A new film of a design's page. Returns the film."""
    doc = _design(design_id)
    pg = designs.page_of(doc, page)
    seconds = min(max(float(seconds or SECONDS), 0.5), 600)
    (W, H, _, _), found, job = _draw(doc, pg, who)
    bg = pg.get("background")
    title = doc["name"] if len(doc["pages"]) < 2 else f"{doc['name']}, {pg.get('name') or 'page'}"
    return films.save({"name": title[:80], "width": W, "height": H, "fps": 30, "length": seconds,
                       "background": bg[:7] if isinstance(bg, str) and len(bg) == 7 else "#000000",
                       "design": {"id": doc["id"], "page": pg["id"], "rev": doc.get("rev", 0)},
                       "tracks": [_track(*row, job, seconds) for row in reversed(found)]}, who)   # a film's top track is in front


def update(film_id, who, base_rev=None):
    """The design as it is now brought into the film made from it: changed layers are drawn again
    and moved as far as they moved in the design, on top of the film's own movement; new layers
    come in on their own track. Clips of layers no longer in the design stay. {film, notes}."""
    film = films.get(film_id)
    if not film:
        raise ValueError("no such film")
    if not film.get("design"):
        raise ValueError("this film was not made from a design")
    doc = _design(film["design"]["id"])
    pg = designs.page_of(doc, film["design"]["page"])
    (W, H, _, _), found, job = _draw(doc, pg, who)
    notes = []
    if (W, H) != (film["width"], film["height"]):
        notes.append(f"the page is now {W} x {H}; the film keeps its {film['width']} x {film['height']} frame")
    by_layer = {}
    for t in film["tracks"]:
        for c in t.get("clips") or []:
            if c.get("layer"):
                by_layer.setdefault(c["layer"], []).append(c)
    above = None   # the track the next new layer goes over: walking bottom to top
    for row in found:
        layer, file, x, y = row
        clips = by_layer.pop(layer["id"], None)
        if clips is None:
            track = _track(*row, job, film["length"])
            at = film["tracks"].index(above) if above in film["tracks"] else sum(t["kind"] == "visual" for t in film["tracks"])
            film["tracks"].insert(at, track)
            above = track
            notes.append(f"new: {_name(layer)}")
            continue
        for c in clips:
            if file is None:
                if not c.get("keys"):
                    c["plugin"], c["params"] = layer["plugin"], layer.get("params") or {}
                continue
            c["src"] = f"job:{job}/{file}"
            c.pop("blend", None)
            if layer.get("blend", "normal") != "normal":
                c["blend"] = layer["blend"]
            dx, dy = x - c["home"][0], y - c["home"][1]
            for q in (c["from"], c["to"], *(c.get("path") or [])):
                q["x"], q["y"] = q.get("x", 0) + dx, q.get("y", 0) + dy
            c["home"] = [x, y]
        above = next(t for t in film["tracks"] if clips[0] in t["clips"])
    if by_layer:
        notes.append(f"{len(by_layer)} layer{'s' if len(by_layer) > 1 else ''} no longer in the design, kept in the film")
    film["design"]["rev"] = doc.get("rev", 0)
    return {"film": films.save(film, who, base_rev), "notes": notes}


def _design(design_id):
    doc = designs.get(design_id)
    if not doc:
        raise ValueError("no such design")
    return doc
