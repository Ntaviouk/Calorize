export const MAX_PHOTOS = 5

/** Downscale an image blob to at most `max` px on the long side and re-encode as JPEG (keeps uploads well under 8 MB). */
export async function shrinkImage(blob: Blob, max = 1600, quality = 0.85): Promise<File> {
  try {
    const bmp = await createImageBitmap(blob)
    const scale = Math.min(1, max / Math.max(bmp.width, bmp.height))
    const w = Math.round(bmp.width * scale)
    const h = Math.round(bmp.height * scale)
    const canvas = document.createElement('canvas')
    canvas.width = w
    canvas.height = h
    canvas.getContext('2d')!.drawImage(bmp, 0, 0, w, h)
    bmp.close()
    const out = await new Promise<Blob | null>((res) => canvas.toBlob(res, 'image/jpeg', quality))
    if (out) return new File([out], 'photo.jpg', { type: 'image/jpeg' })
  } catch {
    /* fall through */
  }
  return new File([blob], (blob as File).name || 'photo.jpg', { type: blob.type || 'image/jpeg' })
}
