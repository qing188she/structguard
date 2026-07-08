"""Continuously send Huawei IoTDA-shaped telemetry to StructGuard."""

import argparse
import json
import math
import random
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone


DEFAULT_URL = "http://127.0.0.1:5000/api/iotda/receive"
DEFAULT_POINTS = [f"P-{index:02d}" for index in range(1, 7)]


def build_notification(point_id, cycle, rng, now=None):
    now = now or datetime.now(timezone.utc)
    point_number = int("".join(filter(str.isdigit, point_id)) or 1)
    phase = cycle / 3 + point_number * 0.7
    risk = 1 if cycle % 12 == 8 and point_number in {2, 5} else 0
    offline = cycle % 19 == 13 and point_number == 4
    vibration = 0.36 + 0.16 * abs(math.sin(phase * 1.4)) + rng.uniform(-0.02, 0.02)
    if risk:
        vibration += 0.48
    event_time = now.isoformat()
    properties = {
        "point_id": point_id,
        "recorded_at": event_time,
        "strain": round(116 + 17 * math.sin(phase) + rng.uniform(-1.8, 1.8), 2),
        "displacement": round(2.5 + 0.75 * math.sin(phase / 2) + rng.uniform(-0.08, 0.08), 2),
        "temperature": round(23 + 4.5 * math.sin(cycle / 18) + point_number * 0.15, 1),
        "vibration_peak": round(vibration, 3),
        "risk_level": risk,
        "ack_ms": 1250 if risk and point_number == 5 else rng.randint(110, 520),
        "cache_len": 2 if cycle % 17 == 9 and point_number == 3 else 0,
        "cat1_state": 0 if offline else 1,
    }
    request_id = f"sim-{now.strftime('%Y%m%dT%H%M%S%fZ')}-{cycle}-{point_id}-{uuid.uuid4().hex[:8]}"
    return {
        "resource": "device.property",
        "event": "report",
        "event_time": now.strftime("%Y%m%dT%H%M%SZ"),
        "event_time_ms": event_time,
        "request_id": request_id,
        "notify_data": {
            "header": {"device_id": f"SIM-{point_id}"},
            "body": {"services": [{
                "service_id": "bridge_monitor",
                "properties": properties,
                "event_time": event_time,
            }]},
        },
    }


def send_notification(url, payload, api_key=None, timeout=10, opener=None):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["X-API-Key"] = api_key
    request = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers, method="POST",
    )
    open_request = opener or urllib.request.urlopen
    with open_request(request, timeout=timeout) as response:
        body = response.read().decode("utf-8")
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}: {body}")
        return json.loads(body)


def run_cycle(url, points, cycle, rng, api_key=None, sender=None):
    sender = sender or send_notification
    results = []
    cycle_time = datetime.now(timezone.utc)
    for point_id in points:
        payload = build_notification(point_id, cycle, rng, cycle_time)
        properties = payload["notify_data"]["body"]["services"][0]["properties"]
        try:
            response = sender(url, payload, api_key=api_key, timeout=10)
            record = response.get("record", {})
            alarm_count = len(response.get("alarms", []))
            print(
                f"[{datetime.now().astimezone():%Y-%m-%d %H:%M:%S}] "
                f"{point_id} id={record.get('id', '-')} strain={properties['strain']} "
                f"vibration={properties['vibration_peak']} alarms={alarm_count}"
            )
            results.append({"ok": True, "point_id": point_id, "response": response})
        except Exception as error:
            print(f"[{datetime.now().astimezone():%Y-%m-%d %H:%M:%S}] {point_id} 发送失败: {error}")
            results.append({"ok": False, "point_id": point_id, "error": str(error)})
    return results


def positive_seconds(value):
    seconds = float(value)
    if seconds <= 0:
        raise argparse.ArgumentTypeError("间隔必须大于 0 秒")
    return seconds


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="持续向 StructGuard 发送 IoTDA 模拟数据")
    parser.add_argument("--url", default=DEFAULT_URL, help="StructGuard 接收接口")
    parser.add_argument("--interval", type=positive_seconds, default=5.0, help="每轮间隔秒数")
    parser.add_argument("--api-key", help="可选 X-API-Key")
    parser.add_argument("--points", default=",".join(DEFAULT_POINTS), help="逗号分隔测点")
    parser.add_argument("--once", action="store_true", help="只执行一轮")
    parser.add_argument("--seed", type=int, default=731, help="随机种子")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    points = [item.strip() for item in args.points.split(",") if item.strip()]
    if not points:
        raise SystemExit("至少需要一个测点")
    rng = random.Random(args.seed)
    print(f"StructGuard 模拟器启动：{len(points)} 个测点，每 {args.interval:g} 秒一轮")
    print(f"接收接口：{args.url}")
    print("按 Ctrl+C 停止")
    cycle = 0
    try:
        while True:
            run_cycle(args.url, points, cycle, rng, api_key=args.api_key)
            if args.once:
                return 0
            cycle += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n模拟器已停止，不再生成新数据。")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
