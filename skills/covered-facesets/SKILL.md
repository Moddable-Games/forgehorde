---
name: covered-facesets
description: "Making a faceset (12 dialogue expressions) for a character whose face must stay hidden or partly covered, such as a masked guard or a hero whose identity is never shown, and checking that no face leaks through. Use before running the faceset tool on any masked, helmeted, hooded or visored character."
---

# Facesets for covered faces

The `faceset` tool draws twelve head-and-shoulders expressions from one picture of a character, each an edit of the neutral one so the person stays the same. A covered face is the hard case: image models like to show a face, and a face that shows through a visor gives away gender and identity.

## Settings

- `face`: `hidden` when the face must never be seen (hood, full mask). The expressions then come from the eyes, the head and the hands.
- `covered`: what stays on in all twelve: `mouth` (mask, respirator, scarf), `eyes` (visor, goggles, dark glasses) or `both`. With `both`, the tool asks for an opaque mirror visor and a chin guard.
- `keep`: the exact covering in words, such as "the black riot helmet with a solid opaque visor glowing blue". Be specific about colour and opacity: "visor" alone often comes out see-through.
- `check`: leave `on`. A local vision model looks at each portrait's head (cropped, so a small face cannot hide) and asks whether eyes, brows, nose, lips or skin show even faintly. A failed portrait is drawn again with another seed, up to two times.
- `model`: `flux2-klein-4b` (Apache 2.0) for anything that will be published or sold; `flux2-klein-9b` is a non-commercial model whose pictures may be published when made on your own machine (see the publishing-licences skill).

## Reading the result

The result says which expressions passed the check. Look at the failed ones yourself before calling the set done. The check is strict, but it is a model: the person has seen faces leak through results that passed. When a face shows, say which expression and what shows.

## Characters whose identity is never shown

Some characters (a player's hero, for example) must never be given a face, skin, gender or ethnicity. For those: `face: hidden`, a covering in `keep`, no gendered words in `words`, and they/them in anything you write about them.
