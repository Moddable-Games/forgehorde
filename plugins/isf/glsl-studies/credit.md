# Credits

The entries identify what each external contributor supplied: shader code, a published method, computed data, a photograph, a specimen or a drawing. A named natural subject identifies what was depicted. The linked commit records the repository contribution. [Project history](https://github.com/gokayfem/glsl-studies/commits/main/) · [Third-party notices](THIRD_PARTY_NOTICES.md)

The [MIT License](LICENSE) covers the project’s shader source, documentation, and project-rendered images, including gallery previews and review sheets. When redistributing a shader, include the project license and any [third-party notices](THIRD_PARTY_NOTICES.md) that apply to its code. Linked photographs, papers, and other external works retain their own terms.

[Sculpt](#sculpt-studies) · [Materials](#material-studies) · [Fur](#fur-studies) · [Fibres](#fibre-studies) · [Leaves](#leaf-studies) · [Terrain](#terrain-studies) · [Volumes](#volume-studies) · [Interfaces](#interface-studies) · [Mechanical parts](#mechanical-parts) · [Construction](#construction-joinery-and-masonry) · [Textiles](#textiles) · [Wear](#wear-deposits-and-ageing) · [Liquids](#liquid-behavior-and-water-surfaces) · [Snow and ice](#snow-and-ice-formations) · [Plants](#plant-structures) · [Animal surfaces](#animal-surface-structures) · [Minerals and crystals](#minerals-and-crystals) · [Paper, pigment, and print](#paper-pigment-and-print) · [Optical components](#optical-components) · [Local deformation](#local-deformation) · [Supporting GLSL files](#supporting-glsl-files)

## Code adapted from published snippets

| Function | File | Source |
|---|---|---|
| `hash11`, `hash12`, `hash13`, `hash22`, `hash32`, `hash33` | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) | David Hoskins, "Hash without Sine", [Shadertoy 4djSRW](https://www.shadertoy.com/view/4djSRW): same constants and structure |
| `voronoi2`, `voronoi3` (exact border distance) | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) | Inigo Quilez, ["Voronoi edges"](https://iquilezles.org/articles/voronoilines/) |
| `citrusVoronoi` | [`materials/lib/05_citrus.glsl`](materials/lib/05_citrus.glsl) | Inigo Quilez, [Voronoi edges](https://iquilezles.org/articles/voronoilines/) |
| `smin`, `smax` | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) | Inigo Quilez, ["Smooth minimum"](https://iquilezles.org/articles/smin/), quadratic form |
| `ropeCoil_smin`, `polish_smin`, `mudCrack_smin`, `mudCrack_smax`, `trimFacet_smax` | [`materials/lib/17_coiling.glsl`](materials/lib/17_coiling.glsl), [`sculpt/lib/02_polish.glsl`](sculpt/lib/02_polish.glsl), [`04_mudcrack.glsl`](sculpt/lib/04_mudcrack.glsl), [`14_trimfacet.glsl`](sculpt/lib/14_trimfacet.glsl) | Inigo Quilez, [Smooth minimum](https://iquilezles.org/articles/smin/) |
| `sdBox`, `sdCylinder` | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) | Inigo Quilez, ["Distance functions"](https://iquilezles.org/articles/distfunctions/) |
| `waxRunoffRoundCone` (exact round cone) | [`materials/lib/14_wax.glsl`](materials/lib/14_wax.glsl) | Inigo Quilez, [round cone](https://iquilezles.org/articles/distfunctions/) |
| Ellipsoid distance bound | [kelp](materials/lib/12_kelp.glsl) and [fur studies](#fur-studies) 01–03 and 05–10 | Inigo Quilez, [ellipsoid bound](https://iquilezles.org/articles/ellipsoids/) and [MIT notice](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid) |

Per-file entries identify additional uses of Quilez’s quadratic blends, Hoskins’s hash family, Krzysztof Narkowicz’s five-coefficient filmic curve and Stephen Hill’s matrix-based display transform. [Sources and notices](THIRD_PARTY_NOTICES.md)

[The material and sculpt refresh](https://github.com/gokayfem/glsl-studies/commit/df8a1c6a63e86f4f7a6b215e9f787c6503d19104) and [the optimisation pass](https://github.com/gokayfem/glsl-studies/commit/b0dd0b474acf0d2da860b21696abb55196cf2259) followed the first publication. The optimisation pass changed how `voronoi2` and `voronoi3` search their cells (inner shell first, pruned outer shell). The construction they compute is still the one credited above. The [notices](THIRD_PARTY_NOTICES.md) document the upstream license for each family of adapted helpers.

### Distance formulas

Inigo Quilez documents the signed distance to a box and its use in rounded boxes, capped solids and extrusion. Entries below credit the matching inside/outside distance construction as a mathematical method. The corresponding code notices apply to the implementations identified in the notices file. [2D primitives](https://iquilezles.org/articles/distfunctions2d/) · [3D primitives and extrusion](https://iquilezles.org/articles/distfunctions/) · [Code notices](THIRD_PARTY_NOTICES.md)

## Methods shared by several studies

| Method | Credit | File |
|---|---|---|
| Value noise with analytic gradients (`noised`) | The project interpolates lattice rows and differentiates each axis. Earlier versions followed Inigo Quilez’s [value noise derivatives](https://iquilezles.org/articles/morenoise/). | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) |
| Tapered disc sweep (`taperedDiscDistance`) | The project minimizes distance to a moving disc with linearly varying radius. Earlier versions used Inigo Quilez’s [uneven capsule](https://iquilezles.org/articles/distfunctions2d/). | [shared helper](materials/lib/00_common.glsl), [citrus](materials/lib/05_citrus.glsl), [kelp](materials/lib/12_kelp.glsl), [rosette](materials/lib/16_rosette.glsl) |
| CIE 1931 colour matching | Chris Wyman, Peter-Pike Sloan, and Peter Shirley published the [Gaussian fit in Equation 4 and Table 1](https://jcgt.org/published/0002/02/01/paper.pdf#page=4). Thin film integrates the fit across 16 wavelength bands to compute its own linear RGB weights. Opal evaluates the lobes directly with widths rounded to 0.1 nm. | [thin film](materials/lib/06_thinfilm.glsl), [opal](materials/lib/10_opal.glsl) |
| `bias`, `gain` | Christophe Schlick, "Fast Alternatives to Perlin's Bias and Gain Functions", Graphics Gems IV, 1994 | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) |
| Value noise and fractal sum (`vnoise`, `fbm`) | Interpolated lattice values and octave summation. Ken Perlin’s gradient noise is historical background | [material common layer](materials/lib/00_common.glsl) and [sculpt common layer](sculpt/lib/00_common.glsl) |
| Cellular patterns | Georgy Voronoi, 1908; Steven Worley, "A Cellular Texture Basis Function", 1996 | several |
| Fibres as camera-facing ribbons over a supporting surface, never thinner than a pixel, lit at the curve's own points | Yuri Artiukh (akella), [Cocoon](https://akella.github.io/codevember-2026/20/), codevember 2026 day 20 ([notes](https://akella.github.io/codevember-2026/20/notes.html), [source](https://github.com/akella/codevember-2026/tree/main/20-cocoon)). Technique and look reference; cited in the files; no code, data or trained weights taken | [material fibre layer](materials/lib/00_fibre.glsl) and [sculpt fibre layer](sculpt/lib/00_fibre.glsl), and the fibre parts of 01 feather, 02 brocade, 10 weave, 20 wrinkle |
| Single-fibre scattering lobes R, TT, TRT | Marschner, Jensen, Cammarano, Worley, Hanrahan, "Light Scattering from Human Hair Fibers", 2003 | [material fibre layer](materials/lib/00_fibre.glsl) and [sculpt fibre layer](sculpt/lib/00_fibre.glsl) |
| Pigment absorption from a target colour | Chiang, Bitterli, Tappan, Burley, "A Practical and Controllable Hair and Fur Model for Production Path Tracing", 2016 | [material fibre layer](materials/lib/00_fibre.glsl) and [sculpt fibre layer](sculpt/lib/00_fibre.glsl) |
| Curve interpolation | Edwin Catmull and Raphael Rom, 1974 | [material fibre layer](materials/lib/00_fibre.glsl) and [sculpt fibre layer](sculpt/lib/00_fibre.glsl), `materials/lib/08_ferrofluid.glsl` |

## Material studies

The shared layers supply the hash, distance functions and fibre routines. Each entry identifies the helpers used in that shader. [Common-layer credits](#code-adapted-from-published-snippets) · [Fibre methods](#methods-shared-by-several-studies)

#### Shader `materials-lib-01-feather`

- **Study** [01 feather](materials/lib/01_feather.glsl)
- **Method or model it implements** Kajiya and Kay, "Rendering Fur with Three Dimensional Textures", 1989 (sheen); fibre layer after Cocoon (shared layer)
- **Look reference** Cocoon and [Feather](https://akella.github.io/codevember-2026/12/real.html) by Yuri Artiukh; a jay covert
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-02-brocade`

- **Study** [02 brocade](materials/lib/02_brocade.glsl)
- **Method or model it implements** Schlick's Fresnel approximation, 1994 (gilt thread); fibre layer after Cocoon (shared layer)
- **Look reference** Antique silk brocade
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-04-jelly`

- **Study** [04 jelly](materials/lib/04_jelly.glsl)
- **Method or model it implements** Beer–Lambert absorption; Fresnel reflectance; Henyey and Greenstein phase function, 1941
- **Look reference** A moulded jelly
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-05-citrus`

- **Study** [05 citrus](materials/lib/05_citrus.glsl)
- **Method or model it implements** Voronoi packing of juice sacs ([Function credits](#code-adapted-from-published-snippets))
- **Look reference** A cut grapefruit
- **Local helper or formula** [Inigo Quilez, Voronoi edges](https://iquilezles.org/articles/voronoilines/) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends) · [Project tapered disc sweep](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-06-thinfilm`

- **Study** [06 thinfilm](materials/lib/06_thinfilm.glsl)
- **Method or model it implements** Airy thin-film reflectance; Snell's law; Plateau's laws and the Young–Laplace relation for the bubble cluster; Wyman et al. colour fit
- **Look reference** Soap bubbles
- **Local helper or formula** [Wyman, Sloan and Shirley, CIE fit](https://jcgt.org/published/0002/02/01/) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-07-endgrain`

- **Study** [07 endgrain](materials/lib/07_endgrain.glsl)
- **Method or model it implements** Kajiya–Kay lobe for the ray-cell sheen
- **Look reference** Walnut end grain
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-08-ferrofluid`

- **Study** [08 ferrofluid](materials/lib/08_ferrofluid.glsl)
- **Method or model it implements** The normal-field instability of Cowley and Rosensweig, 1967, as a pattern law, not a simulation; Catmull–Rom tables
- **Look reference** A ferrofluid dish
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-09-frost`

- **Study** [09 frost](materials/lib/09_frost.glsl)
- **Method or model it implements** Fresnel reflectance
- **Look reference** Six-fold frost crystals
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-10-opal`

- **Study** [10 opal](materials/lib/10_opal.glsl)
- **Method or model it implements** Bragg's law, first order; Snell and Fresnel; Wyman et al. colour fit; Voronoi domains
- **Look reference** Precious opal
- **Local helper or formula** [Wyman, Sloan and Shirley, CIE fit](https://jcgt.org/published/0002/02/01/)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-11-honeycomb`

- **Study** [11 honeycomb](materials/lib/11_honeycomb.glsl)
- **Method or model it implements** Expanded paper ribbons joined along alternating glue lines
- **Look reference** Kraft-paper honeycomb
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-12-kelp`

- **Study** [12 kelp](materials/lib/12_kelp.glsl)
- **Method or model it implements** [Function credits](#code-adapted-from-published-snippets)
- **Look reference** Bladderwrack
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid) · [Project tapered disc sweep](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-13-coral`

- **Study** [13 coral](materials/lib/13_coral.glsl)
- **Method or model it implements** Golden-ratio spacing of corallites
- **Look reference** Staghorn coral
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-14-wax`

- **Study** [14 wax](materials/lib/14_wax.glsl)
- **Method or model it implements** [Function credits](#code-adapted-from-published-snippets)
- **Look reference** A dipped candle
- **Local helper or formula** [Inigo Quilez, round cone](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-15-leather`

- **Study** [15 leather](materials/lib/15_leather.glsl)
- **Method or model it implements** Voronoi grain; Kajiya–Kay style sheen
- **Look reference** Saddle leather
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-16-rosette`

- **Study** [16 rosette](materials/lib/16_rosette.glsl)
- **Method or model it implements** Golden-angle phyllotaxis (Helmut Vogel, 1979)
- **Look reference** Echeveria
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas) · [Project tapered disc sweep](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-17-coiling`

- **Study** [17 coiling](materials/lib/17_coiling.glsl)
- **Method or model it implements** Beer–Lambert absorption; [Function credits](#code-adapted-from-published-snippets)
- **Look reference** Liquid rope coiling of syrup or honey
- **Local helper or formula** [Inigo Quilez, smooth minimum](https://iquilezles.org/articles/smin/)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-18-dew`

- **Study** [18 dew](materials/lib/18_dew.glsl)
- **Method or model it implements** Young's contact angle; Young–Laplace drop profile, approximated; Fresnel
- **Look reference** Droplets on a lotus leaf
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-19-damascus`

- **Study** [19 damascus](materials/lib/19_damascus.glsl)
- **Method or model it implements** Etched surface cut through a twisted stack of contrasting steel layers
- **Look reference** Twist Damascus steel
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-20-gills`

- **Study** [20 gills](materials/lib/20_gills.glsl)
- **Method or model it implements** Lamellae of different lengths beneath a mushroom cap
- **Look reference** An oyster mushroom cap
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

## Sculpt studies

The tool names identify the surface treatment or operation being studied. Shared shader routines are credited in the [common-layer table](#code-adapted-from-published-snippets).

#### Shader `sculpt-lib-01-terrace`

- **Study** [01 terrace](sculpt/lib/01_terrace.glsl)
- **Method or model it implements** Stepped bench heights and bunds for irrigated slopes
- **Look reference** Houdini HeightField Terrace (SideFX); rice paddies
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-02-polish`

- **Study** [02 polish](sculpt/lib/02_polish.glsl)
- **Method or model it implements** [Function credits](#code-adapted-from-published-snippets)
- **Look reference** ZBrush hPolish and Flatten (Maxon); lapping
- **Local helper or formula** [Inigo Quilez, smooth minimum](https://iquilezles.org/articles/smin/)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-03-crater`

- **Study** [03 crater](sculpt/lib/03_crater.glsl)
- **Method or model it implements** Bowl, rim and ejecta profiles that vary with crater size
- **Look reference** Impact craters
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-04-mudcrack`

- **Study** [04 mudcrack](sculpt/lib/04_mudcrack.glsl)
- **Method or model it implements** Voronoi generations; [Function credits](#code-adapted-from-published-snippets)
- **Look reference** Drying mud
- **Local helper or formula** [Inigo Quilez, smooth minimum](https://iquilezles.org/articles/smin/)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-05-hammered`

- **Study** [05 hammered](sculpt/lib/05_hammered.glsl)
- **Method or model it implements** Overlapping impressions of individual tool faces
- **Look reference** Planished sheet metal
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-06-scales`

- **Study** [06 scales](sculpt/lib/06_scales.glsl)
- **Method or model it implements** Overlapping plates with raised free edges
- **Look reference** Reptile and fish scales
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-07-knurl`

- **Study** [07 knurl](sculpt/lib/07_knurl.glsl)
- **Method or model it implements** Crossed grooves for rolled knurling
- **Look reference** Rolled knurling
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-08-panels`

- **Study** [08 panels](sculpt/lib/08_panels.glsl)
- **Method or model it implements** Panel boundaries and recessed seams
- **Look reference** Hard-surface hull plating
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-09-strata`

- **Study** [09 strata](sculpt/lib/09_strata.glsl)
- **Method or model it implements** Variable bedding, laminae, cross-sets and joints
- **Look reference** Sedimentary bedding
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-10-weave`

- **Study** [10 weave](sculpt/lib/10_weave.glsl)
- **Method or model it implements** fibre layer after Cocoon (shared layer)
- **Look reference** Raw denim
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-11-claystrips`

- **Study** [11 claystrips](sculpt/lib/11_claystrips.glsl)
- **Method or model it implements** Laid-down clay ribbons with tool marks
- **Look reference** ZBrush Clay Buildup (Maxon)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-12-facetnoise`

- **Study** [12 facetnoise](sculpt/lib/12_facetnoise.glsl)
- **Method or model it implements** Piecewise-linear noise over planar facets
- **Look reference** Crumpled foil and paper
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-13-chiseledge`

- **Study** [13 chiseledge](sculpt/lib/13_chiseledge.glsl)
- **Method or model it implements** Hertzian cone fracture (Heinrich Hertz, 1881) as the shape of a spall
- **Look reference** Tooled stone
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-14-trimfacet`

- **Study** [14 trimfacet](sculpt/lib/14_trimfacet.glsl)
- **Method or model it implements** Fibonacci sphere of cut directions; [Function credits](#code-adapted-from-published-snippets)
- **Look reference** ZBrush Trim Dynamic (Maxon)
- **Local helper or formula** [Inigo Quilez, smooth maximum by negation](https://iquilezles.org/articles/smin/)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-15-fracture`

- **Study** [15 fracture](sculpt/lib/15_fracture.glsl)
- **Method or model it implements** Voronoi cells
- **Look reference** Houdini Voronoi Fracture (SideFX)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-16-damgroove`

- **Study** [16 damgroove](sculpt/lib/16_damgroove.glsl)
- **Method or model it implements** Pressure-varying grooves along a tool path
- **Look reference** ZBrush Dam Standard (Maxon)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-17-weldbead`

- **Study** [17 weldbead](sculpt/lib/17_weldbead.glsl)
- **Method or model it implements** Overlapping frozen ripples along a fillet weld
- **Look reference** A fillet weld
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-18-peellayer`

- **Study** [18 peellayer](sculpt/lib/18_peellayer.glsl)
- **Method or model it implements** Two coats of paint lifting over a corroded substrate
- **Look reference** Paint failing over rust
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-19-gyroidinfill`

- **Study** [19 gyroidinfill](sculpt/lib/19_gyroidinfill.glsl)
- **Method or model it implements** The gyroid of Alan Schoen, 1970, in its usual trigonometric level-set approximation
- **Look reference** FDM slicer output
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-20-wrinkle`

- **Study** [20 wrinkle](sculpt/lib/20_wrinkle.glsl)
- **Method or model it implements** fibre layer after Cocoon (shared layer)
- **Look reference** Gathered satin
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-21-edge-finish`

- **Study** [21 selected-edge chamfer and fillet](sculpt/lib/21_edge_finish.glsl)
- **Method or model it implements** Two supporting planes and a tangent arc, with orthogonal three-face corner construction
- **Look reference** Brass and steel gauge blocks
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-22-local-scrape`

- **Study** [22 local planar scrape](sculpt/lib/22_local_scrape.glsl)
- **Method or model it implements** Finite flat-ended cutter with a rounded shoulder
- **Look reference** A dressed limestone blank
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-23-profile-engrave`

- **Study** [23 profiled engraving](sculpt/lib/23_profile_engrave.glsl)
- **Method or model it implements** V-bit, ball-nose and flat-bottom cutter sweeps along a specified path
- **Look reference** Engraved brass lettering
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-24-outline-stamp`

- **Study** [24 outline emboss and deboss](sculpt/lib/24_outline_stamp.glsl)
- **Method or model it implements** Drafted signed-outline extrusion and subtraction on a supporting surface
- **Look reference** A domed enamel seal · [Autodesk Fusion emboss operation](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-REF-EMBOSS.htm)
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-25-stepped-pocket`

- **Study** [25 stepped pocket and rebate](sculpt/lib/25_stepped_pocket.glsl)
- **Method or model it implements** Nested offset outlines and independently set cutting depths
- **Look reference** A milled aluminium housing
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-26-fitted-inlay`

- **Study** [26 fitted inlay](sculpt/lib/26_fitted_inlay.glsl)
- **Method or model it implements** Matched cavity and insert with clearance, seating and material classification
- **Look reference** Walnut and brass marquetry
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-27-pinch-crease`

- **Study** [27 pinch and crease](sculpt/lib/27_pinch_crease.glsl)
- **Method or model it implements** Compact inverse coordinate warp with balanced transverse relief
- **Look reference** Pinched modelling wax
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-28-scallop-gouge`

- **Study** [28 directional scallop gouge](sculpt/lib/28_scallop_gouge.glsl)
- **Method or model it implements** Circular tool nose and independent quintic entry and lift ramps
- **Look reference** A gouged wooden tray
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

The tool-study scenes are rendered from [the GLSL example](sculpt/examples/tool_studies.glsl). The example reuses the repository’s common noise and box distance helpers and study 16’s paths. Rounded corner and cutter sections in 21, 22 and 25 use the same box/cylinder distance construction credited to Inigo Quilez above. The closed-outline emboss was informed by the operation documented in the [Autodesk Fusion emboss reference](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-REF-EMBOSS.htm).

## Fur studies

All 10 standalone files under `fur/lib/` use David Hoskins' "Hash without Sine" ([Shadertoy 4djSRW](https://www.shadertoy.com/view/4djSRW)) for procedural hashing, Kajiya–Kay (1989) cylindrical diffuse/volumetric density concepts, Marschner et al. (2003) single-fibre R/TT/TRT lobes, and Chiang et al. (2016) pigment absorption mapping. Full citations and DOI links are in [fur/FUR_REPORT.md](fur/FUR_REPORT.md).

#### Shader `fur-lib-01-zebra-flank`

- **Study** [01 zebra flank](fur/lib/01_zebra_flank.glsl)
- **Method or model it implements** Continuous ray-stepped volumetric shell; follicle-root back-tracing; Marschner/Chiang lobes
- **Look reference** Plains zebra (*Equus quagga*) mid-flank (Cobb & Cobb 2019; Caro 2016)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-02-rex-rabbit-flank`

- **Study** [02 rex rabbit flank](fur/lib/02_rex_rabbit_flank.glsl)
- **Method or model it implements** Upright plush volumetric pile; Worley/FBM micro-tuft sheen breakup
- **Look reference** Rex rabbit (*Oryctolagus cuniculus*, *LIPH* coat; Diribarne et al. 2011, 2012)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-03-merino-sheep-fleece`

- **Study** [03 merino sheep fleece](fur/lib/03_merino_sheep_fleece.glsl)
- **Method or model it implements** 3D Voronoi polygonal staple columns; helical crimp micro-relief
- **Look reference** Merino sheep (*Ovis aries*) mid-side fleece (Goldsworthy & Lang 1954; Chapman & Jackson 1972)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-04-red-fox-brush`

- **Study** [04 red fox brush](fur/lib/04_red_fox_brush.glsl)
- **Method or model it implements** Dual-layer spine-aligned volumetric underfur + guard-hair envelope
- **Look reference** Red fox (*Vulpes vulpes*) tail brush (Larivière & Pasitschniak-Arts 1996)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-05-lion-mane`

- **Study** [05 lion mane](fur/lib/05_lion_mane.glsl)
- **Method or model it implements** Open-perimeter 3D curved tapered locks with gravity droop
- **Look reference** African lion (*Panthera leo*) mane (West & Packer 2002)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-06-musk-ox-skirt`

- **Study** [06 musk ox skirt](fur/lib/06_musk_ox_skirt.glsl)
- **Method or model it implements** Bimodal qiviut under-dome + vertically hanging guard-hair curtain
- **Look reference** Musk ox (*Ovibos moschatus*) flank skirt (Flood et al. 1989)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-07-wild-boar-shoulder`

- **Study** [07 wild boar shoulder](fur/lib/07_wild_boar_shoulder.glsl)
- **Method or model it implements** Hybrid skin SDF + analytic curved tapered bristle capsules in follicular triads
- **Look reference** Wild boar (*Sus scrofa*) shoulder coat · Mowafy and Cassens (pig skin) · [Lin et al. (Lanyu pig follicles)](https://doi.org/10.1038/s41598-026-67413-0) · John C. Hart, sphere tracing
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-08-sea-otter-coat`

- **Study** [08 sea otter coat](fur/lib/08_sea_otter_coat.glsl)
- **Method or model it implements** Continuous ultra-dense pelage with independent wetted clumping and surface wetness
- **Look reference** California sea otter (*Enhydra lutris*) pelage (Williams et al. 1992; Kenyon 1969)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-09-polar-bear-coat`

- **Study** [09 polar bear coat](fur/lib/09_polar_bear_coat.glsl)
- **Method or model it implements** Layered volumetric coat + Yan et al. (2015) medullated scattering approximation
- **Look reference** Polar bear (*Ursus maritimus*) coat (Koon 1998; Cui et al. 2018)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

#### Shader `fur-lib-10-porcupine-quills-fur`

- **Study** [10 porcupine quills & fur](fur/lib/10_porcupine_quills_fur.glsl)
- **Method or model it implements** Exact depth-sorted analytic tapered quill shafts + volumetric wool/guard-hair bed
- **Look reference** North American porcupine (*Erethizon dorsatum*; Woods 1973; Cho et al. 2012) · John C. Hart, sphere tracing
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, ellipsoid bound](THIRD_PARTY_NOTICES.md#round-cone-and-ellipsoid)
- **First commit** [175290f](https://github.com/gokayfem/glsl-studies/commit/175290f810a56b92f70728904d7ef10d8d805cbc)

## Fibre studies

All 10 standalone files under `fibres/lib/` use David Hoskins' "Hash without Sine" ([Shadertoy 4djSRW](https://www.shadertoy.com/view/4djSRW)) for hashing. They implement Marschner et al. (2003) R/TT/TRT single-fibre lobes (with Chiang et al. 2016 roughness conventions) or Kajiya–Kay (1989) anisotropic highlights, plus ACES filmic tone mapping (Narkowicz fit). Two techniques come from Yuri Artiukh's [Cocoon](https://akella.github.io/codevember-2026/20/) ([notes](https://akella.github.io/codevember-2026/20/notes.html)): fibres never drawn thinner than a pixel, with opacity scaled instead, and outside and inside light kept separate until composited. Cocoon is a technique and look reference only; no code, data or trained weights were taken. Approximations, QA and limitations are in [fibres/README.md](fibres/README.md).

#### Shader `fibres-lib-01-milkweed-seed`

- **Study** [01 milkweed seed](fibres/lib/01_milkweed_seed.glsl)
- **Method or model it implements** Tapered Bézier filaments in phyllotaxis; R/TT/TRT with boosted TT for the hollow lumen
- **Look or physical reference** Milkweed (*Asclepias syriaca*) coma; Yan et al. 2015 (medullated fibre scattering); Cummins et al. 2018 (pappus flight)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-02-spider-web-dew`

- **Study** [02 spider web dew](fibres/lib/02_spider_web_dew.glsl)
- **Method or model it implements** Catenary capture spiral; ray–ellipsoid droplets with Snell/Fresnel and an analytic caustic lobe
- **Look or physical reference** Orb-weaver web; Zheng et al. 2010; Vollrath & Porter 2006; Hecht, *Optics*
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-03-silk-membrane`

- **Study** [03 silk membrane](fibres/lib/03_silk_membrane.glsl)
- **Method or model it implements** Crossed strand fields with Beer–Lambert optical depth and a Henyey–Greenstein forward lobe
- **Look or physical reference** Henyey & Greenstein 1941; Aliaga et al. 2017; Khungurn et al. 2015
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-04-torn-paper-edge`

- **Study** [04 torn paper edge](fibres/lib/04_torn_paper_edge.glsl)
- **Method or model it implements** Two-ply torn bevel SDF; thickness-driven warm transmission; rooted cellulose fibrils
- **Look or physical reference** Kubelka & Munk 1931; Donner & Jensen 2005; Niskanen, *Paper Physics*
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-05-glass-fibre-bundle`

- **Study** [05 glass-fibre bundle](fibres/lib/05_glass_fibre_bundle.glsl)
- **Method or model it implements** Cubic-Bézier fibres; analytic TIR end light, curvature-scaled bend leakage, NA-shaped exit
- **Look or physical reference** Snyder & Love, *Optical Waveguide Theory* 1983; Hecht, *Optics*
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-06-copper-wire-wool`

- **Study** [06 copper wire wool](fibres/lib/06_copper_wire_wool.glsl)
- **Method or model it implements** Rotated curled wire shells; conductor Fresnel with anisotropic GGX
- **Look or physical reference** Johnson & Christy 1972 (Cu optical constants); Gulbrandsen 2014; Walter et al. 2007
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-07-carbon-fibre-tow`

- **Study** [07 carbon-fibre tow](fibres/lib/07_carbon_fibre_tow.glsl)
- **Method or model it implements** Twisted, splayed sub-bundle ribbon SDF; longitudinal Gaussian sheen
- **Look or physical reference** Kajiya & Kay 1989; Aliaga et al. 2017; Palik, *Handbook of Optical Constants* (graphite)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-08-dry-grass-awns`

- **Study** [08 dry grass awns](fibres/lib/08_dry_grass_awns.glsl)
- **Method or model it implements** Geniculate awn curves rooted in spikelet lemmas; waxy cuticle R + TT
- **Look or physical reference** Elbaum et al. 2007 (wheat awns)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-09-hemp-rope-end`

- **Study** [09 hemp rope end](fibres/lib/09_hemp_rope_end.glsl)
- **Method or model it implements** 3-level strand/yarn/fibre helices with C2 twist relaxation
- **Look or physical reference** Costello, *Theory of Wire Rope* 1997; Hearle, Grosberg & Backer 1969; Sadeghi et al. 2013 · [Project wind deformation](common/WIND.md)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

#### Shader `fibres-lib-10-hyphal-mat`

- **Study** [10 hyphal mat](fibres/lib/10_hyphal_mat.glsl)
- **Method or model it implements** Smooth-min capsule network in strata; brightfield Beer–Lambert transmission
- **Look or physical reference** Fricker et al. 2017 (mycelial networks); Bartnicki-Garcia 2002 (hyphal tip); Inigo Quilez, ["Smooth minimum"](https://iquilezles.org/articles/smin/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [e421a96](https://github.com/gokayfem/glsl-studies/commit/e421a96597169f3ac1ab040c243eb2f1ae48dbec)

## Leaf studies

The ten previews are renders of the linked shaders, not photographs. The shaders use David Hoskins’ [Hash without Sine](https://www.shadertoy.com/view/4djSRW) for procedural variation and Krzysztof Narkowicz’s [ACES filmic fit](https://knarkowicz.wordpress.com/2016/01/06/aces-filmic-tone-mapping-curve/) for display. Shared lighting methods include GGX highlights, Schlick’s Fresnel approximation and Beer–Lambert attenuation through an estimated blade thickness.

#### Shader `leaves-lib-01-ginkgo`

- **Study** [Ginkgo](leaves/lib/01_ginkgo.glsl)
- **Botanical reference** *Ginkgo biloba*
- **Structure represented** Split fan with repeatedly forked veins · [Tadrist et al. and Vogel on wind response](leaves/GINKGO_WIND.md) · [Dew profile reused from material 18](materials/lib/18_dew.glsl)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-02-japanese-maple`

- **Study** [Japanese maple](leaves/lib/02_japanese_maple.glsl)
- **Botanical reference** *Acer palmatum*
- **Structure represented** Seven serrated lobes radiating from a basal hub
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-03-english-oak`

- **Study** [English oak](leaves/lib/03_english_oak.glsl)
- **Botanical reference** *Quercus robur*
- **Structure represented** Rounded lobes supplied by lateral veins
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-04-monstera`

- **Study** [Monstera](leaves/lib/04_monstera.glsl)
- **Botanical reference** *Monstera deliciosa*
- **Structure represented** Enclosed windows and open marginal splits
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-05-lotus`

- **Study** [Lotus](leaves/lib/05_lotus.glsl)
- **Botanical reference** *Nelumbo nucifera*
- **Structure represented** Waxy shield with radial ribs and a central stalk
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-06-southern-magnolia`

- **Study** [Southern magnolia](leaves/lib/06_southern_magnolia.glsl)
- **Botanical reference** *Magnolia grandiflora*
- **Structure represented** Glossy upper blade and rusty matte underside
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-07-fern-frond`

- **Study** [Fern frond](leaves/lib/07_fern_frond.glsl)
- **Botanical reference** *Polystichum* and *Dryopteris* frond forms
- **Structure represented** Staggered pinnae along a tapering rachis
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-08-olive`

- **Study** [Olive](leaves/lib/08_olive.glsl)
- **Botanical reference** *Olea europaea*
- **Structure represented** Rolled margins and a pale underside
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-09-pine-fascicle`

- **Study** [Pine fascicle](leaves/lib/09_pine_fascicle.glsl)
- **Botanical reference** Five-needle pines (*Pinus*)
- **Structure represented** Five tapered needles emerging from one sheath
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

#### Shader `leaves-lib-10-grass-blade`

- **Study** [Grass blade](leaves/lib/10_grass_blade.glsl)
- **Botanical reference** Grass family (Poaceae)
- **Structure represented** Folded keel, parallel veins and a split tip
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [0fd1e1b](https://github.com/gokayfem/glsl-studies/commit/0fd1e1b0770d2450cbcfc5bc81260cbafc53e5c1)

The ginkgo wind study draws on wind-tunnel studies by Tadrist and colleagues and broad-leaf drag measurements by Steven Vogel. The GLSL deformation and timing were developed for this study. [Research references and implementation details](leaves/GINKGO_WIND.md)

## Terrain studies

The 30 studies use David Hoskins’s hash and Stephen Hill’s matrix-based display transform. The following records identify the field account or photograph used to study the landform. [Shader notices](THIRD_PARTY_NOTICES.md)

### Field references for Series I and II

#### Shader `terrain-lib-01-glacial-trough`

- **Study** [01 glacial trough](terrain/lib/01_glacial_trough.glsl)
- **Landform or feature** Separate profiles for the main trough and hanging tributary
- **Field reference** [NPS glacial-valley account](https://www.nps.gov/articles/ushapedvalleysfjordshangingvalleys.htm) · National Park Service, [Yosemite geology overview](https://www.nps.gov/yose/learn/nature/geology.htm)
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-02-dune-sea`

- **Study** [02 dune sea](terrain/lib/02_dune_sea.glsl)
- **Landform or feature** Asymmetric dune cross-section
- **Field reference** [NPS geological glossary](https://www.nps.gov/subjects/geology/gri-glossary-of-geologic-terms.htm)
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-03-bedded-canyon`

- **Study** [Layered sandstone canyon](terrain/lib/03_bedded_canyon.glsl)
- **Landform or feature** Differential erosion of jointed sandstone beds
- **Field reference** No specific field reference recorded
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-04-clay-badlands`

- **Study** [Clay badlands](terrain/lib/04_clay_badlands.glsl)
- **Landform or feature** Branching washes and rills in bentonite clay
- **Field reference** No specific field reference recorded
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-05-basalt-headland`

- **Study** [Volcanic basalt coast](terrain/lib/05_basalt_headland.glsl)
- **Landform or feature** Marine undercutting of a columnar headland and sea stack
- **Field reference** No specific field reference recorded
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-06-tower-karst`

- **Study** [Tropical tower karst](terrain/lib/06_tower_karst.glsl)
- **Landform or feature** Guilin-style karst towers above a humid valley
- **Field reference** No specific field reference recorded
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-07-braided-outwash`

- **Study** [Braided glacial outwash](terrain/lib/07_braided_outwash.glsl)
- **Landform or feature** Meltwater channels winding around gravel bars
- **Field reference** No specific field reference recorded
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-08-tidal-marsh`

- **Study** [08 tidal marsh](terrain/lib/08_tidal_marsh.glsl)
- **Landform or feature** Vegetation zones set by flooding elevation
- **Field reference** [NOAA salt-marsh and tidal-creek guide](https://repository.library.noaa.gov/view/noaa/42007/noaa_42007_DS1.pdf)
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-09-granite-tarn`

- **Study** [Deglaciated granite slab and tarn](terrain/lib/09_granite_tarn.glsl)
- **Landform or feature** Glacially scoured granite slabs around an alpine lake
- **Field reference** No specific field reference recorded
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-10-polygon-tundra`

- **Study** [10 polygon tundra](terrain/lib/10_polygon_tundra.glsl)
- **Landform or feature** Raised polygon rim around a ponded centre
- **Field reference** [NSIDC low-centre polygon description](https://nsidc.org/learn/cryosphere-glossary/low-center-polygon)
- **First commit** [c9f7d4b](https://github.com/gokayfem/glsl-studies/commit/c9f7d4b8098aedd04a0a6af517bbeb09a260bb10)

#### Shader `terrain-lib-11-impact-crater`

- **Study** [Meteorite impact crater](terrain/lib/11_impact_crater.glsl)
- **Landform or feature** Slumped walls, a breccia floor and radial ejecta
- **Field reference** No specific field reference recorded
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-12-folded-hogbacks`

- **Study** [Folded sedimentary hogbacks](terrain/lib/12_folded_hogbacks.glsl)
- **Landform or feature** Tilted sandstone ribs on a plunging anticline
- **Field reference** No specific field reference recorded
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-13-scoria-breach`

- **Study** [13 scoria breach](terrain/lib/13_scoria_breach.glsl)
- **Landform or feature** Cinder-cone slope and breached rim
- **Field reference** [NPS cinder-cone description](https://www.nps.gov/articles/000/cinder-cones.htm)
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-14-reef-pass`

- **Study** [14 reef pass](terrain/lib/14_reef_pass.glsl)
- **Landform or feature** Atoll ring, lagoon and shelf
- **Field reference** NOAA, [reef types](https://oceanservice.noaa.gov/education/tutorial_corals/coral04_reefs.html)
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-15-evaporite-salar`

- **Study** [Evaporite salar](terrain/lib/15_evaporite_salar.glsl)
- **Landform or feature** Halite polygons surrounding shallow brine pans
- **Field reference** No specific field reference recorded
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-16-yardang-corridor`

- **Study** [Wind-eroded yardangs](terrain/lib/16_yardang_corridor.glsl)
- **Landform or feature** Wind-carved ridges separated by sand lanes
- **Field reference** No specific field reference recorded
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-17-sinter-steps`

- **Study** [Geothermal sinter terraces](terrain/lib/17_sinter_steps.glsl)
- **Landform or feature** Hydrothermal deposition on terraced ground
- **Field reference** National Park Service, [Yellowstone hydrothermal features](https://www.nps.gov/yell/learn/nature/hydrothermal-features.htm)
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-18-sulfide-vents`

- **Study** [18 sulfide vents](terrain/lib/18_sulfide_vents.glsl)
- **Landform or feature** Mineral chimneys and particle-bearing discharge
- **Field reference** NOAA, [hydrothermal vent overview](https://oceanservice.noaa.gov/facts/vents.html)
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-19-rift-front`

- **Study** [Faulted rift escarpment](terrain/lib/19_rift_front.glsl)
- **Landform or feature** Fault facets and coalescing alluvial fans
- **Field reference** No specific field reference recorded
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

#### Shader `terrain-lib-20-avalanche-runout`

- **Study** [Rock-avalanche runout](terrain/lib/20_avalanche_runout.glsl)
- **Landform or feature** Headwall scar, chute and a tongue of blocky debris
- **Field reference** No specific field reference recorded
- **First commit** [2e8597d](https://github.com/gokayfem/glsl-studies/commit/2e8597db65722f3534c1c633eb4e711478a46d29)

### Photographic references for Series III

#### Shader `terrain-lib-21-chalk-coombes`

- **Study** [21 chalk coombes](terrain/lib/21_chalk_coombes.glsl)
- **Photographic reference** [Devil's Dyke, view towards Newtimber Hill](https://commons.wikimedia.org/wiki/File:Devil%27s_Dyke%2C_view_towards_Newtimber_Hill.jpg)
- **Credited creator or organization** AndyScott
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-22-prairie-potholes`

- **Study** [22 prairie potholes](terrain/lib/22_prairie_potholes.glsl)
- **Photographic reference** [Prairie Pothole Landscape South Dakota - 53106527617](https://commons.wikimedia.org/wiki/File:Prairie_Pothole_Landscape_South_Dakota_-_53106527617.jpg)
- **Credited creator or organization** USFWS Mountain-Prairie
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-23-redwood-ravine`

- **Study** [23 redwood ravine](terrain/lib/23_redwood_ravine.glsl)
- **Photographic reference** [US 199 Redwood Highway](https://commons.wikimedia.org/wiki/File:US_199_Redwood_Highway.jpg)
- **Credited creator or organization** Acroterion
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-24-tepui-cloud-forest`

- **Study** [24 tepui cloud forest](terrain/lib/24_tepui_cloud_forest.glsl)
- **Photographic reference** [Roraima3 (79)](https://commons.wikimedia.org/wiki/File:Roraima3_%2879%29.JPG)
- **Credited creator or organization** Paolo Costa Baldi
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-25-lateritic-savanna`

- **Study** [25 lateritic savanna](terrain/lib/25_lateritic_savanna.glsl)
- **Photographic reference** [Serengeti-Landscape-2012](https://commons.wikimedia.org/wiki/File:Serengeti-Landscape-2012.JPG)
- **Credited creator or organization** Bjørn Christian Tørrissen
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-26-autumn-drumlins`

- **Study** [26 autumn drumlins](terrain/lib/26_autumn_drumlins.glsl)
- **Photographic reference** [Puerto Williams, Chili](https://commons.wikimedia.org/wiki/File:Puerto_Williams%2C_Chili.JPG)
- **Credited creator or organization** M.P. Tillema
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-27-birch-peat-upland`

- **Study** [27 birch peat upland](terrain/lib/27_birch_peat_upland.glsl)
- **Photographic reference** [Peatcuttingulsta](https://commons.wikimedia.org/wiki/File:Peatcuttingulsta.jpg) · [Wind deformation](common/WIND.md)
- **Credited creator or organization** Mike Pennington
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-28-corniced-ridge`

- **Study** [28 corniced ridge](terrain/lib/28_corniced_ridge.glsl)
- **Photographic reference** [Mount Windsor Cornice2](https://commons.wikimedia.org/wiki/File:Mount_Windsor_Cornice2.jpg)
- **Credited creator or organization** Tim Gage
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-29-spruce-ice-lake`

- **Study** [29 spruce ice lake](terrain/lib/29_spruce_ice_lake.glsl)
- **Photographic reference** [Aebnistettenflue entlebuch 03](https://commons.wikimedia.org/wiki/File:Aebnistettenflue_entlebuch_03.JPG)
- **Credited creator or organization** Simon Koopmann
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

#### Shader `terrain-lib-30-pressure-ice`

- **Study** [30 pressure ice](terrain/lib/30_pressure_ice.glsl)
- **Photographic reference** [Ridge MOSAiC](https://commons.wikimedia.org/wiki/File:Ridge_MOSAiC.jpg)
- **Credited creator or organization** Evgenii Salganik
- **First commit** [3d29df4](https://github.com/gokayfem/glsl-studies/commit/3d29df4f72b86ef29ec46a361069c11494696918)

The series also used  three photographs to compare tree stands and foliage.

- Markus Säynevirta, [autumn foliage in Heinola](https://commons.wikimedia.org/wiki/File:Autumn_colours_in_Heinola%2C_Finland_%28October_2018%29.jpg).
- Ximonic, Simo Räsänen, [boreal lake and snowy relief](https://commons.wikimedia.org/wiki/File:Skjomtinden_%26_Kongsbakktinden_from_Bogen%2C_2010_September.JPG).
- kallerna, [mountain birch at Saana](https://commons.wikimedia.org/wiki/File:Betula_pubescens_subsp._tortuosa_Saana.jpg).

## Volume and interface studies

### Volume studies

The first two series use the volume rendering equation described by Matt Pharr, Wenzel Jakob and Greg Humphreys. The third uses the optical model, software or observation credited in its entry. [Series I transport](volumes/README.md#transport-in-studies-0110) · [Series II transport](volumes/README.md#studies-1120) · [Experiment sources](volumes/README.md#models-source-data-and-checks)

#### Shader `volumes-lib-01-backlit-cumulus`

- **Study** [Backlit cumulus](volumes/lib/01_backlit_cumulus.glsl)
- **Physical model or feature** Optical depth through a backlit cumulus
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-02-self-shadowed-plume`

- **Study** [Self shadowed plume](volumes/lib/02_self_shadowed_plume.glsl)
- **Physical model or feature** Self-shadowing in a rising smoke plume
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-03-moving-oculus`

- **Study** [Moving oculus](volumes/lib/03_moving_oculus.glsl)
- **Physical model or feature** A moving circular aperture in fog
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-04-valley-inversion`

- **Study** [Valley inversion](volumes/lib/04_valley_inversion.glsl)
- **Physical model or feature** Height-dependent extinction in a valley inversion
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-05-vortex-ring`

- **Study** [Vortex ring](volumes/lib/05_vortex_ring.glsl)
- **Physical model or feature** Toroidal smoke density around a thin central region
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-06-slatted-window`

- **Study** [Slatted window](volumes/lib/06_slatted_window.glsl)
- **Physical model or feature** Slats casting shafts of light in fog
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-07-sweeping-searchlight`

- **Study** [Sweeping searchlight](volumes/lib/07_sweeping_searchlight.glsl)
- **Physical model or feature** Scattering inside a moving, finite searchlight cone
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-08-dust-devil`

- **Study** [Dust devil](volumes/lib/08_dust_devil.glsl)
- **Physical model or feature** An asymmetrically lit annular dust column
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-09-underwater-shimmer`

- **Study** [Underwater shimmer](volumes/lib/09_underwater_shimmer.glsl)
- **Physical model or feature** Water shafts under a prescribed surface irradiance pattern
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-10-eclipse-shadow`

- **Study** [Eclipse shadow](volumes/lib/10_eclipse_shadow.glsl)
- **Physical model or feature** An opaque sphere casting an umbra into haze
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-11-crossed-aerosol-beams`

- **Study** [Crossed aerosol beams](volumes/lib/11_crossed_aerosol_beams.glsl)
- **Physical model or feature** Separate attenuated paths for two coloured beams
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-12-chromatic-extinction-cells`

- **Study** [Chromatic extinction cells](volumes/lib/12_chromatic_extinction_cells.glsl)
- **Physical model or feature** Colour-dependent transmittance through overlapping cells
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-13-auroral-curtain`

- **Study** [Auroral curtain](volumes/lib/13_auroral_curtain.glsl)
- **Physical model or feature** Emission from a folded auroral curtain
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-14-soot-flame`

- **Study** [Soot flame](volumes/lib/14_soot_flame.glsl)
- **Physical model or feature** Thermal-colour emission and absorption in a prescribed soot plume
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-15-twilight-limb`

- **Study** [Twilight limb](volumes/lib/15_twilight_limb.glsl)
- **Physical model or feature** Rayleigh scattering in the limb of an illuminated atmosphere
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · Rayleigh phase function
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-16-laser-sheet-billows`

- **Study** [Laser sheet billows](volumes/lib/16_laser_sheet_billows.glsl)
- **Physical model or feature** A sheet of light cutting through scattering billows
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-17-embedded-lantern`

- **Study** [Embedded lantern](volumes/lib/17_embedded_lantern.glsl)
- **Physical model or feature** A finite embedded light source inside a shell
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-18-mist-against-backdrop`

- **Study** [Mist against backdrop](volumes/lib/18_mist_against_backdrop.glsl)
- **Physical model or feature** Backlighting and front lighting of overlapping mist banks
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-19-shock-cells`

- **Study** [Shock cells](volumes/lib/19_shock_cells.glsl)
- **Physical model or feature** Emission from a train of jet shock cells
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-20-second-scatter-cloud`

- **Study** [Second scatter cloud](volumes/lib/20_second_scatter_cloud.glsl)
- **Physical model or feature** A second-scattering integral sampled in fourteen directions
- **Method, data or observation** [Pharr, Jakob and Humphreys, volume transport](https://pbr-book.org/4ed/Light_Transport_II_Volume_Rendering/The_Equation_of_Transfer) · [Henyey and Greenstein, phase function (PBRT)](https://pbr-book.org/4ed/Volume_Scattering/Phase_Functions)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-lib-21-dust-sheet-echo`

- **Study** [Dust sheet echo](volumes/lib/21_dust_sheet_echo.glsl)
- **Physical model or feature** Excess light-travel time across an illuminated dust sheet
- **Method, data or observation** [NASA, Hubble light echoes](https://science.nasa.gov/mission/hubble/science/science-highlights/seeing-light-echoes/)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-22-two-deck-lidar`

- **Study** [Two deck lidar](volumes/lib/22_two_deck_lidar.glsl)
- **Physical model or feature** A two-way lidar return convolved with a pulse
- **Method, data or observation** [NASA airborne cloud lidar study](https://espo.nasa.gov/casie/content/Statistics_of_Cloud_Optical_Properties_from_Airborne_Lidar_Measurements)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-23-range-gated-fog`

- **Study** [Range gated fog](volumes/lib/23_range_gated_fog.glsl)
- **Physical model or feature** Range gating by round-trip time through fog
- **Method, data or observation** [Experiment model and parameters](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-24-pulsating-dust-cavity`

- **Study** [Pulsating dust cavity](volumes/lib/24_pulsating_dust_cavity.glsl)
- **Physical model or feature** A periodically illuminated dust shell with different path delays
- **Method, data or observation** [NASA, Hubble light echoes](https://science.nasa.gov/mission/hubble/science/science-highlights/seeing-light-echoes/)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-25-fluorescent-dye`

- **Study** [Fluorescent dye](volumes/lib/25_fluorescent_dye.glsl)
- **Physical model or feature** Attenuated excitation and re-emission in a dye volume
- **Method, data or observation** [Experiment model and parameters](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-26-bioluminescent-wake`

- **Study** [Bioluminescent wake](volumes/lib/26_bioluminescent_wake.glsl)
- **Physical model or feature** Spreading and fading emission in a boat wake
- **Method, data or observation** [NOAA, marine bioluminescence](https://oceanservice.noaa.gov/facts/biolum.html)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-27-diver-colour-chart`

- **Study** [Diver colour chart](volumes/lib/27_diver_colour_chart.glsl)
- **Physical model or feature** Wavelength-dependent loss of ambient light underwater
- **Method, data or observation** [NOAA, ocean colour](https://oceanservice.noaa.gov/facts/oceanblue.html)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-28-off-axis-strobe`

- **Study** [Off axis strobe](volumes/lib/28_off_axis_strobe.glsl)
- **Physical model or feature** Backscatter in the overlap of a strobe and a viewing ray
- **Method, data or observation** [Experiment model and parameters](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-29-cirrus-ice-halo`

- **Study** [Cirrus ice halo](volumes/lib/29_cirrus_ice_halo.glsl)
- **Physical model or feature** Minimum deviation through hexagonal ice prisms
- **Method, data or observation** [National Weather Service, ice optics](https://www.weather.gov/arx/why_halos_sundogs_pillars)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-30-plate-crystal-sundogs`

- **Study** [Plate crystal sundogs](volumes/lib/30_plate_crystal_sundogs.glsl)
- **Physical model or feature** Refraction through preferentially oriented ice plates
- **Method, data or observation** [National Weather Service, ice optics](https://www.weather.gov/arx/why_halos_sundogs_pillars)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-31-ice-plate-light-pillar`

- **Study** [Ice plate light pillar](volumes/lib/31_ice_plate_light_pillar.glsl)
- **Physical model or feature** Specular reflection from tilted ice plates
- **Method, data or observation** [National Weather Service, ice optics](https://www.weather.gov/arx/why_halos_sundogs_pillars)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-32-lunar-corona`

- **Study** [Lunar corona](volumes/lib/32_lunar_corona.glsl)
- **Physical model or feature** Circular-aperture diffraction averaged over droplet sizes
- **Method, data or observation** [Experiment model and parameters](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-33-aircraft-glory`

- **Study** [Aircraft glory](volumes/lib/33_aircraft_glory.glsl)
- **Physical model or feature** Backscattering from a narrow distribution of water-droplet radii
- **Method, data or observation** [Scott Prahl, miepython 3.0.2 (phase-table generator)](https://miepython.readthedocs.io/en/latest/03a_normalization.html)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-34-fogbow-to-rainbow`

- **Study** [Fogbow to rainbow](volumes/lib/34_fogbow_to_rainbow.glsl)
- **Physical model or feature** Scattering from small and large droplet populations
- **Method, data or observation** [Scott Prahl, miepython 3.0.2 (phase-table generator)](https://miepython.readthedocs.io/en/latest/03a_normalization.html)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-35-polarized-skylight`

- **Study** [Polarized skylight](volumes/lib/35_polarized_skylight.glsl)
- **Physical model or feature** Rayleigh polarization viewed through a rotating analyzer
- **Method, data or observation** [Experiment model and parameters](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-36-milk-pencil-beam`

- **Study** [Milk pencil beam](volumes/lib/36_milk_pencil_beam.glsl)
- **Physical model or feature** Dipole diffusion for a pencil beam incident on milk
- **Method, data or observation** [Henrik Wann Jensen, Stephen Marschner, Marc Levoy and Pat Hanrahan, dipole diffusion model](https://graphics.stanford.edu/~srm/publications/SG01-subsurf-abstract.html)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-37-marble-relief`

- **Study** [Marble relief](volumes/lib/37_marble_relief.glsl)
- **Physical model or feature** Thickness attenuation and a finite spatial filter for lateral light spread
- **Method, data or observation** [Experiment model and parameters](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-38-nebula-pair`

- **Study** [Nebula pair](volumes/lib/38_nebula_pair.glsl)
- **Physical model or feature** A reflection nebula and an emitting shell
- **Method, data or observation** [European Southern Observatory, reflection and emission nebulae](https://www.eso.org/public/images/potw2340a/)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-39-zodiacal-dust-disk`

- **Study** [Zodiacal dust disk](volumes/lib/39_zodiacal_dust_disk.glsl)
- **Physical model or feature** Sunlight scattered by a flattened interplanetary dust disk
- **Method, data or observation** [European Southern Observatory, zodiacal light and airglow](https://www.hq.eso.org/public/images/potw1614a/)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-lib-40-night-limb-airglow`

- **Study** [Night limb airglow](volumes/lib/40_night_limb_airglow.glsl)
- **Physical model or feature** Line-of-sight emission from two airglow layers
- **Method, data or observation** [European Southern Observatory, zodiacal light and airglow](https://www.hq.eso.org/public/images/potw1614a/)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

### Interface studies

All ten scenes use a shared Snell–Fresnel dielectric renderer. Their table caustics estimate irradiance from the density of transmitted light packets, following Henrik Wann Jensen’s photon-mapping principle. [Dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [Jensen, photon mapping](https://graphics.stanford.edu/~henrik/papers/ewr7/ewr7.html) · [Implementation notes](interfaces/README.md)

#### Shader `interfaces-lib-01-half-filled-tumbler`

- **Study** [Half filled tumbler](interfaces/lib/01_half_filled_tumbler.glsl)
- **Optical feature** Air, glass and water paths across the lip and waterline
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-02-oil-over-water`

- **Study** [Oil over water](interfaces/lib/02_oil_over_water.glsl)
- **Optical feature** Selective absorption in an oil layer above water
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-03-entrained-bubbles`

- **Study** [Entrained bubbles](interfaces/lib/03_entrained_bubbles.glsl)
- **Optical feature** Reversed index transitions at submerged air bubbles
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-04-fluted-crystal`

- **Study** [Fluted crystal](interfaces/lib/04_fluted_crystal.glsl)
- **Optical feature** Refraction and focusing by an outer wall with fourteen flutes
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-05-submerged-lens`

- **Study** [Submerged lens](interfaces/lib/05_submerged_lens.glsl)
- **Optical feature** A submerged biconvex inclusion with a higher refractive index
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-06-inverted-air-bell`

- **Study** [Inverted air bell](interfaces/lib/06_inverted_air_bell.glsl)
- **Optical feature** A trapped air pocket and an internal waterline in a glass dome
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-07-dye-cuvette`

- **Study** [Dye cuvette](interfaces/lib/07_dye_cuvette.glsl)
- **Optical feature** Path-length-dependent dye absorption between parallel walls
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-08-ripple-dish`

- **Study** [Ripple dish](interfaces/lib/08_ripple_dish.glsl)
- **Optical feature** Time-varying refraction by two interfering surface ripples
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [John W. M. Bush, wall meniscus](https://ocw.mit.edu/courses/18-357-interfacial-phenomena-fall-2010/04759cfc15c79928ca9f72a18b3864dd_MIT18_357F10_lec_all.pdf) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-09-pendant-drop`

- **Study** [Pendant drop](interfaces/lib/09_pendant_drop.glsl)
- **Optical feature** A water neck and drop acting as a refracting surface
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission) · [IAPWS, water index](https://iapws.org/technical-guidance/release/Rindex)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-10-dispersive-prism`

- **Study** [Dispersive prism](interfaces/lib/10_dispersive_prism.glsl)
- **Optical feature** Three representative refractive indices splitting a transmitted beam
- **Methods and physical reference** [Pharr, Jakob and Humphreys, dielectric transport](https://pbr-book.org/4ed/Reflection_Models/Specular_Reflection_and_Transmission)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

## Study reference index

These studies follow the first 150 subjects in the project’s GLSL study union list. Gökay Aydoğan directed the collection with OpenAI Codex implementation assistance. The references identify the people, institutions and works that informed a visible feature. Each entry credits the helpers used in that shader. [First 50 studies](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b) · [Next 50 studies](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b) · [Revision of studies 1–100](https://github.com/gokayfem/glsl-studies/commit/24be72aad01280892bada92e13dae79c1c6fd744)

### Mechanical parts

#### Shader `mechanical-lib-01-mating-screw-threads`

- **Study** [Mating screw threads](mechanical/lib/01_mating_screw_threads.glsl)
- **Feature and reference** Bronze nut and steel screw proportions in the cutaway coupling. [Thomson lead screws](https://www.thomsonlinear.com/downloads/screws/Lead_Screws_cten.pdf)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-02-involute-gear-pair`

- **Study** [Involute gear pair](mechanical/lib/02_involute_gear_pair.glsl)
- **Feature and reference** Shared pitch and the tooth contact along the line of action. [KHK gear fundamentals](https://khkgears.net/wp-content/uploads/2015/10/gearabc_a1.pdf)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-03-ratchet-and-pawl`

- **Study** [Ratchet and pawl](mechanical/lib/03_ratchet_and_pawl.glsl)
- **Feature and reference** Pawl pivot and locking flank in the mechanism drawing. [Henry T. Brown, *Five Hundred and Seven Mechanical Movements*, no. 225](https://507movements.com/mm_225.html)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-04-roller-chain-links`

- **Study** [Roller-chain links](mechanical/lib/04_roller_chain_links.glsl)
- **Feature and reference** Plate, bush, roller and pin assembly order. [Tsubaki roller-chain guide](https://tsubaki.eu/assets/Installation%20and%20Maintenance%20Guide_ENG%20logo.pdf)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-05-toothed-timing-belt`

- **Study** [Toothed timing belt](mechanical/lib/05_toothed_timing_belt.glsl)
- **Feature and reference** Belt pitch, pulley engagement and tensile cord. [Gates PowerGrip drive design manual](https://www.gates.com/content/dam/documents-library/catalogs/powergrip-gt3-drive-design-manual-en.pdf)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-06-closed-end-compression-spring`

- **Study** [Closed-end compression spring](mechanical/lib/06_closed_end_compression_spring.glsl)
- **Feature and reference** Closed end turns and ground seating faces. [Lee Spring heavy-duty series](https://www.leespring.com/learn-about-heavy-duty-springs) · [Lee Spring, ground ends](https://www.leespring.com/squareness-parallelism-grinding)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-07-caged-ball-bearing`

- **Study** [Caged ball bearing](mechanical/lib/07_caged_ball_bearing.glsl)
- **Feature and reference** Raceway cross-section and riveted cage halves. [NSK deep-groove bearings](https://www.nsk.com/content/dam/nsk/am/en_us/documents/bearings-americas/Deep-Groove-Ball-Bearings.pdf) · [SKF riveted cages](https://cdn.skfmediahub.skf.com/api/public/0901d196802809de/pdf_preview_medium/0901d196802809de_pdf_preview_medium.pdf)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-08-universal-joint`

- **Study** [Universal joint](mechanical/lib/08_universal_joint.glsl)
- **Feature and reference** Outside snap rings, bearing cups and perpendicular trunnions. [Spicer U-joint identification drawings](https://spicerparts.com/resources/measuring-u-joints)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-09-telescoping-tube-with-collar`

- **Study** [Telescoping tube with collar](mechanical/lib/09_telescoping_tube_with_collar.glsl)
- **Feature and reference** Ferrule, tightening nut and split compression collet. [DragonPlate telescoping collet](https://dragonplate.com/telescoping-collet-set-connects-10-id-to-1125-id)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-10-cam-and-follower`

- **Study** [Cam and follower](mechanical/lib/10_cam_and_follower.glsl)
- **Feature and reference** Roller outer ring in contact with the cam. [THK cam followers](https://www.thk.com/us/en/products/other_rotary_guides/cam_follower/)
- **Local helper or formula** [Krzysztof Narkowicz, filmic curve](THIRD_PARTY_NOTICES.md#krzysztof-narkowicz--aces-filmic-tone-mapping-curve) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `mechanical-lib-11-interleaved-hinge-knuckles`

- **Study** [Interleaved hinge knuckles](mechanical/lib/11_interleaved_hinge_knuckles.glsl)
- **Feature and reference** Hinge pin passing through alternating knuckles, with countersunk leaf fasteners. [SIMONSWERK hinge fittings](https://www.simonswerk.com/en/service/technical-information/fitting-features)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

### Construction, joinery and masonry

#### Shader `construction-lib-01-dovetail-joint`

- **Study** [Dovetail joint](construction/lib/01_dovetail_joint.glsl)
- **Feature and reference** Through tails, end pins and the slope of the dovetail. [Tim Rousseau, Center for Furniture Craftsmanship](https://www.rockler.com/learn/how-to-hand-cut-through-dovetails-video-by-cfc)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-02-mortise-and-tenon`

- **Study** [Mortise and tenon](construction/lib/02_mortise_and_tenon.glsl)
- **Feature and reference** Tenon shoulders and the offset bore for the drawbored peg. [Randall Maxey, mortise and tenon](https://woodworkersinstitute.com/mortise-and-tenon-joint/) · [Vic Tesolin, drawboring](https://woodworkersinstitute.com/drawbore-mortise-and-tenons/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-03-scarf-joint`

- **Study** [Scarf joint](construction/lib/03_scarf_joint.glsl)
- **Feature and reference** Stopped bearing faces, raised table and cross wedges. [Jim Rogers, Timber Frame HQ](https://timberframehq.com/stop-splayed-tabled-scarf/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-04-tongue-and-groove-boards`

- **Study** [Tongue-and-groove boards](construction/lib/04_tongue_and_groove_boards.glsl)
- **Feature and reference** Matching tongue and groove cut into opposite board edges. [Randall Maxey, tongue-and-groove joint](https://woodworkersinstitute.com/tongue-and-groove-joint/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-05-exposed-plywood-plies`

- **Study** [Exposed plywood plies](construction/lib/05_exposed_plywood_plies.glsl)
- **Feature and reference** Bent plywood shell and alternating veneer grain in its cut edge. [Artek bent plywood](https://www.artek.fi/en/products/armchair-42) · [Douglas Coates, photographs by John Bullar](https://woodworkersinstitute.com/the-mechanics-of-joinery-part-one/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-06-lapped-corrugated-sheet`

- **Study** [Lapped corrugated sheet](construction/lib/06_lapped_corrugated_sheet.glsl)
- **Feature and reference** Side-lap width, crest fasteners and support below the sheets. [LYSAGHT, CUSTOM ORB installation guide](https://cdn.dcs.lysaght.com/download/custom-orb-and-custom-blue-orb-brochure)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-07-standing-seam-metal-fold`

- **Study** [Standing-seam metal fold](construction/lib/07_standing_seam_metal_fold.glsl)
- **Feature and reference** Double-lock fold and concealed cleat on continuous decking. [VMZINC, double lock on a nail base](https://www.vmzinc.com/en-us/standing-seam-on-a-nail-base) · [VMZINC technical drawings](https://www.vmzinc.com/en-us/technical-support/technical-drawings)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-08-flemish-brick-bond`

- **Study** [Brick bond with recessed mortar, including Flemish bond](construction/lib/08_flemish_brick_bond.glsl)
- **Feature and reference** Full-depth headers alternating with stretchers across offset courses. [Brick Industry Association, Technical Note 30](https://www.gobrick.com/media/file/30-bonds-and-patterns-in-brickwork.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-09-wedge-shaped-arch-stones`

- **Study** [Wedge-shaped arch stones](construction/lib/09_wedge_shaped_arch_stones.glsl)
- **Feature and reference** Radial bed joints between voussoirs and bearing at the spring line. [Brick Industry Association, Technical Note 31](https://www.gobrick.com/media/file/31-brick-masonry-arches.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-10-overlapping-slate-shingles`

- **Study** [Overlapping slate shingles](construction/lib/10_overlapping_slate_shingles.glsl)
- **Feature and reference** Split slate lamination, edge thickness and grey face. [CUPA PIZARRAS](https://www.cupapizarras.com/int/natural-slate-roofing/slates/cupa2/)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-11-lead-strips-joining-stained-glass`

- **Study** [Lead strips joining stained glass](construction/lib/11_lead_strips_joining_stained_glass.glsl)
- **Feature and reference** Lead came, soldered intersections and painted details in the glass. [Victoria and Albert Museum](https://www.vam.ac.uk/articles/stained-glass-an-introduction)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-12-dry-stone-wall`

- **Study** [Dry-stone wall](construction/lib/12_dry_stone_wall.glsl)
- **Feature and reference** Bearing stones, staggered joints, packing and coping. [The Stone Trust](https://thestonetrust.org/resource-information/how-to/)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-13-clay-roof-tiles`

- **Study** [Clay roof tiles](construction/lib/13_clay_roof_tiles.glsl)
- **Feature and reference** Separate pan and cover tiles at the exposed eave. [Ludowici installation manual](https://ludowici.com/wp-content/uploads/LRT-435-Ludowici-Barrel-Tile-Installation-Manual.pdf)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-14-cobblestones`

- **Study** [Cobblestones](construction/lib/14_cobblestones.glsl)
- **Feature and reference** Porphyry colour and curved sett courses. [CED Stone](https://www.cedstone.co.uk/landscape/product-range/setts-italian-porphyry)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `construction-lib-15-glass-curtain-wall`

- **Study** [Glass curtain wall](construction/lib/15_glass_curtain_wall.glsl)
- **Feature and reference** Captured mullions, gaskets and perimeter pressure plates. [Kawneer 1600 SS](https://www.kawneer.com/products/curtain-wall/1600-ss-curtain-wall-system/)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

### Textiles

#### Shader `textiles-lib-01-stockinette-knit-loops`

- **Study** [Stockinette knit loops](textiles/lib/01_stockinette_knit_loops.glsl)
- **Feature and reference** V-shaped knit face and live stitches. [Craft Yarn Council, fig. 19, diagram courtesy of Leisure Arts](https://www.craftyarncouncil.com/files/DiscoverPDFs/017_KStSt.pdf)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-02-cable-knit-crossings`

- **Study** [Cable-knit crossings](textiles/lib/02_cable_knit_crossings.glsl)
- **Feature and reference** Two-over-two cable crossing above a reverse-stockinette ground. [Knit Picks](https://blog.knitpicks.com/podcast-283-cable-couture/)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-03-crochet-chain`

- **Study** [Crochet chain](textiles/lib/03_crochet_chain.glsl)
- **Feature and reference** One loop drawn through the preceding loop. [MIT Center for Bits and Atoms](https://akaspar.pages.cba.mit.edu/textiles-recitation/background.html)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-04-bobbin-lace-junctions`

- **Study** [Bobbin-lace junctions](textiles/lib/04_bobbin_lace_junctions.glsl)
- **Feature and reference** Thread pairs, pin positions and cross–twist–cross junctions. [Gertrude Whiting, lace sampler. Elena Naomi Kanagy-Loux, The Metropolitan Museum of Art, collection essay](https://www.metmuseum.org/perspectives/gertrude-whiting-bobbin-lace-sampler)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-05-terry-cloth-loop-pile`

- **Study** [Terry-cloth loop pile](textiles/lib/05_terry_cloth_loop_pile.glsl)
- **Feature and reference** Raised pile loops above a woven ground. [CottonWorks](https://cottonworks.com/encyclopedia-item/pile-fabric/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-06-satin-stitch-embroidery-following-a-contour`

- **Study** [Satin-stitch embroidery following a contour](textiles/lib/06_satin_stitch_embroidery_following_a_contour.glsl)
- **Feature and reference** Satin stitches changing direction around a leaf. [Royal School of Needlework](https://rsnstitchbank.org/stitch/turned-satin-stitch)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-07-zipper-teeth-and-slider`

- **Study** [Zipper teeth and slider](textiles/lib/07_zipper_teeth_and_slider.glsl)
- **Feature and reference** Element rows entering the slider’s Y-shaped channel. [YKK’s construction diagrams](https://www.ykk.com/english/ykk/tech/01.html)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-08-two-thread-lockstitch-seam`

- **Study** [Two-thread lockstitch seam](textiles/lib/08_two_thread_lockstitch_seam.glsl)
- **Feature and reference** Needle and bobbin threads interlocking between the two plies. [American & Efird’s seam guide](https://www.amefird.com/wp-content/uploads/2010/01/seam_quality_defects.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-09-quilted-batting-between-stitches`

- **Study** [Quilted batting between stitches](textiles/lib/09_quilted_batting_between_stitches.glsl)
- **Feature and reference** Layer order and changes in loft near the quilting seam. [The Quilters’ Guild](https://www.quiltersguild.org.uk/pages/quilt-making-faq/layering-your-quilt)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-10-woven-selvedge`

- **Study** [Woven selvedge](textiles/lib/10_woven_selvedge.glsl)
- **Feature and reference** Weft turning around the last warp yarn. [Canadian Conservation Institute’s illustrated textile guide](https://www.canada.ca/en/conservation-institute/services/preventive-conservation-guidelines-collections/textiles-costumes.html)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-11-unraveling-knit-with-a-dropped-stitch`

- **Study** [Unraveling knit with a dropped stitch](textiles/lib/11_unraveling_knit_with_a_dropped_stitch.glsl)
- **Feature and reference** Slack ladder rungs above the dropped live loop. [Brooklyn Tweed’s dropped-stitch demonstration](https://brooklyntweed.com/pages/how-to-knit-dropped-stitch-video-tutorial)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-12-velvet`

- **Study** [Velvet](textiles/lib/12_velvet.glsl)
- **Feature and reference** Pile direction and the reversed sheen of a pressure mark. [Kvadrat’s velours handling notes](https://www.kvadrat.dk/en/products/upholstery/8076-byram)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-13-corduroy`

- **Study** [Corduroy](textiles/lib/13_corduroy.glsl)
- **Feature and reference** Cut floats and lengthwise wales. [CottonWorks](https://cottonworks.com/encyclopedia-item/corduroy/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-14-chainmail`

- **Study** [Chainmail](textiles/lib/14_chainmail.glsl)
- **Feature and reference** Four-in-one mail with alternating solid and riveted rows. [Metropolitan Museum’s Mamluk or Ottoman mail shirt](https://resources.metmuseum.org/resources/metpublications/pdf/Islamic_Arms_and_Armor_in_The_Metropolitan_Museum_of_Art.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `textiles-lib-15-sequins`

- **Study** [Sequins](textiles/lib/15_sequins.glsl)
- **Feature and reference** Central holes, cup shape and sewing order of overlapping sequins. [Royal School of Needlework](https://rsnstitchbank.org/ajax/modal_stitchbasic/spangles-held-on-with-purls-goldwork)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

### Wear, deposits and ageing

#### Shader `wear-lib-01-directional-scuff-scratches`

- **Study** [Directional scuff scratches](wear/lib/01_directional_scuff_scratches.glsl)
- **Feature and reference** Groove floor and displaced lips in single-grit scratch cross-sections. [Science of Sharp, single-grit electron micrographs and cross-sections](https://scienceofsharp.com/2019/10/02/grit-scratches-and-sub-surface-damage-part-1/)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-02-contact-wear-on-handled-high-spots`

- **Study** [Contact wear on handled high spots](wear/lib/02_contact_wear_on_handled_high_spots.glsl)
- **Feature and reference** Polished brass high points above recessed patina. [Canadian Conservation Institute](https://www.canada.ca/en/conservation-institute/services/conservation-preservation-publications/canadian-conservation-institute-notes/care--brass-copper.html)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-03-fretting-marks-around-a-joint`

- **Study** [Fretting marks around a joint](wear/lib/03_fretting_marks_around_a_joint.glsl)
- **Feature and reference** Oxide and circumferential damage at a loaded contact. [SKF bearing failure guide, pp. 71–72](https://cdn.skfmediahub.skf.com/api/public/093168a92d25cc46/pdf_preview_medium/14219_3_EN_-_Bearing_failures_LOW_pdf_preview_medium.pdf)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-04-pitting-corrosion`

- **Study** [Pitting corrosion](wear/lib/04_pitting_corrosion.glsl)
- **Feature and reference** Pit mouths, recessed floors and localized cavities. [AMPP’s description of localized cavities](https://www.ampp.org/technical-research/impact/corrosion-basics/group-1/eight-forms-of-corrosion)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-05-copper-verdigris-runoff`

- **Study** [Copper verdigris runoff](wear/lib/05_copper_verdigris_runoff.glsl)
- **Feature and reference** Runoff trails below a weathered copper outlet. [Copper Development Association](https://archive.copper.org/applications/architecture/water_runoff_overview.php)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-06-salt-efflorescence-on-masonry`

- **Study** [Salt efflorescence on masonry](wear/lib/06_salt_efflorescence_on_masonry.glsl)
- **Feature and reference** Crystalline salt deposited on porous masonry. [Brick Industry Association Technical Note 23A](https://www.gobrick.com/media/file/23a-tn23a.pdf)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-07-hard-water-rings`

- **Study** [Hard-water rings](wear/lib/07_hard_water_rings.glsl)
- **Feature and reference** Mineral rings left by evaporating tap-water drops. [X. Li, A. R. Sanderson, S. S. Allen and R. H. Lahr, tap-water deposits](https://pubs.rsc.org/en/content/articlehtml/2020/an/c9an01624d)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-08-greasy-fingerprint-ridges`

- **Study** [Greasy fingerprint ridges](wear/lib/08_greasy_fingerprint_ridges.glsl)
- **Feature and reference** Ridge endings and bifurcations in a deposited fingerprint. [Will Chapman et al., NIST friction-ridge guidance](https://nvlpubs.nist.gov/nistpubs/specialpublications/nist.sp.1151.pdf)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-09-rain-cleaned-tracks-through-dust`

- **Study** [Rain-cleaned tracks through dust](wear/lib/09_rain_cleaned_tracks_through_dust.glsl)
- **Feature and reference** Cleared paths along a rolling drop’s track through dust. [Ghassan Abdelmagid et al., rolling-drop dust removal](https://pmc.ncbi.nlm.nih.gov/articles/PMC9060284/)
- **First commit** [1fbd084](https://github.com/gokayfem/glsl-studies/commit/1fbd084161a8014f08fa13da32fdef03c774af6b)

#### Shader `wear-lib-10-soot-spreading-above-a-vent`

- **Study** [Soot spreading above a vent](wear/lib/10_soot_spreading_above_a_vent.glsl)
- **Feature and reference** Dark deposits above the vent. [Joseph W. Lstiburek, Building Science Corporation, *Up in Smoke*](https://buildingscience.com/sites/default/files/document/bsi-114_up_in_smoke_c.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `wear-lib-11-lint-trapped-along-a-seam`

- **Study** [Lint trapped along a seam](wear/lib/11_lint_trapped_along_a_seam.glsl)
- **Feature and reference** Loose fibres accumulating at a fabric seam. [CottonWorks, *Understanding and Overcoming Pilling*](https://cottonworks.com/wp-content/uploads/2021/08/Fabric-Defects-101-Understanding-Overcoming-Pilling.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `wear-lib-12-rust-spread`

- **Study** [Rust spread](wear/lib/12_rust_spread.glsl)
- **Feature and reference** Changes from intact finish to exposed, corroded metal. [Canadian Conservation Institute, *Caring for metal objects*](https://www.canada.ca/en/conservation-institute/services/preventive-conservation/guidelines/metal-objects.html)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `wear-lib-13-lichen-growth`

- **Study** [Lichen growth](wear/lib/13_lichen_growth.glsl)
- **Feature and reference** Crustose islands on exposed rock. [Melissa Hutchison, field photographs, New Zealand Plant Conservation Network species account](https://www.nzpcn.org.nz/site/assets/files/0/57/703/rhizocarpon-geographicum-subsp-geographicum.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `wear-lib-14-melting`

- **Study** [Melting](wear/lib/14_melting.glsl)
- **Feature and reference** Air bubbles visible inside melting ice. [Meagan Wengrove and colleagues, experiments reported by Steve Lundeberg at Oregon State](https://news.oregonstate.edu/news/bursting-air-bubbles-may-play-key-role-how-glacier-ice-melts-oregon-state-research-suggests)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `wear-lib-15-charring-front`

- **Study** [Charring front](wear/lib/15_charring_front.glsl)
- **Feature and reference** Retained wood anatomy and shrinkage cracks at the advancing char front. [USDA Forest Products Laboratory, chapter 5](https://www.fpl.fs.usda.gov/documnts/fplgtr/fpl_gtr299.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `wear-lib-16-water-staining`

- **Study** [Water staining](wear/lib/16_water_staining.glsl)
- **Feature and reference** Damp discoloration and drying marks on plaster. [Hillingdon’s damp fact sheet](https://www.hillingdon.gov.uk/media/11849/Mould-and-moisture-factfile/pdf/1214265_Condensation_and_damp_leaflet_WEB.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

### Liquid behavior and water surfaces

#### Shader `liquids-lib-01-impact-splash-crown`

- **Study** [Impact splash crown](liquids/lib/01_impact_splash_crown.glsl)
- **Feature and reference** Raised rim and ligaments during the opening of an impact crown. [C. R. Constante-Amores et al., *Anatomy of a Crown Splash*, APS poster](https://assets.gfm.aps.org/64ff2e12199e4c1bbe72580c/poster/original/GFM_2023.pdf) · [Author credits and poster record](https://gfm.aps.org/meetings/dfd-2023/64ff2e12199e4c1bbe72580c)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-02-expanding-capillary-wave-packet`

- **Study** [Expanding capillary-wave packet](liquids/lib/02_expanding_capillary_wave_packet.glsl)
- **Feature and reference** Radial capillary crests in a dispersing wave packet. [Bacot et al., water-bath experiment](https://blog.espci.fr/aeddi/files/2014/06/1510.01277.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-03-coalescing-droplet-neck`

- **Study** [Coalescing droplet neck](liquids/lib/03_coalescing_droplet_neck.glsl)
- **Feature and reference** Rising neck between two sessile drops. [Hernández-Sánchez et al., side-view experiments](https://ris.utwente.nl/ws/files/6663069/PRL109_2012_e184502.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-04-rivulet-splitting-around-an-obstacle`

- **Study** [Rivulet splitting around an obstacle](liquids/lib/04_rivulet_splitting_around_an_obstacle.glsl)
- **Feature and reference** Meandering rivulets on an inclined wetting surface. [Adrian Daerr, wetting experiments](https://labo.msc.u-paris.fr/~daerr/research/wetting.html)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-05-pinned-drop-slipping-down-a-surface`

- **Study** [Pinned drop slipping down a surface](liquids/lib/05_pinned_drop_slipping_down_a_surface.glsl)
- **Feature and reference** Pinned rear cusp and the footprint of a sliding drop. [Adrian Daerr, drop and leaf photographs](https://labo.msc.u-paris.fr/~daerr/research/wetting.html) · [Nolwenn Le Grand, Adrian Daerr and Laurent Limat, sliding-drop measurements](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/abs/shape-and-motion-of-drops-sliding-down-an-inclined-plane/7AEF7AF42BC3311BB42A193FE6F44FE5)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-06-capillary-bridge-between-solids`

- **Study** [Capillary bridge between solids](liquids/lib/06_capillary_bridge_between_solids.glsl)
- **Feature and reference** Liquid waist and wetting lines between two spherical solids. [Timothy P. Farmer and James C. Bird, fig. 1](https://www.bu.edu/fluidlab/files/2016/01/Asymmetric-capillary-bridges-between-contacting-spheres.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-07-kelvin-ship-wake-behind-a-moving-point`

- **Study** [Kelvin ship wake behind a moving point](liquids/lib/07_kelvin_ship_wake_behind_a_moving_point.glsl)
- **Feature and reference** Relative directions of transverse and divergent wake crests. [NUS Centre for Remote Imaging](https://crisp.nus.edu.sg/~research/shipwakes/shipwakes.htm)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-08-shoreline-swash-and-retreat`

- **Study** [Shoreline swash and retreat](liquids/lib/08_shoreline_swash_and_retreat.glsl)
- **Feature and reference** Cross-shore motion of the runup front and the retreating waterline. [USGS Sand Key CoastCam](https://www.usgs.gov/data/usgs-coastcam-sand-key-florida-timestack-imagery-and-coordinate-data)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-09-circular-hydraulic-jump`

- **Study** [Circular hydraulic jump](liquids/lib/09_circular_hydraulic_jump.glsl)
- **Feature and reference** Thin inner film and abrupt circular rise into the roller. [F. Celestini, R. Kofman and J. Rajchenbach, APS gallery experiment](https://engage.aps.org/dfd/resources/virtual-pressroom/2010-pressroom/2010-image-gallery/image-descriptions-2010)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-10-liquid-sheet-breaking-into-ligaments`

- **Study** [Liquid sheet breaking into ligaments](liquids/lib/10_liquid_sheet_breaking_into_ligaments.glsl)
- **Feature and reference** Shape of the impinging jets and breakup of their sheet into ligaments. [Neil S. Rodrigues, Jian Gao, Jun Chen and Paul E. Sojka, APS gallery images](https://engage.aps.org/dfd/resources/virtual-pressroom/2014-pressroom/2014-image-gallery/image-descriptions-2014) · [NASA impingement diagram](https://ntrs.nasa.gov/api/citations/19950017225/downloads/19950017225.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-11-draining-vortex-funnel`

- **Study** [Draining vortex funnel](liquids/lib/11_draining_vortex_funnel.glsl)
- **Feature and reference** Air-core shape and inward-turning dye in a draining vortex. [DTU vortex experiments](https://physics.dtu.dk/research/sections/fluids/research-groups/complex-motion-in-fluids/research/instabilities)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-12-deep-water-swell`

- **Study** [Deep-water swell](liquids/lib/12_deep_water_swell.glsl)
- **Feature and reference** Long swell crests and a floating object as a scale cue. [Woods Hole Oceanographic Institution](https://www.whoi.edu/ocean-learning-hub/ocean-facts/what-causes-ocean-waves/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-13-shore-break`

- **Study** [Shore break](liquids/lib/13_shore_break.glsl)
- **Feature and reference** Overturning lip, air cavity and splash placement near impact. [Martin Erinin, Chang Liu, Xinan Liu, Wouter Mostert, Luc Deike and James Duncan, APS breaker profiles](https://gfm.aps.org/meetings/dfd-2023/6511c170199e4c13335f635a) · [M. A. Erinin et al., plunging-breaker sequence](https://www.cambridge.org/core/journals/journal-of-fluid-mechanics/article/plunging-breakers-part-2-droplet-generation/81DF5A0E35A738127B5F4FB7413F126C)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-14-rain-rings-on-a-pond`

- **Study** [Rain rings on a pond](liquids/lib/14_rain_rings_on_a_pond.glsl)
- **Feature and reference** Short impact disturbance and the outward propagation of rain rings. [Liu et al., figures 5–6](https://agupubs.onlinelibrary.wiley.com/doi/full/10.1002/2015JC010975)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `liquids-lib-15-river-riffle-over-cobbles`

- **Study** [River riffle over cobbles](liquids/lib/15_river_riffle_over_cobbles.glsl)
- **Feature and reference** Water depth, substrate and standing waves at a riffle. [River Habitat Survey field manual, section C](https://www.riverhabitatsurvey.org/RHSfiles/RHSmanual/SectionCRifflesPoolsPointBars.html)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

### Snow and ice formations

#### Shader `ice-lib-01-ribbed-icicle-growth`

- **Study** [Ribbed icicle growth](ice/lib/01_ribbed_icicle_growth.glsl)
- **Feature and reference** Transverse ripples on natural and laboratory icicles. [Chen and Morris, figure 1](https://www.physics.utoronto.ca/nonlinear/preprints/CM13.pdf) · [University of Toronto Icicle Atlas](https://www.physics.utoronto.ca/Icicle_Atlas/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-02-windward-rime-accretion`

- **Study** [Windward rime accretion](ice/lib/02_windward_rime_accretion.glsl)
- **Feature and reference** Windward shrimp-tail feathers on Mount Zao. [Podolskiy et al., figure 1](https://doi.org/10.1029/2011JD017042)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-03-clear-glaze-around-a-wire`

- **Study** [Clear glaze around a wire](ice/lib/03_clear_glaze_around_a_wire.glsl)
- **Feature and reference** Clear ice and irregular projections around a conductor. [Robert J. Shaw, NASA TM-83562, fig. 8](https://ntrs.nasa.gov/api/citations/19840012422/downloads/19840012422.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-04-needle-ice-lifting-soil`

- **Study** [Needle ice lifting soil](ice/lib/04_needle_ice_lifting_soil.glsl)
- **Feature and reference** Needle bundles joining a freezing front to its lifted soil cap. [HopsonRoad, original field photograph](https://commons.wikimedia.org/wiki/File:Anatomy_of_a_Frost_Heave-Numbered.jpg)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-05-buried-ice-lenses`

- **Study** [Buried ice lenses](ice/lib/05_buried_ice_lenses.glsl)
- **Feature and reference** Bands of segregated ice in Taber’s cylindrical silt specimen. [Stephen Taber’s specimen photograph, reproduced by Rempel, Wettlaufer and Worster, fig. 2](https://pages.uoregon.edu/rempel/jfm04re.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-06-pancake-ice-with-raised-rims`

- **Study** [Pancake ice with raised rims](ice/lib/06_pancake_ice_with_raised_rims.glsl)
- **Feature and reference** Raised rims and a mixture of separate and joined Weddell Sea floes. [Mario Hoppmann, EGU Imaggeo](https://imaggeo.egu.eu/view/3991/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-07-snowmelt-sun-cups`

- **Study** [Snowmelt sun cups](ice/lib/07_snowmelt_sun_cups.glsl)
- **Feature and reference** Shallow ablation hollows and the location of surface dirt. [Betterton, figure 2 and discussion of surface dirt](https://arxiv.org/abs/physics/0007099)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-08-penitente-spikes`

- **Study** [Penitente spikes](ice/lib/08_penitente_spikes.glsl)
- **Feature and reference** Alignment and spacing of penitentes on the Chajnantor plateau. [Babak Tafreshi, ESO](https://www.hq.eso.org/public/images/uhd_01_aec_166/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-09-refrozen-granular-crust`

- **Study** [Refrozen granular crust](ice/lib/09_refrozen_granular_crust.glsl)
- **Feature and reference** Refrozen rind above softer snow and partially fused grains. [Avalanche.org melt-freeze crust field examples](https://avalanche.org/avalanche-encyclopedia/snowpack/snow-metamorphism/melt-freeze-processes/melt-freeze-crust/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-10-compressed-footprint-with-displaced-snow`

- **Study** [Compressed footprint with displaced snow](ice/lib/10_compressed_footprint_with_displaced_snow.glsl)
- **Feature and reference** Compaction under load and displaced snow around the impression. [Floyer and Jamieson’s snow penetration experiments](https://arc.lib.montana.edu/snow-science/objects/issw-2006-555-561.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `ice-lib-11-meltwater-channels-incised-into-ice`

- **Study** [Meltwater channels incised into ice](ice/lib/11_meltwater_channels_incised_into_ice.glsl)
- **Feature and reference** Bank shape and incision of a Greenland meltwater channel. [Gleason et al.’s Greenland field measurements](https://pubs.usgs.gov/publication/70170667)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

### Plant structures

#### Shader `plants-lib-01-bark-lenticels`

- **Study** [Bark lenticels](plants/lib/01_bark_lenticels.glsl)
- **Feature and reference** Elongated lenticels on black cherry. [Michael G. Andreu, Erin M. Givens and Melissa H. Friedman, UF/IFAS](https://ask.ifas.ufl.edu/publication/FR296/pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-02-overlapping-bud-scales`

- **Study** [Overlapping bud scales](plants/lib/02_overlapping_bud_scales.glsl)
- **Feature and reference** Resinous scale margins, the side bud and leaf scar on horsechestnut. [Virginia Tech horsechestnut field sheet](https://web.uri.edu/wp-content/uploads/sites/2078/Aesculus-hippocastanum.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-03-pine-cone-opening-with-scale-angle`

- **Study** [Pine cone opening with scale angle](plants/lib/03_pine_cone_opening_with_scale_angle.glsl)
- **Feature and reference** Spiral scale insertion and moisture-dependent rotation. [Eger et al., especially Figure 1](https://advanced.onlinelibrary.wiley.com/doi/10.1002/advs.202200458)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-04-tendril-coiling-around-a-support`

- **Study** [Tendril coiling around a support](plants/lib/04_tendril_coiling_around_a_support.glsl)
- **Feature and reference** Coil reversal and spring-like free segment of the cucumber tendril. [Joshua Puzey and Sharon Gerbode, tendril images, Harvard SEAS](https://seas.harvard.edu/news/uncoiling-cucumbers-enigma)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-05-buttress-root-flare`

- **Study** [Buttress-root flare](plants/lib/05_buttress_root_flare.glsl)
- **Feature and reference** Triangular lateral faces and continuity of the buttress with the trunk. [A. R. Ennos, *Development of buttresses in rainforest trees*](https://www.cambridge.org/core/books/abs/wind-and-trees/development-of-buttresses-in-rainforest-trees-the-influence-of-mechanical-stress/50E17983E112D32506417F67776CC4F1)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-06-hanging-aerial-roots`

- **Study** [Hanging aerial roots](plants/lib/06_hanging_aerial_roots.glsl)
- **Feature and reference** Attachment and downward growth of banyan roots. [K. S. Jacob (compiler), CMC Vellore banyan field sheet](https://www.cmch-vellore.edu/wp-content/uploads/sites/14/2023/11/Banyan.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-07-recurved-stem-prickles`

- **Study** [Recurved stem prickles](plants/lib/07_recurved_stem_prickles.glsl)
- **Feature and reference** Curvature, flattened sides and attachment of rose prickles. [Friederike Gallenmüller, Amélie Feus, Kathrin Fiedler and Thomas Speck, rose-prickle morphology](https://pmc.ncbi.nlm.nih.gov/articles/PMC4667892/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-08-winged-samara-seed`

- **Study** [Winged samara seed](plants/lib/08_winged_samara_seed.glsl)
- **Feature and reference** Light through maple samara membranes, paired wings and venation. [Ned Friedman, Arnold Arboretum, *Samaras in the Sun*](https://arboretum.harvard.edu/stories/samaras-in-the-sun/) · [Silver maple (*Acer saccharinum*), botanical drawing in the US Department of Energy archive](https://lmpublicsearch.lm.doe.gov/lmsites/112377.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-09-packed-pomegranate-arils`

- **Study** [Packed pomegranate arils](plants/lib/09_packed_pomegranate_arils.glsl)
- **Feature and reference** Pale margins and chambers around the arils in cross-section. [UPOV cross-section photographs, attributes 25 and 29](https://www.upov.int/edocs/mdocs/upov/en/tc_edc_jan13/tg_pgran_proj_4.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine) · [Inigo Quilez, quadratic distance blend](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-10-seed-pod-splitting-along-a-seam`

- **Study** [Seed pod splitting along a seam](plants/lib/10_seed_pod_splitting_along_a_seam.glsl)
- **Feature and reference** A folded carpel opening along its two sutures. [Colorado State University fruit key](https://cmg.extension.colostate.edu/wp-content/uploads/sites/59/2020/01/GN-170-Identifying-Trees-and-Shrubs.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-11-sunflower-seed-head-packing`

- **Study** [Sunflower seed-head packing](plants/lib/11_sunflower_seed_head_packing.glsl)
- **Feature and reference** Disc florets and ray florets on a common receptacle. [Stephen G. Saupe, floral morphology exercises](https://faculty.csbsju.edu/SSAUPE/biol308/Lecture/flower_lab.htm)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-12-birch-bark`

- **Study** [Birch bark](plants/lib/12_birch_bark.glsl)
- **Feature and reference** Horizontal peeling and elongated lenticels on birch bark. [Kathy Wolfe and Alison Hitchcock, WSU Extension bark guide](https://s3.wp.wsu.edu/uploads/sites/2073/2020/09/Learn-to-Identify-Trees-by-Their-Bark.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-13-pine-bark-plates`

- **Study** [Pine bark plates](plants/lib/13_pine_bark_plates.glsl)
- **Feature and reference** Plates and fibrous fissures on mature ponderosa pine. [Kathy Wolfe and Alison Hitchcock, WSU Extension bark guide](https://s3.wp.wsu.edu/uploads/sites/2073/2020/09/Learn-to-Identify-Trees-by-Their-Bark.pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-14-rose-petals`

- **Study** [Rose petals](plants/lib/14_rose_petals.glsl)
- **Feature and reference** Localized petal-edge cusps and the velvet-like reflection at grazing angles. [Y. Zhang, O. Y. Cohen, M. Moshe and E. Sharon, *Geometrically frustrated rose petals*](https://pubmed.ncbi.nlm.nih.gov/40310914/) · [Y. Zhang, T. Sun, L. Xie, T. Hayashi, S. Kawabata and Y. Li, petal-surface reflectance](https://pubmed.ncbi.nlm.nih.gov/25912473/)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `plants-lib-15-strawberry`

- **Study** [Strawberry](plants/lib/15_strawberry.glsl)
- **Feature and reference** Receptacle, achenes, calyx and pedicel. [Cal Poly Strawberry Center specimen](https://strawberry.calpoly.edu/news/test-your-strawberry-anatomy-skills-part-2)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **First commit** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

### Animal surface structures

#### Shader `animal-lib-01-human-iris-fibres-responding-to-pupil-dilation`

- **Study** [Human iris fibres responding to pupil dilation](animal/lib/01_human_iris_fibres_responding_to_pupil_dilation.glsl)
- **Feature and reference** Iris zones, collarette, crypts and peripheral contraction furrows. [Wallace L. M. Alward and Reid A. Longmuir, AAO *Color Atlas of Gonioscopy*](https://www.aao.org/Assets/9f280c06-1725-428e-a633-8417000b112d/636451561934030000/gonioscopy-2008-01p001-114-final-pdf)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **Repository history** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `animal-lib-02-compound-eye-facets`

- **Study** [Compound-eye facets](animal/lib/02_compound_eye_facets.glsl)
- **Feature and reference** Hexagonal corneal lenses and bristles between facets. [M. Kryuchkov et al., atomic force microscopy of fruit fly eyes](https://pmc.ncbi.nlm.nih.gov/articles/PMC3141020/) · [Kai J. Jürgens, Maik Drechsler and Achim Paululat, fruit fly anatomical atlas](https://academic.oup.com/genetics/article/228/2/iyae129/7750380)
- **Local helper or formula** [David Hoskins, hash](THIRD_PARTY_NOTICES.md#david-hoskins--hash-without-sine)
- **Repository history** [c3a6f6c](https://github.com/gokayfem/glsl-studies/commit/c3a6f6c708fc2b2c2a74247e426fe0e7d000842b)

#### Shader `animal-lib-03-gecko-toe-pad-lamellae`

- **Study** [Gecko toe-pad lamellae](animal/lib/03_gecko_toe_pad_lamellae.glsl)
- **Feature and reference** Raised ivory lamellae follow three bent toes from ochre scutes to tapered claw tips. Subdigital pad boundaries, transverse plates and terminal digit anatomy. [Anthony P. Russell, Sonia M. Delannoy and Austin M. Garner, Integrative architecture and structural boundaries of the subdigital adhesive toe pads of Gekko gecko (Linnaeus, 1758) and guidelines for toe pad demarcation in other geckos](https://doi.org/10.1111/joa.70251) · The underside photograph informed the pale transverse pads, ochre scale patches and transition into lamellae. [Mark Moffett, Tokay Gecko Foot](https://animalsandearth.com/featured/tokay-gecko-foot-mark-moffett.html)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html) · softUnion() uses the polynomial smooth minimum to join the toe roots to the palm. [Iñigo Quilez, smooth minimum](https://iquilezles.org/articles/smin/) · [MIT notice](THIRD_PARTY_NOTICES.md#quadratic-distance-blends)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/03_gecko_toe_pad_lamellae.glsl)

#### Shader `animal-lib-04-ridged-butterfly-wing-scales`

- **Study** [Ridged butterfly wing scales](animal/lib/04_ridged_butterfly_wing_scales.glsl)
- **Feature and reference** Overlapping blue and brown scale blades lift off the membrane, with toothed tips and angle-sensitive longitudinal ridges. Scale microscopy and scatterometry informed the overlap, longitudinal sculpture and angle-sensitive blue reflection. [M. A. Giraldo and D. G. Stavenga, Brilliant iridescence of Morpho butterfly wing scales is due to both a thin film lower lamina and a multilayered upper lamina](https://pmc.ncbi.nlm.nih.gov/articles/PMC4841846/)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/04_ridged_butterfly_wing_scales.glsl)

#### Shader `animal-lib-05-radial-limpet-shell-ribs`

- **Study** [Radial limpet-shell ribs](animal/lib/05_radial_limpet_shell_ribs.glsl)
- **Feature and reference** Worn primary ribs and smaller ribs radiate from an eccentric apex and terminate at a thick fluted rim. MarLIN specimen photograph informed the cap silhouette, rock setting and radial relief. [Dr Keith Hiscock, Patella vulgata on rock](https://www.marlin.ac.uk/species/detail/1371)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/05_radial_limpet_shell_ribs.glsl)

#### Shader `animal-lib-06-chambered-nautilus-spiral`

- **Study** [Chambered nautilus spiral](animal/lib/06_chambered_nautilus_spiral.glsl)
- **Feature and reference** Recessed septa spiral into the large pearly body chamber, with a pale cut lip and striped outer wall. Bisected Nautilus pompilius specimen informed the cutaway and the relative sizes of the chambers. [Smithsonian National Museum of Natural History, Q?rius collection, Chambered Nautilus, specimen 11004283](https://qrius.si.edu/browse/object/11004283) · Cutaway specimen photograph used to check the outer aperture, polished cut edges and spacing of the septa. [Chris 73, NautilusCutawayLogarithmicSpiral.jpg](https://commons.wikimedia.org/wiki/File:NautilusCutawayLogarithmicSpiral.jpg)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/06_chambered_nautilus_spiral.glsl)

#### Shader `animal-lib-07-hinged-bivalve-shell-with-growth-lines`

- **Study** [Hinged bivalve shell with growth lines](animal/lib/07_hinged_bivalve_shell_with_growth_lines.glsl)
- **Feature and reference** A muscle scar marks the concave valve opposite the warm, ribbed exterior across a shared hinge. The illustrated specimen and hinge discussion informed the commarginal increments and shared dorsal hinge. [Warren D. Allmon and Paula M. Mikkelsen, with specimen PRI 76728 from the Paleontological Research Institution, Class Bivalvia](https://www.digitalatlasofancientlife.org/learn/mollusca/bivalvia/)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/07_hinged_bivalve_shell_with_growth_lines.glsl)

#### Shader `animal-lib-08-sea-urchin-spine-sockets`

- **Study** [Sea-urchin spine sockets](animal/lib/08_sea_urchin_spine_sockets.glsl)
- **Feature and reference** Perforated tubercles rise above granular collars between paired pore rows and plate sutures. The specimen detail informed the smooth articular bosses and smaller surrounding surface features. [Brandon Antonio Segura Torres and Priscilla Vieto Bonilla, Detalle de mamelones de erizo de mar](https://commons.wikimedia.org/wiki/File:Detalle_de_mamelones_de_erizo_de_mar.jpg) · The Toulon specimen informed the sutures and small tubercles between larger spine articulations. [Heinke Schultz, Cidaris cidaris (test, close-up)](https://www.marinespecies.org/aphia.php?p=image&pic=144452)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/08_sea_urchin_spine_sockets.glsl)

#### Shader `animal-lib-09-beetle-wing-cases-opening-along-a-seam`

- **Study** [Beetle wing cases opening along a seam](animal/lib/09_beetle_wing_cases_opening_along_a_seam.glsl)
- **Feature and reference** Separating spotted elytra expose a segmented abdomen and translucent, veined hindwings. Seven-spot ladybird anatomy, paired hardened forewings and membranous hindwings. [Kazuya Saito, Shuhei Nomura, Shuhei Yamamoto, Ryuma Niiyama and Yoji Okabe; specimen photograph by Kazuya Saito, Investigation of hindwing folding in ladybird beetles by artificial elytron transplantation and microcomputed tomography](https://www.u-tokyo.ac.jp/focus/en/press/p_20170908.html)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/09_beetle_wing_cases_opening_along_a_seam.glsl)

#### Shader `animal-lib-10-suction-cup-with-a-deformable-sealing-rim`

- **Study** [Suction cup with a deformable sealing rim](animal/lib/10_suction_cup_with_a_deformable_sealing_rim.glsl)
- **Feature and reference** One-sided pressure compresses a grooved sucker disc and buckles its raised sealing lip. The sucker section and morphology informed the flexible rim, grooved infundibulum and central orifice. [Francesca Tramacere, Alexander Kovalev, Thomas Kleinteich, Stanislav N. Gorb and Barbara Mazzolai, Structure and mechanical properties of Octopus vulgaris suckers](https://pmc.ncbi.nlm.nih.gov/articles/PMC3869157/)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/10_suction_cup_with_a_deformable_sealing_rim.glsl)

#### Shader `animal-lib-11-jointed-insect-antenna`

- **Study** [Jointed insect antenna](animal/lib/11_jointed_insect_antenna.glsl)
- **Feature and reference** A socket, scape and pedicel support a tapering, flexing series of bristled flagellomeres. SEM observations of the flagellum informed the repeated articulations and sparse sensilla. [Kosuke Tateishi, Yukihiro Nishimura, Masayuki Sakuma, Fumio Yokohari and Hidehiro Watanabe, Sensory neurons that respond to sex and aggregation pheromones in the nymphal cockroach](https://pmc.ncbi.nlm.nih.gov/articles/PMC7005046/)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/11_jointed_insect_antenna.glsl)

#### Shader `animal-lib-12-snake-scales`

- **Study** [Snake scales](animal/lib/12_snake_scales.glsl)
- **Feature and reference** Pointed, keeled scales overlap on a curved flank with a pale lateral stripe. Buff-striped keelback close-up informed the arrangement, overlap and centerline relief of individual scales. [Ashwin Baindur (AshLin), AB Keeled Scales.jpg](https://commons.wikimedia.org/wiki/File:AB_Keeled_Scales.jpg)
- **Local helper or formula** visibility() uses the published clearance-to-travel ratio in its finite shadow march. [Iñigo Quilez, Free penumbra shadows for raymarching distance fields — softshadow()](https://vodacek.zvb.cz/archiv/102.html)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/12_snake_scales.glsl)

#### Shader `animal-lib-13-fish-scales`

- **Study** [Fish scales](animal/lib/13_fish_scales.glsl)
- **Feature and reference** Smooth overlapping scale margins with concentric growth rings. The account of imbrication and circuli informed the layered cycloid plates. [Mark McGrouther, Australian Museum, Cycloid and Ctenoid Scales](https://australian.museum/learn/animals/fishes/cycloid-and-ctenoid-scales/) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, sculpt/06_scales](https://github.com/gokayfem/glsl-studies/blob/main/previews/sculpt/06_scales.jpg) · Fish anatomy and olive-to-silver flank reference. [Mark McGrouther, Australian Museum; photograph by Ian Shaw, Australian Bass, Macquaria novemaculeata](https://australian.museum/learn/animals/fishes/australian-bass-macquaria-novemaculeata-steindachner-1866/)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/animal/lib/13_fish_scales.glsl)

### Minerals and crystals

#### Shader `minerals-lib-01-agate-slice-with-bands-growing-inward-from-a-cavity`

- **Study** [Agate slice with bands growing inward from a cavity](minerals/lib/01_agate_slice_with_bands_growing_inward_from_a_cavity.glsl)
- **Feature and reference** Fine pale bands follow the irregular cavity wall. The record and Chip Clark photograph of NMNH 136385 informed the fortification cusps, rind inclusions and smoky and iron-colored bands. [Smithsonian National Museum of Natural History, photograph by Chip Clark, Agate](https://naturalhistory.si.edu/explore/collections/geogallery/10026005) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, materials/10_opal](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/10_opal.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/01_agate_slice_with_bands_growing_inward_from_a_cavity.glsl)

#### Shader `minerals-lib-02-quartz-points-lining-a-geode`

- **Study** [Quartz points lining a geode](minerals/lib/02_quartz_points_lining_a_geode.glsl)
- **Feature and reference** Six-sided violet points project inward from the pale rind. The interior view of the São Gabriel specimen informed the sparkling inner wall and recessed crystal carpet. [Stuart Humphreys, Australian Museum, Amethyst geode, D.47883](https://australian.museum/learn/minerals/mineral-factsheets/amethyst-geode/) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, interfaces/10_dispersive_prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/02_quartz_points_lining_a_geode.glsl)

#### Shader `minerals-lib-03-splitting-mica-sheets`

- **Study** [Splitting mica sheets](minerals/lib/03_splitting_mica_sheets.glsl)
- **Feature and reference** Translucent cleavage sheets peel from one edge of a mica book. The specimen account informed the flat basal sheets, transparency and clipped corners. [Dunn-Seiler Museum, Mississippi State University, December 2023: Muscovite Mica](https://www.museums.msstate.edu/specimen-of-the-month/december-2023-muscovite-mica) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, materials/20_gills](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/20_gills.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/03_splitting_mica_sheets.glsl)

#### Shader `minerals-lib-04-intergrown-pyrite-cubes`

- **Study** [Intergrown pyrite cubes](minerals/lib/04_intergrown_pyrite_cubes.glsl)
- **Feature and reference** Striations change direction across intergrown brass-colored cube faces. The collection description informed the brassy color, cubic habit and parallel striations. [University of New Brunswick, Earth Sciences Collections, Pyrite, UNB-2017-0163](https://unbgeology.lib.unb.ca/specimens/unb-2017-0163) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, sculpt/12_facetnoise](https://github.com/gokayfem/glsl-studies/blob/main/previews/sculpt/12_facetnoise.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/04_intergrown_pyrite_cubes.glsl)

#### Shader `minerals-lib-05-porous-travertine`

- **Study** [Porous travertine](minerals/lib/05_porous_travertine.glsl)
- **Feature and reference** Irregular open pores concentrate along pale calcite beds. The specimen cut parallel to bedding informed the elongated cavities and porous bands. [Oxford University Museum of Natural History; Monica T. Price (website text), Sarah Beggs and Lindsay Percival (collection imaging), Corsi 14, Travertino di Tivoli](https://www.oum.ox.ac.uk/corsi/stones/view/14) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, construction/12_dry_stone_wall](https://github.com/gokayfem/glsl-studies/blob/main/previews/construction/12_dry_stone_wall.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/05_porous_travertine.glsl)

#### Shader `minerals-lib-06-interlocking-granite-grains`

- **Study** [Interlocking granite grains](minerals/lib/06_interlocking_granite_grains.glsl)
- **Feature and reference** Pink feldspar interlocks with smoky quartz, milky plagioclase and dark biotite. The Baveno hand specimen description informed the visible four-mineral color distribution. [Cristian Cavozzi and Teresa Trua, Università di Parma (atlas creators), G-r granite (pink)](https://www.rocks.unipr.it/prodotti/granite-pink/) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, sculpt/02_polish](https://github.com/gokayfem/glsl-studies/blob/main/previews/sculpt/02_polish.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/06_interlocking_granite_grains.glsl)

#### Shader `minerals-lib-07-garnet-crystals-embedded-in-schist`

- **Study** [Garnet crystals embedded in schist](minerals/lib/07_garnet_crystals_embedded_in_schist.glsl)
- **Feature and reference** Silver foliation bends around wine-red garnet porphyroblasts. The petrographic description of sample FZ13 informed the silver matrix, reddish garnets and enveloping schistosity. [Gabriele Cruciani, Dario Fancello, Marcello Franceschelli and Daniela Rubatto, Continuous vs. discontinuous garnet growth in mylonitic micaschists from northeastern Sardinia, Italy](https://doi.org/10.1016/j.lithos.2023.107436) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, ice/05_buried_ice_lenses](https://github.com/gokayfem/glsl-studies/blob/main/previews/ice/05_buried_ice_lenses.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/07_garnet_crystals_embedded_in_schist.glsl)

#### Shader `minerals-lib-08-fossil-fragments-in-a-limestone-cut`

- **Study** [Fossil fragments in a limestone cut](minerals/lib/08_fossil_fragments_in_a_limestone_cut.glsl)
- **Feature and reference** Paired axial sections, transverse lumens and broken shell arcs in dark micrite. The polished face and close-ups of the Bucket Rocks specimen informed the dark micrite, calcite bars around axial lumens, broken ossicles and shell arcs. [The Open University, UK Virtual Microscope, Carboniferous limestone with crinoids](https://virtualmicroscope.org/content/carboniferous-limestone-crinoids) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, sculpt/02_polish](https://github.com/gokayfem/glsl-studies/blob/main/previews/sculpt/02_polish.jpg)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/08_fossil_fragments_in_a_limestone_cut.glsl)

#### Shader `minerals-lib-09-crossed-metal-bands-in-an-etched-meteorite`

- **Study** [Crossed metal bands in an etched meteorite](minerals/lib/09_crossed_metal_bands_in_an_etched_meteorite.glsl)
- **Feature and reference** Intergrown etched lamellae share one polished iron-nickel face around dark sulfide. The Ahnighito image and exhibit account informed the etched orientation domains, grain scale and contrast with iron sulfide. [American Museum of Natural History, exhibit Ahnighito image by Denis Finnin, Iron Crystals](https://www.amnh.org/exhibitions/permanent/meteorites/building-planets/iron-crystals) · Repository image used for the side-by-side visual benchmark in quality.md. [gokayfem/glsl-studies, materials/19_damascus](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/19_damascus.jpg) · Reference for the irregular, dark weathered exterior adjoining the cut face. [Smithsonian Institution, published by NASA, Iron-Nickel Meteorite from Texas with Triangle-Pattern Texture](https://science.nasa.gov/photojournal/iron-nickel-meteorite-from-texas-with-triangle-pattern-texture/)
- **Local helper or formula** randCell adapts the two xorshift/multiply mixing rounds with a 2D seed, modified constants and truncated output (Public domain). [Austin Appleby, MurmurHash3, fmix32](https://github.com/aappleby/smhasher/blob/master/src/MurmurHash3.cpp)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/09_crossed_metal_bands_in_an_etched_meteorite.glsl)

#### Shader `minerals-lib-10-branching-manganese-stains`

- **Study** [Branching manganese stains](minerals/lib/10_branching_manganese_stains.glsl)
- **Feature and reference** Fine and coarse manganese colonies share an intermittent feeder seam across a chipped, bedded limestone face. Specimen photograph guided the dark mineral deposit against the pale matrix and the branching silhouettes. [Roger Griffith (Rosser1954), Pseudofossil dendrites of manganese in limestone](https://commons.wikimedia.org/wiki/File:Pseudofossil_dendrites_of_manganese_in_limestone.jpg) · Visual benchmark for a surface-growing colony against a fractured substrate. [gokayfem/glsl-studies contributors, wear/13_lichen_growth](https://github.com/gokayfem/glsl-studies/blob/main/previews/wear/13_lichen_growth.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/10_branching_manganese_stains.glsl)

#### Shader `minerals-lib-11-oriented-inclusions-producing-a-star-sapphire`

- **Study** [Oriented inclusions producing a star sapphire](minerals/lib/11_oriented_inclusions_producing_a_star_sapphire.glsl)
- **Feature and reference** An oblique crown and low girdle enclose blue color zones. The moving six-ray silk star and the smaller surface reflection cross the dome separately. The oval blue cabochon and the three needle directions at 60 and 120 degrees informed the star and silk. [Pragati Verma (article and cabochon photograph), Meenakshi Chauhan (inclusion photomicrograph), Unusual Combination of Inclusions in Synthetic Star Sapphire](https://www.gia.edu/gems-gemology/summer-2015-gemnews-unusual-combination-inclusions-synthetic-star-sapphire) · Visual and technical benchmark for separating polished-dome reflection from refracted internal optics. [gokayfem/glsl-studies contributors, materials/10_opal](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/10_opal.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/11_oriented_inclusions_producing_a_star_sapphire.glsl)

#### Shader `minerals-lib-12-quartz-cluster`

- **Study** [Quartz cluster](minerals/lib/12_quartz_cluster.glsl)
- **Feature and reference** Refracted paths reveal neighboring prisms, healed fractures and the matrix beneath 36 differently sized crystal points. The Arkansas specimen informed the aggregation of clear crystals into a dense cluster. [James Di Loreto (Berns Quartz photograph), Smithsonian National Museum of Natural History, All Sorts of Quartz — Berns Quartz](https://naturalhistory.si.edu/education/teaching-resources/featured-collections/all-sorts-quartz) · The crystal description guided the six-sided prism, pointed termination and clear-to-milky material. [University of Minnesota, Department of Earth and Environmental Sciences, Quartz &#124; Common Minerals](https://commonminerals.esci.umn.edu/minerals-o-s/quartz) · Visual benchmark for secondary paths through transparent facets. [gokayfem/glsl-studies contributors, interfaces/04_fluted_crystal](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/04_fluted_crystal.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/12_quartz_cluster.glsl)

#### Shader `minerals-lib-13-bismuth-hopper-crystal`

- **Study** [Bismuth hopper crystal](minerals/lib/13_bismuth_hopper_crystal.glsl)
- **Feature and reference** Continuous right-angle walls join the treads. Broken corners reveal their thickness, and narrow metal lips catch the studio light. The specimen and maker description informed the right-angle hopper walls and iridescent oxide finish. [Luciteria Science, Bismuth crystals in Lucite acrylic cubes](https://www.youtube.com/watch?v=tjC38xRerwk) · Visual benchmark for metal edge highlights across connected wall sections. [gokayfem/glsl-studies contributors, construction/07_standing_seam_metal_fold](https://github.com/gokayfem/glsl-studies/blob/main/previews/construction/07_standing_seam_metal_fold.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/13_bismuth_hopper_crystal.glsl)

#### Shader `minerals-lib-14-labradorite`

- **Study** [Labradorite](minerals/lib/14_labradorite.glsl)
- **Feature and reference** A polished cleavage face sits on fractured flanks. Its elongated blue, green and amber domains flash independently as the view changes. Figure 28 and the feldspar section informed the shifting hue, dark fractures, and abrupt divisions within the flash. [Shiyun Jin, Nathan D. Renfro, Aaron C. Palke and James E. Shigley; Figure 28 photographs by Robert Weldon (A–C) and Nathan Renfro (D–E), Structures Behind the Spectacle: A Review of Optical Effects in Phenomenal Gemstones and Their Underlying Nanotextures](https://my.gia.edu/dam/migrated-assets/docs/doc1/summer-2025-phenomenal-gemstones.pdf) · Visual benchmark for internal color domains behind a polished surface. [gokayfem/glsl-studies contributors, materials/10_opal](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/10_opal.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/minerals/lib/14_labradorite.glsl)

### Paper, pigment, and print

#### Shader `print-lib-01-folded-paper-crease-with-sheet-thickness`

- **Study** [Folded paper crease with sheet thickness](print/lib/01_folded_paper_crease_with_sheet_thickness.glsl)
- **Feature and reference** A blue-coated sheet curves back around a continuous spine. The warm core follows the bend, where stretched coating reveals fibres. The far lip curls upward. The narrow hinge line and multi-ply cross section informed the rounded ridge and exposed stock thickness. [Holmen Board &amp; Paper, Creasing and folding](https://www.holmen.com/en/board-and-paper/insights/paper-academy/paperboard-creasing-and-folding/) · Visual and technical benchmark for continuity through a curved cross-section. [gokayfem/glsl-studies contributors, construction/05_exposed_plywood_plies](https://github.com/gokayfem/glsl-studies/blob/main/previews/construction/05_exposed_plywood_plies.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/01_folded_paper_crease_with_sheet_thickness.glsl)

#### Shader `print-lib-02-corrugated-cardboard-cutaway`

- **Study** [Corrugated cardboard cutaway](print/lib/02_corrugated_cardboard_cutaway.glsl)
- **Feature and reference** The slanted tear exposes uneven flute walls and frayed liner ends. On the right, a crushed flute dents the overlying liner. Single-wall construction in Figure 2 informed the two liners and the intervening fluting medium. [European Federation of Corrugated Board Manufacturers (FEFCO), Corrugated board production](https://www.fefco.org/node/1588) · Visual and technical benchmark for thin cell walls, cut boundaries and cast shadows. [gokayfem/glsl-studies contributors, materials/11_honeycomb](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/11_honeycomb.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/02_corrugated_cardboard_cutaway.glsl)

#### Shader `print-lib-03-translucent-watermark`

- **Study** [Translucent watermark](print/lib/03_translucent_watermark.glsl)
- **Feature and reference** A fine wire anchor, laid lines and chain lines become visible under a moving lamp. The folded lower corner shows the attenuation of two layers. The catalogued anchor-in-circle watermark informed the choice of wire motif. [Cooper Hewitt, Smithsonian Design Museum, Drawing, accession 1938-88-2812](https://collections.si.edu/search/detail/edanmdm%3Achndm_1938-88-2812) · The transmitted-light examination informed the variable contrast of the mark within the fibrous sheet. [Fulvia Zaninelli, Matthew J. Westerby and Kimberly Schenck (authors), Sarah Purnell (watermark imaging and tracing), National Gallery of Art, Baroque Twists and Turns: Material Evidence and the Network of Makers of a Seventeenth-Century Drawing of Giovanni Grosso](https://www.nga.gov/research/publications/facture-vol-7-change/baroque-twists-and-turns-material-evidence-and-network-makers-seventeenth-century-drawing-giovanni) · Visual and technical benchmark for visible paper structure and thickness-dependent transmission. [gokayfem/glsl-studies contributors, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/03_translucent_watermark.glsl)

#### Shader `print-lib-04-letterpress-impression-with-ink-squeeze`

- **Study** [Letterpress impression with ink squeeze](print/lib/04_letterpress_impression_with_ink_squeeze.glsl)
- **Feature and reference** An original ampersand has broad pressure flats, tapering strokes and pooled burgundy ink. Grazing light reveals the indented stock and pigment gaps. Surface microscopy of ink distribution and measured relief informed separate ink and paper-impression profiles. [Iris Bautista-Morenilla, Júlia María Olivera López, Cristina Ruiz-Recasens, Oriol Moret Viñals, Lluís Casas Duocastella and Gema Campo-Francés, Non-invasive methods for characterising letterpress prints: Surface microscopy and profilometry](https://doi.org/10.1016/j.culher.2026.01.013) · Visual and technical benchmark for cellulose relief under raking light. [gokayfem/glsl-studies contributors, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/04_letterpress_impression_with_ink_squeeze.glsl)

#### Shader `print-lib-05-offset-halftone-rosette`

- **Study** [Offset halftone rosette](print/lib/05_offset_halftone_rosette.glsl)
- **Feature and reference** Four independently registered screens build the shading of a botanical pear. Pigment overlaps darken, and the dot rims perturb the raking highlight. The illustrated AM rosette pattern informed variable dot area, fixed screen pitch, rotated color separations and the enlarged detail. [Image Permanence Institute, Rochester Institute of Technology, Illustrated Glossary: Dot Patterns](https://www.rit.edu/ipi/dp3/illustrated-glossary-dot-patterns) · Visual benchmark for fruit volume and detail underlying the four-color separation. [gokayfem/glsl-studies contributors, materials/05_citrus](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/05_citrus.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/05_offset_halftone_rosette.glsl)

#### Shader `print-lib-06-misregistered-colour-separations`

- **Study** [Misregistered colour separations](print/lib/06_misregistered_colour_separations.glsl)
- **Feature and reference** Three offset ink screens print a citrus cross-section, veined leaves and registration crosses. The offset overprints in the guide informed the colored fringes and dark overlaps. [Hot Pink Press, Risograph File Set Up Guide](https://static1.squarespace.com/static/6536646de87d8241fb0f02dc/t/696fbd3e010b245ddca95ce5/1768930622700/Risograph%2BFile%2BSet%2BUp%2BGuide%2Bby%2BHot%2BPink%2BPress.pdf) · The studio’s printed overlaid ink samples informed the density of the three intersecting screens. [Helio Press, Riso Guide](https://static1.squarespace.com/static/58107f74c534a5c1440c5ebd/t/5de76d2291057c05bf57cb9b/1575447953841/helio%2Briso%2Bguide%2Bv2.pdf) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/06_misregistered_colour_separations.glsl)

#### Shader `print-lib-07-watercolor-pigment-gathering-at-a-drying-edge`

- **Study** [Watercolor pigment gathering at a drying edge](print/lib/07_watercolor_pigment_gathering_at_a_drying_edge.glsl)
- **Feature and reference** A blue wash leaves sediment in paper valleys and a dense sloping tide line beside an earlier dilute edge. The bead of pigment at a wet wash edge informed the concentrated outer line. [Carmen Gardner, DANIEL SMITH Artists’ Materials, Four basic watercolor washes](https://danielsmith.com/tutorials/extra-fine-watercolors/four-basic-watercolor-washes/) · The authors distinguish edge darkening from pigment granulation in paper depressions. These two effects informed the separate perimeter and paper-relief terms. [Cassidy J. Curtis, Sean E. Anderson, Joshua E. Seims, Kurt W. Fleischer, and David H. Salesin, Computer-Generated Watercolor](https://grail.cs.washington.edu/projects/watercolor/) · The granular wash example and the explanation of particles lodging in the paper valleys informed the patchy sediment term. [Jodi Steele (artist), DANIEL SMITH Artists’ Materials, Enso, illustrated in What causes granulation in watercolors?](https://danielsmith.com/product-updates/primatek-watercolor/what-causes-granulation-in-watercolors/) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/07_watercolor_pigment_gathering_at_a_drying_edge.glsl)

#### Shader `print-lib-08-watercolor-backrun-bloom`

- **Study** [Watercolor backrun bloom](print/lib/08_watercolor_backrun_bloom.glsl)
- **Feature and reference** An irregular pale incursion divides into branching pigment banks over two mingled washes. The description of water entering a settling wash informed the pale displaced area and irregular dark edge. [Anthony Roebuck, Watercolor Affair, Watercolor wet on wet vs wet on dry – tutorial, tips &amp; tricks](https://www.watercoloraffair.com/watercolor-wet-on-wet-vs-wet-on-dry-tutorial-tips-tricks/) · The dampened-paper detail provided a comparison for the flowing, mingled underwash. [Winslow Homer (artist), The Metropolitan Museum of Art, Flower Garden and Bungalow, Bermuda (detail), in Watercolor](https://www.metmuseum.org/perspectives/materials-and-techniques-drawing-watercolor) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/08_watercolor_backrun_bloom.glsl)

#### Shader `print-lib-09-graphite-catching-on-paper-tooth`

- **Study** [Graphite catching on paper tooth](print/lib/09_graphite_catching_on_paper_tooth.glsl)
- **Feature and reference** Pressure-dependent hatch passes accumulate on the raised fibres of a pencil-shaded pear. The explanation of cartridge paper tooth informed the relief-dependent pencil coverage. [Jackson’s Art, A Guide to Paper](https://www.jacksonsart.com/de-de/a-guide-to-paper) · The museum’s illustrated collection of drawing implements informed the wood-sheathed graphite point. [The Metropolitan Museum of Art, Graphite, Materials and Techniques](https://www.metmuseum.org/perspectives/materials-and-techniques-drawing-graphite) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/09_graphite_catching_on_paper_tooth.glsl)

#### Shader `print-lib-10-dry-brush-bristle-skips`

- **Study** [Dry-brush bristle skips](print/lib/10_dry_brush_bristle_skips.glsl)
- **Feature and reference** A loaded flat brush leaves broken indigo trails across an ochre underlayer. The dry-brush instructions informed the concentrated color and scratchy broken marks. [Winsor &amp; Newton, Creating granulation with watercolour](https://www.winsornewton.com/en-ca/blogs/guides/granulation-techniques-watercolour) · The description of a dry brush skimming the sheet informed the exposed paper and undercolor between separated hairs. [The Metropolitan Museum of Art, Watercolor, Materials and Techniques](https://www.metmuseum.org/perspectives/materials-and-techniques-drawing-watercolor) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, fibres/04_torn_paper_edge](https://github.com/gokayfem/glsl-studies/blob/main/previews/fibres/04_torn_paper_edge.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/10_dry_brush_bristle_skips.glsl)

#### Shader `print-lib-11-combed-marbling-bands`

- **Study** [Combed marbling bands](print/lib/11_combed_marbling_bands.glsl)
- **Feature and reference** Combed veins wrap a bound cover beside the cloth hinge and exposed sheets. The nonpareil papers and comb direction informed the spacing and repeated displacement of the bands. [Laura Berretti, Marbled Arts, Catalogue of the Hand Decorated Papers](https://www.marbledarts.com/images/pdf/MARBLED_ARTS_Papers.pdf) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, materials/07_endgrain](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/07_endgrain.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/print/lib/11_combed_marbling_bands.glsl)

### Optical components

#### Shader `optics-lib-01-fresnel-lens-grooves`

- **Study** [Fresnel lens grooves](optics/lib/01_fresnel_lens_grooves.glsl)
- **Feature and reference** Individual conical ramps and risers refract a resolving target above a dark lens support. The description of individual refracting groove surfaces informed the stepped radial deflection. [Edmund Optics, Fresnel Lenses](https://www.edmundoptics.com/c/fresnel-lenses/730/) · The product record informed the transparent acrylic substrate and visible grooves. The study uses a positive optical profile. [Edmund Optics, Conical Groove Plano-Concave (PCV) Fresnel Lenses](https://www.edmundoptics.com/f/PdfExport/12508) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, interfaces/05_submerged_lens](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/05_submerged_lens.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/01_fresnel_lens_grooves.glsl)

#### Shader `optics-lib-02-lenticular-view-selector-sheet`

- **Study** [Lenticular view-selector sheet](optics/lib/02_lenticular_view_selector_sheet.glsl)
- **Feature and reference** Extruded lenslets reveal interlaced lunar and eclipse images as the camera moves. The two-image flip informed the interlaced lunar and eclipse views. [3D Products SRL, DPLenticular, Lenticular effects](https://dplenticular.com/technology/lenticular-effects/) · The extruded PETG specimen informed the finite clear backing and repeated cylindrical surface. [3D Products SRL, DPLenticular, 3D 28 LPI 37° PETG–MF lenticular sheet](https://dplenticular.com/products/3d-28-lpi-petg-mf/) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, interfaces/05_submerged_lens](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/05_submerged_lens.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/02_lenticular_view_selector_sheet.glsl)

#### Shader `optics-lib-03-ruled-diffraction-grating`

- **Study** [Ruled diffraction grating](optics/lib/03_ruled_diffraction_grating.glsl)
- **Feature and reference** A clamped ruled plate reflects the notched source slit in white and spectrally separated orders. The grating equation and plan-view groove spacing informed the angular spectrum and ruled aperture. [Christopher Palmer, Richardson Gratings / MKS Instruments, Diffraction Grating Handbook, eighth edition](https://www.newport.com/medias/sys_master/npresources/h30/h1b/9954522529822/MKS%20Diffraction%20Grating%20Handbook/MKS-Diffraction-Grating-Handbook.pdf) · The component record informed the reflective ruled face and its supporting substrate. The shader uses a visible source. [Thorlabs, Near-IR Ruled Reflective Diffraction Gratings](https://www.thorlabs.com/catalogpages/Obsolete/2022/GR50-0608.pdf) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, interfaces/10_dispersive_prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/03_ruled_diffraction_grating.glsl)

#### Shader `optics-lib-04-corner-cube-retroreflector`

- **Study** [Corner-cube retroreflector](optics/lib/04_corner_cube_retroreflector.glsl)
- **Feature and reference** Three orthogonal mirror faces return a ring source within the triangular aperture. The three perpendicular faces, six ray orders and reversed return direction informed the aperture and its off-axis response. [Thorlabs, Mounted Hollow Retroreflector Mirrors](https://www.thorlabs.com/catalogpages/Obsolete/2025/HRR201-M01.pdf) · Repository render used as the visual benchmark for material response and presentation. [gokayfem/glsl-studies, interfaces/10_dispersive_prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/04_corner_cube_retroreflector.glsl)

#### Shader `optics-lib-05-frosted-transmissive-diffuser`

- **Study** [Frosted transmissive diffuser](optics/lib/05_frosted_transmissive_diffuser.glsl)
- **Feature and reference** A tilted ground-glass disk on three supports spreads printed rings across its face. The bevel and clear edge retain sharper reflections. Ground float-glass surface and even transmitted diffusion. [Edmund Optics, Ground Glass Diffusers](https://www.edmundoptics.com/f/Ground-Glass-Diffusers/12287/) · Round ground faces with distinct polished mounting edges. [Grays Australia, Thorlabs DGK01 ground glass diffuser kit, auction specimen photographs](https://www.grays.com/lot/0180-5060247/laboratory-and-bio-tech/dgk01-1-sm1-mounted-n-bk7-ground-glass-diffuser-kit) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Fluted Crystal](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/04_fluted_crystal.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/05_frosted_transmissive_diffuser.glsl)

#### Shader `optics-lib-06-stress-fringes-between-crossed-polarizers`

- **Study** [Stress fringes between crossed polarizers](optics/lib/06_stress_fringes_between_crossed_polarizers.glsl)
- **Feature and reference** A suspended analyzer reveals the loaded polymer disk between metal noses. The overlap extinguishes the field and leaves colored bands at the contacts. Stress-induced birefringence viewed between crossed polarizers. [Harvard Natural Sciences Lecture Demonstrations, Photoelasticity](https://sciencedemonstrations.fas.harvard.edu/presentations/photoelasticity) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Dispersive Prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/06_stress_fringes_between_crossed_polarizers.glsl)

#### Shader `optics-lib-07-calcite-double-imaging`

- **Study** [Calcite double imaging](optics/lib/07_calcite_double_imaging.glsl)
- **Feature and reference** Clipped cleavage corners and internal planes break up a rotating rhombohedron. The exposed target stays single and the target seen through the top splits. Ordinary image stays fixed while the extraordinary image rotates around it. [R. Nave, HyperPhysics, Georgia State University, Calcite](https://230nsc1.phy-astr.gsu.edu/hbase/phyopt/biref3.html) · Cleaved specimen over ruler markings and a doubled printed target. [Earth Science Australia; page text credits Roger Cicala, specimen photographer unlisted, Double Vision — Iceland Spar](https://earthsci.org/story/double_vision/double_vision.html) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Dispersive Prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/07_calcite_double_imaging.glsl)

#### Shader `optics-lib-08-graded-index-rod-lens`

- **Study** [Graded-index rod lens](optics/lib/08_graded_index_rod_lens.glsl)
- **Feature and reference** Five illuminated paths cross inside a cylindrical rod on saddles. Their outgoing segments meet on a separate screen, and input tilt moves the spot. Plane-ended rod with a continuous radial index gradient that bends rays internally. [GRINTECH GmbH, Gradient Index (GRIN) Lenses – An Introduction](https://www.grintech.de/wp-content/uploads/2026/01/GRINTECH-Catalog-GRIN-Rod-Lenses-01-2026.pdf) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Dispersive Prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/08_graded_index_rod_lens.glsl)

#### Shader `optics-lib-09-privacy-microlouver-film`

- **Study** [Privacy microlouver film](optics/lib/09_privacy_microlouver_film.glsl)
- **Feature and reference** A curved laminate lifts away from a beveled display. The true camera yaw extinguishes the covered rings while the exposed display stays visible. Embedded black microlouvers limit off-axis light transmission. [3M Display Materials &amp; Systems Division, 3M Light Control Films — Application Guide](https://multimedia.3m.com/mws/media/1839616O/3m-light-control-films-app-guide-75050141359-pdf.pdf) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Dispersive Prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/09_privacy_microlouver_film.glsl)

#### Shader `optics-lib-10-cylindrical-anamorphic-lens`

- **Study** [Cylindrical anamorphic lens](optics/lib/10_cylindrical_anamorphic_lens.glsl)
- **Feature and reference** A thick plano-convex cylinder rests on four slender supports above an ink chart. Refraction on both surfaces magnifies the rings along the powered meridian. Cylindrical curvature provides magnification in one axis. [Edmund Optics, What are Cylinder Lenses?](https://www.edmundoptics.com/ViewDocument/UV_Optics_Brochure_18_web.pdf) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Dispersive Prism](https://github.com/gokayfem/glsl-studies/blob/main/previews/interfaces/10_dispersive_prism.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/10_cylindrical_anamorphic_lens.glsl)

#### Shader `optics-lib-11-overlapping-blades-of-a-variable-iris`

- **Study** [Overlapping blades of a variable iris](optics/lib/11_overlapping_blades_of_a_variable_iris.glsl)
- **Feature and reference** A cutaway cover reveals raised leaf edges and brass pivots above a fixed reticle. Opening the iris admits the outer reticle ring. Pivoting spring-steel leaves within a rigid circular iris housing. [Thorlabs, Optomechanics — Zero-Aperture Iris Diaphragms](https://www.thorlabs.com/catalogpages/V21/324.PDF) · Manufacturer photograph of compact metal shutter housing and aperture leaves. [Thorlabs, Diaphragm Shutter](https://www.thorlabs.com/newgrouppage9.cfm?objectgroup_id=17251) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Caged Ball Bearing](https://github.com/gokayfem/glsl-studies/blob/main/previews/mechanical/07_caged_ball_bearing.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/optics/lib/11_overlapping_blades_of_a_variable_iris.glsl)

### Local deformation

#### Shader `deformation-lib-01-hose-kink-with-a-collapsing-bore`

- **Study** [Hose kink with a collapsing bore](deformation/lib/01_hose_kink_with_a_collapsing_bore.glsl)
- **Feature and reference** A section through a reinforced hose shows the liner, fabric cords, wrinkled inner radius and pinching lumen. The unloaded end stays round. Cross-section ovalization and localized buckling under bending, interpreted qualitatively in a rubber hose. [Edmundo Corona and Stelios Kyriakides, An experimental investigation of the degradation and buckling of circular tubes under cyclic bending and external pressure](https://doi.org/10.1016/0263-8231%2891%2990048-N) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Caged Ball Bearing](https://github.com/gokayfem/glsl-studies/blob/main/previews/mechanical/07_caged_ball_bearing.jpg)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/deformation/lib/01_hose_kink_with_a_collapsing_bore.glsl)

#### Shader `deformation-lib-02-folding-bellows`

- **Study** [Folding bellows](deformation/lib/02_folding_bellows.glsl)
- **Feature and reference** Twelve thin paired diaphragms run between bored, drilled flanges. The welded crests stay distinct as the pitch contracts. Alternating inner and outer weld radii and solid end fittings. [VACOM, Edge Welded Bellows — Design and Connectors](https://www.vacom.net/fileadmin/user_upload/1.vacom.net/5.Downloads/5.10Katalog/VACOM_Catalog_Edge_Welded_Bellows_2021.pdf) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Caged Ball Bearing](https://github.com/gokayfem/glsl-studies/blob/main/previews/mechanical/07_caged_ball_bearing.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/deformation/lib/02_folding_bellows.glsl)

#### Shader `deformation-lib-03-soft-contact-flattening`

- **Study** [Soft contact flattening](deformation/lib/03_soft_contact_flattening.glsl)
- **Feature and reference** A steel ram presses an amber elastomer against a marked platen. The upper shoulder flattens, the body spreads and the contact radius increases. Changing rubber sphere contact radius under loading against glass. [Yoshihiro Morishita, Hiroshi Morita, Daisaku Kaneko, and Masao Doi, Contact Dynamics in the Adhesion Process between Spherical Polydimethylsiloxane Rubber and Glass Substrate](https://doi.org/10.1021/la8024155) · Repository rendering benchmark for material, lighting and camera-scale review. [gokayfem/glsl-studies, Jelly](https://github.com/gokayfem/glsl-studies/blob/main/previews/materials/04_jelly.jpg)
- **Local helper or formula** [Inigo Quilez, distance formulation](#distance-formulas)
- **Repository history** [File history](https://github.com/gokayfem/glsl-studies/commits/main/deformation/lib/03_soft_contact_flattening.glsl)

## Supporting GLSL files

Shared functions, renderer stages, examples and numerical checks have their own source records.

#### Shader `common-checks-geometry`

- **GLSL source** [common/checks/geometry.glsl](common/checks/geometry.glsl)
- **Contribution and references** Project checks for the wind coordinate transforms, engraved profiles and cylindrical coating geometry. [Wind model](common/WIND.md) · [Sculpt tools](sculpt/TOOLS.md)
- **First commit** [527923f](https://github.com/gokayfem/glsl-studies/commit/527923f599b06ff1e995d923c492f547366178b3)

#### Shader `common-examples-wind-cable`

- **GLSL source** [common/examples/wind_cable.glsl](common/examples/wind_cable.glsl)
- **Contribution and references** Project cable example using the shared wind deformation. [Wind model and assembly](common/WIND.md)
- **First commit** [c38aa85](https://github.com/gokayfem/glsl-studies/commit/c38aa85396d2ef20b89a486575debcbd091ff5ea)

#### Shader `common-wind`

- **GLSL source** [common/wind.glsl](common/wind.glsl)
- **Contribution and references** Shared damped-spring wind response and instance deformation. Leaf flutter observations by Tadrist, Julio, Saudreau and de Langre, and leaf reconfiguration measurements by Steven Vogel. [Wind model](common/WIND.md) · [Research notes](leaves/GINKGO_WIND.md)
- **First commit** [525e9b9](https://github.com/gokayfem/glsl-studies/commit/525e9b91d3439555e534dc7b478fb55ed7b3306e)

#### Shader `interfaces-checks-reflection`

- **GLSL source** [interfaces/checks/reflection.glsl](interfaces/checks/reflection.glsl)
- **Contribution and references** Project checks of reflected paths, Fresnel splitting and attenuation over a known distance. [Reflected-path check](interfaces/README.md#numerical-checks)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `interfaces-checks-tumbler`

- **GLSL source** [interfaces/checks/tumbler.glsl](interfaces/checks/tumbler.glsl)
- **Contribution and references** Project checks of Fresnel reflectance, the critical angle, medium order and surface intersections. [Tumbler check](interfaces/README.md#numerical-checks)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-examples-receiver-frag`

- **GLSL source** [interfaces/examples/receiver.frag.glsl](interfaces/examples/receiver.frag.glsl)
- **Contribution and references** Normalized flux-deposition kernel for the planar caustic map. The receiver follows Henrik Wann Jensen’s photon-density estimation principle. [Receiver method](interfaces/README.md#table-caustic-pass)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-examples-receiver-vert`

- **GLSL source** [interfaces/examples/receiver.vert.glsl](interfaces/examples/receiver.vert.glsl)
- **Contribution and references** Packet tracing and table-hit projection for the planar caustic map. Method reference: Henrik Wann Jensen, photon mapping. [Receiver method](interfaces/README.md#table-caustic-pass)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-examples-render`

- **GLSL source** [interfaces/examples/render.glsl](interfaces/examples/render.glsl)
- **Contribution and references** Project camera pass assembling dielectric paths and table illumination. [Camera setup](interfaces/README.md#camera-pass) · [Optical methods](interfaces/README.md#optical-assumptions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-examples-transport`

- **GLSL source** [interfaces/examples/transport.glsl](interfaces/examples/transport.glsl)
- **Contribution and references** Dielectric ray transport, Fresnel reflection and Beer–Lambert attenuation. Pharr, Jakob and Humphreys, *Physically Based Rendering*. [Transport assumptions](interfaces/README.md#optical-assumptions)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `interfaces-lib-00-common`

- **GLSL source** [interfaces/lib/00_common.glsl](interfaces/lib/00_common.glsl)
- **Contribution and references** Vessel and medium queries. The wall-meniscus profile uses the linearized model described by John W. M. Bush. [Interfacial phenomena and implementation notes](interfaces/README.md#optical-assumptions) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `materials-lib-00-common`

- **GLSL source** [materials/lib/00_common.glsl](materials/lib/00_common.glsl)
- **Contribution and references** Hash by David Hoskins. Voronoi border distance, smooth minimum and distance primitives after Inigo Quilez. The project computes noise gradients by differentiating lattice interpolation. Bias and gain after Christophe Schlick. [Function credits](#code-adapted-from-published-snippets) · [Methods](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `materials-lib-00-fibre`

- **GLSL source** [materials/lib/00_fibre.glsl](materials/lib/00_fibre.glsl)
- **Contribution and references** Ribbon and subpixel technique after Yuri Artiukh (akella), *Cocoon*. Scattering after Marschner et al., pigment absorption after Chiang et al., and curve interpolation after Catmull and Rom. [Sources by method](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-examples-curved-finish`

- **GLSL source** [sculpt/examples/curved_finish.glsl](sculpt/examples/curved_finish.glsl)
- **Contribution and references** Project specimens comparing engraved flat and cylindrical stock. Uses the engraving study and cylindrical coating operator. [Sculpt tools](sculpt/TOOLS.md) · [Inigo Quilez, distance formulation](#distance-formulas)
- **First commit** [527923f](https://github.com/gokayfem/glsl-studies/commit/527923f599b06ff1e995d923c492f547366178b3)

#### Shader `sculpt-examples-tool-studies`

- **GLSL source** [sculpt/examples/tool_studies.glsl](sculpt/examples/tool_studies.glsl)
- **Contribution and references** Project renderer for sculpt tools 21–28. Surface noise and box distance functions come from the sculpt common layer, and engraved paths reuse study 16. [Assembly](sculpt/TOOLS.md#reproducing-the-gallery)
- **First commit** [fd147f9](https://github.com/gokayfem/glsl-studies/commit/fd147f9ae2d435a606bc7e4523c6ca61a3b302c5)

#### Shader `sculpt-lib-00-common`

- **GLSL source** [sculpt/lib/00_common.glsl](sculpt/lib/00_common.glsl)
- **Contribution and references** Hash by David Hoskins. Voronoi border distance, smooth minimum and distance primitives after Inigo Quilez. The project computes noise gradients by differentiating lattice interpolation. Bias and gain after Christophe Schlick. [Function credits](#code-adapted-from-published-snippets) · [Methods](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-lib-00-fibre`

- **GLSL source** [sculpt/lib/00_fibre.glsl](sculpt/lib/00_fibre.glsl)
- **Contribution and references** Ribbon and subpixel technique after Yuri Artiukh (akella), *Cocoon*. Scattering after Marschner et al., pigment absorption after Chiang et al., and curve interpolation after Catmull and Rom. [Sources by method](#methods-shared-by-several-studies)
- **First commit** [9371b5e](https://github.com/gokayfem/glsl-studies/commit/9371b5ef93e4b686ae6bb4f07c16c1de0ab9d7b8)

#### Shader `sculpt-operators-cylinder-coating`

- **GLSL source** [sculpt/operators/cylinder_coating.glsl](sculpt/operators/cylinder_coating.glsl)
- **Contribution and references** Project cylindrical coordinate chart, engraved stroke and layered coating operator. [Curved-surface specimens](sculpt/examples/curved_finish.glsl)
- **First commit** [527923f](https://github.com/gokayfem/glsl-studies/commit/527923f599b06ff1e995d923c492f547366178b3)

#### Shader `volumes-checks-emission`

- **GLSL source** [volumes/checks/emission.glsl](volumes/checks/emission.glsl)
- **Contribution and references** Project checks of the integrated source over transparent and absorbing segments. [Emission model](volumes/README.md#studies-1120)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-checks-experiments`

- **GLSL source** [volumes/checks/experiments.glsl](volumes/checks/experiments.glsl)
- **Contribution and references** Project numerical checks for lidar, gating, dye excitation, prism deviation, diffraction, disk sampling and diffusion. [Models and checks](volumes/README.md#models-source-data-and-checks)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-checks-slab`

- **GLSL source** [volumes/checks/slab.glsl](volumes/checks/slab.glsl)
- **Contribution and references** Project homogeneous-slab checks of Beer–Lambert transport and Henyey–Greenstein phase normalization. [Numerical checks](volumes/README.md#numerical-checks)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-examples-components`

- **GLSL source** [volumes/examples/components.glsl](volumes/examples/components.glsl)
- **Contribution and references** RGB emission, direct scattering and optional second scattering. Transport after Pharr, Jakob and Humphreys, with Henyey–Greenstein and Rayleigh phase functions. [Volume transport](volumes/README.md#studies-1120)
- **First commit** [fea3a34](https://github.com/gokayfem/glsl-studies/commit/fea3a343be5523ada7aaf093e3d1f7b4159a8298)

#### Shader `volumes-examples-experiment-common`

- **GLSL source** [volumes/examples/experiment_common.glsl](volumes/examples/experiment_common.glsl)
- **Contribution and references** Project helpers for sky radiance, refraction at ice prisms, dielectric Fresnel transmission and finite-source sampling. [Optical models and references](volumes/README.md#models-source-data-and-checks)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-examples-experiment-render`

- **GLSL source** [volumes/examples/experiment_render.glsl](volumes/examples/experiment_render.glsl)
- **Contribution and references** Project fragment entry point, exposure and display transform for the optical experiments. [Experiment setup](volumes/README.md#studies-2140)
- **First commit** [59edae8](https://github.com/gokayfem/glsl-studies/commit/59edae8fe5afd2966f449296cb4ee51f249495cc)

#### Shader `volumes-examples-render`

- **GLSL source** [volumes/examples/render.glsl](volumes/examples/render.glsl)
- **Contribution and references** Single-scattering path integration using Beer–Lambert transmittance and the Henyey–Greenstein phase function. [Transport after Pharr, Jakob and Humphreys](volumes/README.md#transport-in-studies-0110)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

#### Shader `volumes-lib-00-common`

- **GLSL source** [volumes/lib/00_common.glsl](volumes/lib/00_common.glsl)
- **Contribution and references** Shared Beer–Lambert transmittance, Henyey–Greenstein phase, density noise and light helpers. [Volume transport and references](volumes/README.md#transport-in-studies-0110)
- **First commit** [fca1578](https://github.com/gokayfem/glsl-studies/commit/fca157879abeb3cb34c917a8ed733c96f5f321ac)

## Further reading

These publications provide additional context for the named studies.

| Study | Subject reference |
| --- | --- |
| Involute gear pair | Brian Dengel, KHK USA. Tooth contact along the line of action and the relationship between pitch and pressure angle. [Gear Mesh and Tooth Modifications](https://khkgears.us/media/bn2liunc/gear-solutions_khk_gear-mesh-and-tooth-modifications.pdf) |
| Flemish brick bond | Brick Industry Association. Figure 1 shows how headers and stretchers alternate within a course. [Technical Notes 30, Bonds and Patterns in Brickwork](https://www.gobrick.com/media/file/30-bonds-and-patterns-in-brickwork.pdf) |
| Stockinette knit loops | Craft Yarn Council. Figure 19 shows the columns of V-shaped loops on the knit face. Diagram courtesy of Leisure Arts. [Stockinette Stitch](https://www.craftyarncouncil.com/files/DiscoverPDFs/017_KStSt.pdf) |
| Pitting corrosion and fretting marks | Association for Materials Protection and Performance. Its illustrated guide compares localized cavities with wear at contacting surfaces. [Forms of Corrosion](https://www.ampp.org/technical-research/what-is-corrosion/forms-of-corrosion) |
| Lichen growth | The U.S. National Park Service illustrates crustose, foliose and fruticose growth forms. [Lichens at Katahdin Woods and Waters](https://www.nps.gov/kaww/lichens.htm) |
| Kelvin ship wake | Marc Rabaud and Frédéric Moisy compare observed wake angles with the classical Kelvin wedge. [Ship Wakes: Kelvin or Mach Angle?](https://journals.aps.org/prl/abstract/10.1103/PhysRevLett.110.214503) |
| Windward rime and clear glaze | The World Meteorological Organization distinguishes rime, clear ice and glaze by the properties of the deposit. [International Cloud Atlas, Icing](https://cloudatlas.wmo.int/en/icing.html) |
| Pine cone opening | Étienne Reyssat and L. Mahadevan measure how a cone scale bends as it dries and wets. [Hygromorphs](https://pmc.ncbi.nlm.nih.gov/articles/PMC2838359/) |
| Compound-eye facets | Microscopy shows the packing of individual corneal lenses across the fruit fly eye. [Analysis of the corneal surface of Drosophila](https://pmc.ncbi.nlm.nih.gov/articles/PMC3141020/) |
