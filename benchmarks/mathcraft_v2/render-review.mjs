// Local review only. Uses the actual app's installed Markdown/KaTeX packages.
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath, pathToFileURL} from 'node:url';

const [input, destination] = process.argv.slice(2);
if (!input || !destination) throw new Error('Usage: node render-review.mjs render-input.json output-directory');
const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../frontend');
const require = createRequire(path.join(frontend, 'package.json'));
const React = require('react');
const {renderToStaticMarkup} = require('react-dom/server');
const {default: ReactMarkdown} = await import(pathToFileURL(require.resolve('react-markdown')));
const {default: remarkMath} = await import(pathToFileURL(require.resolve('remark-math')));
const {default: rehypeKatex} = await import(pathToFileURL(require.resolve('rehype-katex')));
const katex = require('katex');
const entries = JSON.parse(fs.readFileSync(input, 'utf8'));
fs.mkdirSync(destination, {recursive:true});
const assets = path.join(destination,'assets');
fs.mkdirSync(assets,{recursive:true});
const css = require.resolve('katex/dist/katex.min.css');
fs.copyFileSync(css,path.join(assets,'katex.min.css'));
fs.cpSync(path.join(path.dirname(css),'fonts'),path.join(assets,'fonts'),{recursive:true});
const escape = s => String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const checks=[];
const cards=[];
for (const entry of entries) {
  const fields=[];
  const errors=[];
  for(const name of ['prompt','solution','answer','hint','teacherTip']) {
    const text=entry.question?.[name];
    if(typeof text!=='string') continue;
    let html='';
    try {
      // Match OutputPage.tsx: same plugins and their default options.
      html=renderToStaticMarkup(React.createElement(ReactMarkdown,{remarkPlugins:[remarkMath],rehypePlugins:[rehypeKatex]},text));
      if(html.includes('katex-error')) errors.push(`${name}:app_katex_error`);
      const spans=entry.checks?.latex?.[name]?.spans ?? [];
      for(const span of spans) {
        try {katex.renderToString(span.latex,{displayMode:span.delimiter==='$$',throwOnError:true,trust:false});}
        catch(error) {errors.push(`${name}:${error.message}`);}
      }
      const rendered=(html.match(/class="katex"/g)||[]).length;
      if(rendered<spans.length) errors.push(`${name}:math_not_rendered_by_markdown`);
      const display=(html.match(/class="katex-display"/g)||[]).length;
      if(display<spans.filter(s=>s.delimiter==='$$').length) errors.push(`${name}:display_math_rendered_inline`);
    } catch(error) {errors.push(`${name}:${error.message}`);}
    fields.push(`<h3>${escape(name)}</h3>${html}`);
  }
  const assessable=Boolean(entry.question);
  checks.push({review_id:entry.review_id,assessable,render_pass:assessable && errors.length===0,errors});
  cards.push(`<article><h2>${escape(entry.review_id)} · ${escape(entry.language)}</h2><p>${escape(entry.brief?.[entry.language]||'')}</p>${fields.join('')}<details><summary>Original final response</summary><pre>${escape(entry.final_response||'')}</pre></details>${errors.length?`<p class="error">${escape(errors.join('\n'))}</p>`:''}</article>`);
}
const versions={react:require('react/package.json').version,katex:require('katex/package.json').version};
const html=`<!doctype html><html lang="en"><meta charset="utf-8"><title>MathCraft v2 blinded output review</title><link rel="stylesheet" href="assets/katex.min.css"><style>body{max-width:920px;margin:40px auto;padding:0 24px;font:17px/1.55 system-ui;color:#181818}article{border-top:1px solid #ccc;margin:36px 0;padding-top:20px}h3{font-size:16px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px;background:#f5f5f5;padding:15px}.error{color:#a00;white-space:pre-wrap}.katex-display{overflow-x:auto}details{margin:20px 0}</style><h1>MathCraft v2 blinded output review</h1><p>Use statements-first.csv to derive answers before opening this full view. Rendering success is not a mathematics verdict. Model identities are withheld from this preview.</p>${cards.join('')}</html>`;
fs.writeFileSync(path.join(destination,'preview.html'),html);
fs.writeFileSync(path.join(destination,'render-checks.json'),JSON.stringify({versions,checks},null,2)+'\n');
console.log(JSON.stringify({preview:path.join(destination,'preview.html'),responses:entries.length,render_pass:checks.filter(c=>c.render_pass).length,versions}));
