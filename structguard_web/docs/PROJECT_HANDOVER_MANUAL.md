# StructGuard 项目说明与交接手册

## 1. 文档目的

本文面向后续开发、测试、部署和华为云 IoTDA 对接人员，说明项目边界、代码结构、数据流程、接口契约、数据库结构、已知限制和交接检查项。

配套操作文档见 [USER_AND_IOTDA_GUIDE.md](USER_AND_IOTDA_GUIDE.md)。

## 2. 项目概览

StructGuard 是一个结构监测预览系统，适用于桥梁、人行天桥和城市基础设施的数据采集与超限预警。系统将设备遥测数据标准化后写入 SQLite，根据配置阈值生成并记录报警，通过浏览器展示运行总览、实时测点、历史趋势和报警中心。

当前版本定位为单机演示和对接验证版本，不是已经完成安全加固的生产系统。

### 2.1 技术栈

- Python 3.13、Flask 3.1、Jinja2。
- SQLite。
- HTML5、CSS3、原生 JavaScript。
- ECharts CDN、Lucide Icons CDN。
- pytest。

### 2.2 页面

| 地址 | 功能 |
| --- | --- |
| `/` | 运行统计、24 小时趋势、最新状态和最近报警 |
| `/realtime` | 最新测点数据，每 5 秒自动刷新 |
| `/history` | 按字段查询 1h、6h、24h 历史趋势 |
| `/alarms` | 报警统计与事件列表 |
| `/debug` | 手工提交 IoTDA JSON 并查看解析结果 |

## 3. 代码目录

```text
structguard_web/
├── app.py                    # 本地启动入口
├── requirements.txt          # Python 依赖
├── README.md                 # 快速入门
├── structguard.db            # 运行生成的 SQLite 数据库
├── docs/
│   ├── PROJECT_HANDOVER_MANUAL.md
│   └── USER_AND_IOTDA_GUIDE.md
├── structguard/
│   ├── __init__.py           # Flask 应用工厂、数据库初始化和样本灌入
│   ├── routes.py             # 页面和 JSON API
│   ├── ingest.py             # IoTDA 数据解析、标准化和入库
│   ├── alarms.py             # 报警规则
│   ├── database.py           # 表结构、运行统计及数据查询
│   └── mock_data.py          # 初始样本和模拟上报
├── templates/                # 五个页面及公共布局
├── static/css/               # 视觉系统
├── static/js/                # API 调用、图表和实时刷新
└── tests/                    # 自动化测试
```

## 4. 系统数据流

```text
设备或华为云适配器
        │ JSON
        ▼
POST /api/iotda/receive
        │
        ├─ parse_iotda() 统一字段
        ├─ 写入 monitor_data
        ├─ 更新 device_status
        ├─ evaluate_alarms() 判断报警
        └─ 写入 alarm_event
                 │
                 ▼
        /api/dashboard /api/latest
        /api/history /api/alarms
                 │
                 ▼
        浏览器每 5 秒刷新数据库数据
```

模拟上报接口 `/api/mock/push` 与真实上报使用同一条入库和报警流程。

## 5. 标准数据模型

| 字段 | 类型 | 含义 | 示例 |
| --- | --- | --- | --- |
| `point_id` | String | 测点或设备标识 | `P-01` |
| `recorded_at` | ISO 8601 String | 采集时间，建议 UTC 且带时区 | `2026-07-05T14:30:00Z` |
| `strain` | Float | 应变 | `128.6` |
| `displacement` | Float | 位移 | `3.1` |
| `temperature` | Float | 温度 | `25.2` |
| `vibration_peak` | Float | 振动峰值 | `0.42` |
| `risk_level` | Integer | 结构风险等级 | `0` |
| `ack_ms` | Integer | 通信确认延迟，毫秒 | `236` |
| `cache_len` | Integer | 设备待上传缓存数 | `0` |
| `cat1_state` | Integer | Cat.1 链路状态，1 在线、0 离线 | `1` |

无法转换为数字的值保存为 `NULL`。缺失 `point_id` 和 `device_id` 时使用 `UNKNOWN`。原始请求始终保存到 `raw_json`，便于排查映射问题。

### 5.1 当前接受的 JSON 形态

首选 IoTDA 设备属性格式：

```json
{
  "services": [{
    "service_id": "bridge_monitor",
    "properties": {
      "point_id": "P-01",
      "strain": 128.6,
      "displacement": 3.1,
      "temperature": 25.2,
      "vibration_peak": 0.42,
      "risk_level": 0,
      "ack_ms": 236,
      "cache_len": 0,
      "cat1_state": 1
    },
    "event_time": "2026-07-05T14:30:00.000Z"
  }]
}
```

也支持根级 `properties` 或直接在根对象放置标准字段。多个 service 出现同名字段时，后出现的值覆盖前值。

注意：当前解析器从 `properties` 内读取 `event_time`，不会自动读取 service 同级的 `event_time`。正式接入时应由适配器将时间映射为 `properties.recorded_at`，或扩展 `parse_iotda()`。

## 6. API 契约

