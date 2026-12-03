// Captura una placa 9:16 (900x1600 CSS a 1440x2560 px). Uso: node captura_placa.js <html> <png> <chrome.exe>
const path = require('path');
const puppeteer = require('puppeteer-core');

(async () => {
  const [html, png, chrome] = process.argv.slice(2);
  const browser = await puppeteer.launch({
    executablePath: chrome, headless: true,
    userDataDir: path.join(__dirname, '..', '.cache_navegador'),
    args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
  });
  try {
    const page = await browser.newPage();
    page.on('pageerror', (e) => console.error('Error en la página:', e.message));
    await page.setViewport({ width: 900, height: 1600, deviceScaleFactor: 1.6 });
    await page.goto('file:///' + html.split(path.sep).join('/'), { waitUntil: 'networkidle0', timeout: 180000 });
    await page.waitForFunction(() => document.title === 'LISTO', { timeout: 120000 });
    await new Promise((r) => setTimeout(r, 600));
    await page.screenshot({ path: png, clip: { x: 0, y: 0, width: 900, height: 1600 } });
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
