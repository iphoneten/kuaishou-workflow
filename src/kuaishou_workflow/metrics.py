"""Parse profile recent-work metrics without inventing missing values."""
import re
import math
from decimal import Decimal
from datetime import datetime, timedelta, timezone

CST = timezone(timedelta(hours=8))

FIELDS = (
    ("plays", "播放量"),
    ("likes", "点赞量"),
    ("comments", "评论量"),
    ("finish_rate", "完播率"),
    ("fans", "涨粉量"),
    ("collects", "收藏量"),
)


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value if math.isfinite(value) else None
    if not isinstance(value, str):
        return None
    match = re.fullmatch(r"\s*([+-]?(?:\d{1,3}(?:[,，]\d{3})+|\d+)(?:\.\d+)?)(?:\s*(万亿|亿|万|千))?\s*(%)?\s*", value)
    if not match:
        return None
    number = Decimal(match.group(1).replace(",", "").replace("，", ""))
    number *= {None: 1, "千": 1000, "万": 10000, "亿": 100000000, "万亿": 1000000000000}[match.group(2)]
    return int(number) if number == number.to_integral() else float(number)


def parse_item(text):
    """Return legacy-compatible field names and a full publication timestamp."""
    if not isinstance(text, str):
        raise ValueError("作品文本必须是字符串")
    before = text.split("发布于", 1)[0].strip()
    result = {"title": before.splitlines()[0].strip() if before else ""}
    labels = "|".join(re.escape(label) for _, label in FIELDS)
    published = re.search(r"发布于\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?=\s|$|" + labels + ")", text)
    result["published"] = published.group(1) if published and _datetime(published.group(1)) else None
    metric_text = text[published.end():] if published else text
    for key, label in FIELDS:
        match = re.search(
            re.escape(label) + r"\s*([+-]?\d[\d,，]*(?:\.\d+)?(?:\s*(?:万亿|亿|万|千))?\s*%?)(?=\s|$|" + labels + ")",
            metric_text,
        )
        result[key] = _number(match.group(1)) if match else None
    return result


def _datetime(value):
    if not isinstance(value, str) or not re.match(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}", value):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=CST)


