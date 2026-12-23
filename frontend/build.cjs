const fs = require("node:fs");
const path = require("node:path");
const esbuild = require("esbuild");
const root = path.join(__dirname, "../php-portal/assets");

// Resolve packages relative to the importing file, including in restricted Windows workspaces.
const localFiles = {
  name: "source-files",
  setup(build) {
    build.onResolve({ filter: /.*/ }, ({ importer, path: specifier }) => {
      const dir = importer ? path.dirname(importer) : __dirname;
      const file = specifier.startsWith(".")
        ? require.resolve(path.resolve(dir, specifier))
        : require.resolve(specifier, { paths: [dir] });
      return { path: file, namespace: "src" };
    });
    build.onLoad({ filter: /.*/, namespace: "src" }, ({ path: file }) => ({
      contents: fs.readFileSync(file, "utf8"),
      loader: file.endsWith(".css") ? "css" : file.endsWith(".jsx") ? "jsx" : "js",
    }));
  },
};

async function bundle() {
  const result = await esbuild.build({
    entryPoints: { portal: "./portal.jsx" }, outdir: root,
    bundle: true, minify: true, target: "es2020", jsx: "automatic",
    define: { "process.env.NODE_ENV": '"production"' },
    plugins: [localFiles], write: false, legalComments: "inline",
  });
  fs.mkdirSync(root, { recursive: true });
  for (const file of result.outputFiles) fs.writeFileSync(file.path, file.contents);
  const licenses = ["react", "react-dom", "scheduler"].map(name => {
    const directory = path.dirname(require.resolve(name));
    return name + "\n" + fs.readFileSync(path.join(directory, "LICENSE"), "utf8");
  });
  fs.writeFileSync(path.join(root, "licenses.txt"), licenses.join("\n"));
}

bundle().catch(error => { console.error(error); process.exitCode = 1; });
