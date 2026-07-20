# StructGuard 结构监测云平台

一个面向桥梁及城市基础设施监测的 Flask 预览系统，包含实时监测、历史趋势、超限报警、报警记录与 IoTDA 调试功能。

完整文档：

- [项目说明与交接手册](docs/PROJECT_HANDOVER_MANUAL.md)
- [使用与华为云 IoTDA 对接手册](docs/USER_AND_IOTDA_GUIDE.md)
- [网页侧架构与技术说明](docs/WEB_PLATFORM_ARCHITECTURE.md)

## 安装与启动

```powershell
python -m pip install -r requirements.txt
python app.py
```

访问 `http://127.0.0.1:5000`。首次启动会在项目目录创建 `structguard.db`；已有数据会保留，记录不足 150 条时自动补足。设置环境变量 `FLASK_DEBUG=1` 可开启 Flask 调试模式。

## 测试

```powershell
python -m pytest -q
```

## API

- `POST /api/iotda/receive`：接收 IoTDA JSON。
- `GET /api/latest`：各测点最新数据。
- `GET /api/dashboard`：运行统计、最新状态、最近报警和 24 小时趋势。
- `GET /api/history?field=strain&range=24h`：历史序列；范围支持 `1h`、`6h`、`24h`。
- `GET /api/alarms`：报警事件及统计。
- `POST /api/mock/push`：新增模拟数据，可用 JSON 字段覆盖默认值。

IoTDA 示例：

```json
{"services":[{"properties":{"point_id":"P-01","strain":128.6,"risk_level":0,"cat1_state":1}}]}
```

## 重置演示数据

停止服务并备份后删除 `structguard.db`，再次执行 `python app.py`。应用会自动重建表和 150 条样本。报警阈值和数据格式详见调试页面。

数据库结构、备份恢复和华为云转发步骤见 [数据库使用手册](docs/DATABASE_GUIDE.md)。

## 持续模拟实时数据

先在第一个终端启动应用：

```powershell
F:\conda\python.exe app.py
```

再在第二个终端启动独立模拟器：

```powershell
F:\conda\python.exe scripts\live_simulator.py
```

模拟器默认每 5 秒通过 IoTDA 接口更新 `P-01` 至 `P-06`。按 `Ctrl+C` 终止模拟器；Flask 服务不会随之停止。完整参数和联调方法见 [数据库使用手册](docs/DATABASE_GUIDE.md#12-独立实时数据模拟器)。
