/* Capture the existing interface using synthetic inputs and an isolated,
 * deterministic backend. Dependencies belong in /tmp, not the application. */
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');

const root = path.resolve(__dirname, '..');
const temporary = process.env.CAPTURE_DIR || '/tmp/contextcompass-presentation-capture';
const backend = process.env.DEMO_BACKEND || 'http://127.0.0.1:8011';
const frontend = process.env.DEMO_FRONTEND || 'http://localhost:5173';
const prompts = [
  'I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.',
  'What kind of hotel should I choose?',
  'How long should I stay?',
  'My employer will reimburse the hotel separately.',
];

(async () => {
  await fs.mkdir(path.join(root, 'assets'), {recursive:true});
  await fs.mkdir(temporary, {recursive:true});
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless:true,
  });
  const context = await browser.newContext({
    viewport:{width:1440, height:900}, deviceScaleFactor:1,
    recordVideo:{dir:temporary, size:{width:1440, height:900}},
  });
  await context.route('http://localhost:8000/api/**', async route => {
    const response = await route.fetch({url:route.request().url().replace('http://localhost:8000', backend)});
    await route.fulfill({response});
  });
  const page = await context.newPage();
  const errors=[];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(frontend);
  await page.getByRole('heading',{name:'Start a study session'}).waitFor();
  await page.getByRole('radio',{name:/Full ContextCompass/}).check();
  await page.getByRole('textbox',{name:/Scenario ID/}).fill('presentation-synthetic');
  await page.getByRole('button',{name:'Start session',exact:true}).click();
  await page.locator('.composer input').waitFor();
  const sessionId=new URL(page.url()).searchParams.get('session');
  const info=await (await context.request.get(`${backend}/api/sessions/${sessionId}`)).json();
  assert.equal(info.metadata.provider,'deterministic','Use an isolated deterministic backend for recording.');
  const stateUrl=`${backend}/api/state`;
  const stateOptions={headers:{'X-ContextCompass-Session':sessionId}};
  async function send(text, count, typed=false){
    const input=page.locator('.composer input');
    await input.fill('');
    if(typed) await input.pressSequentially(text,{delay:23});
    else await input.fill(text);
    await page.getByRole('button',{name:'Send',exact:true}).click();
    await page.waitForFunction(count=>document.querySelectorAll('.message').length===count,count);
  }
  for(let i=0;i<3;i++)await send(prompts[i],2*(i+1));
  await page.locator('.message').first().scrollIntoViewIfNeeded();
  await page.screenshot({path:path.join(root,'assets','01-context-ledger.png')});
  const start=Date.now();
  const marks={};
  marks.start=0;
  await page.waitForTimeout(2500);
  marks.change=(Date.now()-start)/1000;
  await send(prompts[3],8,true);
  await page.locator('.drift-modal').waitFor();
  marks.review=(Date.now()-start)/1000;
  await page.screenshot({path:path.join(root,'assets','02-review.png')});
  await page.locator('.drift-modal').screenshot({path:path.join(root,'assets','02-review-detail.png')});
  await page.waitForTimeout(4200);
  await page.getByRole('button',{name:'Accept update & inspect impact',exact:true}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.impact-card').length===2);
  await page.locator('.impact-card').first().scrollIntoViewIfNeeded();
  marks.impact=(Date.now()-start)/1000;
  await page.screenshot({path:path.join(root,'assets','03-impact.png')});
  await page.locator('.impact-section').screenshot({path:path.join(root,'assets','03-impact-detail.png')});
  const beforeRepair=await (await context.request.get(stateUrl,stateOptions)).json();
  await page.waitForTimeout(4200);
  await page.getByRole('button',{name:'Regenerate affected output',exact:true}).first().click();
  await page.waitForFunction(()=>document.querySelectorAll('.message').length===9 && document.querySelectorAll('.impact-card').length===1);
  await page.locator('.message').last().scrollIntoViewIfNeeded();
  await page.locator('.impact-card').first().scrollIntoViewIfNeeded();
  marks.repair=(Date.now()-start)/1000;
  await page.screenshot({path:path.join(root,'assets','04-selective-repair.png')});
  await page.waitForTimeout(5400);
  const response=await context.request.get(stateUrl,stateOptions);
  const state=await response.json();
  assert.equal(state.messages.length,9);
  assert.deepEqual(state.messages.slice(0,8),beforeRepair.messages,'Repair must preserve the original messages.');
  assert.equal(state.messages.filter(m=>m.role==='assistant').length,5);
  assert.equal(state.drift_events.filter(e=>e.status==='accepted').length,1);
  assert.equal(await page.locator('.impact-card').count(),1);
  assert.equal(errors.length,0,errors.join('\n'));
  marks.end=(Date.now()-start)/1000;
  // video start is measured against the media file, not navigation time.
  const video=page.video();
  await context.close();
  const rawVideo=await video.path();
  await fs.writeFile(path.join(temporary,'capture.json'),JSON.stringify({
    rawVideo,marks,contentDuration:marks.end,
    description:'Actual React/FastAPI interaction, deterministic engine, synthetic travel scenario; no model request.',
    checks:{messages:9,originalAssistantAnswersPreserved:4,acceptedDriftEvents:1,remainingImpactCards:1,browserErrors:errors.length},
  },null,2));
  await browser.close();
  console.log(JSON.stringify({rawVideo,marks,checks:'review, two impacts, one appended repair, one remaining impact; all passed'}));
})().catch(error=>{console.error(error);process.exit(1)});
