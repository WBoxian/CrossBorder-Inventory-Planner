'use strict'
const data = window.PLANNER
const HUBS = Object.keys(data.hubs)
const $ = (s) => document.querySelector(s)
const fmt = (v, d = 0) =>
  Number(v).toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d })
const pc = (v) => (Number.isFinite(v) ? (100 * v).toFixed(1) + '%' : '—')
const total = (arr, key) => arr.reduce((n, v) => n + v[key], 0)
const esc = (s) =>
  String(s)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;')
const pretty = (d) => d.slice(5).replace('-', '/')
const rise = (n, unit = '') => (n > 0 ? '+' : n < 0 ? '−' : '') + fmt(Math.abs(n)) + unit
const market = (k) => data.hubs[k] || '四仓合计'
const button = (s, id, active, attr = 'select') =>
  `<button data-${attr}="${id}" aria-pressed="${active === id}">${s}</button>`
const legend = (a, b) => `<div class="legend"><span>${a}</span><span>${b}</span></div>`

function atlas(lanes, active) {
  // Reference points are schematic city anchors. Lines represent totals in both directions.
  const xy = {
    IE: [146, 81, -48, 40],
    NL: [382, 108, 9, -61],
    FR: [328, 214, -49, 29],
    DE: [463, 178, 22, -21],
  }
  const land = window.LAND.map(
    ([code, d]) =>
      `<path d="${d}" class="coast ${code ? 'target' : ''} ${active === code ? 'chosen' : ''}"/>`,
  ).join('')
  const lineNames = [],
    lines = []
  for (let i = 0; i < 4; i++)
    for (let j = i + 1; j < 4; j++) {
      const a = HUBS[i],
        b = HUBS[j],
        [x, y] = xy[a],
        [u, v] = xy[b]
      const n = lanes[i][j] + lanes[j][i]
      const path = `M${x} ${y} Q${(x + u) / 2 + (v - y) * 0.15} ${(y + v) / 2 - (u - x) * 0.15} ${u} ${v}`
      const description = `${market(a)} → ${market(b)} ${fmt(lanes[i][j])} 件，反向 ${fmt(lanes[j][i])} 件`
      lineNames.push({ path, n, description, off: active !== 'all' && active !== a && active !== b })
    }
  for (const r of lineNames.sort((a, b) => a.n - b.n))
    lines.push(
      `<path d="${r.path}" class="route ${r.off ? 'dim' : ''}" stroke-width="${1 + Math.sqrt(r.n) / 24}"><title>${r.description}</title></path>`,
    )
  const points = HUBS.map((k, i) => {
    const [x, y, dx, dy] = xy[k],
      n = lanes[i].reduce((a, b) => a + b, 0)
    const label = `${market(k)}仓 · 为其他仓代发 ${fmt(n)} 件`
    return `<g class="port ${active === k ? 'is-focus' : ''}" data-hub="${k}" tabindex="0" role="button" aria-label="${label}" aria-pressed="${active === k}" transform="translate(${x},${y})">
    <title>${label}</title>
    <circle class="halo" r="19"/><circle class="point" r="9"/><circle fill="white" r="3"/>
    <g transform="translate(${dx},${dy})"><rect width="100" height="46" rx="5"/>
    <text x="10" y="18" class="city">${market(k)} <tspan x="69">${k}</tspan></text>
    <text x="10" y="36" class="port-num">${fmt(n)} 件</text></g></g>`
  }).join('')
  return `<svg class="atlas" viewBox="0 0 640 375" role="group" aria-label="四个模拟仓的代发线路，选择仓库查看详情">
 <defs><pattern id="mesh" x="0" y="0" width="54" height="54" patternUnits="userSpaceOnUse"><path d="M0 54V0H54" fill="none" stroke="#ccdae3" stroke-width="1"/></pattern></defs>
 <rect width="100%" height="100%" fill="#e9f0f5"/><rect width="100%" height="100%" fill="url(#mesh)"/>
 <g fill-rule="evenodd">${land}</g><text x="239" y="121" class="sea">英国</text><text x="446" y="278" class="sea">瑞士</text><text class="sea" x="48" y="251">北 大 西 洋</text>
 ${lines.join('')}${points}
 <g transform="translate(607,24)" text-anchor="middle" fill="#536777" font-size="11"><text>N</text><path d="M0 5l-6 20L0 21l6 4Z"/></g>
 <text x="17" y="354" class="hint">示意仓位 · 线宽表示双向代发量</text></svg>`
}

function trend(points, a, b, max = 1) {
  const w = 650,
    h = 274,
    l = 57,
    t = 21,
    r = 13,
    bottom = h - 36,
    usable = bottom - t
  const x = (i) => l + (i * (w - l - r)) / (points.length - 1)
  const y = (v) => bottom - (v / max) * usable
  const xy = (key) => points.map((o, i) => [x(i), y(o[key])])
  const path = (key) => {
    let inside = false
    return xy(key)
      .map(([xx, yy], i) => {
        if (points[i][key] == null) {
          inside = false
          return ''
        }
        const s = `${inside ? 'L' : 'M'}${xx.toFixed(1)},${yy.toFixed(1)}`
        inside = true
        return s
      })
      .join('')
  }
  const grid = Array.from({ length: 5 }, (_, i) => (i / 4) * max)
    .map(
      (n) =>
        `<line x1="${l}" x2="${w - r}" y1="${y(n)}" y2="${y(n)}"/><text x="${l - 10}" y="${y(n) + 4}" text-anchor="end">${Math.round(n * 100)}%</text>`,
    )
    .join('')
  const dates = points
    .map((o, i) =>
      (i % 5 === 0 && i < points.length - 3) || i === points.length - 1
        ? `<text x="${x(i)}" y="${h - 8}" text-anchor="${i === points.length - 1 ? 'end' : 'middle'}">${pretty(o.date)}</text>`
        : '',
    )
    .join('')
  const series = ['a', 'b']
    .map(
      (k) =>
        `<path d="${path(k)}" class="l${k}"/>${points.map((p, i) => (p[k] === null ? '' : `<circle class="dot-${k}" cx="${x(i)}" cy="${y(p[k])}" r="3.6"/>`)).join('')}`,
    )
    .join('')
  const tip = (i) => `${pretty(points[i].date)} 周  ·  ${a} ${pc(points[i].a)}  /  ${b} ${pc(points[i].b)}`
  const hover = points
    .map(
      (o, i) =>
        `<rect x="${x(i) - 12}" y="0" width="27" height="${bottom + 12}" fill="transparent" class="slice" data-tip="${esc(tip(i))}"><title>${tip(i)}</title></rect>`,
    )
    .join('')
  return `<div class="trend">${legend(a, b)}
 <svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${a}与${b}逐周曲线"><g class="grid">${grid}${dates}</g>${series}${hover}</svg>
 <div class="tip" tabindex="0" title="可用左右方向键逐周核对" aria-live="polite">${tip(points.length - 1)}</div></div>`
}
function bindTrend() {
  const slices = [...document.querySelectorAll('.slice')],
    tip = $('.tip')
  if (!tip) return
  let i = slices.length - 1
  const show = (index) => {
    slices[i].classList.remove('focus')
    i = Math.max(0, Math.min(slices.length - 1, index))
    slices[i].classList.add('focus')
    tip.textContent = slices[i].dataset.tip
  }
  slices.forEach((s, index) => {
    s.addEventListener('pointerenter', () => show(index))
    s.addEventListener('click', () => show(index))
  })
  tip.onkeydown = (e) => {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault()
      show(i + (e.key === 'ArrowLeft' ? -1 : 1))
    }
  }
}
