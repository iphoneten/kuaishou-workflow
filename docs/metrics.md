# 只读快手数据闭环

## 快照的真实范围

`KuaishouClient.capture_snapshot() -> dict` 只读 `https://cp.kuaishou.com/profile` 的 `.recent-works-item`。登录未确认、验证码/身份验证闸、DOM 未载入时停止，不处理账号验证。

返回字段：

| 字段 | 含义 |
| --- | --- |
| `scope` | 固定 `profile_recent_works` |
| `complete` | 固定 `False`，不是全账号作品库 |
| `captured_at` | UTC ISO 时间，结尾 `Z` |
| `published_timezone` | `Asia/Shanghai`，平台无时区发布日期的解释口径 |
| `item_count` | 必须等于 `len(items)` |
| `items` | 本次 DOM 实际可见近期作品的解析结果；可选 `work_id` 仅在读到稳定作品字符串 ID 时出现 |
| `limitations` | 数据范围与缺值限制 |

只创建/关闭自己的 page，断开 Playwright 不关闭用户 Chrome。空列表只有在近期作品区域明确显示无作品时才有效；其他空状态、空标题卡片报错，禁止把页面加载失败保存成“0作品”。profile 可能不再展示较早作品，这不表示作品被删除。

## 解析器

`metrics.parse_item(text)` 保留旧快照字段名：`title`、`published`、`plays`、`likes`、`comments`、`finish_rate`、`fans`、`collects`。

- `published` 保留完整 `YYYY-MM-DD HH:MM:SS`，校验实际日期，不再用通用数字正则把发布日期截成“2026”。缺失、无效日期返回 `None`。
- 实际 profile 的 `innerText` 会拼成 `...22:43:35播放量 105点赞量 1...`，字段之间未必有空格。日期/数值边界同时允许下一个准确字段名，不能强制要求字段后有空格，也不能随意接受被截断的畸形时间。
- 标题取“发布于”前的第一行；不把标题截成固定长度来造成去重冲突。
- 指标返回数值。支持中文 `千`、`万`、`亿`、`万亿`，英文/中文千位逗号、整数、小数和百分号。`1.25万 -> 12500`、`2亿 -> 200000000`、`37.5% -> 37.5`。
- `finish_rate` 的单位是**百分点**，不是 0–1 小数。不要再乘 100，也不要与其他口径的百分率直接混用。
- `--`、破折号、暂无、缺字段或畸形数值均保留 `None`；真正的 `0` 才是零。报告会排除 NaN/Infinity/布尔伪指标。缺失播放量不能补算成零。

## 按发布年龄选择可比样本

```python
from kuaishou_workflow.metrics import build_report

report = build_report(snapshots, age_hours=24, tolerance_hours=6)
```

`snapshots` 可来自新 `capture_snapshot()`，也兼容旧 `{date, time, items}` 格式。旧时间与无时区发布日期按中国标准时间 UTC+08:00 解释；新采集时间保留明确时区。旧数据只有年份时不能恢复出真实发布日期，会明确排除。

规则：

1. 有 `work_id` 时按稳定作品 ID 分组，以不同 ID 区分同标题、同秒发布的作品；没有 ID 时回退到**完整标题 + 同一实际发布时间**，时区转换后表示同一时刻的记录也会去重。无 ID 的跨快照单条同键记录保持旧去重方式。同一快照内若多张卡片具有同标题/同发布时间，其中无 ID 的卡片逐条排除为 `ambiguous_identity`，不把它们静默合并；有 ID 与无 ID 混合时也不将后者归到前者。
2. 逐条计算“采集时间减发布时间”的真实年龄。默认选择 18–30 小时窗口内、播放量实际存在的一个样本，优先距 24 小时最近者；同距时用更早采集时间。不会无条件取最新快照，也不会把 2 小时和 72 小时作品按播放量排名。
3. 每条作品最多进入 `comparable` 一次。已选入的作品不会因为另一次快照缺采集时间又被列为排除；可识别的排除作品也去重。
4. 窗口是有限正数，且 `0 <= tolerance_hours < age_hours`，防止把零小时冷启动纳入比较。
5. 缺标题、发布时间、采集时间、窗口内播放量、未来发布时间等都有明确排除原因。传入 `item_count` 与实际 items 不一致时报错。

报告结构：

- `age_hours`、`tolerance_hours`：本次比较口径。
- `comparable`：选中的真实样本，包含旧指标字段、`captured_at` 和实际 `age_hours`；缺少次要指标仍是 `None`。按作品标识确定性排列，不是播放量排行榜。
- `ambiguous_identity_count`：无 ID 同快照碰撞的观察条数，和 `excluded` 中 `ambiguous_identity` 条目数一致；这是观察数量，不是可推断的独立作品总数。
- `excluded`：排除作品，包含 `title`、`published`、`reason`。原因包括 `cold_start`、`outside_age_window`、`missing_plays`、`missing_publication`、`missing_capture_time`、`missing_title`、`future_publication`、`ambiguous_identity`。碰撞项按卡片逐条保留。
- `limitations`：近期作品不完整、窗口年龄仍不完全相同、缺指标、身份碰撞、可比作品不足等限制。不足两条时明确不输出流量排名/提升结论。

单次最新快照只能提供当时的数据，并不能倒推作品发布满 24 小时的播放量。持续保存真实快照，才可能得到 24/48/72 小时可比样本。不要把账号“昨日”聚合数据与单条作品累计数据混在同一口径。

## 私有存储与测试

快照和报告由调用方保存到被 Git 忽略的 `runs/`。只读 smoke 以 `0700/0600` 保存并回读校验 JSON，不输出昵称、账号 ID、cookie、token、签名或完整页面 body。它还确认现有标签完整保留、自己的新标签已关闭、Chrome 没有退出。

```bash
TMPDIR="${TMPDIR:-$HOME/.cache/kuaishou-workflow}" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  python3 -m unittest discover -s tests -p 'test_metrics*.py' -v

TMPDIR="${TMPDIR:-$HOME/.cache/kuaishou-workflow}" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  python3 tests/test_kuaishou_smoke.py --live-read-only --timeout 30
```

只读实际结果位于 `runs/platform-smoke/`：`check-login.json`、`snapshot.json`、`report.json`、`summary.json`。不要将该目录复制到技能包或提交 GitHub。发布授权与抓取快照授权仍需分开；这个命令不会上传视频、点击发布或修改已发布作品。
