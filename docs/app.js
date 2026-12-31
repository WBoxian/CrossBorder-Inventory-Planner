'use strict'
const titleMap = {
  overview: '履约总览',
  forecast: '需求预测',
  simulate: '策略试算',
  orders: '补货清单',
  ask: '库存助手',
}
const { results: reports, scores } = data.test
const nav = $('nav')
const main = $('#main')
const ui = { hub: 'all', mode: 'fixed', model: reports.plan.policy.model, lead: 3, cover: 6, cross: 15 }
const routes = { overview, forecast: forecasts, simulate, orders: orderView, ask: assistant }
function heading(label, sub, tools = '') {
  return `<div class="pagehead"><div><h1>${label}</h1><p class="sub">${sub}</p></div>${tools}</div>`
}
function numbers(items) {
  return `<section class="numbers" aria-label="关键指标">${items.map(([label, v, detail]) => `<div><h3>${label}</h3><strong>${v}</strong><small>${detail}</small></div>`).join('')}</section>`
}
function comparePct(v, ref) {
  const pct = (v / ref - 1) * 100
  return `<b>${pct > 0 ? '+' : pct < 0 ? '−' : ''}${Math.abs(pct).toFixed(1)}%</b>`
}
function rows(k, mode) {
  const byHub = data.weeks.filter((r) => k === 'all' || k === r.hub),
    prefix = mode === 'fixed' ? 'fixed_' : ''
  const units = total(byHub, 'units'),
    base = total(byHub, 'base_miss'),
    miss = total(byHub, mode + '_miss')
  return {
    units,
    miss,
    base,
    fill: 1 - miss / units,
    rate: 1 - base / units,
    stock: total(byHub, mode + '_stock2') / 52,
    baseStock: total(byHub, 'base_stock2') / 52,
    sent: total(byHub, prefix + 'sent'),
    received: total(byHub, prefix + 'received'),
    buy: total(byHub, prefix + 'purchase'),
    baseBuy: total(byHub, 'fixed_purchase'),
  }
}
function overview() {
  const { mode, hub } = ui,
    fixed = mode === 'fixed',
    r = rows(hub, mode)
  const scope = hub === 'all' ? '欧洲四仓' : market(hub) + '仓'
  const gain = r.base - r.miss,
    pp = (r.fill - r.rate) * 100
  const delta =
    gain > 0 ? '少缺 ' + fmt(gain) + ' 件' : gain < 0 ? '多缺 ' + fmt(-gain) + ' 件' : '缺货量不变'
  const traces = Array.from({ length: 26 }, (_, i) => {
    const pick = data.weeks.filter((v) => v.week === i + 1 && (hub === 'all' || v.hub === hub)),
      demand = total(pick, 'units')
    return {
      date: pick[0].date,
      a: demand ? 1 - total(pick, mode + '_miss') / demand : null,
      b: demand ? 1 - total(pick, 'base_miss') / demand : null,
    }
  })
  const note = fixed
    ? `逐周沿用独立仓的采购单，仅开放同款跨仓代发，累计采购 <b>${fmt(r.buy)}</b> 件。`
    : `全网库存上限不变，按新预测滚动补货并跨仓代发。累计采购 <b>${fmt(r.buy)}</b> 件，较独立仓 ${comparePct(r.buy, r.baseBuy)}。`
  const toggles = `<div class="switch" aria-label="对照方案">${button('固定采购', 'fixed', mode, 'mode') + button('动态补货', 'plan', mode, 'mode')}</div>`
  const option = `<div class="filters" aria-label="选择市场">${['all', ...HUBS].map((x) => button(x === 'all' ? '全网' : market(x), x, hub, 'hub')).join('')}</div>`
  main.innerHTML =
    heading('四仓履约总览', '英国零售商 · 2011.06.06 – 12.04 · 26 周历史销量回放', toggles) +
    `<div class="strip">${option}<span class="flag">模拟仓网</span></div>` +
    numbers([
      ['销售需求 / 件', fmt(r.units), '457 个 SKU · ' + scope],
      [
        '件数满足率',
        pc(r.fill),
        '独立仓 ' +
          pc(r.rate) +
          '　<b class="' +
          (gain < 0 ? 'warn' : '') +
          '">' +
          (pp > 0 ? '+' : '') +
          pp.toFixed(1) +
          ' 个百分点</b>',
      ],
      ['缺货件数', fmt(r.miss), '较独立仓 ' + comparePct(r.miss, r.base)],
      ['平均现货 / 件', fmt(r.stock), '较独立仓 ' + comparePct(r.stock, r.baseStock)],
    ]) +
    `<div class="conclusion ${gain < 0 ? 'alert' : ''}"><span class="delta">${gain < 0 ? '↘' : '↗'}</span><span><b>${scope}较独立仓${delta}。</b>${note}</span></div>
 <div class="duo">
 <section class="panel geographic"><div class="panelhead"><h2>海外仓代发网络</h2><small>各仓代其他仓发出的件数</small></div>
 ${atlas(fixed ? data.fixed_lanes : data.lanes, hub)}
 </section>
 <section class="panel"><div class="panelhead"><h2>每周件数满足率</h2><small>${scope} · 26 周</small></div>
 ${trend(traces, fixed ? '固定采购代发' : '动态补货代发', '独立仓')}
 <div class="chart-note">按需求地统计，满足率以售出件数为分母。${hub === 'all' ? '周起点为周一。' : '无需求的周留空。'}</div></section>
 </div>
 <section class="panel spacer"><div class="panelhead"><h2>分仓表现</h2><small>按需求地统计 · 数量单位为件</small></div>
 <div class="scroll"><table><thead><tr><th>市场</th><th>需求量</th><th>独立仓满足率</th><th>当前满足率</th><th>替他仓发</th><th>由他仓发</th><th>缺货变化</th><th>仍缺货</th></tr></thead><tbody>
 ${HUBS.map((k) => {
   const v = rows(k, mode)
   return `<tr class="${hub === k ? 'sel' : ''}"><td><button class="link" data-hub="${k}">${market(k)} <small>${k}</small></button></td><td>${fmt(v.units)}</td><td>${pc(v.rate)}</td><td><b>${pc(v.fill)}</b></td><td>${fmt(v.sent)}</td><td>${fmt(v.received)}</td><td class="${v.miss > v.base ? 'warn' : ''}">${rise(v.miss - v.base)}</td><td>${fmt(v.miss)}</td></tr>`
 }).join('')}
 </tbody></table></div></section>
 <p class="notice">每周先满足本仓订单，再从有同款余货的仓库直接发出。假设跨仓代发当周可达，全网每周最多 ${fmt(reports.plan.cross_cap)} 件。模拟履约改善不等于实际降本。</p>`
  main.querySelectorAll('[data-hub]').forEach((b) => {
    const pick = () => {
      ui.hub = b.dataset.hub === hub ? 'all' : b.dataset.hub
      overview()
    }
    b.onclick = pick
    if (b.tagName === 'g')
      b.onkeydown = (e) => {
        if (['Enter', ' '].includes(e.key)) {
          e.preventDefault()
          pick()
        }
      }
  })
  main.querySelectorAll('[data-mode]').forEach(
    (b) =>
      (b.onclick = () => {
        ui.mode = b.dataset.mode
        overview()
      }),
  )
  bindTrend()
}

