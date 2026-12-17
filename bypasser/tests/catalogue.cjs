// Run the actual bundled HTML in an offline headless browser.
const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {execFileSync}=require('node:child_process');
const fs=require('node:fs');
const folder=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'catalogue-'));

async function main(){
  execFileSync('python3',[path.join(__dirname,'../software/build.py'),folder]);
  const index=JSON.parse(fs.readFileSync(path.join(folder,'index.json')));
  const options={headless:true};
  if(process.env.CHROME_PATH) options.executablePath=process.env.CHROME_PATH;
  else {
    const binary=require('@sparticuz/chromium');
    options.executablePath=await binary.executablePath();
    options.args=binary.args;
  }
  const browser=await chromium.launch(options);
  try {
    const page=await browser.newPage({offline:true,viewport:{width:360,height:640}});
    page.setDefaultTimeout(4000);
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    const seen=[];
    async function load(pkg){
      const html=execFileSync('unzip',['-p',path.join(folder,pkg+'.zip'),'share/index.html']);
      const file=path.join(folder,pkg+'.html');
      fs.writeFileSync(file,html);
      await page.goto(pathToFileURL(file).href);
      assert.equal(await page.title(),index[pkg].title);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),pkg);
      seen.push(pkg);
    }
    const out=()=>page.locator('output').textContent();
    await load('calculator');
    for(const name of ['4','5','÷','3','=']) await page.getByRole('button',{name,exact:true}).click();
    assert.equal(await out(),'15');
    await page.keyboard.type('/0'); await page.keyboard.press('Enter');
    assert.equal(await out(),'Error');
    assert.equal(await page.locator('li').count(),1);
    await page.click('#clear'); assert.equal(await page.locator('li').count(),0);
    await load('contrast');
    await page.fill('#bg','#000000'); assert.equal(await out(),'21.00:1');
    await page.click('#swap'); assert.equal(await page.inputValue('#fg'),'#000000');
    await page.fill('#bg','#000000'); assert.match(await page.textContent('#grade'),/Below AA/);
    await load('converter');
    await page.selectOption('select',{index:2}); await page.fill('input','0'); assert.equal(await out(),'32 °F');
    await page.click('button'); await page.fill('input','32'); assert.equal(await out(),'0 °C');
    await load('dates');
    await page.fill('#start','2024-02-28'); await page.fill('#end','2024-03-01'); assert.equal(await out(),'2 days');
    await page.fill('#end','2024-02-27'); assert.equal(await out(),'-1 day');
    await load('split');
    assert.equal(await out(),'Total 55.00\n2 × 18.33\n1 × 18.34');
    await page.fill('#people','0'); assert.equal(await out(),'Check the amounts');
    await load('stopwatch');
    await page.click('#toggle'); await page.click('#lap'); await page.click('#toggle');
    assert.equal(await page.locator('li').count(),1); assert.notEqual(await out(),'00:00.00');
    await page.click('#reset'); assert.equal(await out(),'00:00.00');
    await load('timer');
    await page.click("button:first-child"); await page.click("#pause");
    assert.equal(await page.textContent("#pause"),"Resume");
    await page.click("#pause"); await page.click("#reset");
    assert.equal(await out(),"05:00");
    await page.fill('input','0.01'); await page.click('button:first-child');
    await page.getByText('Time is up').waitFor();
    await load('words');
    await page.fill('#text','one  two\nthree'); assert.match(await out(),/Words: 3\nCharacters: 14\nLines: 2/);
    await page.click('button'); assert.match(await out(),/Words: 0/);
    assert.deepEqual(seen.sort(),Object.keys(index).sort());
    assert.deepEqual(errors,[]);
    console.log('Offline browser interactions passed:',seen.join(', '));
  } finally { await browser.close(); }
}
main().finally(()=>fs.rmSync(folder,{recursive:true,force:true})).catch(error=>{console.error(error);process.exitCode=1});
