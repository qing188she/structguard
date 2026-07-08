# StructGuard 数据库使用手册

## 1. 数据库概况

StructGuard 默认使用项目目录下的 `structguard.db`。数据库格式为 SQLite 3，适用于当前单机 Flask 服务、演示环境和华为云单路持续写入。

当前初始化策略：

- 保留全部已有数据。
- `monitor_data` 少于 150 条时只补充差额。
- 等于或超过 150 条时不新增、不删除。
- 新增样本来源标记为 `seed`。
- 启用 WAL，允许浏览器读取时接收接口继续写入。

正式数据库升级备份位于 `backups/`。备份文件名包含生成时间，恢复前不要删除。

## 2. 表结构

### 2.1 `monitor_data`

每行代表一次测点采集。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | INTEGER | 自增主键 |
| `point_id` | TEXT | 测点或设备标识 |
| `recorded_at` | TEXT | 设备采集时间，建议 UTC ISO 8601 |
| `strain` | REAL | 应变 |
| `displacement` | REAL | 位移 |
| `temperature` | REAL | 温度 |
| `vibration_peak` | REAL | 振动峰值 |
| `risk_level` | INTEGER | 风险等级，0 正常 |
| `ack_ms` | INTEGER | 通信确认延迟，毫秒 |
| `cache_len` | INTEGER | 设备缓存条数 |
| `cat1_state` | INTEGER | Cat.1 状态，1 在线、0 离线 |
| `raw_json` | TEXT | 未修改的原始请求 JSON |
| `source` | TEXT | `legacy`、`seed`、`mock`、`iotda` 或 `adapter` |
| `request_id` | TEXT | 华为云消息 ID，非空时唯一 |
| `service_id` | TEXT | IoTDA 产品模型服务 ID |
| `received_at` | TEXT | 服务器接收时间，UTC ISO 8601 |

索引：

- `idx_monitor_time(recorded_at)`
- `idx_monitor_point_time(point_id, recorded_at)`
- `uq_monitor_request_id(request_id)`：仅对非空值生效，用于防止云端重复推送。

### 2.2 `alarm_event`

保存由一条监测数据触发的报警。一条监测数据可以产生多个报警，通过 `monitor_id` 关联 `monitor_data.id`。

### 2.3 `device_status`

每个 `point_id` 只有一行，保存最近一次链路状态、延迟、缓存数和上报时间。

## 3. 自动迁移与补足

每次创建 Flask 应用时执行：

1. 建立缺失的数据表。
2. 检查 `monitor_data` 字段。
3. 为旧库增加 `source`、`request_id`、`service_id` 和 `received_at`。
4. 将旧记录标记为 `legacy`，并用 `recorded_at` 回填 `received_at`。
5. 建立去重索引。
6. 统计记录数并补足至 150 条。

该过程幂等，多次启动不会不断生成样本。

## 4. 实时读写配置

