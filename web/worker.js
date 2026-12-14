// Runs Pyodide (Python in WebAssembly) off the main thread and imports the real aml package.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";
importScripts(PYODIDE + "pyodide.js");

const FILES = ["aml/__init__.py", "aml/config.py", "aml/generate.py", "aml/scenarios.py",
  "aml/scoring.py", "aml/evaluate.py", "aml/casefile.py"];

let py, bridge;
const say = (msg) => postMessage({ type: "status", msg });

async function boot(base) {
  say("Downloading Python (about 10 MB, cached after the first visit)…");
  py = await loadPyodide({ indexURL: PYODIDE });
  say("Loading numpy and pandas…");
  await py.loadPackage(["numpy", "pandas"], { messageCallback: () => {} });
  say("Loading the aml package from this repo…");
  py.FS.mkdirTree("/home/pyodide/aml");
  for (const f of [...FILES, "web/bridge.py"]) {
    const r = await fetch(base + f, { cache: "no-cache" });
    if (!r.ok) throw new Error("Could not fetch " + f);
    const dest = f.startsWith("web/") ? "/home/pyodide/" + f.slice(4) : "/home/pyodide/" + f;
    py.FS.writeFile(dest, await r.text());
  }
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
  bridge = py.pyimport("bridge");
}

onmessage = async (e) => {
  const { id, fn, args, base } = e.data;
  try {
    if (fn === "boot") {
      await boot(base);
      postMessage({ id, ok: true, result: bridge.defaults() });
      return;
    }
    const out = bridge[fn](...(args || []));
    postMessage({ id, ok: true, result: out });
  } catch (err) {
    postMessage({ id, ok: false, error: String(err && err.message || err).split("\n").slice(-3).join(" ") });
  }
};
