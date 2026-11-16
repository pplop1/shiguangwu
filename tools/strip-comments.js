/**
 * One-shot: strip every comment from public/js and public/css sources.
 * JS uses the char-scanner from server/minify (string/regex aware).
 * Each JS file is syntax-checked before writing; on failure the file is left untouched.
 */
const fs = require('fs');
const path = require('path');
const { stripJsComments } = require('../server/minify');

const PUB = path.join(__dirname, '..', 'public');

function validJs(code) {
  try { new Function(code); return true; } catch (e) { return false; }
}

let jsFiles = 0, jsSaved = 0, jsSkipped = [];
fs.readdirSync(path.join(PUB, 'js')).filter(f => f.endsWith('.js')).forEach(f => {
  const abs = path.join(PUB, 'js', f);
  const src = fs.readFileSync(abs, 'utf8');
  const before = (src.match(/(^|\n)\s*(\/\/|\/\*)/g) || []).length;
  const out = stripJsComments(src);
  jsFiles += 1;
  if (!validJs(out)) { jsSkipped.push(f); return; }
  if (out !== src) { fs.writeFileSync(abs, out, 'utf8'); jsSaved += 1; }
  console.log('  %s: -%d comment lines', f, before);
});

// CSS: only /* */ is legal, and content:"…" never contains /* in this project
let cssSaved = 0;
fs.readdirSync(path.join(PUB, 'css')).filter(f => f.endsWith('.css')).forEach(f => {
  const abs = path.join(PUB, 'css', f);
  const src = fs.readFileSync(abs, 'utf8');
  const out = src.replace(/\/\*[\s\S]*?\*\//g, '');
  if (out !== src) { fs.writeFileSync(abs, out, 'utf8'); cssSaved += 1; }
});

console.log('\nJS: %d files processed, %d rewritten, skipped: %s',
  jsFiles, jsSaved, jsSkipped.length ? jsSkipped.join(',') : 'none');
console.log('CSS: %d files rewritten', cssSaved);
