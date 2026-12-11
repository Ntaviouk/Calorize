// Renders scripts/og-image.html to public/og-image.png (1200x630).
// Needs playwright-core and its browsers. The e2e Browser library ships both (Windows paths):
//   PLAYWRIGHT_CORE=e2e/.venv/Lib/site-packages/Browser/wrapper/node_modules/playwright-core
//   PLAYWRIGHT_BROWSERS_PATH=$PLAYWRIGHT_CORE/.local-browsers
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, join } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const core = process.env.PLAYWRIGHT_CORE
if (!core) throw new Error('Set PLAYWRIGHT_CORE to a playwright-core directory')
const { chromium } = (await import(pathToFileURL(join(core, 'index.js')).href)).default
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 })
await page.goto(pathToFileURL(join(here, 'og-image.html')).href)
await page.evaluate(() => document.fonts.ready)
const shot = await page.screenshot()
// 256-colour palette keeps the gradients under ~60 KB (a full-colour PNG is ~300 KB); sharp is already in node_modules
const sharp = (await import('sharp')).default
await sharp(shot).png({ palette: true, quality: 90, effort: 10, colours: 256, dither: 0.6 }).toFile(join(here, '..', 'public', 'og-image.png'))
await browser.close()
