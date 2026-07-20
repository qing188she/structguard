document.addEventListener('DOMContentLoaded', () => {
  window.refreshRealtimeNow = createPoller(refreshRealtime);
});

const numberValue = (value, digits = 1, unit = '') => (
  value == null ? '-' : `${Number(value).toFixed(digits)}${unit ? ` ${unit}` : ''}`
);

const intValue = (value, unit = '') => (
  value == null ? '-' : `${Number(value)}${unit ? ` ${unit}` : ''}`
);

const boolValue = (value) => {
  if (value == null) return '-';
  return Number(value) ? '是' : '否';
};

const messageType = (value) => ({
  0: '周期监测包',
  1: '心跳状态包',
  2: '告警包',
  feature: '属性上报',
}[value] || value || '-');

const stateLabel = (value, labels) => (
  value == null ? '-' : (labels[value] || `${value}`)
);

const LINK_OFFLINE_AFTER_MS = 10 * 1000;

const recentlyReceived = (value) => {
  const date = new Date(value);
  return value && !Number.isNaN(date.getTime()) && Date.now() - date.getTime() <= LINK_OFFLINE_AFTER_MS;
};

const linkState = (item, device) => {
  if (!recentlyReceived(item.received_at)) return { className: 'danger', label: '离线' };
  if (device?.cat1_state === 0 || item.cat1_state === 0 || item.cloud_state === 0 || item.ip_state === 0) {
    return { className: 'danger', label: '离线' };
  }
  return { className: 'normal', label: '在线' };
};

const validMaskLabel = (value) => {
  if (value == null) return '-';
  const bits = [
    ['应变', 0], ['温湿度', 1], ['加速度', 2],
    ['角速度', 3], ['时间', 4], ['标定', 5],
  ];
  return bits.filter(([, bit]) => value & (1 << bit)).map(([label]) => label).join('、') || '无有效位';
};

const alarmCodeLabel = (value) => {
  if (value == null || Number(value) === 0) return value == null ? '-' : '正常';
  const bits = [
    ['应变超限', 0], ['倾角超限', 1], ['振动超限', 2], ['温湿度异常', 3],
    ['传感器故障', 4], ['下位机异常', 5], ['Cat.1异常', 6], ['电源异常', 7],
  ];
  return bits.filter(([, bit]) => value & (1 << bit)).map(([label]) => label).join('、');
};

const escapeHtml = (value) => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
}[char]));

const RESERVED_POINTS = [
  { point_id: 'SG-RESERVED-01', placeholder: true },
  { point_id: 'SG-RESERVED-02', placeholder: true },
  { point_id: 'SG-RESERVED-03', placeholder: true },
];

function detail(label, value) {
  return `<div><dt>${label}</dt><dd>${value}</dd></div>`;
}

