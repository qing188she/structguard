# StructGuard 使用与华为云 IoTDA 对接手册

## 1. 日常启动

在项目目录打开终端：

```powershell
cd E:\structguard\structguard_web
F:\conda\python.exe app.py
```

出现 `Running on http://127.0.0.1:5000` 后，在浏览器访问该地址。终端窗口必须保持开启；结束使用时按 `Ctrl+C`。

如果 5000 端口已被占用，先关闭旧的 Flask 进程，避免浏览器连接到旧版本页面。

## 2. 页面使用

### 2.1 运行总览

查看结构健康度、设备在线率、开放报警、样本数、24 小时趋势和巡检建议。页面数据需要刷新浏览器后重新聚合。

### 2.2 实时监测

页面打开后立即读取各测点最新记录，以后每 5 秒刷新一次。“模拟上报”可生成一条演示数据。

### 2.3 历史趋势

选择应变、位移、温度或振动等字段，再选择 1h、6h 或 24h。图表数据来自 SQLite。

### 2.4 报警中心

查看结构风险、振动、通信延迟、缓存和离线报警。当前版本只能查询，不能在页面上关闭报警。

### 2.5 巡检报告

报告按当前数据库数据计算。可使用“打印报告”输出纸质或 PDF 版本。

### 2.6 IoTDA 调试

输入 JSON 后发送。成功时右侧显示标准记录和新增报警；此页面适合在配置华为云前验证字段映射。

## 3. 先在本地验证数据通路

PowerShell 示例：

```powershell
$body = @{
  services = @(@{
    service_id = "bridge_monitor"
    properties = @{
      point_id = "P-CLOUD-01"
      recorded_at = "2026-07-05T14:30:00Z"
      strain = 128.6
      displacement = 3.1
      temperature = 25.2
      vibration_peak = 0.42
      risk_level = 0
      ack_ms = 236
      cache_len = 0
      cat1_state = 1
    }
  })
} | ConvertTo-Json -Depth 6

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:5000/api/iotda/receive `
  -ContentType 'application/json' `
  -Body $body
```

随后打开 `/realtime`，最多等待 5 秒。也可立即检查：

```powershell
Invoke-RestMethod http://127.0.0.1:5000/api/latest
```

如需在未接入华为云时持续观察更新，请运行：

```powershell
F:\conda\python.exe scripts\live_simulator.py
```

