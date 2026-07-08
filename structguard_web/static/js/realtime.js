document.addEventListener('DOMContentLoaded', () => {
  const refreshNow = createPoller(refreshRealtime);
  document.querySelector('[data-mock]')?.addEventListener('click', async () => {
    await api('/api/mock/push', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
    refreshNow();
  });
});

async function refreshRealtime() {
  const grid = document.querySelector('[data-sensor-grid]');
  const state = document.querySelector('[data-refresh-state]');
  try {
    const data = await api('/api/latest');
    const devices = Object.fromEntries(data.devices.map(x => [x.point_id, x]));
    grid.innerHTML = data.items.length ? data.items.map(x => `<article class="sensor-card"><header><b>${x.point_id}</b><span class="${x.risk_level ? 'danger' : 'normal'}">${x.risk_level ? '风险' : '稳定'}</span></header><strong>${x.strain == null ? '-' : Number(x.strain).toFixed(1)} <small>με</small></strong><dl><div><dt>位移</dt><dd>${x.displacement == null ? '-' : Number(x.displacement).toFixed(2)} mm</dd></div><div><dt>振动</dt><dd>${x.vibration_peak == null ? '-' : Number(x.vibration_peak).toFixed(3)} g</dd></div><div><dt>温度</dt><dd>${x.temperature == null ? '-' : Number(x.temperature).toFixed(1)} ℃</dd></div><div><dt>链路</dt><dd class="${devices[x.point_id]?.cat1_state ? 'normal' : 'danger'}">${devices[x.point_id]?.cat1_state ? '在线' : '离线'}</dd></div></dl></article>`).join('') : '<p class="empty">暂无实时测点</p>';
    const online = data.devices.filter(x => x.cat1_state === 1).length;
    document.querySelector('[data-live-metrics]').innerHTML = `<article><span>活动测点</span><strong>${data.items.length}</strong><small>最近有效设备</small></article><article><span>链路在线</span><strong>${online}</strong><small>Cat.1 正常</small></article><article><span>风险测点</span><strong class="risk">${data.items.filter(x => x.risk_level).length}</strong><small>当前最新状态</small></article><article><span>刷新周期</span><strong>5</strong><small>秒</small></article>`;
    state.textContent = '更新于 ' + new Date().toLocaleTimeString();
  } catch (error) {
    state.textContent = '刷新失败：' + error.message;
  }
}
