const chartTheme = {
  textStyle: { color: '#746f65' },
  grid: { left: 46, right: 24, top: 35, bottom: 35 },
  tooltip: {
    trigger: 'axis',
    backgroundColor: '#fcfbf7',
    borderColor: '#d8d0c2',
    textStyle: { color: '#252924' },
    extraCssText: 'box-shadow:0 10px 30px rgba(63,51,38,.12);border-radius:9px;',
  },
  xAxis: {
    type: 'category',
    axisLine: { lineStyle: { color: '#bdb3a3' } },
    axisTick: { show: false },
    axisLabel: { color: '#746f65' },
  },
  yAxis: {
    type: 'value',
    splitLine: { lineStyle: { color: '#e5dfd4' } },
    axisLabel: { color: '#746f65' },
  },
};

document.addEventListener('DOMContentLoaded', () => {
  if (document.querySelector('#overview-chart')) setupOverview();
  if (document.querySelector('#history-chart')) setupHistory();
});

function populatePointSelect(select, items) {
  if (!select) return;
  const selected = select.value;
  const pointIds = [...new Set(items.map(item => item.point_id).filter(Boolean))].sort();
  select.innerHTML = '<option value="">全部测点</option>' + pointIds.map(pointId =>
    `<option value="${pointId}">${pointId}</option>`
  ).join('');
  if (pointIds.includes(selected)) select.value = selected;
}

function dashboardParams(pointId) {
  const params = new URLSearchParams();
  if (pointId) params.set('point_id', pointId);
  return params.toString();
}

function dashboardTrendParams(pointId) {
  return historyParams('strain', '24h', pointId);
}

function historyParams(field, range, pointId) {
  const params = new URLSearchParams({ field, range });
  if (pointId) params.set('point_id', pointId);
  return params.toString();
}

function setupOverview() {
  const chart = echarts.init(document.querySelector('#overview-chart'));
  const point = document.querySelector('[data-dashboard-point]');
  const refresh = async () => {
    const selectedPoint = point?.value || '';
    const params = dashboardParams(selectedPoint);
    const [data, trend] = await Promise.all([
      api(`/api/dashboard${params ? `?${params}` : ''}`),
      api(`/api/history?${dashboardTrendParams(selectedPoint)}`),
    ]);
    populatePointSelect(point, data.latest);
    document.querySelector('[data-dashboard-online-rate]').textContent = `${data.stats.online_rate}%`;
    document.querySelector('[data-dashboard-online-detail]').textContent = `${data.stats.online_devices} / ${data.stats.devices} 个测点`;
    document.querySelector('[data-dashboard-alarms]').textContent = data.stats.open_alarms;
    document.querySelector('[data-dashboard-records]').textContent = data.stats.data_points;
    document.querySelector('[data-dashboard-updated]').textContent = `更新于 ${new Date().toLocaleTimeString()}`;
    const list = document.querySelector('.data-list');
    if (list) list.innerHTML = data.latest.map(item => `<div><b>${item.point_id}</b><span>${item.strain == null ? '-' : Number(item.strain).toFixed(1)} με</span><em class="${item.risk_level ? 'danger' : 'normal'}">${item.risk_level ? '风险' : '稳定'}</em></div>`).join('');
    const alarms = document.querySelector('.alarm-list');
    if (alarms) alarms.innerHTML = data.alarms.length ? data.alarms.map(item => `<div><span class="alarm-icon ${item.severity}">!</span><p><b>${item.message}</b><small>${item.point_id} · ${formatLocalTime(item.occurred_at)}</small></p></div>`).join('') : '<p class="empty">当前没有报警</p>';
    chart.clear();
    chart.setOption({ ...chartTheme, xAxis: { ...chartTheme.xAxis, data: trend.items.map(x => formatLocalTime(x.recorded_at)) }, series: [{ type: 'line', smooth: true, showSymbol: false, data: trend.items.map(x => x.value), lineStyle: { color: '#d95d39', width: 2 }, itemStyle: { color: '#d95d39' }, areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: 'rgba(217,93,57,.20)' }, { offset: 1, color: 'rgba(217,93,57,0)' }] } } }] });
  };
  createPoller(refresh);
  point?.addEventListener('change', refresh);
  addEventListener('resize', () => chart.resize());
}

function setupHistory() {
  let range = '24h';
  const field = document.querySelector('[data-field]');
  const point = document.querySelector('[data-history-point]');
  const chart = echarts.init(document.querySelector('#history-chart'));
  const load = async () => {
    const [data, latest] = await Promise.all([
      api(`/api/history?${historyParams(field.value, range, point?.value || '')}`),
      api('/api/latest'),
    ]);
    populatePointSelect(point, latest.items);
    chart.clear();
    chart.setOption({ ...chartTheme, xAxis: { ...chartTheme.xAxis, data: data.items.map(x => formatLocalDateTime(x.recorded_at)) }, series: [{ type: 'line', smooth: true, showSymbol: data.items.length < 30, data: data.items.map(x => x.value), lineStyle: { color: '#d95d39' }, itemStyle: { color: '#d95d39' } }] });
    document.querySelector('[data-chart-count]').textContent = `${data.items.length} 个样本 · ${new Date().toLocaleTimeString()}`;
  };
  const refresh = createPoller(load);
  field.onchange = refresh;
  point?.addEventListener('change', refresh);
  document.querySelectorAll('[data-range]').forEach(button => button.onclick = () => {
    range = button.dataset.range;
    document.querySelectorAll('[data-range]').forEach(x => x.classList.toggle('active', x === button));
    refresh();
  });
  addEventListener('resize', () => chart.resize());
}