应用为每个数据库连接设置：

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
```

运行时可能看到：

- `structguard.db`：主数据库。
- `structguard.db-wal`：尚未合并回主库的提交记录。
- `structguard.db-shm`：WAL 共享内存文件。

服务运行时不要单独复制、删除或改名这三个文件。备份应使用 SQLite backup API，或先正常停止服务再复制完整数据库。

## 5. 推荐写入方式

在线数据必须调用 API，不建议用数据库工具直接 INSERT。API 会同时完成标准化、设备状态更新、报警、原始 JSON 保存和去重。

### 5.1 本地标准格式

```powershell
$body = @{
  properties = @{
    point_id = "P-CLOUD-01"
    recorded_at = "2026-07-07T12:00:00Z"
    strain = 126.8
    displacement = 2.9
    temperature = 24.6
    vibration_peak = 0.41
    risk_level = 0
    ack_ms = 180
    cache_len = 0
    cat1_state = 1
  }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:5000/api/iotda/receive `
  -ContentType 'application/json' `
  -Body $body
```

成功返回 HTTP 200。前端在下一次 5 秒轮询时显示最新值。

### 5.2 使用 API Key

启动服务前设置：

```powershell
$env:STRUCTGUARD_INGEST_API_KEY = "替换为高强度随机值"
F:\conda\python.exe app.py
```

调用时增加：

```powershell
-Headers @{ "X-API-Key" = "替换为高强度随机值" }
```

未配置环境变量时保持本地兼容，不检查 API Key。公网环境不得在无反向代理、无网络访问控制的情况下关闭鉴权。

## 6. 华为云 IoTDA 数据转发

### 6.1 服务端准备

华为云无法访问本机 `127.0.0.1`。需要先把项目部署到具有公网入口的服务器，并准备：

- 公网域名，例如 `monitor.example.com`。
- 可信 HTTPS 证书。
- 反向代理或 API 网关。
- 公网 URL：`https://monitor.example.com/api/iotda/receive`。
- 生产 WSGI 服务，不能使用 Flask 自带开发服务器。
- 安全组/防火墙只开放必要端口。

### 6.2 IoTDA 产品模型

在 IoTDA 产品服务中配置 `point_id`、`strain`、`displacement`、`temperature`、`vibration_peak`、`risk_level`、`ack_ms`、`cache_len`、`cat1_state`。设备上报名称和类型必须一致。

### 6.3 规则引擎配置

1. 登录华为云 IoTDA 控制台并选择正确实例。
2. 确认设备详情页已经能看到最新属性。
3. 进入“规则 > 数据转发”。
4. 创建规则，数据来源选择“设备属性”。
5. 资源选择目标资源空间、产品或设备，事件选择属性上报 `report`。
6. 转发目标选择“第三方应用服务（HTTP 推送）”。
7. 推送 URL 填 `https://monitor.example.com/api/iotda/receive`。
8. HTTPS 场景按控制台要求配置 CA 证书、证书域名和 SNI。
9. 启动规则。
10. 让设备上报一次属性，检查 IoTDA 转发记录和服务端访问日志。

StructGuard 已支持华为云属性通知信封：

```json
{
  "resource": "device.property",
  "event": "report",
  "event_time": "20260707T120000Z",
  "request_id": "cloud-message-001",
  "notify_data": {
    "header": {"device_id": "cloud-device-id"},
    "body": {
      "services": [{
        "service_id": "bridge_monitor",
        "properties": {
          "point_id": "P-CLOUD-01",
          "strain": 126.8,
          "cat1_state": 1
        },
        "event_time": "2026-07-07T12:00:00.000Z"
      }]
    }
  }
}
```

处理流程：展开 `notify_data.body.services`，用设备 ID 补充缺失的 `point_id`，保存 `service_id`、`request_id` 和原始 JSON，事务入库并返回 HTTP 200。相同 `request_id` 再次推送时返回 `duplicate: true`，不会重复生成数据和报警。

### 6.4 IoTDA Token 与 X-API-Key

IoTDA 控制台的 Token 用于华为云推送签名，不等同于本项目的 `X-API-Key`。当前项目尚未实现华为云签名头算法。

推荐生产方案：

1. 由 Nginx、API 网关或独立适配服务验证华为云签名和来源。
2. 验证成功后由代理向 StructGuard 内网接口增加 `X-API-Key`。
3. StructGuard 配置相同的 `STRUCTGUARD_INGEST_API_KEY`。

如果调试阶段让 IoTDA 直接请求 StructGuard，应用侧不能要求 IoTDA 无法提供的自定义头。此时可暂不配置 `STRUCTGUARD_INGEST_API_KEY`，但必须用测试环境、HTTPS、IP 白名单或安全组限制保护接口。

### 6.5 联调验证

1. 查看服务端日志，确认 POST 返回 200 且响应时间小于 15 秒。
2. 打开 `/api/latest`，确认出现云端设备或测点。
3. 打开 `/realtime`，最多 5 秒应显示新数据。
4. 打开 `/history`，确认趋势增加新点。
5. 上报 `risk_level: 1`，确认报警中心最多 5 秒出现结构风险报警。
6. 重放同一 `request_id`，确认数据库行数不增加。

## 7. 常用查询

使用 SQLite 工具或 Python 只读查询：

```sql
SELECT COUNT(*) FROM monitor_data;

SELECT source, COUNT(*)
FROM monitor_data
GROUP BY source;

SELECT point_id, recorded_at, strain, risk_level, source
FROM monitor_data
ORDER BY id DESC
LIMIT 20;

SELECT alarm_type, severity, COUNT(*)
FROM alarm_event
GROUP BY alarm_type, severity;

SELECT * FROM device_status ORDER BY point_id;
```

检查完整性：

```sql
PRAGMA integrity_check;
```

结果应为 `ok`。

## 8. 备份与恢复

### 8.1 在线备份

推荐使用项目函数：

```python
from structguard.database import backup_database

backup = backup_database("structguard.db")
print(backup)
```

备份自动写入 `backups/`。

### 8.2 恢复

1. 停止 Flask/WSGI 服务。
2. 将当前 `structguard.db`、`-wal`、`-shm` 文件另行保存。
3. 把选定备份复制为 `structguard.db`。
4. 启动应用，让迁移程序检查结构。
5. 执行 `PRAGMA integrity_check` 并核对记录数。

不要在服务运行时直接覆盖主数据库。

## 9. 离线修改数据库

如果确实需要使用 SQLiteStudio、DB Browser for SQLite 等工具：

1. 停止应用。
2. 创建备份。
3. 修改业务字段，不修改主键和外键关系。
4. 不手工复用非空 `request_id`。
5. 提交后运行完整性检查和测试。
6. 重新启动应用。

在线修改应经 API 完成。绕过 API 会导致 `device_status`、报警和 `raw_json` 不一致。

## 10. 常见故障

### `database is locked`

- 确认只有一个维护工具在写数据库。
- 不要长时间保持手工事务。
- 检查是否有人在运行时复制或编辑 WAL 文件。
- 当前应用最长等待 5000 毫秒；仍失败时接收接口返回 503，上游应重试。

### IoTDA 显示推送失败

- URL 必须能从公网访问，不能使用 `127.0.0.1`。
- 检查 HTTPS 证书链、域名、安全组和反向代理。
- 成功响应必须为 HTTP 200，且应在 15 秒内完成。
- 检查是否误开 API Key，但 IoTDA 没有经过注入该请求头的代理。

### API 返回 401

服务配置了 `STRUCTGUARD_INGEST_API_KEY`，但请求缺少或错误设置 `X-API-Key`。

### API 返回 `duplicate: true`

同一个 `request_id` 已成功处理。这是正常去重，不需要再次写库。

### 前端没有立即变化

主要页面每 5 秒刷新一次。先访问 `/api/latest` 判断数据是否已经入库，再检查浏览器网络请求和控制台错误。

## 11. 何时迁移 PostgreSQL

出现以下情况时不再建议继续使用 SQLite：

- 多个应用实例同时写入。
- 写入并发明显增加或持续出现锁等待。
- 数据量增长到需要长期分区、归档和复杂分析。
- 需要数据库级账号权限、审计、高可用和远程运维。

迁移时保留现有 API 和标准数据模型，让前端无需感知底层数据库变化。

## 12. 独立实时数据模拟器

模拟器文件为 `scripts/live_simulator.py`。它不会直接编辑 SQLite，而是构造华为云 IoTDA 属性通知并调用 `/api/iotda/receive`，因此数据库记录、设备状态、报警和前端刷新流程与未来云端数据一致。

### 12.1 启动

打开第一个 PowerShell 终端：

```powershell
cd E:\structguard\structguard_web
F:\conda\python.exe app.py
```

保持第一个终端运行，再打开第二个终端：

```powershell
cd E:\structguard\structguard_web
F:\conda\python.exe scripts\live_simulator.py
```

默认每 5 秒执行一轮，每轮依次写入 `P-01` 至 `P-06` 共 6 条数据。终端会显示本地时间、测点、数据库 ID、应变、振动和报警数。

浏览器可同时打开：

- `http://127.0.0.1:5000/`
- `http://127.0.0.1:5000/realtime`
- `http://127.0.0.1:5000/history`
- `http://127.0.0.1:5000/alarms`
- `http://127.0.0.1:5000/report`

页面最多 5 秒获取一次数据库最新数据。数据库保存 UTC 时间，页面统一转换为电脑当前时区。

### 12.2 终止

切换到运行模拟器的第二个终端，按：

```text
Ctrl+C
```

看到“模拟器已停止，不再生成新数据”后，数据库不再新增模拟数据。Flask 仍会继续运行。

如果还要停止网站，再切换到第一个终端按 `Ctrl+C`。

### 12.3 单轮测试

只生成一轮 6 条数据后自动退出：

```powershell
F:\conda\python.exe scripts\live_simulator.py --once
```

### 12.4 修改刷新节奏

模拟器每 2 秒生成一轮，前端仍每 5 秒读取数据库：

```powershell
F:\conda\python.exe scripts\live_simulator.py --interval 2
```

### 12.5 指定测点

只更新三个测点：

```powershell
F:\conda\python.exe scripts\live_simulator.py --points P-01,P-02,P-03
```

### 12.6 使用 API Key

如果 Flask 启动前配置了：

```powershell
$env:STRUCTGUARD_INGEST_API_KEY="cloud-secret"
```

模拟器也必须携带相同密钥：

```powershell
F:\conda\python.exe scripts\live_simulator.py --api-key cloud-secret
```

### 12.7 指定接口地址

```powershell
F:\conda\python.exe scripts\live_simulator.py `
  --url http://127.0.0.1:5000/api/iotda/receive
```

远程测试时可将地址替换为 HTTPS 公网接收接口。

### 12.8 固定随机序列

```powershell
F:\conda\python.exe scripts\live_simulator.py --seed 731
```

相同种子会产生相同趋势与扰动序列，但每条消息仍具有唯一 `request_id`。

### 12.9 全部参数

```powershell
F:\conda\python.exe scripts\live_simulator.py --help
```

可用参数：`--url`、`--interval`、`--api-key`、`--points`、`--once`、`--seed`。

### 12.10 常见问题

- 显示“连接被拒绝”：先启动 Flask，并确认端口为 5000。
- 返回 401：Flask 启用了 API Key，模拟器缺少或传错 `--api-key`。
- 单个测点发送失败：模拟器会继续其他测点，并在下一轮重试。
- 停止模拟器后页面仍变化一次：浏览器可能正在完成最后一个 5 秒轮询，但数据库不会继续新增。
