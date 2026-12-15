// Run with node tests/predict.cjs. The statistics here are synthetic, no server required.
const {chromium} = require("playwright-core");
const path = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const specs = require("../experiments.json");
const options = {headless:true, args:["--disable-gpu"]};
if (process.env.CHROME_PATH) options.executablePath = process.env.CHROME_PATH;
else options.channel = "chrome";

async function exercise(specs) {
  const host = document.querySelector("#host");
  const metrics = {1:"边缘占比",2:"边缘占比",3:"平均梯度幅值",4:"平均绝对误差",
    5:"平均绝对误差",6:"平均绝对变化",7:"保留像素比例",8:"保留像素比例",9:"灰度标准差"};
  // Each fixture gives the expected minimum and maximum choices independently.
  const cases = [
    [[1,2,10],"0","2"], [[10,2,1],"2","0"], [[1,2,1],"tie","1"],
    [[2,1,2],"1","tie"], [[0,0,0],"tie","tie"]
  ];
  const fits = () => document.documentElement.scrollWidth <= innerWidth;
  let total = 0;
  for (const spec of specs) {
    const metric = metrics[spec.id];
    const suffix = [1,2,7,8].includes(spec.id) ? "%" : "";
    for (const [values,min,max] of cases) {
      const expected = [4,5,7].includes(spec.id) ? min : max;
      const rows = spec.values.map((value,i) => ({
        value, params:{...spec.fixed,[spec.key]:value}, url:"blob:private-photo",
        stats:{[metric]:values[i].toFixed(2)+suffix, 输出尺寸:"640 × 480"}
      }));
      for (const choice of ["0","1","2","tie","skip"]) {
        const tag = [innerWidth,spec.id,values,choice].join(" / ");
        let calls = 0;
        window.predictExperiment(host,spec,rows,()=>calls++);
        if (calls || !fits() || !host.textContent.includes(metric)) throw Error("prompt: "+tag);
        host.querySelector(choice==="skip" ? ".predict-skip" : '[data-choice="'+choice+'"]').click();
        const wanted = choice==="skip" ? "skipped" : choice===expected ? "correct" : "incorrect";
        if (calls!==1 || !fits() || host.querySelector(".predict-feedback")?.dataset.result!==wanted)
          throw Error("feedback: "+tag+" expected "+wanted);
        const numbers = host.querySelectorAll(".predict-value b");
        if (numbers.length!==3 || rows.some((row,i)=>numbers[i].textContent!==row.stats[metric]))
          throw Error("measurements: "+tag);
        total++;
      }
    }
  }
  return total;
}

(async () => {
  const browser = await chromium.launch(options);
  try {
    const page = await browser.newPage({locale:"zh-CN",offline:true});
    const asset = file => path.join(__dirname,"../static",file);
    await page.setContent('<main class="wrap"><div class="compare card"><div id="host"></div></div></main>');
    for (const file of ["style.css","compare.css","predict.css"])
      await page.addStyleTag({path:asset(file)});
    await page.addScriptTag({path:asset("predict.js")});
    let total = 0;
    for (const width of [320,768,1280]) {
      await page.setViewportSize({width,height:900});
      total += await page.evaluate(exercise,specs);
    }
    assert.equal(total,9*5*5*3);
    const note = "我观察到明暗变化。";
    await page.fill(".predict-reflection",note);
    const pending = page.waitForEvent("download");
    await page.click(".predict-export");
    const text = fs.readFileSync(await (await pending).path(),"utf8");
    assert.ok(text.includes(note) && text.includes("640 × 480"));
    assert.doesNotMatch(text,/private-photo|undefined|data:image/);
    console.log("PASS",total,"synthetic prediction cases and one offline text export");
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e); process.exitCode=1;});
