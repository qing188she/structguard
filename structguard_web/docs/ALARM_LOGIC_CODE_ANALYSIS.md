# StructGuard 测点矩阵参数与报警逻辑代码分析

## 1. 文档范围

本文基于当前项目代码整理测点矩阵参数含义、后端报警判断流程、前端显示状态与报警处置方式。分析对象包括：

- `structguard/ingest.py`：IoTDA/模拟数据解析、字段归一化、入库、设备状态更新。
- `structguard/alarms.py`：阈值分类、系统报警、设备告警码、报警生命周期。
- `structguard/metric_config.py`：默认演示阈值配置。
- `structguard/database.py`：数据库表结构、报警查询、配置更新、处置接口。
- `static/js/realtime.js`：测点矩阵卡片字段展示与“稳定/风险/告警”前端状态。
- `structguard/routes.py`：数据接收、最新状态、报警中心和配置 API。

注意：现有 `PROJECT_HANDOVER_MANUAL.md` 中仍保留部分早期静态报警规则描述，当前运行逻辑应以本文件引用的代码实现为准。

## 2. 测点矩阵参数来源与含义

实时测点矩阵由 `/api/latest` 返回的 `monitor_data` 最新记录和 `device_status` 状态共同渲染。对应代码：

- 后端接口：`structguard/routes.py` 的 `/api/latest`。
- 最新记录查询：`structguard/database.py` 的 `latest_records()`。
- 前端渲染：`static/js/realtime.js` 的 `sensorCard()`。

| 页面字段 | 后端字段 | 含义 | 当前用途 |
| --- | --- | --- | --- |
| 测点编号 | `point_id` | 测点或设备 ID | 作为数据、配置、报警生命周期的主键维度之一 |
| 大号应变值 | `strain` / `strain_ue` | 应变，单位 `με` | 参与结构阈值报警，前端作为主读数展示 |
| 卡片状态 | `risk_level`、`alarm_code` | 前端即时状态 | `alarm_code` 非零显示“告警”；否则 `risk_level` 非零显示“风险”；都为 0/空显示“稳定” |
| 温度 | `temperature` / `temperature_c` | 环境温度 | 参与配置阈值判断 |
| 湿度 | `humidity_pct` | 相对湿度 | 当前仅展示和入库，不在默认阈值配置中参与报警 |
| 振动峰值 | `vibration_peak` / `vib_peak_g` | 瞬时振动峰值，单位 `g` | 当前仅展示和历史查询，后端默认阈值不直接使用该字段 |
| 振动 RMS | `vibration_rms_10min` / `vib_rms_g` | 10 分钟振动均方根 | 参与配置阈值报警 |
| 姿态 | `roll_deg`、`pitch_deg` | 横滚角/俯仰角 | 当前仅展示和入库，设备告警码可表达倾角超限 |
| 信号 | `cat1_csq`、`rssi_dbm` | Cat.1 信号质量和接收强度 | 当前仅展示和历史查询，不直接触发后端报警 |
| 链路 | `cat1_state`、`cloud_state`、`ip_state`、`device_status.cat1_state` | 在线/离线状态 | 后端 `cat1_state == 0` 触发离线报警；前端用多个状态推断在线/离线 |
| 消息 | `msg_type`、`seq` | 消息类型和序号 | 用于判断上报类型和排查丢包/乱序 |
| 校时 | `time_valid` | 设备时间是否有效 | 当前仅展示和入库 |
| 重传 | `replay`、`retry_count` | 是否重放/重传及次数 | 当前仅展示和入库 |
| 云状态 | `cloud_state` | 云连接状态 | 可反推 `cat1_state`，前端也用于链路显示 |
| IP 状态 | `ip_state` | IP 连接状态 | 可反推 `cat1_state`，前端也用于链路显示 |
| 有效位 | `valid_mask` | 数据项有效位图 | 前端解释为应变、温湿度、加速度、角速度、时间、标定 |
| 告警码 | `alarm_code` | 设备侧告警位图 | 后端生成 `device_alarm_code` 报警；前端展开为可读标签 |

