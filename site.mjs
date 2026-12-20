// Compile the public site solely from the reviewed, anonymized snapshot.
import {readFileSync, writeFileSync, mkdirSync, copyFileSync, readdirSync} from "node:fs";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";

process.chdir(fileURLToPath(new URL(".",import.meta.url)));
const read = name => readFileSync(name,"utf8");
const tag = '<script id="payload" type="application/json">';
const payload = read("demo/index.html").split(tag)[1]?.split("</script>")[0];
const report = JSON.parse(payload);
assert.equal(report.meko?.redacted,true,"Only the public Meko snapshot may be published");
assert(!/\bmko_tkn_|\b[0-9a-f]{32,64}\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b/i.test(payload),
       "Unredacted identifiers are not permitted");
assert.equal(Object.keys(report.traces.shared).length,report.events.length);
const html = read("ui/index.html")
  .replace('<style>/*CSS*/</style>', '<link href="styles.css" rel="stylesheet">')
  .replace('<script>/*ICONS*/</script>', '<script src="icons.js"></script>')
  .replace('<script>/*APP*/</script>', '<script src="app.js"></script>')
  .replace('/*DATA*/',()=>payload.replaceAll("<","\\u003c"));
const assets = ["app.js","styles.css","icons.js","LUCIDE-LICENSE.txt"];
const allowed = new Set(["index.html","Relay-demo.mp4",...assets]);
mkdirSync("dist",{recursive:true});
for (const entry of readdirSync("dist",{withFileTypes:true})) {
  assert(entry.isFile() && allowed.has(entry.name),"Unexpected entry in dist · "+entry.name);
}
writeFileSync("dist/index.html",html);
for (const name of assets) copyFileSync("ui/"+name,"dist/"+name);
writeFileSync("dist/app.js",read("ui/app.js").replace("/*SIMULATOR*/",()=>read("ui/simulator.js")));
copyFileSync("Relay-demo.mp4","dist/Relay-demo.mp4");
console.log("Relay public build · "+report.events.length+" events · "+allowed.size+" files");
