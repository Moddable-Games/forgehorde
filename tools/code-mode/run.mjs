// Code Mode sandbox: runs one agent-written script in QuickJS (WebAssembly).
//
// The script has no network, files, processes or timers of its own. Everything it does
// goes through one host function: a request written to stdout as a JSON line, answered by
// ForgeHorde on stdin. ForgeHorde makes the call as the agent (its key's scopes, its audit
// lines), so this process never holds a key.
//
// stdin, first line: {"mode": "search" | "execute", "code": "...", "catalog": {...},
//                     "cpu_ms": 10000, "memory_mb": 64}
// stdout lines:      {"t": "call", "id": n, "fn": "...", "args": {...}}
//                    {"t": "log", "line": "..."}
//                    {"t": "done", "value": ...} | {"t": "error", "message": "..."}
// stdin, later:      {"id": n, "ok": true, "value": ...} | {"id": n, "ok": false, "error": "..."}

import { createInterface } from "node:readline";
import { newQuickJSWASMModuleFromVariant, shouldInterruptAfterDeadline } from "quickjs-emscripten-core";
import variant from "@jitl/quickjs-wasmfile-release-sync";

const out = (msg) => process.stdout.write(JSON.stringify(msg) + "\n");
const lines = createInterface({ input: process.stdin });
const waiting = new Map();   // call id -> deferred promise inside QuickJS
let setup = null, nextId = 1, context = null;

// The API a script sees. Every function returns a promise.
const PRELUDE = `
const __call = (fn, args) => __host(JSON.stringify({ fn, args: args === undefined ? {} : args })).then((s) => JSON.parse(s));
const forge = Object.freeze({
  tools: () => __call("tools"),
  run: (tool, inputs = {}, options = {}) => __call("run", { tool, inputs, ...options }),
  start: (tool, inputs = {}, options = {}) => __call("start", { tool, inputs, ...options }),
  wait: (job) => __call("wait", { job }),
  output: (job, name) => __call("output", { job, name }),
  file: (job, name) => "job:" + job + "/" + name,
  call: (name, args = {}) => __call("call", { name, args }),
});
const console = Object.freeze({
  log: (...parts) => __log(parts.map((p) => (typeof p === "string" ? p : JSON.stringify(p))).join(" ")),
});
`;

async function main(init) {
  const QuickJS = await newQuickJSWASMModuleFromVariant(variant);
  const runtime = QuickJS.newRuntime();
  runtime.setMemoryLimit((init.memory_mb || 64) * 1024 * 1024);
  runtime.setMaxStackSize(1024 * 1024);
  const cpu = init.cpu_ms || 10000;
  // A fresh CPU budget for each stretch of script code, so waiting on a job costs nothing
  // but a loop that never yields is stopped.
  const budget = () => runtime.setInterruptHandler(shouldInterruptAfterDeadline(Date.now() + cpu));
  const vm = runtime.newContext();
  context = vm;

  const log = vm.newFunction("__log", (h) => { out({ t: "log", line: String(vm.dump(h)).slice(0, 2000) }); });
  vm.setProp(vm.global, "__log", log);
  log.dispose();

  const host = vm.newFunction("__host", (h) => {
    const request = JSON.parse(vm.dump(h));
    const deferred = vm.newPromise();
    const id = nextId++;
    waiting.set(id, deferred);
    out({ t: "call", id, fn: request.fn, args: request.args });
    deferred.settled.then(() => { budget(); runtime.executePendingJobs(); });
    return deferred.handle;
  });
  vm.setProp(vm.global, "__host", host);
  host.dispose();

  if (init.mode === "search") {
    const catalog = vm.unwrapResult(vm.evalCode("(" + JSON.stringify(init.catalog || {}) + ")"));
    vm.setProp(vm.global, "catalog", catalog);
    catalog.dispose();
  }

  budget();
  vm.unwrapResult(vm.evalCode(PRELUDE)).dispose();
  const started = vm.evalCode(`(async () => {\n${init.code}\n})()`, "script.js");
  if (started.error) {
    const err = vm.dump(started.error);
    started.error.dispose();
    return out({ t: "error", message: describe(err) });
  }
  const settled = vm.resolvePromise(started.value);
  started.value.dispose();
  runtime.executePendingJobs();
  const result = await settled;
  if (result.error) {
    const err = vm.dump(result.error);
    result.error.dispose();
    out({ t: "error", message: describe(err) });
  } else {
    const value = vm.dump(result.value);
    result.value.dispose();
    out({ t: "done", value: value === undefined ? null : value });
  }
  for (const d of waiting.values()) d.dispose();
  vm.dispose();
  runtime.dispose();
}

function describe(err) {
  if (err && typeof err === "object") return [err.name, err.message].filter(Boolean).join(": ") || JSON.stringify(err);
  return String(err);
}

lines.on("line", (line) => {
  if (!setup) {
    setup = main(JSON.parse(line)).then(
      () => process.exit(0),
      (e) => { out({ t: "error", message: describe(e) }); process.exit(1); });
    return;
  }
  const reply = JSON.parse(line);
  const deferred = waiting.get(reply.id);
  if (!deferred) return;
  waiting.delete(reply.id);
  const vm = context;
  if (reply.ok) {
    const s = vm.newString(JSON.stringify(reply.value === undefined ? null : reply.value));
    deferred.resolve(s);
    s.dispose();
  } else {
    const e = vm.newError(String(reply.error));
    deferred.reject(e);
    e.dispose();
  }
});
