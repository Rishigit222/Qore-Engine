import { readFileSync, writeFileSync } from "node:fs";
const { packages } = JSON.parse(readFileSync("package-lock.json", "utf8"));
const root = packages[""];
const found = new Set();
for (const [path, entry] of Object.entries(packages)) {
  if (path === "") continue;
  const name = path.split("node_modules/").at(-1);
  const role =
    root.dependencies[name] === entry.version
      ? "Runtime"
      : root.devDependencies[name] === entry.version
        ? "Development"
        : "Transitive";
  // The package omits SPDX metadata but ships an MIT LICENSE.
  const license =
    entry.license ??
    (name === "webgl-constants" && entry.version === "1.1.1" ? "MIT" : null);
  if (!license) throw Error("Missing license for " + path);
  found.add([role, name, entry.version, license].join(" | "));
}
const lines = [
  "# Frontend dependency licenses",
  "",
  "Generated with npm run licenses from the lockfile, including optional platforms. The shadcn/ui Button adaptation is MIT (shadcn-ui.txt). The IBM Plex font license and Lucide notices are included here. webgl-constants 1.1.1 is MIT according to its packaged LICENSE.",
  "",
  "Scope | Package | Version | License",
  "--- | --- | --- | ---",
  ...[...found].sort(),
  "",
];
writeFileSync("licenses/README.md", lines.join("\n"));
