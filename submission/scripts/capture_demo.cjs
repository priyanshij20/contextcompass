/* Record real UI actions with synthetic data and an isolated deterministic API. */
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const cues = require('../demo-cues.json');

const target = process.env.CAPTURE_DIR || '/tmp/contextcompass-final/capture';
const backend = process.env.DEMO_BACKEND || 'http://127.0.0.1:8013';
const frontend = process.env.DEMO_FRONTEND || 'http://127.0.0.1:5183';
const prompts = [
  'I am planning a 4-day NYC trip and my total budget is $1000 including the hotel.',
  'What kind of hotel should I choose?',
  'How long should I stay?',
  'My employer will reimburse the hotel separately.',
];

const overlayStyle = `
  body{background:#16223b}
  .app-shell{margin-top:60px;min-height:0}
  .app-shell main{height:calc(100vh - 224px);grid-template-columns:minmax(0,1.45fr) minmax(380px,1fr)}
  .message{font-size:18px;max-width:88%;line-height:1.43}
  .turn,.context-meta{font-size:12px}
  .context-card,.composer input,.impact-card p,.explain{font-size:16px}
  .impact-head,.impact-source,.impact-reason,.ledger-help,* .overlay .trigger{font-size:15px}
  .impact-card button,.modal-actions button,.composer button{font-size:15px}
  .drift-modal{width:880px}
  .compare p{font-size:18px}
  .compare span{font-size:12px}
  #video-top,#video-caption,#video-cover,#video-pointer{position:fixed;z-index:20;pointer-events:none}
  #video-top{inset:0 0 auto;height:60px;background:#16223b;color:white;display:flex;align-items:center;
    justify-content:space-between;padding:0 28px;font-size:23px;font-weight:700}
  #video-top small{font-size:16px;color:#c8d5f4;font-weight:500}
  #video-caption{inset:auto 0 0;height:78px;background:#16223b;color:white;display:grid;place-items:center;
    text-align:center;padding:0 220px;font-size:24px;line-height:1.28}
  #video-cover{inset:60px 0 78px;background:#f6f8fd;display:grid;place-items:center;z-index:21}
  #video-cover[hidden]{display:none}
  #video-cover article{width:min(1050px,86vw);border-left:8px solid #3558d4;padding:18px 44px 26px}
  #video-cover h1{font-size:72px;letter-spacing:-.04em;line-height:1.05;margin:12px 0 22px}
  #video-cover p{font-size:29px;color:#334461;margin:15px 0;line-height:1.4}
  #video-cover .byline{font-size:21px;font-weight:700;color:#3558ab}
  #video-cover ol{font-size:28px;padding-left:36px;margin:18px 0 30px;line-height:1.65}
  #video-pointer{z-index:22;width:17px;height:17px;display:none;background:#fff;border:3px solid #1649ff;
    border-radius:50%;transform:translate(-50%,-50%);box-shadow:0 0 0 3px #1649ff44}
  .video-focus{outline:3px solid #3558d4;outline-offset:-3px}
`;

