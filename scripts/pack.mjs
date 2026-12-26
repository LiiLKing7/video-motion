// Dependency-free packaging for hosts with Node and native video vision.
// Only pass a renderer you authored and inspected. This step never executes it.
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { resolve } from 'node:path';

const [jsonPath, jsPath, output] = process.argv.slice(2);
if (!output || !output.endsWith('.html') || [jsonPath, jsPath].map(p=>resolve(p)).includes(resolve(output))) {
  throw new Error('Usage: node scripts/pack.mjs timeline.json renderer.js timeline.html');
}
const lock = JSON.parse(await readFile(new URL('player-lock.json', import.meta.url), 'utf8'));
async function playerFile(name) {
  const local = new URL('../'+name, import.meta.url);
  const valid = bytes => createHash('sha256').update(bytes).digest('hex') === lock.files[name];
  const cached = await readFile(local).catch(()=>null);
  if (cached && valid(cached)) return cached.toString('utf8');
  const remote = 'https://raw.githubusercontent.com/LiiLKing7/video-motion/'+lock.revision+'/'+name;
  const response = await fetch(remote, {signal:AbortSignal.timeout(30000)});
  if (!response.ok) throw new Error('Player unavailable. Use the full offline ZIP.');
  const data = Buffer.from(await response.arrayBuffer());
  if (!valid(data)) throw new Error('Unexpected GitHub content for '+name);
  if (!cached) {
    try {
      await mkdir(new URL('.',local),{recursive:true});
      await writeFile(local,data,{flag:'wx'});
    } catch { /* A read-only installation can use the verified in-memory copy. */ }
  }
  return data.toString('utf8');
}
const [raw, renderer, player, glass] = await Promise.all([
  readFile(jsonPath, 'utf8'),
  readFile(jsPath, 'utf8'),
  playerFile('scripts/player.html'),
  playerFile('assets/LiiLliquid.js')
]);
const { video, frame_start_ms: times, animation, chapters = [] } = JSON.parse(raw.replace(/^\uFEFF/, ''));
if (!Array.isArray(times) || times.length !== video.frames || times[0] !== 0 ||
    !Number.isFinite(video.end_ms) || times.some((t,i)=>!Number.isFinite(t) || t >= (times[i+1] ?? video.end_ms)) ||
    video.display_px.length !== 2 || !video.display_px.every(n=>Number.isInteger(n) && n>0)) {
  throw new Error('Check clock and dimensions');
}
let end = 0;
for (const scene of animation.scenes) {
  if (!Number.isInteger(scene.start) || !Number.isInteger(scene.end) || scene.start < 0 ||
      scene.start > end || scene.end <= end || scene.end > times.length) throw new Error('Check scene coverage');
  end = scene.end;
}
if (end !== times.length) throw new Error('Incomplete timeline');
const data = JSON.stringify({video, frame_start_ms:times, animation, chapters}).replaceAll('<','\\u003c');
if (/<\/script|data:(audio|image|video)|file:\/\/|https?:\/\/|blob:|\b(fetch|eval|importScripts|WebSocket|XMLHttpRequest)\s*\(/i.test(renderer+' '+data)) {
  throw new Error('Review external code or media references');
}
const bundle = player
  .replace('A.layers.forEach(layer);','custom(ctx,i,times[i],A,W,H);')
  .replace('function draw(f){',()=> 'const custom=(()=>{\n'+renderer+'\nreturn render;})();\nfunction draw(f){')
  .replace('___GLASS___',()=>glass)
  .replace('___DATA___',()=>data);
await writeFile(output,bundle,{flag:'wx'});
console.log('Offline player built. Review the rendered frames against the source.');
