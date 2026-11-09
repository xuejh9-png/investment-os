/** Isolated Chromium integration test of built UI + real source/frozen bridge.
 * Never uses the normal WebView profile, ledger or pending research queue.
 */
import { chromium } from '@playwright/test';
import { spawn, spawnSync } from 'node:child_process';
import { createInterface } from 'node:readline';
import { mkdtempSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
const root = resolve(fileURLToPath(new URL('../..', import.meta.url)));
const out = join(root, 'artifacts/value-screen'); mkdirSync(out, {recursive:true});
const temp = mkdtempSync(join(tmpdir(), 'investment-opportunity-flow-'));
const db = join(temp, 'test-ledger.db'), profile = join(temp, 'chromium-profile');
const py = join(root, '.venv-desktop/bin/python');
const env = {...process.env, INVESTMENT_OS_DAILY_REFRESH:'0', INVESTMENT_OS_RESEARCH_AUTO:'0',
  INVESTMENT_OS_DATA_DIR:temp,
  INVESTMENT_OS_RESEARCH_DIR:join(process.env.HOME, 'Library/Application Support/com.investmentos.desktop/research')};
const init = spawnSync(py, ['-c', 'import sys; from pathlib import Path; from investment_os.storage.repository import Repository; Repository(Path(sys.argv[1]))', db], {cwd:root,env,encoding:'utf8'});
assert.equal(init.status,0,init.stderr);
const token = crypto.randomBytes(24).toString('hex');
const bin = process.env.VALUE_TEST_BRIDGE;
const child = spawn(bin || py, [...(bin ? [] : ['-m','investment_os.api']), '--db', db, '--port','0','--token-stdin','--print-handshake'], {cwd:root,env,stdio:['pipe','pipe','pipe']});
child.stdin.write(token+'\n');
let stderr=''; child.stderr.on('data',x=>{stderr+=x;});
const config = await new Promise((yes,no)=>{
 const timer=setTimeout(()=>no(new Error('Bridge timed out')),30000);
 createInterface({input:child.stdout}).on('line',line=>{
  if(line.startsWith('INVESTMENT_OS_BRIDGE ')){clearTimeout(timer); const c=JSON.parse(line.slice(21));yes({port:c.port,token});}
 });
 child.on('error',no);child.on('exit',code=>{if(code)no(new Error('Bridge exited: '+stderr));});
});
let context, page;
const errors=[], results={environment:'isolated Chromium profile + built frontend + source/frozen sidecar',temp,steps:[]};
async function launch() {
 const c=await chromium.launchPersistentContext(profile,{viewport:{width:1280,height:900}});
 await c.addInitScript(c=>{window.__INVESTMENT_OS_DESKTOP__=true;window.__INVESTMENT_OS_BRIDGE__=c;},config);
 const p=c.pages()[0];p.on('pageerror',e=>errors.push(e.message));return [c,p];
}
try {
 [context,page]=await launch();
 const url='file://'+join(root,'frontend/dist/index.html');
 await page.goto(url+'?theme=light#/opportunities');
 await page.waitForFunction(() => document.querySelector('[data-testid="screen-coverage"]') || /数据覆盖不足，不能判断|本地数据服务未连接|未连接真实数据|筛选数据未连接/.test(document.body.innerText), undefined, {timeout:150000});
 results.coverage=await page.getByTestId('screen-coverage').innerText();
 const checks=page.getByRole('checkbox'), count=await checks.count(); assert.ok(count<=10);
 const realBoard=await (await fetch(`http://127.0.0.1:${config.port}/api/research/opportunities`, {headers:{'x-investment-os-token':token}})).json();
 assert.equal(realBoard.coverage.displayed,count);
 assert.equal(realBoard.coverage.eligible,realBoard.coverage.priority_eligible+realBoard.coverage.priority_rejected);
 assert.equal(realBoard.coverage.priority_eligible,count+realBoard.coverage.deferred);
 results.actualPriority={coverage:realBoard.coverage,candidates:realBoard.candidates};
 if(count<3) results.unverified=['实际合法候选不足3只，未完整验证两只确认与第三只未选场景；没有降低门槛凑数'];
 if(count>0) {
 const selectionCount=Math.min(2,count);
 const selected=[];
 for(let i=0;i<Math.min(3,count);i++) selected.push(await checks.nth(i).getAttribute('aria-label'));
 for(let i=0;i<selectionCount;i++) await checks.nth(i).check();
 await page.getByRole('button',{name:`确认加入研究（${selectionCount}）`,exact:true}).click();
 await page.getByRole('status').filter({hasText:`已确认 ${selectionCount} 只`}).waitFor();
 results.steps.push(`confirmed ${selectionCount}; ${count>=3?'third left unselected':'third unavailable in actual data'}`);
 await page.screenshot({path:join(out,'01-opportunities-light.png'),fullPage:true});
 await page.getByRole('button',{name:'查看研究列表 →'}).click();
 const stored=await page.evaluate(()=>JSON.parse(localStorage.getItem('ios3.researchQueue.v1.live')).entries);
 assert.equal(stored.length,selectionCount);
 assert.ok(stored.every(e=>e.candidate.priority_reason && e.candidate.priority_evidence));
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),selectionCount);
 if(count>=3) assert.ok(!stored.some(e=>selected[2].endsWith(e.candidate.symbol)));
 await page.screenshot({path:join(out,'02-research-index.png'),fullPage:true});
 await page.reload();await page.getByRole('button',{name:/移出待研究/}).first().waitFor();
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),selectionCount);
 results.steps.push('research index + reload retain confirmed entries');
 const symbol=stored[0].candidate.symbol;
 await page.goto(url+'?theme=light#/research/'+symbol);
 await page.getByText('机会初筛 · 人工确认记录',{exact:true}).waitFor();
 await page.getByText('三情景估值草稿',{exact:false}).first().waitFor();
 await page.getByText('正在读取报告期与来源…',{exact:true}).waitFor({state:'hidden',timeout:40000});
 assert.ok((await page.locator('body').innerText()).includes(stored[0].candidate.thesis));
 assert.ok((await page.locator('body').innerText()).includes(stored[0].candidate.priority_reason));
 await page.screenshot({path:join(out,'03-research-detail.png'),fullPage:true});
 results.steps.push('opened existing facts/valuation tools and preserved screening snapshot');
 await context.close();[context,page]=await launch();
 await page.goto(url+'?theme=dark#/research');await page.getByRole('button',{name:/移出待研究/}).first().waitFor();
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),selectionCount);
 results.steps.push('closed and restarted Chromium process/profile: entries retained');
 await page.goto(url+'?theme=dark#/opportunities');await page.getByRole('checkbox').first().waitFor();
 for(const e of stored) await page.getByRole('checkbox',{name:`选择 ${e.candidate.name} ${e.candidate.symbol}`,exact:true}).check();
 await page.getByRole('button',{name:`确认加入研究（${selectionCount}）`,exact:true}).click();
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('ios3.researchQueue.v1.live')).entries.length),selectionCount);
 await page.screenshot({path:join(out,'04-opportunities-dark.png'),fullPage:true});
 results.steps.push('duplicate confirm retains count and initial snapshot');
 await page.setViewportSize({width:420,height:860});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false);
 await page.screenshot({path:join(out,'05-opportunities-small.png'),fullPage:true});
 await page.goto(url+'#/research');await page.getByRole('button',{name:/移出待研究/}).first().waitFor();
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false);
 await page.getByRole('button',{name:/移出待研究/}).first().click();
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),selectionCount-1);
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('ios3.researchQueue.v1.live')).entries.length),selectionCount);
 results.steps.push('small window no page overflow; move out archives selection without erasing history');
 } else {
  await page.getByText('当前没有通过优先研究门槛的候选',{exact:true}).waitFor();
  results.steps.push('actual zero-candidate state; no forced selection');
 }
 // Isolated UI boundaries only: intercepted responses, never formal data/results.
 // Separate from the actual public-data workflow reported above.
 const fixtures=Array.from({length:11},(_,i)=>({...realBoard.candidates[0],symbol:String(600100+i),name:`边界测试${i}`,rank:i+1,priority_reason:'隔离合成边界测试',quality:'测试用',thesis:'测试用'}));
 let boundary;
 await page.route('**/api/research/opportunities?**',route=>route.fulfill({json:boundary}));
 results.syntheticUiBoundaries=[];
 for(const n of [0,1,10,11]) {
  boundary={...realBoard,candidates:fixtures.slice(0,n),coverage:{...realBoard.coverage,displayed:n}};
  await page.goto(url+'?theme=light#/opportunities');await page.reload();
  if(n>10) {
   await page.getByRole('alert').filter({hasText:'筛选服务尚未提供新版质量核对结果'}).waitFor();
   assert.equal(await page.getByRole('checkbox').count(),0);
  } else if(n===0) {
   await page.getByText('当前没有通过优先研究门槛的候选',{exact:true}).waitFor();
   assert.equal(await page.getByRole('checkbox').count(),0);
  } else {
   await page.getByRole('checkbox').first().waitFor();
   assert.equal(await page.getByRole('checkbox').count(),n);
  }
  results.syntheticUiBoundaries.push({input:n,expected:n>10?'reject outdated/oversized response':n,status:'PASS'});
 }
 boundary={...realBoard,coverage:{...realBoard.coverage,priority_limit:undefined}};
 await page.reload();await page.getByRole('alert').filter({hasText:'筛选服务尚未提供新版质量核对结果'}).waitFor();
 assert.equal(await page.getByRole('checkbox').count(),0);
 await page.unroute('**/api/research/opportunities?**');
 results.steps.push('isolated synthetic UI: 0/1/10 render, 11 and old-service response fail closed');
 assert.deepEqual(errors,[]);
 results.status=count>=3?'PASS':'PASS_PARTIAL_REAL_DATA';results.consoleErrors=errors;
} catch(e) {results.status='FAIL';results.error=String(e);results.body=page ? (await page.locator('body').innerText()).slice(0,8000) : '';if(page)await page.screenshot({path:join(out,'failure.png'),fullPage:true});throw e;}
finally {if(context)await context.close();child.kill('SIGTERM');writeFileSync(join(out,'flow-report.json'),JSON.stringify(results,null,2));console.log(JSON.stringify(results,null,2));}
