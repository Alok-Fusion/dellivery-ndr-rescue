/* The courier slip's barcode: a real Code 128 (set B), so a hand scanner can read the AWB off the screen. */
const CODE128 = ("212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 211214 211232 2331112").split(" ");
function barcode(text) {
  const codes = [...String(text)].map(c => c.charCodeAt(0) - 32);
  if (!codes.length || codes.some(c => c < 0 || c > 94)) return "";
  const check = codes.reduce((sum, c, i) => sum + c * (i + 1), 104) % 103;
  let x = 0, path = "";
  for (const c of [104, ...codes, check, 106]) [...CODE128[c]].forEach((w, i) => { if (i % 2 === 0) path += `M${x} 0h${w}v1h-${w}z`; x += +w; });
  return `<svg class="bars" viewBox="0 0 ${x} 1" preserveAspectRatio="none" shape-rendering="crispEdges" aria-hidden="true"><path fill="currentColor" d="${path}"/></svg>`;
}
/* Fine-line engraving, as on security-printed paper. The AWB decides the petals, so every slip carries its own. */
function engraving(seed) {
  let h = 2166136261; for (const c of String(seed)) h = Math.imul(h ^ c.charCodeAt(0), 16777619) >>> 0;
  const ring = (petals, base, swing, copies) => {
    let d = ""; for (let i = 0; i <= 180; i++) { const a = i * Math.PI / 90, r = base + swing * Math.cos(petals * a); d += (i ? "L" : "M") + (r * Math.cos(a)).toFixed(1) + " " + (r * Math.sin(a)).toFixed(1); }
    return Array.from({length:copies}, (_, i) => `<path d="${d}z" transform="rotate(${(360 / petals / copies * i).toFixed(2)})"/>`).join("");
  };
  return `<svg class="engraving" viewBox="-100 -100 200 200" fill="none" stroke="currentColor" stroke-width=".35" aria-hidden="true">${ring(8 + h % 7, 78, 20, 9)}${ring(5 + (h >>> 5) % 5, 42, 17, 8)}${ring(3 + (h >>> 9) % 4, 17, 8, 6)}</svg>`;
}