| 方法与地址 | 输入 | 输出及状态 |
| --- | --- | --- |
| `POST /api/iotda/receive` | JSON 对象或 IoTDA 通知信封 | `{record, alarms, duplicate}`，返回 200 |
| `GET /api/latest` | 无 | `{items, devices}`，200 |
| `GET /api/dashboard` | 无 | `{stats, latest, alarms, history}`，200 |
| `GET /api/history?field=strain&range=24h&point_id=P-01` | 查询参数 | `{items}`，200；非法字段或范围返回 400 |
| `GET /api/alarms?status=open` | 可选状态 | `{total, counts, items}`，200 |
| `POST /api/mock/push` | 可选字段覆盖 JSON | `{record, alarms}`，201 |

历史字段白名单：`strain`、`displacement`、`temperature`、`vibration_peak`、`risk_level`、`ack_ms`。范围仅支持 `1h`、`6h`、`24h`。

## 7. 数据库

### 7.1 `monitor_data`

保存标准字段、采集时间和完整原始 JSON。`point_id + recorded_at` 当前没有唯一约束，上游重试可能写入重复记录。

### 7.2 `alarm_event`

一条监测数据可产生多个报警。状态默认 `open`，当前版本没有关闭报警的写接口。

### 7.3 `device_status`

以 `point_id` 为主键，保存每个测点最近一次链路状态、延迟、缓存数和时间。

启动时保留数据库现有数据；`monitor_data` 少于 150 条时只补足差额，达到或超过 150 条时不新增。

## 8. 报警规则

| 条件 | 类型 | 等级 |
| --- | --- | --- |
| `risk_level >= 1` | `structure_risk` | critical |
| `vibration_peak > 0.8` | `vibration` | warning |
| `ack_ms > 1000` | `latency` | warning |
| `cache_len > 0` | `cache` | notice |
| `cat1_state == 0` | `offline` | critical |

报警阈值位于 `structguard/alarms.py`。修改阈值时必须同步修改测试和本手册。

## 9. 前端实时更新机制

总览、实时、历史、报警和报告页面加载后立即读取数据库，之后每 5 秒刷新。设备新数据写入数据库后，下一次轮询即可显示，不需要 WebSocket。

Dashboard 的 Jinja 数据只在页面刷新时更新；其中 ECharts 图表在页面加载时请求一次 24h 历史接口。若业务要求总览页持续更新，应增加定时轮询或升级为 SSE/WebSocket。

## 10. 开发、测试与数据库重置

```powershell
cd E:\structguard\structguard_web
F:\conda\python.exe -m pip install -r requirements.txt
F:\conda\python.exe -m pytest -q
F:\conda\python.exe app.py
```

访问 `http://127.0.0.1:5000`。停止服务使用 `Ctrl+C`。

重置演示数据：先停止服务，备份后删除 `structguard.db`，再启动应用。数据库会重新建表并生成 150 条样本。

## 11. 当前限制与生产化清单

以下事项在公网或正式生产部署前必须处理：

- Flask 自带开发服务器不能用于生产；使用 Waitress、Gunicorn（Linux）或其他 WSGI 服务。
- 当前没有登录、API Key、IoTDA Token 签名验证、限流和 CSRF 策略。
- 当前 SQLite 适合单机预览；并发写入或多实例部署应迁移到 PostgreSQL/MySQL。
- 接收接口已返回 200，并支持 IoTDA `notify_data.body.services` 通知信封和 `request_id` 去重。
- IoTDA 原生 Token 签名验证仍需在反向代理或适配服务实现；应用内部支持可选 `X-API-Key`。
- 当前没有防重复键，IoTDA 或网络重试可能产生重复数据。
- CDN 资源依赖外网；内网部署需要把 ECharts 和 Lucide 静态文件本地化。
- 需要 HTTPS 域名、可信证书、反向代理、日志轮转、备份和监控。
- 时间统一建议存 UTC，展示层再转换为本地时区。

## 12. 交接检查表

- [ ] 新维护者能安装依赖并启动应用。
- [ ] `python -m pytest -q` 全部通过。
- [ ] 六个页面可访问。
- [ ] 使用 `/debug` 上报一条数据成功。
- [ ] `/realtime` 在 5 秒内出现新数据。
- [ ] 已确认生产环境数据库、域名、HTTPS 和 WSGI 方案。
- [ ] 已确认 IoTDA 使用“HTTP 推送”还是“应用侧主动拉取”。
- [ ] 已记录华为云区域、IoTDA 实例 ID、项目 ID、产品 ID、服务 ID和字段映射。
- [ ] 密钥只保存在环境变量或密钥管理服务，不进入代码仓库。
- [ ] 已完成 IoTDA 通知信封解析、200 响应、签名验证和重复消息处理。

## 13. 维护责任边界

- 设备/嵌入式人员：保证上报字段和产品模型一致。
- 华为云配置人员：负责 IoTDA 产品、设备、规则、证书和推送目标。
- 后端人员：负责鉴权、格式适配、入库、幂等性和报警。
- 前端人员：负责 API 展示、轮询/推送刷新和错误状态。
- 运维人员：负责域名、HTTPS、WSGI、反向代理、日志、监控和备份。