## 3. 数据进入系统后的处理流程

数据入口包括真实 IoTDA 推送和模拟推送：

- `POST /api/iotda/receive`
- `POST /api/mock/push`

核心流程在 `ingest_payload()` 中完成：

1. `normalize_iotda()` 接收华为云通知信封、`services`、根级 `properties` 或根级标准字段。
2. 将别名字段归一化，例如：
   - `strain_ue`、`test_value` -> `strain`
   - `temperature_c` -> `temperature`
   - `vib_peak_g` -> `vibration_peak`
   - `vib_rms_g` -> `vibration_rms_10min`
   - `alarm_level` -> `risk_level`
   - `pending_count` -> `cache_len`
3. 数值、整数、布尔字段分别转换；无法转换的字段写入 `quality_issues`，该条记录标记为 `data_status = invalid`。
4. 如果没有 `cat1_state`，但有 `cloud_state` 或 `ip_state`，系统会反推链路状态：值为 `1` 时在线，否则离线。
5. 写入 `monitor_data`，保存标准字段和完整 `raw_json`。
6. 为本测点本次出现的指标自动创建演示阈值配置。
7. 调用 `process_sample_alarms()` 生成或更新报警。
8. 更新 `device_status`。如果上报时间比当前设备状态更早，则不会回退设备最新状态。

## 4. 后端报警判断模型

当前后端报警分为四类。

### 4.1 配置阈值报警

代码位置：`structguard/alarms.py` 的 `classify_threshold()` 和 `process_sample_alarms()`。

阈值来自 `monitor_metric_config` 表。每个测点、每个指标可配置：

- `level1_lower` / `level1_upper`
- `level2_lower` / `level2_upper`
- `level3_lower` / `level3_upper`
- `enabled`
- `config_status`
- `threshold_basis`
- `inspection_advice`

判断方式：

```text
从 3 级到 1 级依次检查。
如果 value <= levelN_lower 或 value >= levelN_upper，则命中 N 级。
先检查 3 级，因此会优先返回最高等级。
没有命中或 value 为空，返回 0。
```

等级映射：

| level | severity | 含义 |
| --- | --- | --- |
| 0 | 无 | 正常 |
| 1 | `notice` | 提醒 |
| 2 | `warning` | 警告 |
| 3 | `critical` | 严重 |

### 4.2 默认演示阈值

代码位置：`structguard/metric_config.py` 的 `DEMO_CONFIGS`。

当某个测点首次上报某项指标时，系统会为该测点自动创建演示配置。当前默认值如下：

| 指标 | 默认阈值 | 影响健康/结构判断 | 说明 |
| --- | --- | --- | --- |
| `risk_level` | 直接映射 1-3 级 | 是 | 上游分析等级直接映射 |
| `strain` | 一级上限 `150`，二级上限 `180` | 是 | 演示阈值，需替换为工程复核值 |
| `displacement` | 二级上限 `4.0`，三级上限 `5.0` | 是 | 演示设计值 5 mm |
| `temperature` | 一级下限 `-20`，一级上限 `60` | 否 | 系统/环境范围 |
| `vibration_rms_10min` | 一级上限 `31.5`，二级上限 `50.0` | 是 | 10 分钟 RMS，单位说明为 `cm/s^2` |

重要结论：截图里的 `vibration_peak` 当前不会按默认结构阈值直接生成报警；后端默认使用的是 `vibration_rms_10min`。如果项目希望对峰值 `g` 进行冲击报警，需要新增对应配置或规则。

### 4.3 系统运行报警

代码位置：`structguard/alarms.py` 的 `SYSTEM_RULES`。

| 条件 | alarm_type | level | severity | 是否影响健康 |
| --- | --- | --- | --- | --- |
| `ack_ms > 1000` | `latency` | 2 | `warning` | 否 |
| `cache_len > 0` | `cache` | 1 | `notice` | 否 |
| `cat1_state == 0` | `offline` | 3 | `critical` | 否 |

