// OpenVector bridge for the Vectorise tool: trace one picture once with OpenVector's engine
// (npm "openvector", installed in .cache/envs/openvector) and save it in every format asked for.
// stdin:  {image, outdir, controls: {advanced, category, quality, paletteMode, colorCount, backgroundMode,
//          palette, sensitivity, antiAlias, complexity, minimumPixels, artifactRejection, clusterColors,
//          smoothness, detectCorners, curveComplexity, smoothingAntiAlias}, shrink, formats: ["svg", ...],
//          export: {layout, thinStroke, compact, curveMode}}
// stdout: {files, paletteCount, settings, width, height}
import { existsSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const here = path.dirname(new URL(import.meta.url).pathname);
const require = createRequire(path.resolve(here, "../../.cache/envs/openvector/package.json"));
const { CoreSession } = await import(require.resolve("openvector"));

const job = JSON.parse(readFileSync(0, "utf8"));
const session = new CoreSession();
const doc = session.createDocument();
const ext = path.extname(job.image).toLowerCase() === ".png" ? ".png" : ".png";
doc.setSource(readFileSync(job.image), "picture.png");
if (job.shrink) doc.shrinkSource();
const result = doc.runBatchImage({ ...job.controls, extension: ext });
if (result.fitting?.status !== undefined && result.fitting.status !== 0 && !result.state?.fittingComplete) {
  throw new Error(`fitting did not complete (status ${result.fitting.status})`);
}
const files = [];
for (const format of job.formats) {
  const name = `vector.${format}`;
  const target = path.join(job.outdir, name);
  if (existsSync(target)) rmSync(target);   // saveVector never overwrites
  const saved = doc.saveVector(target, job.export || {});
  if (saved.status !== 0 || saved.error) throw new Error(`${format}: ${saved.error?.message ?? `status ${saved.status}`}`);
  files.push(name);
}
const s = doc.snapshot({});
console.log(JSON.stringify({ files, paletteCount: result.paletteCount, settings: result.settings,
  width: s.width ?? null, height: s.height ?? null }));
