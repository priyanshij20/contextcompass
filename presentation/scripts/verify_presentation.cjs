/* Verify the exported browser deck, including a real-time 2:45 rehearsal. */
const {chromium}=require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs/promises');
const {pathToFileURL}=require('node:url');

(async()=>{
  const root=path.resolve(__dirname,'..');
  await fs.mkdir(path.join(root,'previews'),{recursive:true});
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
  const page=await browser.newPage({viewport:{width:1600,height:957}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(pathToFileURL(path.join(root,'index.html')).href);
  assert.equal(await page.locator('.slide').count(),3);
  await page.evaluate(async()=>{
    await document.fonts.ready;
    await Promise.all([...document.querySelectorAll('image')].map(img=>new Promise((resolve,reject)=>{
      const check=new Image();check.onload=resolve;check.onerror=reject;check.src=img.getAttribute('href');
    })));
  });
  for(let i=0;i<3;i++){
    await page.evaluate(i=>window.presentation.show(i),i);
    await page.locator('#canvas').screenshot({path:path.join(root,'previews',`slide-0${i+1}.png`)});
  }
  await page.getByRole('button',{name:'Reset',exact:true}).click();
  await page.getByRole('button',{name:'Start timed talk',exact:true}).click();
  console.log('Timed rehearsal started; slide count and local images passed.');
  const check=async(expected,label)=>{
    const state=await page.evaluate(()=>window.presentation.getState());
    assert.equal(state.index,expected,label);console.log(JSON.stringify({checkpoint:label,...state}));return state;
  };
  await page.waitForTimeout(40900);
  await check(1,'0:40 slide 2');
  await page.waitForTimeout(24500);
  await check(1,'1:05 demo playing');
  const playing=await page.locator('video').evaluate(v=>({paused:v.paused,currentTime:v.currentTime,error:v.error?.message || null}));
  assert.equal(playing.paused,false);assert(playing.currentTime>0);assert.equal(playing.error,null);
  console.log(JSON.stringify({video:playing}));
  await page.waitForTimeout(20000);
  assert.equal(await page.locator('video').evaluate(v=>v.ended),true);
  console.log('MP4 playback reached the end.');
  await page.waitForTimeout(25200);
  await check(2,'1:50 slide 3');
  await page.waitForTimeout(55000);
  const final=await check(2,'2:45 stop');
  assert.equal(final.finished,true);assert.equal(final.running,false);assert.equal(final.elapsed,165);
  assert.equal(errors.length,0,errors.join('\n'));
  const report={slides:3,target_seconds:165,actualTimedRehearsal:true,localImagesLoaded:true,
    videoPlayedAndEnded:true,automaticTransitionsVerified:[40,110,165],javascriptErrors:errors.length};
  await fs.writeFile(path.join(root,'presentation-verification.json'),JSON.stringify(report,null,2)+'\n');
  await browser.close();console.log('Presentation verification passed.');
})().catch(error=>{console.error(error);process.exit(1)});