这些报警用于判断通信链路、缓存和设备在线状态，不代表结构本体一定异常。

### 4.4 设备告警码报警

代码位置：`structguard/alarms.py` 的 `ALARM_CODE_BITS`。

`alarm_code` 是位图字段，每一位代表一种设备侧告警：

| bit | 含义 |
| --- | --- |
| 0 | 应变超过阈值 |
| 1 | 倾角超过阈值 |
| 2 | 振动超过阈值 |
| 3 | 温湿度异常 |
| 4 | 传感器故障 |
| 5 | 下位机通信异常 |
| 6 | Cat.1 网络异常 |
| 7 | 电源异常 |

后端等级规则：

```text
alarm_code == 0 -> level 0，表示恢复正常
低 4 位任意一位为 1 -> level 2，warning
高 4 位任意一位为 1 -> level 3，critical
```

当前代码中，只要 `alarm_code` 有任意 active bit，`affects_health` 会置为 `1`。如果正式项目要区分“设备故障”和“结构健康”，建议进一步拆分影响范围。

### 4.5 数据质量报警

如果上报字段无法转换为合法数字或布尔值，`normalize_iotda()` 会记录 `quality_issues`，并将 `data_status` 标为 `invalid`。

`process_sample_alarms()` 会追加 `data_quality` 事件：

```text
data_status == invalid -> level 1 / notice
data_status == valid -> level 0
affects_health = 0
```

因此，格式错误会报警，但不参与结构健康扣分或结构异常判断。

## 5. 报警生命周期

报警状态机在 `structguard/alarms.py` 的 `_advance()` 中实现。

活动报警唯一键：

```text
point_id + metric + alarm_type + status='open'
```

数据库也创建了唯一索引 `uq_active_alarm`，避免同一测点、同一指标、同一类型重复打开多条活动报警。

处理规则：

1. 如果本次 level > 0，且没有活动报警，则新增一条 `alarm_event`，状态为 `open`。
2. 如果本次 level > 0，且已有活动报警，则更新同一条记录：
   - 更新当前等级 `level`
   - 更新最高等级 `max_level`
   - 更新当前值 `current_value`
   - 更新峰值 `peak_value`
   - `occurrence_count + 1`
   - `recovery_count` 清零
3. 如果本次 level = 0，且已有活动报警，则累加 `recovery_count`。
4. 连续 3 次正常后，活动报警关闭：
   - `status = closed`
   - 写入 `ended_at`

这个设计避免每个异常样本都生成新报警，也避免一次瞬时恢复就关闭报警。

## 6. 前端状态与报警中心的区别

实时卡片顶部状态由前端直接判断：

```text
alarm_code 非零 -> 告警
risk_level 非零 -> 风险
否则 -> 稳定
```

这只是测点矩阵的快速视觉状态，不完全等同于报警中心的活动报警。

报警中心读取 `/api/alarms`，展示的是 `alarm_event` 表中的生命周期事件，包含：

- `severity`
- `message`
- `metric`
- `level`
- `max_level`
- `current_value`
- `peak_value`
- `occurrence_count`
- `status`
- `handling_status`
- `inspection_advice`
- `threshold_basis`

因此实际判断和追溯应以报警中心记录为准，实时卡片适合用于快速发现异常测点。

## 7. 告警处置与配置 API

相关接口：

| 接口 | 用途 |
| --- | --- |
| `GET /api/alarms?status=open` | 查询活动报警 |
| `GET /api/alarms?status=closed` | 查询已恢复报警 |
| `GET /api/alarms?status=handled` | 查询已处置报警 |
| `GET /api/alarms?status=legacy` | 查询迁移来的旧报警 |
| `POST /api/alarms/<alarm_id>/handle` | 填写处置措施 |
| `GET /api/configs?point_id=...` | 查询测点指标阈值配置 |
| `PUT /api/configs/<point_id>/<metric>` | 更新测点某指标阈值配置 |