def build_report(snapshots, age_hours=24, tolerance_hours=6):
    """Select an age-matched sample per stable work ID or legacy identity."""
    if (not isinstance(age_hours, (int, float)) or not isinstance(tolerance_hours, (int, float)) or
            not math.isfinite(age_hours) or not math.isfinite(tolerance_hours) or
            age_hours <= 0 or tolerance_hours < 0 or tolerance_hours >= age_hours):
        raise ValueError("发布年龄窗口必须为有限正数，且0 <= 容差 < 目标年龄")

    records, unidentifiable = [], []
    same_snapshot = {}
    ids_by_legacy = {}
    for snapshot_index, snapshot in enumerate(snapshots):
        if "item_count" in snapshot and snapshot["item_count"] != len(snapshot["items"]):
            raise ValueError("snapshot.item_count与items数量不一致")
        captured_value = snapshot.get("captured_at")
        if not captured_value and snapshot.get("date") and snapshot.get("time"):
            captured_value = snapshot["date"] + "T" + snapshot["time"]
        captured = _datetime(captured_value)
        for item_index, item in enumerate(snapshot["items"]):
            title = item.get("title")
            published_value = item.get("published")
            published = _datetime(published_value)
            if not isinstance(title, str) or not title.strip():
                unidentifiable.append({"title": title, "published": published_value, "reason": "missing_title"})
                continue
            if published is None:
                reason = "missing_capture_time" if captured is None else "missing_publication"
                unidentifiable.append({"title": title, "published": published_value, "reason": reason})
                continue
            legacy = (title, published.astimezone(timezone.utc).isoformat())
            work_id = item.get("work_id")
            no_work_id = not isinstance(work_id, str) or not work_id
            same_snapshot.setdefault((snapshot_index, legacy), []).append((item_index, no_work_id))
            if no_work_id:
                work_id = None
            else:
                ids_by_legacy.setdefault(legacy, set()).add(work_id)
            records.append({"snapshot_index": snapshot_index, "item_index": item_index,
                            "item": item, "title": title, "published_value": published_value,
                            "published": published, "captured": captured, "legacy": legacy,
                            "work_id": work_id})

    colliding = {(snapshot_index, item_index)
                 for (snapshot_index, _), positions in same_snapshot.items() if len(positions) > 1
                 for item_index, no_work_id in positions if no_work_id}
    groups, excluded_by_work, ambiguous = {}, {}, []

    def exclusion(record, reason):
        row = {"title": record["title"], "published": record["published_value"], "reason": reason}
        if record["work_id"] is not None:
            row["work_id"] = record["work_id"]
        return row

    def record_key(record):
        if record["work_id"] is not None:
            return ("id", record["work_id"])
        known_ids = ids_by_legacy.get(record["legacy"], set())
        if len(known_ids) == 1:
            return ("id", next(iter(known_ids)))
        if len(known_ids) > 1:
            return None
        return ("legacy",) + record["legacy"]

    for record in records:
        position = (record["snapshot_index"], record["item_index"])
        known_ids = ids_by_legacy.get(record["legacy"], set())
        if position in colliding or (record["work_id"] is None and len(known_ids) > 1):
            ambiguous.append(exclusion(record, "ambiguous_identity"))
            continue
        key = record_key(record)
        if record["captured"] is None:
            excluded_by_work[key] = exclusion(record, "missing_capture_time")
            continue
        age = (record["captured"] - record["published"]).total_seconds() / 3600
        if age < 0:
            excluded_by_work[key] = exclusion(record, "future_publication")
            continue
        normalized = {field: _number(record["item"].get(field)) for field, _ in FIELDS}
        sample = dict(record["item"], **normalized,
                      captured_at=record["captured"].isoformat(), age_hours=age)
        groups.setdefault(key, []).append(sample)

    comparable_pairs = []
    for key, samples in sorted(groups.items()):
        window_samples = [sample for sample in samples if abs(sample["age_hours"] - age_hours) <= tolerance_hours]
        candidates = [sample for sample in window_samples if sample.get("plays") is not None]
        if candidates:
            comparable_pairs.append((key, min(candidates,
                key=lambda sample: (abs(sample["age_hours"] - age_hours), sample["captured_at"]))))
        else:
            reason = "missing_plays" if window_samples else (
                "cold_start" if all(sample["age_hours"] < age_hours - tolerance_hours for sample in samples)
                else "outside_age_window")
            representative = samples[0]
            row = {"title": representative.get("title"), "published": representative.get("published"),
                   "reason": reason}
            if isinstance(representative.get("work_id"), str) and representative["work_id"]:
                row["work_id"] = representative["work_id"]
            excluded_by_work[key] = row

    selected = {key for key, _ in comparable_pairs}
    excluded = unidentifiable + ambiguous
    excluded.extend(excluded_by_work[key] for key in sorted(excluded_by_work) if key not in selected)
    comparable = [sample for _, sample in comparable_pairs]
    limitations = ["仅近期作品快照，不是完整作品库。", "窗口内样本并非严格同一发布年龄，不能推断因果。"]
    if ambiguous:
        limitations.append("无ID碰撞以观察条数逐条列为ambiguous_identity；无法确定对应作品或作品总数。")
    if len(comparable) < 2:
        limitations.append("可比作品不足两条；不输出流量排名或提升结论。")
    if any(item.get(key) is None for item in comparable for key, _ in FIELDS):
        limitations.append("部分指标缺失，保留null；不能当作零或补算。")
    return {"age_hours": age_hours, "tolerance_hours": tolerance_hours,
            "comparable": comparable, "excluded": excluded,
            "ambiguous_identity_count": len(ambiguous), "limitations": limitations}
