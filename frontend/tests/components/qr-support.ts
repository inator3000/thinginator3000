import jsQR from 'jsqr'

/**
 * What a QR decoder reads from an SVG QR code (`<svg viewBox="0 0 n n">` with
 * one `<path>` of `M x y h w v1 h -w z` modules, as the kit draws it): its
 * modules drawn 4px each into RGBA pixels, read by jsQR. `null` when no code
 * reads.
 */
export function decodeSvgQr(svg: string): string | null {
  const side = Number(/viewBox="0 0 (\d+) \1"/.exec(svg)?.[1])
  const path = /<path[^>]* d="([^"]+)"/.exec(svg)?.[1]
  if (!side || !path) return null
  const dark = new Set<number>()
  for (const [, x, y, w] of path.matchAll(/M(\d+) (\d+)h(\d+)v1h-\d+z/g)) {
    for (let at = 0; at < Number(w); at++) dark.add(Number(y) * side + Number(x) + at)
  }
  const scale = 4
  const width = side * scale
  const data = new Uint8ClampedArray(width * width * 4).fill(255)
  for (let py = 0; py < width; py++) {
    for (let px = 0; px < width; px++) {
      if (!dark.has(Math.floor(py / scale) * side + Math.floor(px / scale))) continue
      const at = (py * width + px) * 4
      data[at] = data[at + 1] = data[at + 2] = 0
    }
  }
  return jsQR(data, width, width)?.data ?? null
}
