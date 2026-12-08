// Headless workbench check; uses a fresh browser profile and a disposable dataset.
import { spawn, execFileSync } from 'node:child_process';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { once } from 'node:events';
import { setTimeout as sleep } from 'node:timers/promises';
import assert from 'node:assert/strict';

const [cli, probe, worker] = process.argv.slice(2).map(x => resolve(x));
const root = await mkdtemp(join(tmpdir(), 'tb-memory-browser-'));
const database = join(root, 'graph');
const chrome = process.env.TRIPLEBIT_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
let service, browser, ws;
async function wait(fn) {
  for (let i=0; i<200; i++) {
    if (await fn()) return;
    await sleep(50);
  }
  throw Error('workbench check timed out');
}
try {
  execFileSync(probe, ['verify', database]);
  service = spawn(process.env.PYTHON || 'python3', ['-u', '-m', 'triplebit_http.server', database,
    '--binary', cli, '--dataset', '--port', '0', '--memory-explorer', worker,
    '--memory-explorer-predicate', 'urn:snap:patent:cites'],
    {env:{...process.env, PYTHONPATH:'python'}, stdio:['ignore','pipe','inherit']});
  const [urlResult] = await Promise.race([once(service.stdout,'data'), once(service,'exit'),
    sleep(10000,undefined,{ref:false}).then(()=>{throw Error('HTTP startup timeout');})]);
  const url = String(urlResult).trim();
  assert.match(url,/^http:\/\/127\.0\.0\.1:\d+$/);
  browser = spawn(chrome, ['--headless','--no-first-run','--disable-background-networking',
    '--remote-debugging-port=0','--user-data-dir='+join(root,'profile'),'about:blank'],
    {stdio:'ignore'});
  let port;
  await wait(async()=>{try{
    port=(await readFile(join(root,'profile/DevToolsActivePort'),'utf8')).split('\n')[0]; return !!port;
  }catch{return false;}});
  const [tab] = await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
  ws=new WebSocket(tab.webSocketDebuggerUrl);
  await Promise.race([new Promise((ok,bad)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',bad,{once:true});}),
    sleep(10000,undefined,{ref:false}).then(()=>{throw Error('devtools connection timeout');})]);
  const seen=[], pending=new Map();
  let sequence=0;
  ws.addEventListener('message', ({data})=>{
    const msg=JSON.parse(data);
    if(msg.id&&pending.has(msg.id)){
      const [resolve,reject,timeout]=pending.get(msg.id);pending.delete(msg.id);clearTimeout(timeout);
      if(msg.error)reject(Error(msg.error.message));else resolve(msg.result);
    }
    if(msg.method==='Network.responseReceived'&&new URL(msg.params.response.url).pathname==='/v1/shortest-path'){
      seen.push(Object.fromEntries(Object.entries(msg.params.response.headers).map(([k,v])=>[k.toLowerCase(),v])));
    }
  });
  function call(method,params={}) {
    return new Promise((resolve,reject)=>{
      const id=++sequence;
      pending.set(id,[resolve,reject,setTimeout(()=>{pending.delete(id);reject(Error(method+' timed out'));},10000)]);
      ws.send(JSON.stringify({id,method,params}));
    });
  }
  async function evaluate(expression) {
    const r=await call('Runtime.evaluate',{expression,returnByValue:true});
    if(r.exceptionDetails)throw Error(r.exceptionDetails.exception.description);
    return r.result.value;
  }
  await call('Network.enable');
  await call('Page.navigate',{url:url+'/workbench'});
  await wait(async()=>await evaluate("Boolean(document.querySelector('#operation'))"));
  const submit=()=>evaluate("document.querySelector('#operation').closest('form').requestSubmit()");
  await evaluate("document.querySelector('#operation').value='shortest-path';"+
    "document.querySelector('#operation').dispatchEvent(new Event('change'));"+
    "document.querySelector('#source').value='urn:a';document.querySelector('#target').value='urn:d';"+
    "document.querySelector('#predicate').value='urn:snap:patent:cites'");
  for(let n=1;n<=3;n++){
    await submit();
    await wait(async()=>seen.length>=n&&await evaluate("document.querySelector('#status').textContent==='Shortest path: 2 hops.'"));
    assert.equal(seen[n-1]['x-triplebit-exploration-backend'],'memory');
    assert.equal(await evaluate("document.querySelectorAll('#steps li').length"),2);
  }
  console.log('PASS: workbench shows the same two-hop path over three real resident HTTP responses');
} finally {
  ws?.close();
  for(const p of [browser,service]){
    if(p?.exitCode===null){p.kill();await once(p,'exit');}
  }
  await rm(root,{recursive:true,force:true,maxRetries:4});
}
