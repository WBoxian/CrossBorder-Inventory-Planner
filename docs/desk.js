'use strict'
const orders = data.orders.map((row) => Object.fromEntries(data.fields.map((k, i) => [k, row[i]])))
const desk = {}
const segments = [...new Set(orders.map((o) => o.segment))].sort()
const planTotals = { slots: total(orders, 'buy'), requested: total(orders, 'request') }
const columns = {
  sku: '商品编码',
  name: '商品名称',
  hub: '模拟仓',
  segment: '分层',
  quantity: '26 周需求',
  lost: '26 周缺货',
  on_hand: '到货后现货',
  in_transit: '未到在途',
  forecast: '未来四周预测',
  reorder_to: '目标库存',
  request: '补货申请',
  due_1: '下周到货',
  due_2: '下下周到货',
  first_gap: '首个缺口周次（0 为无）',
  gap: '到货前预计缺口',
  buy: '建议采购',
  unit_retail: '参考零售价 GBP',
}
function resetDesk() {
  Object.assign(desk, {
    hub: 'all',
    segment: 'all',
    query: '',
    page: 0,
    only: true,
    alert: false,
    zero: false,
    sort: 'buy',
  })
}
resetDesk()
const sorted = (rs, field) =>
  rs.slice().sort((a, b) => b[field] - a[field] || a.sku.localeCompare(b.sku) || a.hub.localeCompare(b.hub))
