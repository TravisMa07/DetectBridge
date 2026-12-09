import { build } from "esbuild";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import path from "node:path";
const require = createRequire(import.meta.url);
const notices = await Promise.all(
  ["react", "react-dom", "scheduler"].map(async (name) => {
    const license = path.join(
      path.dirname(require.resolve(name + "/package.json")),
      "LICENSE",
    );
    return name + "\n" + (await readFile(license, "utf8"));
  }),
);
await build({
  entryPoints: ["src.tsx"],
  bundle: true,
  minify: true,
  outfile: "dist/admin.js",
  banner: { js: "/*!\n" + notices.join("\n") + "\n*/" },
});
