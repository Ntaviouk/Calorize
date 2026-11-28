// Generates PWA PNG icons from public/favicon.svg
import sharp from 'sharp'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

const BG = '#0c1d18'
const out = (name) => fileURLToPath(new URL(`../public/${name}`, import.meta.url))
const source = readFileSync(new URL('../public/favicon.svg', import.meta.url), 'utf8')

for (const [name, size] of [['icon-192.png', 192], ['icon-512.png', 512], ['apple-touch-icon.png', 180]]) {
  // iOS fills transparent pixels itself (the rounded corners), so the home-screen icon gets the background baked in
  const img = sharp(Buffer.from(source), { density: 384 }).resize(size, size)
  await (name === 'apple-touch-icon.png' ? img.flatten({ background: BG }) : img).png().toFile(out(name))
}

// maskable: full-bleed flat background with the mark (defs + centred group, without the rounded tile) inset into the safe zone
const defs = source.match(/<defs>[\s\S]*?<\/defs>/)?.[0]
const mark = source.match(/<g transform="translate\(256 256\)">[\s\S]*<\/g>/)?.[0]
if (!defs || !mark) throw new Error('favicon.svg structure changed: cannot build the maskable icon')
const maskable = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">${defs}<rect width="512" height="512" fill="${BG}"/><g transform="translate(256 256) scale(0.86) translate(-256 -256)">${mark}</g></svg>`
await sharp(Buffer.from(maskable), { density: 384 }).resize(512, 512).png().toFile(out('icon-maskable-512.png'))
