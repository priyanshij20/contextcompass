/* Exercise the real player controls with local media and an accelerated clock.
 * Media playback still uses the browser's actual video player. No app/API calls.
 */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert=require('node:assert/strict');
const fs=require('node:fs/promises');
const path=require('node:path');
const {pathToFileURL}=require('node:url');

(async()=>{
  const root=path.resolve(__dirname,'..');
  const browser=await chromium.launch({
    executablePath:process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    headless:true,
  });
  try{
    const page=await browser.newPage({viewport:{width:1600,height:957}});
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.clock.install();
    await page.goto(pathToFileURL(path.join(root,'index.html')).href);
    await page.evaluate(()=>document.fonts.ready);
    const clip=()=>page.locator('#demo').evaluate(v=>({paused:v.paused,time:v.currentTime,ended:v.ended}));
    const state=()=>page.evaluate(()=>window.presentation.getState());
    const replay=page.locator('#demo-button');
    const pause=page.locator('#demo-pause');
    const playAndWait=async()=>{
      await replay.click();
      await page.waitForFunction(()=>{const v=document.querySelector('#demo');return !v.paused&&v.currentTime>.15});
    };

    await page.getByRole('button',{name:'Next slide',exact:true}).click();
    assert(await replay.isVisible());assert(await pause.isVisible());assert(await pause.isDisabled());
    await playAndWait();
    assert.match(await replay.textContent(),/Replay demo/);
    assert.equal(await pause.textContent(),'Pause demo');
    await pause.click();
    const stopped=await clip();
    await page.waitForTimeout(400);
    assert((await clip()).paused);assert(Math.abs((await clip()).time-stopped.time)<.05);
    assert.equal(await pause.textContent(),'Resume demo');
    await pause.click();
    await page.waitForFunction(t=>document.querySelector('#demo').currentTime>t+.1,stopped.time);
    console.log('Manual pause and resume passed.');

    await page.getByRole('button',{name:'Next slide',exact:true}).click();
    assert((await clip()).paused);assert(!(await replay.isVisible()));
    await page.getByRole('button',{name:'Previous slide',exact:true}).click();
    assert(await replay.isVisible());
    await playAndWait();
    assert((await clip()).time<1,'Returning to the slide must allow replay from the beginning.');
    await page.locator('#demo').evaluate(v=>{v.currentTime=v.duration-.2});
    await page.waitForFunction(()=>document.querySelector('#demo').ended);
    assert(await replay.isVisible());assert(await pause.isDisabled());
    await playAndWait();
    assert(!(await clip()).ended);
    console.log('Replay after leaving the slide and after the clip ends passed.');

    await page.getByRole('button',{name:'Reset',exact:true}).click();
    await page.getByRole('button',{name:'Start timed talk',exact:true}).click();
    await page.clock.fastForward(58200);
    await page.waitForFunction(()=>{const v=document.querySelector('#demo');return !v.paused&&v.currentTime>.1});
    assert.equal((await state()).index,1);
    await pause.click();
    const timedStop=await clip();const before=(await state()).elapsed;
    await page.clock.fastForward(1000);
    assert((await clip()).paused,'The talk timer must not override an explicit video pause.');
    assert(Math.abs((await clip()).time-timedStop.time)<.05);
    assert((await state()).running);assert((await state()).elapsed>before+.8);

    await page.getByRole('button',{name:'Pause',exact:true}).click();
    await page.getByRole('button',{name:'Start timed talk',exact:true}).click();
    await page.waitForTimeout(200);
    assert((await clip()).paused,'Resuming the talk must respect the video pause.');
    await pause.click();
    await page.waitForFunction(t=>document.querySelector('#demo').currentTime>t+.1,timedStop.time);
    await page.getByRole('button',{name:'Pause',exact:true}).click();
    const toolbarStop=await clip();assert(toolbarStop.paused);
    await page.getByRole('button',{name:'Start timed talk',exact:true}).click();
    await page.waitForFunction(t=>document.querySelector('#demo').currentTime>t+.1,toolbarStop.time);
    console.log('Independent demo pause and talk-timer pause/resume passed.');

    await page.clock.fastForward(120000);
    assert((await state()).finished);assert.equal((await state()).elapsed,165);
    assert((await clip()).paused);
    await page.getByRole('button',{name:'Previous slide',exact:true}).click();
    await playAndWait();
    assert((await clip()).time<1);
    await fs.mkdir(path.join(root,'previews'),{recursive:true});
    await page.locator('#canvas').screenshot({path:path.join(root,'previews','demo-controls.png')});
    assert.equal(errors.length,0,errors.join('\n'));
    const reportPath=path.join(root,'presentation-verification.json');
    let report={};
    try{report=JSON.parse(await fs.readFile(reportPath,'utf8'))}catch(error){if(error.code!=='ENOENT')throw error}
    report.demoControls={pauseResume:true,replayAfterSlideReturn:true,replayAfterEnd:true,
      userPauseRespectedDuringTimedTalk:true,toolbarPauseResume:true,replayAfterTalk:true,javascriptErrors:0};
    await fs.writeFile(reportPath,JSON.stringify(report,null,2)+'\n');
    console.log('Demo controls verification passed.');
  }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exit(1)});
