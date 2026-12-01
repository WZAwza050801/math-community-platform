const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { wrap } = require("node:module");
const { Script } = require("node:vm");
const test = require("node:test");

const root = path.resolve(__dirname, "..");

function walk(directory) {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    if (entry.name === "node_modules") return [];
    const file = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(file) : [file];
  });
}

const files = walk(root);

test("app manifest routes and tab entries resolve to local page files", () => {
  const app = JSON.parse(fs.readFileSync(path.join(root, "app.json"), "utf8"));
  const routes = new Set(app.pages);
  const tabRoutes = app.tabBar.list.map((item) => item.pagePath);

  assert.equal(routes.size, app.pages.length, "page routes must be unique");
  for (const route of tabRoutes) assert.ok(routes.has(route), `tab route is not registered: ${route}`);
  for (const route of routes) {
    for (const extension of [".js", ".json", ".wxml"]) {
      const file = path.join(root, `${route}${extension}`);
      assert.ok(fs.existsSync(file), `registered page file is missing: ${path.relative(root, file)}`);
    }
  }
});

test("internal Mini Program page targets are registered in app.json", () => {
  const app = JSON.parse(fs.readFileSync(path.join(root, "app.json"), "utf8"));
  const routes = new Set(app.pages);
  const routePattern = /\/?pages\/([A-Za-z0-9_/-]+)(?=[?#"'`\s)}]|$)/g;
  const invalid = [];

  for (const file of files.filter((candidate) =>
    /\.(js|json|wxml)$/.test(candidate)
      && path.basename(candidate) !== "app.json"
      && !candidate.split(path.sep).includes("test")
  )) {
    const source = fs.readFileSync(file, "utf8");
    for (const match of source.matchAll(routePattern)) {
      const target = `pages/${match[1].replace(/\/+$/, "")}`;
      if (!routes.has(target)) {
        invalid.push(`${path.relative(root, file)} -> ${target}`);
      }
    }
  }

  assert.deepEqual(invalid, [], `unregistered page targets:\n${invalid.join("\n")}`);
});

test("all Mini Program JSON files parse", () => {
  const jsonFiles = files.filter((file) => file.endsWith(".json"));
  assert.ok(jsonFiles.length > 0);
  for (const file of jsonFiles) {
    assert.doesNotThrow(
      () => JSON.parse(fs.readFileSync(file, "utf8")),
      `invalid JSON: ${path.relative(root, file)}`
    );
  }
});

test("all Mini Program JavaScript files parse as CommonJS source", () => {
  const jsFiles = files.filter((file) => file.endsWith(".js"));
  assert.ok(jsFiles.length > 0);
  for (const file of jsFiles) {
    assert.doesNotThrow(
      () => new Script(wrap(fs.readFileSync(file, "utf8")), { filename: file }),
      `invalid JavaScript: ${path.relative(root, file)}`
    );
  }
});

test("community index uses explicit WXML state conditions", () => {
  const template = fs.readFileSync(
    path.join(root, "pages/community/index.wxml"),
    "utf8"
  );

  assert.match(template, /wx:if="\{\{state === 'error'\}\}"/);
  assert.match(template, /wx:if="\{\{state === 'empty'\}\}"/);
  assert.match(template, /wx:if="\{\{state === 'ok'\}\}"/);
  assert.doesNotMatch(template, /\bwx:(?:elif|else)\b/);
});

test("WXML does not combine wx:else with wx:for", () => {
  const invalid = files
    .filter((file) => file.endsWith(".wxml"))
    .flatMap((file) => {
      const template = fs.readFileSync(file, "utf8");
      return (template.match(/<[^>]+>/g) || [])
        .filter((tag) => /\bwx:else\b/.test(tag) && /\bwx:for\s*=/.test(tag))
        .map((tag) => `${path.relative(root, file)}: ${tag}`);
    });

  assert.deepEqual(invalid, [], `invalid conditional loops:\n${invalid.join("\n")}`);
});
