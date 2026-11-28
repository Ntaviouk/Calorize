// Generates PWA PNG icons from public/favicon.svg
import sharp from 'sharp'
import { readFileSync } from 'node:fs'

const svg = readFileSync(new URL('../public/favicon.svg', import.meta.url))
for (const [name, size] of [['icon-192.png', 192], ['icon-512.png', 512], ['apple-touch-icon.png', 180]]) {
  // iOS fills transparent pixels itself, so the home-screen icon gets the app background baked in
  const img = sharp(svg, { density: 384 }).resize(size, size)
  await (name === 'apple-touch-icon.png' ? img.flatten({ background: '#0a0a0a' }) : img).png().toFile(new URL(`../public/${name}`, import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
}
// maskable: full-bleed background with the logo inset
const mask = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" fill="#0a0a0a"/><g transform="translate(76 76) scale(0.703)">${readFileSync(new URL('../public/favicon.svg', import.meta.url), 'utf8').replace(/<svg[^>]*>|<\/svg>|<rect[^>]*\/>/g, '')}</g></svg>`)
await sharp(mask, { density: 384 }).resize(512, 512).png().toFile(new URL('../public/icon-maskable-512.png', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'))
