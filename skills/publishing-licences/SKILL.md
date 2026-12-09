---
name: publishing-licences
description: "Which ForgeHorde tools and models may make pictures, sound and video for something public or commercial (a website, a game, a product), and what each licence asks in return. Use before choosing a model for anything that will leave this machine."
---

# Licences for published work

Every tool records the licences of the models it runs. They fall into three groups:

- **Open for any use**: Apache 2.0, MIT, CC0. The output is yours. Prefer these for anything published.
- **Usable with conditions**: OpenRAIL (use restrictions, commercial use allowed), Stability AI Community (free under a revenue limit, registration and credit above it), Skywork Community (pass the licence on with the model), Fixed Seed Open (free under a revenue limit).
- **Non-commercial models**: FLUX.2 Klein 9B, Anima, RD Flow 64, Depth Anything V2 Large. Some of these still say their outputs may be used commercially; read the tool's own line before relying on that, and when unsure use an open model instead.

The table in `references/licences.md` is built from each tool's own record each time this skill is served, so it matches the installed tools.

## Rules of thumb

- Pictures for a public site or a product: FLUX.2 Klein 4B or Z-Image-Turbo (Apache 2.0) by default. FLUX.2 Klein 9B pictures may be published too: its licence (FLUX Non-Commercial License v2.1, read 2026-12-09) lets outputs be used for any purpose (section 2(d)), so long as the model runs only on the owner's own machine. Never offer Klein 9B to other people: not as a service, not through another person's key, not bundled into a product. Its section 4(a) also mentions "data produced by the FLUX Model"; say so when someone asks whether a 9B picture is safe to sell.
- Each result's provenance names its model and licence. Keep it with the file you publish.
- A licence line that says "read <date>" was checked against the model card on that day. If the person asks whether something is safe to sell, say what the line says and when it was read; do not give legal advice.
