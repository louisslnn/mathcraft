// Resolve only the JS renderer dependency closure, not the frontend build tools.
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const app=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../../frontend');
const queue=['react','react-dom','react-markdown','remark-math','rehype-katex','katex'].map(name=>[name,app]);
const found=new Map();
while(queue.length){
 const [name,parent]=queue.shift();const require=createRequire(path.join(parent,'package.json'));
 let entry;
 try {entry=require.resolve(name+'/package.json');}
 catch {entry=require.resolve(name);}
 let dir=path.dirname(entry);
 while(dir!==path.dirname(dir)){
  const file=path.join(dir,'package.json');
  if(fs.existsSync(file)&&JSON.parse(fs.readFileSync(file,'utf8')).name===name)break;
  dir=path.dirname(dir);
 }
 const pkg=JSON.parse(fs.readFileSync(path.join(dir,'package.json'),'utf8'));
 if(found.has(dir))continue;
 const relative=path.relative(path.join(app,'node_modules'),dir);
 if(relative.startsWith('..')||path.isAbsolute(relative))throw new Error('Renderer dependency outside frontend node_modules: '+dir);
 found.set(dir,{name,version:pkg.version,directory:dir,relative});
 for(const dep of Object.keys(pkg.dependencies??{}))queue.push([dep,dir]);
}
process.stdout.write(JSON.stringify([...found.values()]));
