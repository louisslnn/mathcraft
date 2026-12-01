// Same React Markdown/remark-math/rehype-katex stack and defaults as OutputPage.
import {createRequire} from 'node:module';
import {pathToFileURL,fileURLToPath} from 'node:url';
import path from 'node:path';
import fs from 'node:fs';
import readline from 'node:readline';
import {performance} from 'node:perf_hooks';
const require=createRequire(path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../frontend/package.json'));
const React=require('react');
const {renderToStaticMarkup}=require('react-dom/server');
const {default:Markdown}=await import(pathToFileURL(require.resolve('react-markdown')));
const {default:remarkMath}=await import(pathToFileURL(require.resolve('remark-math')));
const {default:rehypeKatex}=await import(pathToFileURL(require.resolve('rehype-katex')));
const katex=require('katex');
const versions={};
for(const name of ['react','react-dom','react-markdown','remark-math','rehype-katex','katex']){
 let dir=path.dirname(require.resolve(name));
 while(dir!==path.dirname(dir)){
  const file=path.join(dir,'package.json');
  if(fs.existsSync(file)){const pkg=JSON.parse(fs.readFileSync(file,'utf8'));if(pkg.name===name){versions[name]=pkg.version;break;}}
  dir=path.dirname(dir);
 }
}
const pluginRequire=createRequire(require.resolve('rehype-katex'));
versions['rehype-katex/katex']=pluginRequire('katex/package.json').version;
process.stdout.write(JSON.stringify({ready:true,node:process.version,versions})+'\n');
for await (const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})) {
 const start=performance.now();const errors=[];const html={};
 try {
  const entry=JSON.parse(line);
  for(const name of ['prompt','solution','answer','hint','teacherTip']) {
   if(typeof entry.question?.[name]!=='string') {errors.push(`${name}:missing`);continue;}
   const text=entry.question[name];
   html[name]=renderToStaticMarkup(React.createElement(Markdown,{remarkPlugins:[remarkMath],rehypePlugins:[rehypeKatex]},text));
   if(html[name].includes('katex-error'))errors.push(`${name}:katex_error`);
   const spans=entry.latex?.[name]?.spans??[];
   for(const span of spans)try{katex.renderToString(span.latex,{displayMode:span.delimiter==='$$',throwOnError:true,trust:false});}catch(e){errors.push(`${name}:${e.message}`);}
   if((html[name].match(/class="katex"/g)||[]).length<spans.length)errors.push(`${name}:math_not_rendered`);
   if((html[name].match(/class="katex-display"/g)||[]).length<spans.filter(s=>s.delimiter==='$$').length)errors.push(`${name}:display_math_inline`);
  }
 }catch(e){errors.push(String(e));}
 process.stdout.write(JSON.stringify({render_pass:errors.length===0,errors,html,render_seconds:(performance.now()-start)/1000})+'\n');
}
