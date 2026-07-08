# StructGuard 实时数据库升级设计规格

## 1. 目标

在不删除、不覆盖现有 `structguard.db` 业务数据的前提下，将数据库补足至至少 150 条监测记录；增强 SQLite 实时读写能力；让总览、实时监测、历史趋势、报警和报告每 5 秒从数据库获取最新状态；支持后续华为云 IoTDA HTTP/HTTPS 数据转发直接接入；交付独立数据库使用手册。

## 2. 方案选择

采用增强型 SQLite 单库方案。当前系统是单机 Flask 预览应用，SQLite 与现有代码、测试和部署方式完全匹配。启用 WAL、忙等待和短事务后可支持当前规模下页面持续读取与云端单路持续写入。PostgreSQL 作为未来多实例、高并发部署的迁移方向，本期不引入双数据库抽象。

## 3. 数据保留与补足

- 启动时统计 `monitor_data` 的现有记录数。
- 少于 150 条时只新增差额；等于或超过 150 条时不生成样本。
- 不删除已有记录，不修改已有记录的监测值、时间、报警或设备状态；迁移仅增加元数据列并回填兼容值。
- 新增样本继续使用现有结构监测字段，覆盖至少 6 个测点、最近 24 小时、正常和异常状态。
- 补足过程幂等：多次启动不会继续增加样本。
- 当前正式数据库在升级前生成时间戳备份；迁移在事务中执行，失败时回滚并保留备份。

## 4. 数据库结构与迁移

`monitor_data` 保留现有字段，并通过启动迁移增加：

- `source TEXT NOT NULL DEFAULT 'legacy'`：`legacy`、`seed`、`mock`、`iotda` 或 `adapter`。
- `request_id TEXT`：IoTDA 消息 ID，用于幂等去重。
- `service_id TEXT`：IoTDA 产品模型服务 ID。
- `received_at TEXT NOT NULL`：服务器实际接收时间，UTC ISO 8601。

建立 `request_id` 非空时的唯一部分索引；同一非空 `request_id` 再次到达时不重复写入监测数据和报警，而是返回首次入库结果及 `duplicate: true`。

迁移使用 `PRAGMA table_info` 判断字段是否存在后再执行 `ALTER TABLE`，确保旧数据库可就地升级。旧记录的 `source` 为 `legacy`，`received_at` 回填为 `recorded_at`。

连接初始化统一设置：

- `PRAGMA foreign_keys = ON`
- `PRAGMA journal_mode = WAL`
- `PRAGMA synchronous = NORMAL`
- `PRAGMA busy_timeout = 5000`

每次 API 请求使用独立连接。写入监测记录、设备状态和全部报警必须处于同一事务；异常时回滚。

## 5. IoTDA 数据兼容

接收接口保持 `POST /api/iotda/receive`，支持四种输入：

1. IoTDA 通知信封 `notify_data.body.services`。
2. 设备侧 `services[].properties`。
3. 根级 `properties`。
4. 根级标准字段。

通知信封解析规则：

- 校验 `resource == 'device.property'`、`event == 'report'`。
- 从 `notify_data.body.services` 读取属性。
- `request_id` 取通知根字段。
- `point_id` 优先使用 properties 中的值，缺失时使用 `notify_data.header.device_id`。
- `service_id` 保存最后一个包含属性的服务 ID。
- `recorded_at` 优先使用 properties 中的值，其次 service 同级 `event_time`，再次通知 `event_time_ms`、通知 `event_time`，最后使用服务器当前 UTC 时间。
- 原始通知完整保存到 `raw_json`。
- 成功或重复消息均在 15 秒内返回 HTTP 200；非法 JSON 或非法通知返回 400；数据库暂时忙返回 503。

本期为接入准备 API Key 配置：当环境变量 `STRUCTGUARD_INGEST_API_KEY` 非空时，请求必须携带 `X-API-Key` 且匹配；本地未配置时保持兼容。华为云原生 Token 签名算法应在取得实际控制台推送头样本后再实现，不在未知头格式下臆造。

## 6. 150 条样本设计

- 目标最小记录数：150。
- 测点：`P-01` 至 `P-06`。
- 时间跨度：最近 24 小时，按确定性序列分布。
- 字段：应变、位移、温度、振动、风险、延迟、缓存和链路状态。
- 正常数据占多数，规律性插入风险、振动超限、延迟、缓存和离线事件，保证报警与报告页面有足够样本。
- 样本来源标记 `seed`；现有记录不重新标记，除迁移默认的 `legacy`。

## 7. 前端动态更新

刷新间隔统一为 5000 毫秒，并在页面卸载时清理计时器：

- `/realtime`：刷新最新测点和设备状态。
- `/history`：按当前字段、范围和测点筛选重新加载图表。
- `/alarms`：按当前状态筛选重新加载统计与列表。
- `/report`：重新加载报告聚合。
- `/`：新增 `/api/dashboard` 聚合接口，一次请求返回指标、最新测点、最近报警和 24 小时趋势，避免每 5 秒发起多个请求；更新 DOM 和现有 ECharts 实例。

当上一次请求尚未结束时不发起下一次请求，避免慢网络下请求堆积。页面显示最后更新时间；失败时保留旧数据并显示错误状态，下一周期继续重试。

## 8. API 变化

- `POST /api/iotda/receive`：成功状态从 201 调整为 200，增加通知信封、去重和可选 API Key。
- `POST /api/mock/push`：继续返回 201，写入来源为 `mock`。
- `GET /api/dashboard`：新增聚合端点。
- 其他查询 API 保持兼容。

## 9. 错误处理与数据安全

- 迁移和补足前备份正式数据库。
- 输入非对象、非法通知信封、缺少属性时返回 400。
- 数据库锁等待最长 5 秒，仍失败时返回 503，便于上游重试。
- 非法数字保存为 `NULL`，不阻断其他字段。
- 不向客户端返回 SQL、文件路径或堆栈。
- 直接修改 SQLite 文件只用于离线维护；在线数据必须经接收 API 写入，避免绕过事务、报警和设备状态更新。

## 10. 测试与验收

自动化测试覆盖：

- 旧数据库字段迁移且原记录不变。
- 79 条等任意现有数量补足到 150，第二次启动仍为 150。
- 已有 150 条以上时不删除数据。
- WAL、外键和忙等待配置。
- IoTDA 通知信封字段、设备 ID、service ID 和时间映射。
- 相同 `request_id` 只写一次且返回重复标志。
- API Key 开启和关闭两种模式。
- IoTDA 成功返回 200。
- `/api/dashboard` 聚合来自数据库。
- 前端脚本使用 5000 毫秒刷新，保留加载、错误和防重入逻辑。
- 完整测试、真实数据库备份与迁移、150 条计数、真实 HTTP 写入和页面刷新验证。

## 11. 数据库手册

新增 `docs/DATABASE_GUIDE.md`，内容包括：

- 文件位置、表结构、字段和索引。
- 启动迁移和 150 条补足规则。
- 查询、备份、恢复、重置和离线编辑。
- 通过 API 实时写入示例。
- 华为云 IoTDA 控制台转发步骤、URL、请求格式、API Key 和验证流程。
- WAL 文件说明、并发注意事项、重复消息和常见故障。
- 从 SQLite 迁移 PostgreSQL 的触发条件。

## 12. 最终交付状态

最终数据库保留全部现有数据并至少有 150 条 `monitor_data`。应用启动后所有主要数据页面每 5 秒从数据库刷新。华为云 IoTDA 可将设备属性通知推送至公网 HTTPS `/api/iotda/receive`，经验证、解包、去重、入库和报警后在前端下一刷新周期显示。
