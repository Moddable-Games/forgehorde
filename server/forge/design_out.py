"""Every output of a design in one place, for the REST routes and MCP: the file itself
(download) or a finished Gallery job (keep), with notes on anything that will differ."""
from . import curation, design_psd, design_render, design_svg, designs, licences, renders

FORMATS = {
    "png": ("PNG picture", "image/png", "png"),
    "jpeg": ("JPEG picture", "image/jpeg", "jpg"),
    "webp": ("WebP picture", "image/webp", "webp"),
    "pdf": ("PDF (screen colours, vectors and text kept)", "application/pdf", "pdf"),
    "print": ("Print PDF (PDF/X-4, CMYK, bleed and crop marks)", "application/pdf", "pdf"),
    "svg": ("SVG (one page)", "image/svg+xml", "svg"),
    "psd": ("Photoshop PSD (one page, layers kept)", "image/vnd.adobe.photoshop", "psd"),
}


def export(doc, fmt, page=None, scale=None, dpi=None, marks=True, all_pages=False):
    """(bytes, file name, media type, notes). scale: pixels per point for pictures (screen
    pages default 1, print pages dpi / 72 with dpi default 300)."""
    if fmt not in FORMATS:
        raise ValueError(f"format is one of {', '.join(FORMATS)}")
    pg = designs.page_of(doc, page)
    stem = renders.stem(doc.get("name"), "design")
    if len(doc["pages"]) > 1 and not all_pages:
        stem += "-" + renders.stem(pg.get("name"), "page")
    notes = []
    if fmt in ("png", "jpeg", "webp"):
        k = float(scale) if scale else (float(dpi or 300) / 72 if pg.get("print") else 1.0)
        data = design_render.raster(pg, k, fmt, bleed=False)
    elif fmt == "pdf":
        data = design_render.pdf(doc, None if all_pages else [pg["id"]])
    elif fmt == "print":
        if not any(p.get("print") for p in ([pg] if not all_pages else doc["pages"])):
            notes.append("a screen page has no bleed: set it as a print page for bleed and crop marks")
        data = design_render.print_pdf(doc, None if all_pages else [pg["id"]], marks=marks)
        stem += "-print"
    elif fmt == "svg":
        text, notes = design_svg.svg(doc, pg["id"])
        data = text.encode()
    else:
        data, notes = design_psd.psd(doc, pg["id"], dpi)
    return data, f"{stem}.{FORMATS[fmt][2]}", FORMATS[fmt][1], notes + licence_notes(doc)


def licence_notes(doc):
    """Notes on pictures made with non-commercial models (licences.py): those whose terms let
    the pictures be used commercially, and those to check. A design marked for commercial use
    ("commercial": true) gets a warning first when any picture needs checking."""
    found = licences.report(designs.sources(doc))
    lines = []
    for outputs, note in (("check", "check the licence before commercial use"),
                          ("allowed", "pictures usable commercially by the model's terms")):
        group = [f for f in found if f["outputs"] == outputs]
        if group:
            n = len({f["source"] for f in group})
            lines.append(f"{n} picture{'s' if n > 1 else ''} from non-commercial models, {note}: "
                         + "; ".join(sorted({f["why"] for f in group})))
    if doc.get("commercial") and any(f["outputs"] == "check" for f in found):
        lines.insert(0, "WARNING: this design is marked for commercial use; check the licence of the pictures below")
    return lines


def keep(doc, fmt, who, page=None, scale=None, dpi=None, marks=True, all_pages=False):
    """The export kept in the Gallery as a finished job (in the design's set as its collection,
    else Designs; titled, described and tagged from the design): pictures as
    themselves; PDF, SVG and PSD with a PNG of the page beside them to see in the Gallery."""
    data, name, _, notes = export(doc, fmt, page, scale, dpi, marks, all_pages)
    pg = designs.page_of(doc, page)
    inputs = {"design": doc["id"], "rev": doc.get("rev"), "page": pg["id"], "format": fmt}
    result = inputs | {"sources": designs.sources(doc), "notes": notes,
                       "licences": licences.report(designs.sources(doc))}   # provenance: what limits its use
    extra = None
    if fmt not in ("png", "jpeg", "webp"):
        preview = design_render.raster(pg, min(1.0, 1600 / max(float(pg["width"]), float(pg["height"]))) * (2 if pg.get("print") else 1))
        extra = {name: data}
        name, data = name.rsplit(".", 1)[0] + "-preview.png", preview
    out = renders.keep("design-editor", doc["name"], name, data, None, None, inputs, result, who,
                       doc.get("set") or "Designs", extra)
    # the design's words go with it, so Curate starts filled in (still in the inbox)
    title = doc["name"] if len(doc.get("pages") or []) < 2 or all_pages else f"{doc['name']}, {pg.get('name') or 'page'}"
    for f in out["files"]:
        curation.update([{"job": out["job"], "file": f}], who, title=title,
                        description=doc.get("description") or "", tags=doc.get("tags") or [])
    return out | {"notes": notes}
