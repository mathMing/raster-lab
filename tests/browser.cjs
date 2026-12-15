// Standalone smoke test with real HTTP requests, file selection and browser storage.
const {chromium} = require("playwright-core");
const path = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const base = process.env.BASE_URL || "http://127.0.0.1:7867";
const options = {headless:true, args:["--disable-gpu"]};
if (process.env.CHROME_PATH) options.executablePath = process.env.CHROME_PATH;
else options.channel = "chrome";

(async () => {
  const browser = await chromium.launch(options);
  const errors = [];
  try {
    const page = await browser.newPage({viewport:{width:1440,height:925},locale:"zh-CN"});
    page.setDefaultTimeout(25000);
    page.on("pageerror", e => errors.push(e.message));
    const click = q => page.locator(q).first().click();
    const ready = () => page.waitForSelector("#download:enabled");
    const screenshot = async name => {
      if (!process.env.CAPTURE_DIR) return;
      await page.waitForSelector("#toast",{state:"hidden"});
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({path:path.join(process.env.CAPTURE_DIR,name+".png"),fullPage:true});
    };
    const fits = async () => assert.ok(await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth), "horizontal overflow at " + page.url());
    const ask = async q => {
      await page.fill("#question", q);
      await page.press("#question","Enter");
      await page.waitForSelector("#answer .answer-text",{timeout:90000});
    };
    await page.goto(base);
    await ready();
    await screenshot("lab");
    await click("#quickCompare");
    await page.waitForSelector("#benchResult .run");
    const rows = page.locator("#benchResult .run");
    assert.equal(await rows.count(),3);
    const stats = await page.locator(".run small:first-of-type").allInnerTexts();
    const ratios = stats.map(s=>Number(s.match(/[0-9.]+/)[0]));
    assert.ok(ratios[0]>ratios[1] && ratios[1]>ratios[2]);
    const csvWait=page.waitForEvent("download");
    await click("#benchResult .spread .link");
    const csv=await csvWait;
    const text=fs.readFileSync(await csv.path(),"utf8");
    assert.equal(text.split("\r\n").length,4);
    assert.ok(text.includes("边缘占比"));
    await rows.last().click();
    await ready();
    assert.equal(await page.inputValue("#num-low"),"85");
    await click("#reset");
    await ready();
    await click("#presets button:nth-child(2)");
    await page.waitForSelector("#benchResult .run");
    assert.match(await page.innerText("#benchResult h3"),/中值滤波/);
    await page.fill("#goal","降低阈值会留下更多边缘吗？");
    await click("#compareNow");
    await page.waitForSelector("#benchResult .run");
    assert.match(await page.innerText("#benchResult h3"),/低阈值/);
    await page.locator("#bench").scrollIntoViewIfNeeded();
    await page.evaluate(()=>Promise.all(Array.from(document.querySelectorAll(".run img"),im=>im.decode())));
    console.log("PASS compare tool, PNG previews, CSV, apply",await page.innerText("#benchMode"));
    if (process.env.CAPTURE_DIR) await page.locator("#bench").screenshot({path:path.join(process.env.CAPTURE_DIR,"compare.png")});
    await page.check("#predictMode");
    for(const choice of ["2","0","skip"]) {
      await click("#quickCompare");
      await page.waitForSelector(".predict-choice");
      assert.equal(await rows.count(),0);
      assert.equal(await page.locator("#benchResult .observation,#benchResult details,#benchResult .spread button").count(),0);
      if(choice==="2" && process.env.CAPTURE_DIR) await page.locator("#bench").screenshot({path:path.join(process.env.CAPTURE_DIR,"prediction.png")});
      await click(choice==="skip"?".predict-skip":'.predict-choice[data-choice="'+choice+'"]');
      assert.equal(await rows.count(),3);
      assert.equal(await page.getAttribute(".predict-feedback","data-result"),choice==="2"?"incorrect":choice==="0"?"correct":"skipped");
      if(choice==="2") {
        await page.fill(".predict-reflection","低阈值降低后细线增加，还要检查背景噪声。");
        if (process.env.CAPTURE_DIR) await page.locator("#bench").screenshot({path:path.join(process.env.CAPTURE_DIR,"feedback.png")});
        const wait=page.waitForEvent("download");
        await click(".predict-export");
        assert.match(fs.readFileSync(await (await wait).path(),"utf8"),/还要检查背景噪声/);
      }
    }
    await page.uncheck("#predictMode");
    console.log("PASS three real prediction flows and notes");
    await page.fill("#goal","明天天气怎么样");
    await click("#compareNow");
    await page.waitForSelector("#benchResult .notice");
    await page.fill("#goal","");
    await click("[data-img=kyoto]");
    await ready();
    assert.equal(await page.innerText("#benchResult"),"");
    await page.evaluate(()=>window.scrollTo(0,0));
    await page.press("#split","ArrowRight");
    assert.equal(await page.inputValue("#split"),"61");
    await click("#enlarge");
    await page.waitForSelector("#modal #stage");
    await page.keyboard.press("Escape");
    await page.waitForSelector("#stageHost #stage");
    for (const id of ["before","after","both"]) {
      await click("#views [data-view="+id+"]");
      assert.equal(await page.getAttribute("#stage","data-view"),id);
    }
    const initial = await page.textContent("#metrics");
    await page.fill("#num-low","85");
    await page.press("#num-low","Enter");
    await ready();
    assert.notEqual(await page.textContent("#metrics"),initial);
    await click("#save");
    const download = page.waitForEvent("download");
    await click("#download");
    const png = await download;
    assert.equal(png.suggestedFilename(),"Canny-85-105.png");
    assert.equal(fs.readFileSync(await png.path()).subarray(1,4).toString(),"PNG");
    await click("#reset");
    await ready();
    assert.equal(await page.textContent("#metrics"),initial);
    console.log("PASS compare, enlarge, threshold, download, reset");
    for (const id of ["lake","bridge","cat","kyoto"]) {
      await click("[data-img="+id+"]");
      await ready();
      assert.equal(await page.getAttribute("[data-img="+id+"]","aria-pressed"),"true");
    }
    for (const m of ["高斯平滑","直方图均衡","Sobel","降采样","中值滤波","Canny"]) {
      await page.selectOption("#method",m);
      await ready();
      assert.ok((await page.textContent("#tag")).includes(m));
    }
    const upload = path.join(__dirname,"../static/bridge.jpg");
    await page.setInputFiles("#file",upload);
    await ready();
    assert.equal(await page.innerText("#filename"),"bridge.jpg");
    await click("#save");
    await click("[data-img=kyoto]");
    await ready();
    await click('nav [href="#history"]');
    await click(".row .open");
    const chooser = page.waitForEvent("filechooser");
    await click("#dialogBody .primary");
    await (await chooser).setFiles(upload);
    await ready();
    assert.equal(await page.innerText("#filename"),"bridge.jpg");
    await click("[data-img=kyoto]");
    await ready();
    console.log("PASS 4 samples, 6 algorithms, custom upload and replay");
    await click("#why");
    await page.waitForSelector("#answer .answer-text",{timeout:90000});
    assert.match(await page.innerText("#answer .answer-text"),/与强边缘连通.*\[1\]/);
    await screenshot("ask");
    console.log("PASS Canny",await page.innerText("#answer .meta"));
    await ask("Sobel 和 Canny 有什么区别？");
    assert.equal(await page.locator("#answer details").count(),2);
    await click("#tryParts");
    await page.waitForSelector("#answer .part.missing",{timeout:90000});
    assert.equal(await page.locator(".part.supported").count(),2);
    assert.match(await page.innerText(".parts-summary"),/2 \/ 3/);
    await click(".part:last-child .citation");
    assert.match(await page.innerText("#answer details:last-of-type p mark:first-of-type"),/低通滤波/);
    await screenshot("evidence");
    for(const width of [320,390,768,1440]) {
      await page.setViewportSize({width,height:925});
      await fits();
    }
    await click("#papers");
    assert.equal(await page.locator(".paper-list a").count(),5);
    await click("#close");
    console.log("PASS article links, missing item, quote navigation and widths");
    await ask("明天天气怎么样？");
    assert.equal(await page.locator("#answer details").count(),0);
    assert.match(await page.innerText("#answer .meta"),/资料不足/);
    await page.fill("#search","降采样");
    await click("#notes summary");
    await page.locator("#notes details").first().getByText("加入复习").click();
    await page.waitForSelector("#planForm");
    assert.equal(await page.inputValue("#topic"),"降采样");
    await click("#planForm .primary");
    await page.waitForSelector(".lesson input",{timeout:90000});
    const times = await page.locator(".lesson b").allTextContents();
    assert.deepEqual(times.map(v=>parseInt(v)),[6,6,6,5]);
    await click(".lesson input");
    await screenshot("plan");
    await click("#schedule details:last-child summary");
    assert.match(await page.innerText("#schedule pre"),/split_time/);
    await page.reload();
    await page.waitForSelector(".lesson");
    assert.ok(await page.locator(".lesson input").first().isChecked());
    await click("#free summary");
    await page.fill("#request","一个半小时复习 Canny，分三轮");
    await click("#planForm .primary");
    await page.waitForSelector(".lesson");
    assert.deepEqual((await page.locator(".lesson b").allTextContents()).map(v=>parseInt(v)),[30,30,30]);
    await page.fill("#request","复习 Canny 用 2 分钟分 3 轮");
    await click("#planForm .primary");
    await page.waitForSelector("#schedule [role=alert]");
    console.log("PASS comparison, refusal, notes, plan, persistence, tool trace, invalid duration");
    await click('nav [href="#history"]');
    await screenshot("history");
    await page.locator(".row .open").last().click();
    await ready();
    assert.equal(await page.inputValue("#num-low"),"85");
    await click("#reset");
    await ready();
    for (const width of [390,320,768,920]) {
      await page.setViewportSize({width,height:844});
      for (const id of ["lab","ask","plan","history"]) {
        await click('nav [href="#'+id+'"]');
        await page.waitForSelector("#"+id);
        await fits();
        if (id==="lab" && width===390) await screenshot("mobile");
      }
    }
    await click("#clear");
    await click("#close");
    assert.ok(await page.locator(".row").count());
    await click("#clear");
    await click("#dialogBody .primary");
    await page.waitForSelector("#records .empty");
    await page.reload();
    await page.waitForSelector("#records .empty");
    assert.deepEqual(errors,[]);
    console.log("PASS history, deletion, all views at 320/390/768/920, no uncaught errors");
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e); process.exitCode=1;});
