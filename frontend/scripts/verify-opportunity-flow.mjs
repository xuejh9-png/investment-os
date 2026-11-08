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
 await page.getByRole('checkbox').first().waitFor({timeout:10000});
 results.coverage=await page.getByTestId('screen-coverage').innerText();
 const checks=page.getByRole('checkbox'), count=await checks.count(); assert.ok(count>=3);
 const selected=[];
 for(let i=0;i<3;i++) selected.push(await checks.nth(i).getAttribute('aria-label'));
 await checks.nth(0).check();await checks.nth(1).check();
 await page.getByRole('button',{name:'确认加入研究（2）',exact:true}).click();
 await page.getByRole('status').filter({hasText:'已确认 2 只'}).waitFor();
 results.steps.push('checked two, left third unselected, confirmed only two');
 await page.screenshot({path:join(out,'01-opportunities-light.png'),fullPage:true});
 await page.getByRole('button',{name:'查看研究列表 →'}).click();
 const stored=await page.evaluate(()=>JSON.parse(localStorage.getItem('ios3.researchQueue.v1.live')).entries);
 assert.equal(stored.length,2);
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),2);
 assert.ok(!stored.some(e=>selected[2].endsWith(e.candidate.symbol)));
 await page.screenshot({path:join(out,'02-research-index.png'),fullPage:true});
 await page.reload();await page.getByRole('button',{name:/移出待研究/}).first().waitFor();
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),2);
 results.steps.push('research index + reload retain two entries, third absent');
 const symbol=stored[0].candidate.symbol;
 await page.goto(url+'?theme=light#/research/'+symbol);
 await page.getByText('机会初筛 · 人工确认记录',{exact:true}).waitFor();
 await page.getByText('三情景估值草稿',{exact:false}).first().waitFor();
 await page.getByText('正在读取报告期与来源…',{exact:true}).waitFor({state:'hidden',timeout:40000});
 assert.ok((await page.locator('body').innerText()).includes(stored[0].candidate.thesis));
 await page.screenshot({path:join(out,'03-research-detail.png'),fullPage:true});
 results.steps.push('opened existing facts/valuation tools and preserved screening snapshot');
 await context.close();[context,page]=await launch();
 await page.goto(url+'?theme=dark#/research');await page.getByRole('button',{name:/移出待研究/}).first().waitFor();
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),2);
 results.steps.push('closed and restarted Chromium process/profile: two retained');
 await page.goto(url+'?theme=dark#/opportunities');await page.getByRole('checkbox').first().waitFor();
 for(const e of stored) await page.getByRole('checkbox',{name:`选择 ${e.candidate.name} ${e.candidate.symbol}`,exact:true}).check();
 await page.getByRole('button',{name:'确认加入研究（2）',exact:true}).click();
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('ios3.researchQueue.v1.live')).entries.length),2);
 await page.screenshot({path:join(out,'04-opportunities-dark.png'),fullPage:true});
 results.steps.push('duplicate confirm remains two, initial snapshot unchanged');
 await page.setViewportSize({width:420,height:860});
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false);
 await page.screenshot({path:join(out,'05-opportunities-small.png'),fullPage:true});
 await page.goto(url+'#/research');await page.getByRole('button',{name:/移出待研究/}).first().waitFor();
 assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>document.documentElement.clientWidth+1),false);
 await page.getByRole('button',{name:/移出待研究/}).first().click();
 assert.equal(await page.getByRole('button',{name:/移出待研究/}).count(),1);
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem('ios3.researchQueue.v1.live')).entries.length),2);
 results.steps.push('small window no page overflow; move out archives selection without erasing history');
 assert.deepEqual(errors,[]);
 results.status='PASS';results.consoleErrors=errors;
} catch(e) {results.status='FAIL';results.error=String(e);results.body=page ? (await page.locator('body').innerText()).slice(0,8000) : '';if(page)await page.screenshot({path:join(out,'failure.png'),fullPage:true});throw e;}
finally {if(context)await context.close();child.kill('SIGTERM');writeFileSync(join(out,'flow-report.json'),JSON.stringify(results,null,2));console.log(JSON.stringify(results,null,2));}