function forecasts() {
  const chosen = reports.plan.policy.model,
    model = ui.model,
    r = scores[model],
    base = scores.ma8
  const pts = data.errors.map((v) => ({ date: v.date, a: v[model] / v.actual, b: v.ma8 / v.actual }))
  const ymax = Math.max(1, Math.ceil(Math.max(...pts.map((x) => Math.max(x.a, x.b))) * 2) / 2)
  const segment = {}
  for (const x of orders) if (x.hub === HUBS[0]) segment[x.segment] = (segment[x.segment] || 0) + 1
  main.innerHTML =
    heading(
      '滚动需求预测',
      '每周预测未来 4 周 · 23 个完整窗口 · 点击模型查看对比',
      `<select id="selectModel" aria-label="预测方法">${Object.entries(data.models)
        .map(([k, t]) => `<option value="${k}" ${k === model ? 'selected' : ''}>${t}</option>`)
        .join('')}</select>`,
    ) +
    numbers([
      ['单品 WAPE', pc(r.sku.wape), '比 8 周均值 ' + comparePct(r.sku.wape, base.sku.wape)],
      ['单品 × 仓 WAPE', pc(r.lane.wape), '逐仓逐品计算绝对误差'],
      ['全网 WAPE', pc(r.network.wape), '合并所有仓与商品后计算'],
      ['预测偏差', pc(r.sku.bias), r.sku.bias < 0 ? '总量预测偏低' : '总量预测偏高'],
    ]) +
    `<div class="duo forecast">
 <section class="panel"><div class="panelhead"><h2>单品误差走势</h2><small>WAPE 越低越好</small></div>
 ${trend(pts, data.models[model], '8 周均值', ymax)}
 <p class="chart-note">横轴为每次预测的起始周。先合并四仓，再按商品逐一计算绝对误差。</p></section>
 <section class="panel"><div class="panelhead"><h2>商品分层</h2><small>选一个格子核对补货</small></div>
 <div class="matrix"><span>销售额／波动</span><span>X　低</span><span>Y　中</span><span>Z　高</span>
 ${['A', 'B', 'C'].map((a, i) => `<span>${a}　${['高', '中', '低'][i]}</span>` + ['X', 'Y', 'Z'].map((b) => `<button data-seg="${a + b}" style="--p:${Math.sqrt(segment[a + b] / Math.max(...Object.values(segment))).toFixed(3)}" aria-label="${a + b} 类 ${segment[a + b]} 个商品">${segment[a + b]}<small> SKU</small></button>`).join('')).join('')}</div>
 <p class="chart-note">按前 52 周销售额累计 80%、95% 划分 ABC。按四周销量的变异系数 0.5 和 1.0 区分 XYZ。商品范围在评测前冻结。</p>
 </section></div>
 <section class="panel spacer"><div class="panelhead"><h2>十种预测方法</h2><small>验证期选型 · 留出期复核</small></div>
 <div class="scroll"><table><thead><tr><th>方法</th><th>验证期单品 WAPE</th><th>留出期单品 WAPE</th><th>单品 × 仓 WAPE</th><th>市场 WAPE</th><th>总量偏差</th></tr></thead>
 <tbody>${Object.entries(data.models)
   .map(([k, n]) => {
     const v = scores[k]
     return `<tr class="${k === model ? 'sel' : ''}"><td><button class="link" data-model="${k}">${n}</button>${k === chosen ? '<span class="tag">采用</span>' : k === 'ma8' ? '<span class="tag">基线</span>' : ''}</td><td>${pc(data.validation[k].sku.wape)}</td><td>${pc(v.sku.wape)}</td><td>${pc(v.lane.wape)}</td><td>${pc(v.market.wape)}</td><td>${pc(v.sku.bias)}</td></tr>`
   })
   .join('')}</tbody></table></div></section>
 <p class="notice">分层预测按各市场 8 周均量估计总需求，再按长期商品占比分配。验证期按单品 WAPE 加一半绝对偏差率选择方案，留出期未重新选型。批发订单集中，误差可能超过 100%。</p>`
  const update = (k) => {
    ui.model = k
    forecasts()
  }
  $('#selectModel').onchange = (e) => update(e.target.value)
  main.querySelectorAll('[data-model]').forEach((el) => (el.onclick = () => update(el.dataset.model)))
  main.querySelectorAll('[data-seg]').forEach(
    (el) =>
      (el.onclick = () => {
        resetDesk()
        desk.segment = el.dataset.seg
        location.hash = 'orders'
      }),
  )
  bindTrend()
}
function simulate() {
  const { lead, cover, cross } = ui
  const trial = data.caseGrid.find((x) => x.lead === lead && x.cover === cover && x.cross === cross)
  const r = trial.plan,
    b = trial.base
  const step = (k, name, levels, unit, copy) =>
    `<div class="parameter"><div><h3>${name}</h3><small>${copy}</small></div><div class="switch">${levels.map((i) => button(i + unit, i, ui[k], k)).join('')}</div></div>`
  const list = ['base', 'forecast', 'fixed', 'share', 'greedy', 'plan']
  const labels = [
    '8 周均值 · 独立仓',
    '分层预测 · 独立仓',
    '基线采购单 · 跨仓代发',
    '8 周均值 · 跨仓代发',
    '分层预测 · 就近代发',
    '分层预测 · 优化代发',
  ]
  const trialRows = data.caseGrid.filter((x) => x.lead === lead && x.cover === cover)
  const extra = reports.base.lost - reports.fixed.lost,
    dispatched = reports.fixed.cross_ship
  main.innerHTML =
    heading(
      '补货策略试算',
      '切换 27 种历史回放组合 · 各组使用相同的 26 周销量',
      '<button id="defaults" class="outline">恢复主方案</button>',
    ) +
    numbers([
      ['件数满足率', pc(r.fill), '独立仓 ' + pc(b.fill)],
      ['少缺货 / 件', fmt(b.lost - r.lost), '剩余缺货 ' + fmt(r.lost) + ' 件'],
      ['平均现货 / 件', fmt(r.stock), '较独立仓 ' + comparePct(r.stock, b.stock)],
      ['累计采购 / 件', fmt(r.units_ordered), '较独立仓 ' + comparePct(r.units_ordered, b.units_ordered)],
    ]) +
    `<div class="duo">
 <section class="panel"><div class="panelhead"><h2>选择约束</h2><small>一次调整一个参数</small></div>
 ${step('lead', '采购提前期', [1, 3, 5], ' 周', '下单至到货的时间')}
 ${step('cover', '库存上限', [4, 6, 8], ' 周', '按训练期周均销量折算，含在途')}
 ${step('cross', '跨仓额度', [5, 15, 30], '%', '相对于训练期周均销量')}
 <div class="aside">库存上限 <b>${fmt(r.cap)}</b> 件，每周跨仓最多 <b>${fmt(r.cross_cap)}</b> 件。</div>
 </section>
 <section class="panel"><div class="panelhead"><h2>代发额度与满足率</h2></div>
 <div class="bars">${[{ cross: 0, plan: b }, ...trialRows].map((z) => `<div class="${z.cross === cross ? 'chosen' : ''}"><span>${z.cross ? z.cross + '% 额度' : '原独立仓'}</span><span><i style="width:${pc(z.plan.fill)}"></i></span><b>${pc(z.plan.fill)}</b></div>`).join('')}</div>
 <div class="aside">从 15% 放宽至 30%，多满足 <b>${fmt(trialRows[1].plan.lost - trialRows[2].plan.lost)}</b> 件，增加 <b>${fmt(trialRows[2].plan.cross_ship - trialRows[1].plan.cross_ship)}</b> 件代发。是否划算还取决于实际运费和毛利。</div>
 </section></div>
 <section class="panel spacer"><div class="panelhead"><h2>主方案拆解</h2><small>固定参数 · 3 周提前期 / 6 周上限 / 15% 代发额度</small></div>
 <div class="scroll"><table><thead><tr><th>对照策略</th><th>件数满足率</th><th>订单行足额率</th><th>缺货件数</th><th>跨仓件数</th><th>累计采购</th><th>平均现货</th></tr></thead>
 <tbody>${list
   .map((k, i) => {
     const o = reports[k]
     return `<tr class="${k === 'plan' ? 'sel' : ''}"><td>${labels[i]}</td><td>${pc(o.fill)}</td><td>${pc(o.line_fill)}</td><td>${fmt(o.lost)}</td><td>${fmt(o.cross_ship)}</td><td>${fmt(o.units_ordered)}</td><td>${fmt(o.stock)}</td></tr>`
   })
   .join('')}</tbody></table></div></section>
 <section class="panel spacer parity">
 <div><h2>固定采购时，代发运费的盈亏平衡点</h2>
 <p>沿用原采购单，在 26 周内跨仓代发 ${fmt(dispatched)} 件，净多满足 ${fmt(extra)} 件。若各商品单件贡献相同，每件代发的平均增量运费最多可占单件贡献的 <b>${pc(extra / dispatched)}</b>。</p>
 <small>单件贡献已扣除正常履约成本。忽略期末库存价值差和持有成本变化，仅作敏感性分析。</small></div>
 <div class="balance"><label for="fee">假设增量运费占比 <b id="ratio"></b></label>
 <input id="fee" type="range" min="0" max="100" value="${ui.fee ?? 25}" step="1">
 <output id="net" for="fee"></output></div></section>
 <p class="notice">上方试算仅变更假设，不改写补货清单。主方案较就近代发多满足 ${fmt(reports.greedy.lost - reports.plan.lost)} 件。固定采购对照严格沿用基线每个商品、市场、周次的补货数量，供事后复核。</p>`
  for (const key of ['lead', 'cover', 'cross'])
    main.querySelectorAll('[data-' + key + ']').forEach(
      (b) =>
        (b.onclick = () => {
          ui[key] = +b.dataset[key]
          simulate()
        }),
    )
  const fee = $('#fee')
  fee.oninput = () => {
    ui.fee = Number(fee.value)
    $('#ratio').textContent = ui.fee + '%'
    const net = extra - (dispatched * ui.fee) / 100
    $('#net').textContent = '净贡献变化相当于 ' + rise(Math.round(net)) + ' 件的单件贡献'
    $('#net').classList.toggle('warn', net < 0)
  }
  fee.oninput()
  $('#defaults').onclick = () => {
    Object.assign(ui, { lead: 3, cover: 6, cross: 15, fee: 25 })
    simulate()
  }
}
function render() {
  const id = location.hash.slice(1)
  const route = id === 'review' ? 'orders' : Object.hasOwn(routes, id) ? id : 'overview'
  if (id === 'review') {
    resetDesk()
    Object.assign(desk, { only: false, alert: true, zero: true, sort: 'gap' })
  } else if (desk.zero) resetDesk()
  $('#detail').close()
  document.title = titleMap[route] + ' · 跨境库存计划'
  nav.querySelectorAll('a').forEach((a) => {
    if (a.hash === '#' + route) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  })
  if (innerWidth < 941)
    nav.querySelector('[aria-current]').scrollIntoView({ block: 'nearest', inline: 'nearest' })
  routes[route]()
  window.scrollTo(0, 0)
}
addEventListener('hashchange', render)
$('.skip').onclick = (e) => {
  e.preventDefault()
  main.focus()
}
render()