function filtered() {
  const q = desk.query.trim().toUpperCase()
  return sorted(
    orders.filter(
      (r) =>
        (desk.hub === 'all' || desk.hub === r.hub) &&
        (desk.segment === 'all' || desk.segment === r.segment) &&
        (!desk.only || r.buy > 0) &&
        (!desk.zero || r.buy === 0) &&
        (!desk.alert || r.gap > 0) &&
        (!q || r.sku.includes(q) || r.name.includes(q)),
    ),
    desk.sort,
  )
}
const option = (v, t, active) => `<option value="${v}" ${v === active ? 'selected' : ''}>${t}</option>`
function orderView() {
  main.innerHTML =
    heading(
      '补货清单',
      '模拟决策日 ' + data.asof + ' · 预计到货 ' + data.eta + ' · 单位为件',
      '<button class="primary" id="export">导出筛选结果 ↓</button>',
    ) +
    numbers([
      ['到货后现货', fmt(total(orders, 'on_hand')), '含本周已到采购单'],
      ['在途库存', fmt(total(orders, 'in_transit')), '已扣除本周到货'],
      ['合计补货申请', fmt(planTotals.requested), '目标库存减去现货和在途'],
      ['本周建议采购', fmt(planTotals.slots), '全网库存上限 ' + fmt(data.test.results.plan.cap) + ' 件'],
    ]) +
    `<section class="panel orders">
 <div class="riskbar"><div><h2>到货前风险</h2><small>假设四周需求均匀发生，结合在途到货周估算。暂不计其他仓代发。</small></div>
 <div class="review-actions">
 <button id="risky" aria-pressed="${desk.alert && !desk.zero}">全部风险 ${fmt(orders.filter((r) => r.gap).length)}</button>
 <button id="uncovered" aria-pressed="${desk.zero}">无新增采购 ${fmt(orders.filter((r) => r.gap && !r.buy).length)}</button>
 </div></div>
 <div class="toolbar">
 <input type="search" id="query" aria-label="搜索 SKU 或英文品名" placeholder="搜索 SKU 或英文品名" value="${esc(desk.query)}">
 <select id="hub" aria-label="模拟仓">${option('all', '全部仓库', desk.hub) + HUBS.map((k) => option(k, market(k) + '仓', desk.hub)).join('')}</select>
 <select id="segment" aria-label="商品分层">${option('all', '全部分层', desk.segment) + segments.map((k) => option(k, k + ' 类', desk.segment)).join('')}</select>
 <select id="sort" aria-label="排序字段">${Object.entries({
   buy: '建议量最高',
   gap: '预计缺口最大',
   lost: '历史缺货最多',
   request: '申请量最高',
   forecast: '预测量最高',
   on_hand: '现货最多',
 })
   .map(([k, s]) => option(k, s, desk.sort))
   .join('')}</select>
 <label><input type="checkbox" id="only" ${desk.only ? 'checked' : ''} ${desk.zero ? 'disabled' : ''}>仅看建议采购</label>
 <button class="link" id="reset">重置</button></div>
 <div class="list-info" id="matched" aria-live="polite"></div>
 <div id="order-table"></div></section>
 <p class="notice">点击商品核对建议。全网申请量超过可用名额时，先按比例取整数，再按小数余数从大到小补齐。上方总量涵盖全部仓库，不随筛选改变。这里没有连接采购系统。</p>`
  $('#query').oninput = (e) => {
    desk.query = e.target.value
    desk.page = 0
    drawList()
  }
  for (const k of ['hub', 'segment', 'sort', 'only'])
    $('#' + k).onchange = (e) => {
      desk[k] = k === 'only' ? e.target.checked : e.target.value
      desk.page = 0
      drawList()
    }
  $('#reset').onclick = () => {
    resetDesk()
    if (location.hash === '#review') {
      location.hash = 'orders'
      return
    }
    orderView()
  }
  $('#uncovered').onclick = () => {
    location.hash = desk.zero ? 'orders' : 'review'
  }
  $('#risky').onclick = () => {
    const on = !desk.alert || desk.zero
    if (desk.zero) history.replaceState(null, '', '#orders')
    resetDesk()
    Object.assign(desk, { only: !on, alert: on, sort: on ? 'gap' : 'buy', page: 0 })
    orderView()
  }
  $('#export').onclick = () => download(filtered())
  drawList()
}
function drawList() {
  const found = filtered(),
    size = 12,
    n = Math.ceil(found.length / size)
  const rows = found.slice(desk.page * size, (desk.page + 1) * size)
  $('#export').disabled = !rows.length
  $('#matched').textContent = `已筛选 ${fmt(found.length)} 条　·　建议采购 ${fmt(total(found, 'buy'))} 件`
  $('#order-table').innerHTML = rows.length
    ? `<div class="scroll"><table class="po"><thead><tr><th>商品 / SKU</th><th>模拟仓</th><th>分层</th><th>现货</th><th>在途</th><th>四周预测</th><th>目标库存</th><th>申请</th><th>预计缺口</th><th>建议采购</th></tr></thead><tbody>
 ${rows.map((r, i) => `<tr data-id="${i}"><td><button class="link">${r.sku}</button><span title="${esc(r.name)}">${esc(r.name)}</span></td><td>${market(r.hub)}</td><td>${r.segment}</td><td>${fmt(r.on_hand)}</td><td>${fmt(r.in_transit)}</td><td>${fmt(r.forecast, 1)}</td><td>${fmt(r.reorder_to)}</td><td>${fmt(r.request)}</td><td class="${r.gap ? 'warn' : ''}">${fmt(r.gap)}</td><td><b>${fmt(r.buy)} ↗</b></td></tr>`).join('')}</tbody></table></div>
 <div class="pages"><button class="outline" id="prev" ${desk.page === 0 ? 'disabled' : ''}>上一页</button><span>${desk.page + 1} / ${n}</span><button class="outline" id="next" ${desk.page + 1 >= n ? 'disabled' : ''}>下一页</button></div>`
    : '<div class="empty">没有符合条件的记录。可取消「仅看建议采购」或更换筛选条件。</div>'
  main.querySelectorAll('tr[data-id]').forEach((row) => (row.onclick = () => explain(rows[+row.dataset.id])))
  if (rows.length) {
    $('#prev').onclick = () => {
      desk.page--
      drawList()
    }
    $('#next').onclick = () => {
      desk.page++
      drawList()
    }
  }
}
function download(rows) {
  const cell = (v) => '"' + String(v).replaceAll('"', '""') + '"'
  const keys = Object.keys(columns)
  const csv = [
    ['决策日', '预计到货', ...Object.values(columns)],
    ...rows.map((r) => [data.asof, data.eta, ...keys.map((k) => (k === 'hub' ? market(r[k]) : r[k]))]),
  ]
    .map((r) => r.map(cell).join(','))
    .join('\r\n')
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob(['\ufeff', csv], { type: 'text/csv;charset=utf-8' }))
  a.download = `四仓补货模拟_${data.asof}_${desk.hub}.csv`
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
function rationale(r) {
  const base = `目标库存 ${fmt(r.reorder_to)} 件，扣除现货 ${fmt(r.on_hand)} 件及在途 ${fmt(r.in_transit)} 件`
  if (!r.request) return base + '，当前库存位置已覆盖目标，无需补货。'
  return `${base}，尚需 ${fmt(r.request)} 件。全网可用 ${fmt(planTotals.slots)} 个名额，按申请量占比及最大余数法分到 ${fmt(r.buy)} 件。`
}
function ahead(r) {
  const gap = r.gap
    ? `第 ${r.first_gap} 周起可能缺货，新采购到货前预计缺 ${fmt(r.gap)} 件。优先核对同款余货与催交可行性。`
    : '按周均需求估算，新采购到货前无预计缺口。'
  return `下周及再下一周分别到货 ${fmt(r.due_1)}、${fmt(r.due_2)} 件。${gap}`
}
function explain(r) {
  const pop = $('#detail')
  pop.innerHTML = `<div class="panelhead"><h2 id="drawer-heading">${market(r.hub)}仓 · ${r.sku}</h2><button class="outline" id="close">关闭 ×</button></div>
 <p>${esc(r.name)} · ${r.segment} 类</p><h3>本周建议采购</h3>
 <strong class="big">${fmt(r.buy)} 件</strong><p>${rationale(r)}</p><div class="aside">${ahead(r)}</div>
 <dl>${[
   ['四周销量预测', fmt(r.forecast, 2) + ' 件'],
   ['含安全库存的目标量', fmt(r.reorder_to) + ' 件'],
   ['预计到货日', r.buy ? data.eta : '无新采购'],
   ['过去 26 周需求', fmt(r.quantity) + ' 件'],
   ['过去 26 周模拟缺货', fmt(r.lost) + ' 件'],
   ['训练期单件参考售价', '£ ' + fmt(r.unit_retail, 2)],
 ]
   .map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`)
   .join('')}</dl>
 <p class="notice">按动态补货方案的末期状态推演，决策时尚未读取后续销量。参考售价不代表采购成本。</p>`
  $('#close').onclick = () => pop.close()
  pop.showModal()
}
function inspect(k, sku = '', only = false) {
  resetDesk()
  Object.assign(desk, { hub: k, query: sku, only })
  location.hash = 'orders'
}

function assistant() {
  main.innerHTML =
    heading('库存助手', '本地规则查询 · 读取动态补货结果，不会提交采购单') +
    `<section class="panel qa"><h2>查库存、找缺货、核对补货依据</h2>
 <form id="askform"><input id="prompt" maxlength="120" autocomplete="off" aria-label="库存问题" placeholder="例如，荷兰仓 22629 为什么只补 47 件？" required><button class="primary">查询 →</button></form>
 <div id="samples">${['哪个仓缺货最多？', '法国仓建议补多少件？', '荷兰仓 22629 为什么补货？', '德国仓库存多少？', '到货前哪些商品有风险？', '跨仓代发有什么用？'].map((s) => `<button class="outline">${s}</button>`).join('')}</div>
 <article aria-live="polite" id="reply"></article></section>
 <p class="notice">支持按四个市场、商品编码或分层查现货、在途、补货、缺货与四周预测。仅在当前页面运行，无需上传文件或输入个人信息。</p>`
  const ask = (q) => {
    const res = answer(q)
    $('#reply').innerHTML = `<small>${res.scope}</small><h2>${esc(res.title)}</h2><p>${esc(res.text)}</p>
  ${res.action ? `<button id="goto" class="link">${res.action.title} ↗</button>` : ''}`
    if (res.action) $('#goto').onclick = res.action.run
  }
  $('#askform').onsubmit = (e) => {
    e.preventDefault()
    ask($('#prompt').value)
  }
  $('#samples')
    .querySelectorAll('button')
    .forEach(
      (b) =>
        (b.onclick = () => {
          $('#prompt').value = b.textContent
          ask(b.textContent)
        }),
    )
  ask('哪个仓缺货最多？')
}

function answer(raw) {
  const q = raw.trim().toUpperCase()
  const invalid = (msg) => ({ scope: '查询提示', title: '请缩小查询范围', text: msg })
  const hubs = HUBS.filter(
    (h) => q.includes(market(h)) || new RegExp('(^|[^A-Z])' + h + '([^A-Z]|$)').test(q),
  )
  if (hubs.length > 1) return invalid('一次选择一个市场，或用“四仓”查合计。')
  if (/\d{6,}/.test(q)) return invalid('请核对商品编码，应为五位数字和可选英文字母。')
  const refs = q.match(/[0-9]{5}[A-Z]*/g) || []
  const level = segments.find((s) => q.includes(s))
  if (refs.length > 1) return invalid('一次仅核对一个商品编码。')
  if (/(成本|利润|价格|运费|订舱|下单|付款|删除|修改|明年|今天|昨天|实际发货|天气|人员)/.test(q))
    return invalid('当前数据只支持历史回放和模拟补货，不支持该问题或操作。')
  const h = hubs[0] || 'all',
    id = refs[0] || ''
  const unknownMarket =
    !hubs.length &&
    /(日本|中国|美国|西班牙|瑞士|意大利|英国|加拿大|比利时|其他国家|海外仓|[\u4e00-\u9fa5]{2}仓)/.test(
      q.replace(/四仓|所有仓|哪些仓|各个仓|哪个仓|全仓|跨仓|独立仓/g, ''),
    )
  if (unknownMarket) return invalid('可查询爱尔兰、法国、德国、荷兰四个市场。')
  if (/(货号|SKU|编码)/.test(q) && !id && !/最多|哪些|最大/.test(q))
    return invalid('商品编码由五位数字和可选英文字母组成。')
  const rs = orders.filter(
    (o) => (h === 'all' || h === o.hub) && (!id || o.sku === id) && (!level || o.segment === level),
  )
  if (!rs.length) return invalid('未找到匹配组合。请在补货清单核对商品编号。')
  const dest = {
    title: '查阅补货清单',
    run: () => {
      inspect(h, id)
      if (level) desk.segment = level
    },
  }
  const scope = [market(h), id, level && level + ' 类'].filter(Boolean).join(' · ')
  const result = (title, text, action = dest) => ({ scope, title, text, action })
  if (/跨仓|代发|满足率/.test(q)) {
    if (id || level) return invalid('代发对照支持市场或全网维度，请去掉商品或分层。')
    const a = rows(h, 'plan'),
      b = rows(h, 'fixed')
    return result(
      `动态补货下件数满足率 ${pc(a.fill)}`,
      `26 周回放中，独立仓为 ${pc(a.rate)}，锁定采购单并允许跨仓代发后为 ${pc(b.fill)}。动态补货累计采购 ${fmt(a.buy)} 件，独立仓采购 ${fmt(a.baseBuy)} 件。`,
      {
        title: '查看履约总览',
        run: () => {
          ui.hub = h
          ui.mode = 'plan'
          location.hash = 'overview'
        },
      },
    )
  }
  if (/缺口|到货前|风险|催货/.test(q)) {
    const risks = rs.filter((r) => r.gap > 0),
      top = sorted(risks, 'gap')[0]
    const action = {
      title: '查看风险清单',
      run: () => {
        inspect(h, id)
        Object.assign(desk, { alert: true, sort: 'gap', segment: level || 'all' })
      },
    }
    return result(
      top ? `${fmt(risks.length)} 个商品与仓库组合可能缺货` : '预计到货前无缺口',
      top
        ? `最大缺口在${market(top.hub)}仓的 ${top.sku}。${ahead(top)}按周均预测估算，未计入代发。`
        : '按目前的周均需求和在途计划估算，实际需求可能波动。',
      top ? action : dest,
    )
  }
  if (/缺货|短缺|未满足|断货/.test(q)) {
    const lost = total(rs, 'lost'),
      n = total(rs, 'quantity')
    if (h === 'all' && /哪.*仓|哪个市场|哪国|哪个国家/.test(q)) {
      const name = HUBS.map((k) => ({
        name: market(k),
        lost: total(
          rs.filter((x) => x.hub === k),
          'lost',
        ),
      })).sort((a, b) => b.lost - a.lost)[0]
      return result(
        lost ? `${name.name}仓缺货量最高` : '没有缺货记录',
        lost
          ? `模拟期缺货 ${fmt(name.lost)} 件，占四仓缺货的 ${pc(name.lost / lost)}。按件数定位，不能据此判断每单履约成本。`
          : '该范围没有模拟缺货。',
      )
    }
    const worst = sorted(rs, 'lost')[0]
    return result(
      `过去 26 周模拟缺货 ${fmt(lost)} 件`,
      `需求 ${fmt(n)} 件。` +
        (n ? `件数满足率 ${pc(1 - lost / n)}。` : '没有需求，无法计算满足率。') +
        (lost ? `优先核对 ${market(worst.hub)}仓的 ${worst.sku}，缺货 ${fmt(worst.lost)} 件。` : ''),
    )
  }
  if (/补|采购|建议|申请/.test(q)) {
    const top = sorted(rs, 'buy')[0]
    return result(
      `建议采购 ${fmt(total(rs, 'buy'))} 件`,
      rs.length === 1
        ? rationale(top)
        : `${data.asof} 模拟清单，合计申请 ${fmt(total(rs, 'request'))} 件。` +
            (top.buy
              ? `建议量最高的是 ${market(top.hub)}仓 ${top.sku}，共 ${fmt(top.buy)} 件。`
              : '本期未分配新增采购。'),
    )
  }
  if (/预测|销量|需求/.test(q))
    return result(
      `未来四周预计 ${fmt(total(rs, 'forecast'), 1)} 件`,
      `基于 ${data.asof} 之前的销售数据，按 8 周市场总量和 39 周商品占比分配。`,
    )
  if (/库存|在途|现货|可用/.test(q) || id)
    return result(
      `现货 ${fmt(total(rs, 'on_hand'))} 件，另有在途 ${fmt(total(rs, 'in_transit'))} 件`,
      `${data.asof} 收货后的模拟状态，已到货的数量不再计入在途。`,
    )
  return invalid('试试查询某个市场的库存、缺货、代发或采购建议。')
}