function sensorCard(item, device) {
  if (item.placeholder) {
    return `<article class="sensor-card">
      <header><b>${item.point_id}</b><span>待接入</span></header>
      <strong>-</strong>
      <dl>
        ${detail('状态', '待接入')}
        ${detail('说明', '预留测点')}
      </dl>
    </article>`;
  }
  const link = linkState(item, device);
  const statusClass = item.risk_level || item.alarm_code ? 'danger' : 'normal';
  const statusText = item.alarm_code ? '告警' : (item.risk_level ? '风险' : '稳定');
  return `<article class="sensor-card">
    <header><b>${item.point_id}</b><span class="${statusClass}">${statusText}</span></header>
    <strong>${numberValue(item.strain, 1, 'με')}</strong>
    <dl>
      ${detail('温度', numberValue(item.temperature, 1, '℃'))}
      ${detail('湿度', numberValue(item.humidity_pct, 1, '%RH'))}
      ${detail('振动峰值', numberValue(item.vibration_peak, 3, 'g'))}
      ${detail('振动RMS', numberValue(item.vibration_rms_10min, 3, 'g'))}
      ${detail('姿态', `${numberValue(item.roll_deg, 1, '°')} / ${numberValue(item.pitch_deg, 1, '°')}`)}
      ${detail('信号', `${intValue(item.cat1_csq)} CSQ / ${intValue(item.rssi_dbm, 'dBm')}`)}
      ${detail('链路', `<span class="${link.className}">${link.label}</span>`)}
      ${detail('消息', `${messageType(item.msg_type)} #${item.seq ?? '-'}`)}
      ${detail('校时', boolValue(item.time_valid))}
      ${detail('重传', `${boolValue(item.replay)} / ${intValue(item.retry_count)}次`)}
      ${detail('云状态', stateLabel(item.cloud_state, { 0: '未连接', 1: '在线', 2: '正在连接', 3: '正在重连', 4: '连接异常' }))}
      ${detail('IP状态', stateLabel(item.ip_state, { 0: '未连接', 1: '已连接', 2: '连接中', 3: '未知' }))}
      ${detail('有效位', validMaskLabel(item.valid_mask))}
      ${detail('告警码', alarmCodeLabel(item.alarm_code))}
    </dl>
    <div class="sensor-actions"><button class="icon-danger" data-delete-point="${escapeHtml(item.point_id)}">删除测点</button></div>
  </article>`;
}

function openDeleteDialog(pointId) {
  const dialog = document.querySelector('[data-delete-dialog]');
  if (!dialog) return;
  dialog.dataset.pointId = pointId;
  dialog.querySelector('[data-delete-name]').textContent = pointId;
  dialog.querySelector('[data-delete-status]').textContent = '';
  dialog.hidden = false;
}

function closeDeleteDialog() {
  const dialog = document.querySelector('[data-delete-dialog]');
  if (!dialog) return;
  dialog.hidden = true;
  delete dialog.dataset.pointId;
}

document.addEventListener('click', async event => {
  const deleteButton = event.target.closest('[data-delete-point]');
  if (deleteButton) {
    openDeleteDialog(deleteButton.dataset.deletePoint);
    return;
  }
  if (event.target.closest('[data-delete-cancel]')) {
    closeDeleteDialog();
    return;
  }
  const confirm = event.target.closest('[data-delete-confirm]');
  if (!confirm) return;
  const dialog = document.querySelector('[data-delete-dialog]');
  const pointId = dialog?.dataset.pointId;
  if (!pointId) return;
  const status = dialog.querySelector('[data-delete-status]');
  status.textContent = '正在删除...';
  try {
    await api(`/api/points/${encodeURIComponent(pointId)}`, { method: 'DELETE' });
    closeDeleteDialog();
    window.refreshRealtimeNow?.();
  } catch (error) {
    status.textContent = `删除失败：${error.message}`;
  }
});

async function refreshRealtime() {
  const grid = document.querySelector('[data-sensor-grid]');
  const state = document.querySelector('[data-refresh-state]');
  try {
    const data = await api('/api/latest');
    const devices = Object.fromEntries(data.devices.map(x => [x.point_id, x]));
    const cards = [...data.items, ...RESERVED_POINTS];
    grid.innerHTML = cards.length
      ? cards.map(item => sensorCard(item, devices[item.point_id])).join('')
      : '<p class="empty">暂无实时测点</p>';
    const online = data.items.filter(item => linkState(item, devices[item.point_id]).className === 'normal').length;
    const alarming = data.items.filter(x => x.risk_level || x.alarm_code).length;
    document.querySelector('[data-live-metrics]').innerHTML = `<article><span>活动测点</span><strong>${data.items.length}</strong><small>最近有效设备</small></article><article><span>链路在线</span><strong>${online}</strong><small>10秒内收到新数据</small></article><article><span>风险测点</span><strong class="risk">${alarming}</strong><small>风险等级或告警码非零</small></article><article><span>刷新周期</span><strong>5</strong><small>秒</small></article>`;
    state.textContent = '更新于 ' + new Date().toLocaleTimeString();
  } catch (error) {
    state.textContent = '刷新失败：' + error.message;
  }
}
