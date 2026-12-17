const fs = require("fs");
global.window = {}; eval(fs.readFileSync(process.argv[2], "utf8"));
const marked = global.window.marked || global.marked || module.exports;
let md = fs.readFileSync(process.argv[3], "utf8");
const fm = md.match(/^---\n([\s\S]*?)\n---\n/); let title = "", sub = "";
if (fm) { title = (fm[1].match(/title: "(.*)"/) || [])[1] || ""; sub = (fm[1].match(/subtitle: "(.*)"/) || [])[1] || ""; md = md.slice(fm[0].length); }
const slides = md.split(/\n---\n/).map((s) => `<section class="slide">${marked.parse(s)}</section>`).join("\n");
const css = `@page { size: 13.333in 7.5in; margin: 0; }
body { margin: 0; font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; color: #16191D; }
.slide { width: 13.333in; height: 7.5in; box-sizing: border-box; padding: 0.55in 0.75in; page-break-after: always; overflow: hidden; position: relative; }
.slide::after { content: "Storm Readiness · Laurentian Grid Co. (illustrative)"; position: absolute; bottom: 0.25in; left: 0.75in; font-size: 10pt; color: #8A9099; }
.cover { background: #0B2A4A; color: #fff; display: flex; flex-direction: column; justify-content: center; }
.cover h1 { font-size: 40pt; margin: 0 0 12pt; } .cover p { font-size: 18pt; color: #C9D6E6; }
h1 { font-size: 26pt; margin: 0 0 14pt; color: #0B2A4A; border-bottom: 3px solid #0B5CAD; padding-bottom: 6pt; }
h1 + h1 { margin-top: 20pt; }
p, li { font-size: 14pt; line-height: 1.4; } li { margin-bottom: 5pt; }
table { border-collapse: collapse; width: 100%; font-size: 12pt; margin: 8pt 0; }
th { background: #F1F4F8; text-align: left; } th, td { border: 1px solid #D9DEE5; padding: 5pt 8pt; vertical-align: top; }
blockquote { margin: 10pt 0; padding: 8pt 12pt; background: #F6F8FA; border-left: 4px solid #8A9099; font-size: 12pt; color: #374151; }
blockquote p { font-size: 12pt; }
pre { background: #F6F8FA; padding: 10pt; font-size: 11pt; white-space: pre-wrap; } code { font-size: 11pt; }
strong { color: #0B2A4A; }`;
const html = `<!doctype html><html><head><meta charset="utf-8"><style>${css}</style></head><body>
<section class="slide cover"><h1>${title}</h1><p>${sub}</p></section>${slides}</body></html>`;
fs.writeFileSync(process.argv[4], html);
