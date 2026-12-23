"""Opt-in live smoke: reads login/profile only, never enters publish page.

Run explicitly: PYTHONPATH=src python3 tests/test_kuaishou_smoke.py --live-read-only
unittest discovery does not run this smoke test.
"""
import argparse
import json
import os
from pathlib import Path
import stat
from datetime import datetime
from urllib.request import urlopen


def _tab_ids(cdp):
    with urlopen(cdp.rstrip("/") + "/json/list", timeout=5) as response:
        return {row["id"] for row in json.load(response) if row.get("type") == "page"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-read-only", action="store_true", required=True)
    parser.add_argument("--cdp", default="http://127.0.0.1:9222")
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()
    from kuaishou_workflow.kuaishou import KuaishouClient
    from kuaishou_workflow.metrics import build_report

    out = Path(__file__).resolve().parents[1] / "runs" / "platform-smoke"
    previous_umask = os.umask(0o077)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    out.chmod(0o700)

    def save(name, payload):
        target = out / name
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        target.chmod(0o600)
        assert json.loads(target.read_text(encoding="utf-8")) == payload
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
        return str(target)

    before = _tab_ids(args.cdp)
    summary = {"read_only": True, "published_this_run": False}
    try:
        client = KuaishouClient(args.cdp, timeout_s=args.timeout)
        login = client.check_login()
        summary["login_path"] = save("check-login.json", login)
        summary["logged_in"] = login["logged_in"]
        if not login["logged_in"]:
            raise RuntimeError("LOGIN_NOT_CONFIRMED")
        snapshot = client.capture_snapshot()
        assert snapshot["scope"] == "profile_recent_works"
        assert snapshot["complete"] is False
        assert snapshot["item_count"] == len(snapshot["items"])
        dated = [item for item in snapshot["items"] if item["published"] is not None]
        for item in dated:
            datetime.strptime(item["published"], "%Y-%m-%d %H:%M:%S")
        summary["complete_publication_timestamps"] = len(dated)
        summary["snapshot_path"] = save("snapshot.json", snapshot)
        report = build_report([snapshot])
        summary["report_path"] = save("report.json", report)
        summary.update(item_count=snapshot["item_count"],
                       comparable_count=len(report["comparable"]), excluded_count=len(report["excluded"]))
    except Exception as exc:
        # Never write a Playwright traceback, page body, URL query or user details.
        summary.update(error_type=type(exc).__name__, error="只读核验未完成；请检查登录态或DOM兼容性，未尝试发布。")
    finally:
        after = _tab_ids(args.cdp)
        summary["existing_tabs_preserved"] = before.issubset(after)
        summary["no_owned_tabs_left"] = after.issubset(before)
        summary["browser_still_connected"] = True
        summary["summary_path"] = str(out / "summary.json")
        save("summary.json", summary)
        os.umask(previous_umask)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if "error" in summary or not summary["existing_tabs_preserved"] or not summary["no_owned_tabs_left"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