async function run() {
  await fs.mkdir(target, {recursive: true});
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  });
  const size = {width: 1600, height: 900};
  const context = await browser.newContext({
    viewport: size, recordVideo: {dir: target, size}, reducedMotion: 'reduce',
  });
  try {
    await context.route('http://localhost:8000/api/**', async route => {
      const response = await route.fetch({url: route.request().url().replace('http://localhost:8000', backend)});
      await route.fulfill({response});
    });
    const page = await context.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(frontend);
    await page.getByRole('radio', {name: /Full ContextCompass/}).check();
    await page.getByRole('button', {name: 'Start session', exact: true}).click();
    const composer = page.locator('.composer input');
    await composer.waitFor();
    const sessionId = new URL(page.url()).searchParams.get('session');
    const session = await (await context.request.get(`${backend}/api/sessions/${sessionId}`)).json();
    assert.equal(session.metadata.provider, 'deterministic', 'Use a deterministic backend for the capture.');
    async function state() {
      const response = await context.request.get(`${backend}/api/state`, {
        headers: {'X-ContextCompass-Session': sessionId},
      });
      assert.ok(response.ok());
      return response.json();
    }
    await page.addStyleTag({content: overlayStyle});
    await page.evaluate(captions => {
      const mount = (id, html) => {
        const element = document.createElement('div');
        element.id = id;
        element.innerHTML = html;
        document.body.append(element);
        return element;
      };
      mount('video-top', '<span>System walkthrough</span><small>ContextCompass · Fictional travel example</small>');
      const caption = mount('video-caption', '');
      mount('video-cover', '<article><p class="byline">Priyanshi Jain</p><h1>ContextCompass</h1><p>Finding and updating outdated advice in AI conversations</p></article>');
      const pointer = mount('video-pointer', '');
      document.addEventListener('mousemove', event => {
        pointer.style.display = 'block';
        pointer.style.left = `${event.clientX}px`;
        pointer.style.top = `${event.clientY}px`;
      });
      window.startDemoCaptions = () => {
        for (const [second, line] of captions) setTimeout(() => {
          caption.textContent = line;
        }, second * 1000);
      };
    }, cues);

    const zero = Date.now();
    await page.evaluate(() => window.startDemoCaptions());
    const at = async second => {
      const delay = zero + second * 1000 - Date.now();
      if (delay > 0) await page.waitForTimeout(delay);
    };
    const show = async (title, focus) => {
      await page.evaluate(label => {
        document.querySelector('#video-cover').hidden = true;
        document.querySelector('#video-top span').textContent = label;
        document.querySelectorAll('.video-focus').forEach(element => element.classList.remove('video-focus'));
      }, title);
      if (focus) {
        await focus.scrollIntoViewIfNeeded();
        await focus.evaluate(element => element.classList.add('video-focus'));
      }
    };
    const click = async locator => {
      await locator.hover();
      await page.waitForTimeout(350);
      await locator.click();
    };
    async function send(text, count, submittedAt) {
      await composer.hover();
      await composer.pressSequentially(text, {delay: 19});
      await at(submittedAt);
      await click(page.getByRole('button', {name: 'Send', exact: true}));
      await page.waitForFunction(expected => document.querySelectorAll('.message').length === expected, count);
    }
    await at(12);
    await show('Set up the trip');
    await send(prompts[0], 2, 19);
    const budget = page.locator('.context-card').filter({hasText: /including accommodation/i}).first();
    await at(33);
    await show('Check where the budget came from', budget);
    const first = await state();
    assert.ok(first.context.some(item => item.origin === 'user' && item.source_turn === 1));
    await at(51);
    await show('Ask for hotel and trip-length advice');
    await send(prompts[1], 4, 54);
    await at(58);
    await show('Hotel recommendation', page.locator('.message.assistant').last());
    await at(62);
    await show('Ask about the length of the trip');
    await send(prompts[2], 6, 64);
    await show('Trip-length recommendation', page.locator('.message.assistant').last());
    await at(73);
    await show('Tell the assistant what changed');
    await send(prompts[3], 8, 87);
    const modal = page.locator('.drift-modal');
    await modal.waitFor();
    const pending = await state();
    const change = pending.drift_events.find(event => event.status === 'pending');
    assert.equal(change.trigger_text, prompts[3]);
    assert.ok(pending.context.some(item => item.id === change.context_id && item.status === 'questionable'));
    await show('Review the proposed change');
    await at(105);
    await modal.getByRole('button', {name: 'Keep old constraint'}).hover();
    await at(111);
    await click(modal.getByRole('button', {name: 'Accept update & inspect impact'}));
    const cards = page.locator('.impact-card');
    await cards.nth(1).waitFor();
    assert.equal(await cards.count(), 2);
    await page.locator('.context-panel').evaluate(panel => { panel.scrollTop = panel.scrollHeight; });
    await show('See which earlier answers used the budget');
    const accepted = await state();
    assert.equal(accepted.drift_events[0].status, 'accepted');
    assert.ok(accepted.context.some(item => item.id === change.context_id && item.status === 'superseded'));
    assert.ok(accepted.context.some(item => item.status === 'active' && item.source_turn === change.trigger_turn));
    await at(126);
    const original = cards.first().getByRole('link', {name: 'View original answer'});
    const originalId = (await original.getAttribute('href')).slice(1);
    await click(original);
    await show('Check the original hotel recommendation', page.locator('.message').filter({hasText: /\$100–\$140/}).first());
    await at(138);
    await click(cards.first().getByRole('button', {name: 'Regenerate affected output'}));
    await page.waitForFunction(() => document.querySelectorAll('.message').length === 9
      && document.querySelectorAll('.impact-card').length === 1);
    const after = await state();
    assert.deepEqual(after.messages.slice(0, 8), accepted.messages);
    assert.match(after.messages[8].text, /^Updated hotel recommendation/);
    assert.equal(after.dependencies.filter(dep => dep.repaired && dep.message_id === originalId).length, 1);
    await show('Read the new hotel recommendation', page.locator('.message.assistant').last());
    await at(157);
    await show('Leave the other answer available for review', cards.first());
    await at(166);
    await page.evaluate(() => {
      document.querySelector('#video-top span').textContent = 'What you just saw';
      document.querySelector('#video-pointer').style.display = 'none';
      const cover = document.querySelector('#video-cover');
      cover.querySelector('article').innerHTML = '<h1>ContextCompass</h1><ol><li>Check the new detail against its source.</li><li>Find the earlier answers that used it.</li><li>Update the answer you choose.</li></ol><p>github.com/priyanshij20/contextcompass</p>';
      cover.hidden = false;
    });
    await at(180.5);
    assert.deepEqual(errors, []);
    const video = page.video();
    await context.close();
    const rawVideo = await video.path();
    await fs.writeFile(path.join(target, 'capture.json'), JSON.stringify({
      rawVideo, recordedSeconds: 180.5, mode: 'deterministic', synthetic: true,
      impactCardsBeforeRepair: 2, impactCardsAfterRepair: 1,
      originalsPreserved: 4, appendedRepairs: 1, browserErrors: errors.length, modelRequests: 0,
    }, null, 2) + '\n');
    console.log('Verified source turn, accepted change, two linked answers, one appended repair, and the untouched second card.');
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