默认每 5 秒生成一轮六测点数据。切换到模拟器终端按 `Ctrl+C` 即可停止；详细参数见 [数据库使用手册](DATABASE_GUIDE.md#12-独立实时数据模拟器)。

## 4. 华为云 IoTDA 推荐接入架构

```text
现场设备
   │ MQTT/MQTTS 或 HTTPS 属性上报
   ▼
华为云 IoTDA 产品模型与设备
   │ 规则引擎：设备属性 report
   ▼
公网 HTTPS 适配接口
   │ 展开通知信封、验证签名、字段映射、去重
   ▼
StructGuard ingest_payload()
   │
   ├─ SQLite/PostgreSQL
   └─ 浏览器每 5 秒刷新数据库数据
```

华为云官方说明：设备属性上报以 `services[].properties` 为核心，属性必须与产品模型一致；规则引擎可以把设备属性通过 HTTP/HTTPS 推送给第三方服务器。正式 HTTPS 推送需要配置服务器证书。官方文档见：

- [设备属性上报](https://support.huaweicloud.com/api-iothub/iot_06_v5_7010.html)
- [数据转发流程](https://support.huaweicloud.com/usermanual-iothub/iot_01_0024.html)
- [使用 HTTP/HTTPS 转发](https://support.huaweicloud.com/usermanual-iothub/iot_01_0001.html)
- [设备属性上报通知格式](https://support.huaweicloud.com/api-iothub/iot_06_v5_01202.html)

## 5. IoTDA 控制台配置步骤

界面名称可能随华为云版本变化，核心步骤如下：

1. 在 IoTDA 创建产品，建立服务 `bridge_monitor`。
2. 在产品模型中定义字段，名称和类型必须与本手册第 6 节一致。
3. 注册设备，记录设备 ID、产品 ID、资源空间、实例 ID 和所属区域。
4. 让设备通过 MQTT/MQTTS 或 HTTPS 上报属性。
5. 在 IoTDA 设备详情页确认属性已经更新；云端看不到数据时先检查产品模型字段和设备上报字段是否一致。
6. 进入“规则 > 数据转发”，创建规则。
7. 数据来源选择“设备属性”，事件选择属性上报 `report`，按资源空间、产品或设备过滤。
8. 转发目标选择“第三方应用服务（HTTP 推送）”。
9. 推送 URL 填公网地址，例如 `https://monitor.example.com/api/iotda/receive`。
10. HTTPS 场景配置可信服务器证书和域名；配置 Token 后，后端必须验证华为云签名头。
11. 启动规则，使用一台设备上报测试属性。
12. 检查应用日志、`/api/latest`、实时页和报警页。

`127.0.0.1` 只能本机访问，不能直接填写到华为云推送 URL。调试阶段可使用一台有公网 HTTPS 的测试服务器；正式环境应部署到云服务器或容器平台，并使用可信域名证书。

## 6. 建议的 IoTDA 产品模型

| 属性名 | IoTDA 类型建议 | 必选 | 说明 |
| --- | --- | --- | --- |
| `point_id` | string | 是 | 全局稳定的测点标识 |
| `strain` | double | 否 | 应变 |
| `displacement` | double | 否 | 位移 |
| `temperature` | double | 否 | 温度 |
| `vibration_peak` | double | 否 | 振动峰值 |
| `risk_level` | int | 否 | 0 正常，1 及以上风险 |
| `ack_ms` | int | 否 | 通信延迟毫秒 |
| `cache_len` | int | 否 | 本地缓存条数 |
| `cat1_state` | int | 否 | 1 在线，0 离线 |

数值范围和单位应由硬件、结构专业人员共同确定，不要照搬模拟数据作为工程阈值。

## 7. IoTDA HTTP 推送适配要求

IoTDA 属性通知不是裸 `services`，而是：

```json
{
  "resource": "device.property",
  "event": "report",
  "event_time": "20260705T143000Z",
  "request_id": "message-id",
  "notify_data": {
    "header": {
      "device_id": "cloud-device-id"
    },
    "body": {
      "services": [{
        "service_id": "bridge_monitor",
        "properties": {
          "point_id": "P-CLOUD-01",
          "strain": 128.6,
          "cat1_state": 1
        },
        "event_time": "2026-07-05T14:30:00.000Z"
      }]
    }
  }
}
```

当前版本已直接支持该通知信封，处理过程为：

1. 验证 HTTP 推送 Token 对应的签名头。
2. 确认 `resource == device.property` 且 `event == report`。
3. 取出 `notify_data.body.services`。
4. 若 properties 中没有 `point_id`，用 `notify_data.header.device_id` 补充。
5. 将 service 的 `event_time` 映射到 `properties.recorded_at`。
6. 使用 `request_id` 建唯一索引或去重表，避免重试重复写入。
7. 调用 `ingest_payload()`。
8. 入库成功或识别为重复消息后立即返回 HTTP 200。

IoTDA 官方推送规则要求成功响应为 200；当前接口已满足该要求。

## 8. “从华为云拉取后转交前端”的适配器方式

如果团队已有独立程序从 IoTDA 应用侧 API、AMQP、DIS 或其他云服务取到数据，不必让前端直接访问华为云。适配器只需把数据转换为标准 JSON，再 POST 到 StructGuard：

```python
import os
import requests


def forward_to_structguard(cloud_device_id, cloud_services):
    merged = {}
    recorded_at = None
    for service in cloud_services:
        merged.update(service.get("properties", {}))
        recorded_at = service.get("event_time") or recorded_at

    merged.setdefault("point_id", cloud_device_id)
    if recorded_at:
        merged["recorded_at"] = recorded_at

    response = requests.post(
        os.environ["STRUCTGUARD_INGEST_URL"],
        json={"properties": merged},
        headers={"X-API-Key": os.environ["STRUCTGUARD_API_KEY"]},
        timeout=10,
    )
    response.raise_for_status()
```

说明：StructGuard 已支持可选 `X-API-Key` 校验，通过环境变量 `STRUCTGUARD_INGEST_API_KEY` 启用。云端 IAM 凭据、Token、API Key 不得写入源码。

华为云应用侧主动查询通常需要区域 Endpoint、项目 ID、IAM Token 和 IoTDA 实例 ID。官方查询设备属性接口见 [ListProperties](https://support.huaweicloud.com/api-iothub/iot_06_v5_0035.html)。对于持续遥测，推荐规则引擎推送或 AMQP 消费，而不是高频轮询每台设备。

## 9. 联调验收流程

1. 在本地使用 `/debug` 验证标准 JSON。
2. 在 IoTDA 控制台确认设备最新属性已更新。
3. 在接收服务日志中确认收到通知，记录 `request_id` 和 `device_id`。
4. 确认接口在 15 秒内返回 HTTP 200。
5. 查询 `/api/latest`，确认目标 `point_id` 的数值和时间正确。
6. 打开 `/realtime`，最多等待 5 秒看到新数值。
7. 上报 `risk_level: 1`，确认报警中心产生结构风险报警。
8. 重放相同 `request_id`，确认生产适配器不会重复写入。
9. 断开设备或上报 `cat1_state: 0`，确认离线报警。
10. 检查 UTC 与本地时间显示是否符合约定。

## 10. 常见故障

### 页面一直显示旧版本

确认只有一个进程占用 5000 端口。停止旧进程后重新运行 `app.py`，再强制刷新浏览器。

### 云端有数据，StructGuard 没有数据

- 检查转发规则是否已启动。
- 检查推送 URL 是否为公网可访问的 HTTPS 地址。
- 检查证书链、域名和安全组端口。
- 检查 IoTDA 推送是否收到非 200 或超过 15 秒。
- 检查是否仍把完整通知信封直接交给当前 `parse_iotda()`。
- 检查产品模型字段和上报属性是否同名同类型。

### 数据已入库，实时页没更新

- 直接访问 `/api/latest` 判断是后端还是浏览器问题。
- 等待页面 5 秒轮询周期，或重新打开页面。
- 打开浏览器开发者工具检查接口请求和 JavaScript 错误。

### 所有数据进入 `UNKNOWN`

适配器没有提供 `point_id` 或 `device_id`。把 IoTDA `notify_data.header.device_id` 映射到 `point_id`。

### 历史图没有数据

检查 `recorded_at` 是否为可比较的 ISO 8601 UTC 字符串，以及查询范围是否为 `1h`、`6h`、`24h`。

## 11. 安全注意事项

- 不把 IAM 用户密码、AK/SK、Token、设备密钥或 API Key 写入 Git。
- 公网接收接口必须启用 HTTPS、签名验证、请求体大小限制、限流和日志脱敏。
- 使用最小权限 IAM 用户和定期轮换的密钥。
- 不在日志中打印完整鉴权头。
- 数据库和日志需要备份、保留周期和访问控制。