`handle_alarm()` 要求处置措施不能为空，否则返回错误。处置只改变 `handling_status`、`handling_action`、`handled_at`，不会强制关闭报警；报警关闭仍由连续 3 次正常样本驱动。

## 8. 对截图中 SG-GW-001 的判断方法

按截图可见字段：

```text
应变 96.8 με
温度 25.9 ℃
湿度 54.6 %RH
振动峰值 0.027 g
振动RMS 0.009 g
姿态 -0.4° / 0.3°
信号 27 CSQ / -59 dBm
链路 在线
校时 是
重传 否 / 0 次
云状态 在线
IP状态 已连接
告警码 正常
```

根据当前代码，可得到以下判断：

1. 前端卡片显示“稳定”，是因为 `risk_level` 为空/0 且 `alarm_code` 为 0。
2. 后端若存在该测点 `strain` 默认演示配置，`96.8 με` 低于 `150` 一级阈值，不会触发应变报警。
3. `temperature = 25.9` 在 `-20` 到 `60` 范围内，不会触发温度报警。
4. `vibration_rms_10min = 0.009` 低于默认 RMS 阈值，不会触发 RMS 振动报警。
5. `alarm_code = 0` 会推动设备告警码类报警恢复。
6. `cat1_state` 或由 `cloud_state/ip_state` 推断为在线时，不触发离线报警。
7. `信号 CSQ/RSSI`、`湿度`、`姿态`、`重传次数` 当前主要用于展示和排查，不直接触发默认后端报警。

## 9. 推荐的工程化报警落地方式

当前项目已经具备报警闭环骨架，但默认配置仍是演示阈值。正式使用建议按以下步骤落地：

1. 为每个真实测点配置 `monitor_metric_config`，将 `config_status` 从 `demo` 改为 `approved`。
2. 将 `strain`、`displacement`、`vibration_rms_10min` 的阈值替换为设计限值、历史基线或专项评估值。
3. 明确哪些指标 `affects_health = 1`，哪些只是系统运行或数据质量报警。
4. 如果需要对 `vibration_peak`、`humidity_pct`、`roll_deg`、`pitch_deg` 直接报警，新增相应指标配置或后端规则。
5. 对 `alarm_code` 做工程拆分：结构类位可以影响健康，设备/电源/网络类位建议只作为系统报警。
6. 运维流程中优先看 `/api/alarms?status=open` 或报警中心页面；测点矩阵用于快速定位。
7. 报警处置应填写实际动作，例如“现场复核应变片接线”“检查 Cat.1 天线和 SIM 卡”“复测构件裂缝宽度”。

## 10. 代码依据索引

| 主题 | 代码位置 |
| --- | --- |
| 等级到严重性的映射 | `structguard/alarms.py` `LEVEL_SEVERITY` |
| 系统报警规则 | `structguard/alarms.py` `SYSTEM_RULES` |
| 设备告警码位图 | `structguard/alarms.py` `ALARM_CODE_BITS` |
| 阈值分类 | `structguard/alarms.py` `classify_threshold()` |
| 报警生命周期 | `structguard/alarms.py` `_advance()` |
| 每条样本报警处理 | `structguard/alarms.py` `process_sample_alarms()` |
| 演示阈值 | `structguard/metric_config.py` `DEMO_CONFIGS` |
| 字段归一化与别名 | `structguard/ingest.py` `FLOAT_FIELDS`、`INT_FIELDS`、`FIELD_ALIASES` |
| 入库与设备状态更新 | `structguard/ingest.py` `ingest_payload()` |
| 表结构 | `structguard/database.py` `SCHEMA` |
| 报警查询与处置 | `structguard/database.py` `alarm_summary()`、`handle_alarm()` |
| 阈值配置更新 | `structguard/database.py` `update_metric_config()` |
| 实时矩阵展示 | `static/js/realtime.js` `sensorCard()` |
| API 路由 | `structguard/routes.py` |
