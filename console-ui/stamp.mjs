// Records which sources the built page was made from; a Python test compares them.
import { createHash } from "node:crypto";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";

const names = ["index.html", "package.json", "package-lock.json", "vite.config.js",
  "public/favicon.svg",
  ...readdirSync("src").map((name) => `src/${name}`)].sort();
const hash = createHash("sha256");
for (const name of names) {
  const text = readFileSync(name, "utf8").replaceAll("\r\n", "\n");
  hash.update(`${name}\n${createHash("sha256").update(text).digest("hex")}\n`);
}
writeFileSync("../src/copilot/console/static/build.json",
  JSON.stringify({ sources: names, sha256: hash.digest("hex") }, null, 2) + "\n");
