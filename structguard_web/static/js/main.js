const api = async (url, options = {}) => {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
};

window.STRUCTGUARD_POLL_INTERVAL_MS = 5000;
window.formatLocalDateTime = (value) => {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) return value || '-';
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
  }).format(date);
};
window.formatLocalTime = (value) => {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) return value || '-';
  return new Intl.DateTimeFormat('zh-CN', {
    hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date);
};
window.createPoller = (task) => {
  let inFlight = false;
  const run = async () => {
    if (inFlight) return;
    inFlight = true;
    try { await task(); } finally { inFlight = false; }
  };
  run();
  const timer = setInterval(run, window.STRUCTGUARD_POLL_INTERVAL_MS);
  addEventListener('beforeunload', () => clearInterval(timer), { once: true });
  return run;
};

document.addEventListener('DOMContentLoaded', () => {
  window.lucide?.createIcons();
  const sidebar = document.querySelector('.sidebar');
  document.querySelector('[data-menu]')?.addEventListener('click', () => sidebar?.classList.toggle('open'));
  const clock = document.querySelector('[data-clock]');
  const tick = () => {
    if (clock) clock.textContent = new Intl.DateTimeFormat('zh-CN', {
      dateStyle: 'medium', timeStyle: 'medium', hour12: false,
    }).format(new Date());
  };
  tick();
  setInterval(tick, 1000);
  setupAlarmPolling();
  if (document.querySelector('[data-report]')) createPoller(loadReport);
  setupDebug();
});

function setupAlarmPolling() {
  const body = document.querySelector('[data-alarm-table]');
  if (!body) return;
  const status = document.querySelector('[data-alarm-status]');
  const refresh = createPoller(() => loadAlarms(status?.value || ''));
  status?.addEventListener('change', refresh);
}

async function loadAlarms(status = '') {
  const body = document.querySelector('[data-alarm-table]');
  try {
    const data = await api('/api/alarms?status=' + encodeURIComponent(status));
    const metrics = document.querySelector('[data-alarm-metrics]');
    metrics.innerHTML = `<article><span>报警总数</span><strong>${data.total}</strong><small>全部事件</small></article><article><span>严重</span><strong class="risk">${data.counts.critical || 0}</strong><small>需立即关注</small></article><article><span>警告</span><strong>${data.counts.warning || 0}</strong><small>阈值异常</small></article><article><span>提醒</span><strong>${data.counts.notice || 0}</strong><small>运行提示</small></article>`;
    body.innerHTML = data.items.length ? data.items.map(x => `<tr>
      <td class="${x.severity === 'critical' ? 'danger' : ''}">${x.level ? `${x.level}级` : x.severity}</td>
      <td>${x.point_id}<small>${x.category || '-'}</small></td>
      <td>${x.message}<small>${x.metric || x.alarm_type}</small></td>
      <td>${x.current_value ?? x.value ?? '-'}<small>峰值 ${x.peak_value ?? '-'}</small></td>
      <td>${formatLocalDateTime(x.started_at || x.occurred_at)}<small>${formatLocalDateTime(x.last_occurred_at || x.occurred_at)}</small></td>
      <td>${x.occurrence_count || 1}</td>
      <td>${x.status === 'open' ? '活动中' : (x.legacy ? '历史迁移' : '已恢复')}</td>
      <td>${x.handling_status === 'handled' ? x.handling_action : (x.status === 'open' ? `<button data-handle-id="${x.id}">记录处置</button>` : '未处置')}<small>${x.inspection_advice || ''}</small></td>
    </tr>`).join('') : '<tr><td colspan="8" class="empty">没有匹配的报警</td></tr>';
  } catch (error) {
    body.innerHTML = `<tr><td colspan="8">刷新失败：${error.message}</td></tr>`;
  }
}

document.addEventListener('click', async event => {
  const button = event.target.closest('[data-handle-id]');
  if (!button) return;
  const action = window.prompt('请输入处置措施');
  if (!action?.trim()) return;
  await api(`/api/alarms/${button.dataset.handleId}/handle`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action: action.trim() }),
  });
  loadAlarms(document.querySelector('[data-alarm-status]')?.value || '');
});

async function loadReport() {
  const root = document.querySelector('[data-report]');
  if (!root) return;
  try {
    const r = await api('/api/report');
    root.innerHTML = `<article class="panel summary"><div class="panel-head"><div><span>综合研判</span><h2>结构健康评估</h2></div></div><div class="report-score">${r.health_grade || '—'}<small>${r.health_score ?? '—'} 分（展示映射）</small></div><p>${r.advice}</p></article><article class="panel"><h2>评估状态</h2><ul><li>${r.assessment_status}</li><li>${r.data_points} 条监测记录</li><li>${r.devices} 个已登记测点</li><li>设备在线率 ${r.online_rate}%</li></ul></article><article class="panel"><h2>风险概况</h2><strong class="report-score">${r.open_alarms}</strong><p>当前活动报警事件</p></article><article class="panel"><h2>巡检建议</h2><p>${r.advice}</p></article>`;
  } catch (error) {
    root.insertAdjacentHTML('afterbegin', `<p class="danger">报告刷新失败：${error.message}</p>`);
  }
}

function setupDebug() {
  const input = document.querySelector('[data-debug-input]');
  if (!input) return;
  const example = { services: [{ service_id: 'bridge_monitor', properties: { point_id: 'P-01', strain: 128.6, displacement: 3.1, temperature: 25.2, vibration_peak: .42, risk_level: 0, ack_ms: 236, cache_len: 0, cat1_state: 1 } }] };
  const fill = () => { input.value = JSON.stringify(example, null, 2); };
  fill();
  document.querySelector('[data-example]').onclick = fill;
  document.querySelector('[data-debug-send]').onclick = async () => {
    const out = document.querySelector('[data-debug-output]');
    const status = document.querySelector('[data-debug-status]');
    try {
      const data = await api('/api/iotda/receive', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: input.value });
      out.textContent = JSON.stringify(data, null, 2);
      status.textContent = '200 · 入库成功';
    } catch (error) {
      out.textContent = error.message;
      status.textContent = '请求失败';
    }
  };
}
