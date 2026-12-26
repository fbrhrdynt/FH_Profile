// Builds the review preview into dist/. Needs esbuild, react and react-dom on NODE_PATH
// (or installed here). React goes into vendor.js; app.js stays readable.

import { copyFileSync, cpSync, mkdirSync, readFileSync, statSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const nodePaths = (process.env.NODE_PATH ?? "").split(":").filter(Boolean);
const esbuild = require(require.resolve("esbuild", { paths: [here, ...nodePaths] }));

const out = join(here, "dist");
mkdirSync(out, { recursive: true });
const shared = { bundle: true, format: "iife", target: "es2020", nodePaths, logLevel: "warning" };
const define = { "process.env.NODE_ENV": '"production"' };

await esbuild.build({
  ...shared, define, minify: true, legalComments: "eof", outfile: join(out, "vendor.js"),
  stdin: {
    resolveDir: here,
    contents: `import * as React from "react";
      import * as ReactDOM from "react-dom";
      import * as ReactDOMClient from "react-dom/client";
      import * as JSXRuntime from "react/jsx-runtime";
      window.__vendor = { React, ReactDOM, ReactDOMClient, JSXRuntime };`,
  },
});

const GLOBALS = { react: "React", "react-dom": "ReactDOM", "react-dom/client": "ReactDOMClient", "react/jsx-runtime": "JSXRuntime" };
const useVendor = {
  name: "use-vendor",
  setup(build) {
    build.onResolve({ filter: /^react(\/jsx-runtime|-dom(\/client)?)?$/ }, (args) => ({ path: args.path, namespace: "vendor" }));
    build.onLoad({ filter: /.*/, namespace: "vendor" }, (args) => ({ contents: `module.exports = window.__vendor.${GLOBALS[args.path]};` }));
  },
};

await esbuild.build({
  ...shared, define, jsx: "automatic", charset: "utf8", plugins: [useVendor],
  entryPoints: [join(here, "src/main.tsx")], outfile: join(out, "app.js"),
});

copyFileSync(join(here, "src/index.html"), join(out, "index.html"));
copyFileSync(join(here, "src/styles.css"), join(out, "styles.css"));
cpSync(join(here, "src/fonts"), join(out, "fonts"), { recursive: true });

for (const file of ["index.html", "styles.css", "app.js", "vendor.js"]) {
  console.log(`${file.padEnd(12)} ${(statSync(join(out, file)).size / 1024).toFixed(0).padStart(5)} KB`);
}
if (!readFileSync(join(out, "app.js"), "utf8").includes("window.__vendor")) throw new Error("app.js bundled React by mistake");
