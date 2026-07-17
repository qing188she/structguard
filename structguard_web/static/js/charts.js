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

function setupOverview() {
  const chart = echarts.init(document.querySelector('#overview-chart'));
  const refresh = async () => {
    const data = await api('/api/dashboard');
    document.querySelector('[data-dashboard-score]').textContent = data.report.health_grade || '—';
    document.querySelector('[data-dashboard-score-detail]').textContent = `${data.report.health_score ?? '—'} 分 · ${data.report.assessment_status}`;
    document.querySelector('[data-dashboard-online-rate]').textContent = `${data.report.online_rate}%`;
    document.querySelector('[data-dashboard-online-detail]').textContent = `${data.report.online_devices} / ${data.report.devices} 个测点`;
    document.querySelector('[data-dashboard-alarms]').textContent = data.report.open_alarms;
    document.querySelector('[data-dashboard-records]').textContent = data.report.data_points;
    document.querySelector('[data-dashboard-gauge-score]').textContent = data.report.health_grade || '—';
    document.querySelector('[data-dashboard-gauge]').style.setProperty('--score', data.report.health_score || 0);
    document.querySelector('[data-dashboard-advice]').textContent = data.report.advice;
    document.querySelector('[data-dashboard-updated]').textContent = `更新于 ${new Date().toLocaleTimeString()}`;
    const list = document.querySelector('.data-list');
    if (list) list.innerHTML = data.latest.map(item => `<div><b>${item.point_id}</b><span>${item.strain == null ? '-' : Number(item.strain).toFixed(1)} με</span><em class="${item.risk_level ? 'danger' : 'normal'}">${item.risk_level ? '风险' : '稳定'}</em></div>`).join('');
    const alarms = document.querySelector('.alarm-list');
    if (alarms) alarms.innerHTML = data.alarms.length ? data.alarms.map(item => `<div><span class="alarm-icon ${item.severity}">!</span><p><b>${item.message}</b><small>${item.point_id} · ${formatLocalTime(item.occurred_at)}</small></p></div>`).join('') : '<p class="empty">当前没有报警</p>';
    chart.setOption({ ...chartTheme, xAxis: { ...chartTheme.xAxis, data: data.history.map(x => formatLocalTime(x.recorded_at)) }, series: [{ type: 'line', smooth: true, showSymbol: false, data: data.history.map(x => x.value), lineStyle: { color: '#d95d39', width: 2 }, itemStyle: { color: '#d95d39' }, areaStyle: { color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: 'rgba(217,93,57,.20)' }, { offset: 1, color: 'rgba(217,93,57,0)' }] } } }] });
  };
  createPoller(refresh);
  addEventListener('resize', () => chart.resize());
}

function setupHistory() {
  let range = '24h';
  const field = document.querySelector('[data-field]');
  const chart = echarts.init(document.querySelector('#history-chart'));
  const load = async () => {
    const data = await api(`/api/history?field=${field.value}&range=${range}`);
    chart.setOption({ ...chartTheme, xAxis: { ...chartTheme.xAxis, data: data.items.map(x => formatLocalDateTime(x.recorded_at)) }, series: [{ type: 'line', smooth: true, showSymbol: data.items.length < 30, data: data.items.map(x => x.value), lineStyle: { color: '#d95d39' }, itemStyle: { color: '#d95d39' } }] });
    document.querySelector('[data-chart-count]').textContent = `${data.items.length} 个样本 · ${new Date().toLocaleTimeString()}`;
  };
  const refresh = createPoller(load);
  field.onchange = refresh;
  document.querySelectorAll('[data-range]').forEach(button => button.onclick = () => {
    range = button.dataset.range;
    document.querySelectorAll('[data-range]').forEach(x => x.classList.toggle('active', x === button));
    refresh();
  });
  addEventListener('resize', () => chart.resize());
}
