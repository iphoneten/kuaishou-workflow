# 本地验收范围

## 已实际执行

- 当前macOS环境：Python 3.9.6、Pillow 11.3.0、numpy 2.0.2、真实Say、FFmpeg、Playwright和独立虚拟环境。
- 完整测试：216项通过；Ruff静态检查通过；Git索引隐私扫描无命中。独立审查仍有`known-issues.md`所列阻断，测试通过不等于全流程通过。
- `kw doctor`确认核心依赖与中文字体可用，不把环境检查当平台登录检查。
- `kw run`使用真实四镜物流模块、Tingting和逐句PCM，输出1080×1920、30fps、H.264＋AAC视频；完整解码539帧、17.966667秒，逐句信号有效。任务停在`awaiting_review`且无审批。
- `kw replace-voice`保留原文和主题画面，真实调用`zh-CN-XiaoxiaoNeural`（Edge，+8%），输出新任务并重建字幕/时间轴；原片未覆盖。
- Edge短片及换声版均经真实完整解码；没有伪造TTS或平台响应。
- 首帧、每镜关键帧和片尾抽帧已视觉审查，未见主标题/字幕裁字或CTA覆盖；这是抽帧范围的结果，不保证每一帧或所有平台UI安全区。
- 前一版的`kw status --check-login`与`kw snapshot`曾只读访问已有Chrome，实际取得5条近期作品；范围为`profile_recent_works`、`complete=False`。后续收紧验证闸后，当前真实复测会因加载层父级类名变化提前返回`verification_required`，未取得新的快照。离线解析测试通过不代表此兼容问题已经解决。
- `kw report`实际按发布年龄窗口重算；单次快照并不能还原严格24小时播放量，可比样本不足时不输出排名。
- 离线CI smoke使用明确标注的测试音轨，实际编码/解码，且不调用网络TTS或平台发布。测试音轨不是配音验收证据。
- Python wheel与源码包已实际构建，运行产物、浏览器profile、账号数据及本机私有路径配置未打包到Git索引。

## 不声称已完成

- 新统一项目没有执行真实快手上传或发布。历史脚本的成功不替代新版本发布验收；明天的GitHub授权也不是快手发布授权。
- 指标复审发现并复现混合CST/UTC快照同距择早错误；`metrics`离线单测通过仍不能证明该场景正确。详情见`known-issues.md`。
- 未人工完整试听成片，不把技术峰值、RMS或抽帧检查当成听感通过。所有样片仍待人工审核，未写入发布审批。
- 未在真正Linux主机运行；字体路径分支与离线CI配置有测试，但GitHub Actions尚未执行。
- 未上传GitHub，用户本人授权完成后才创建私有仓库并推送；未设置定时任务。

## 可重现

```bash
python -m unittest discover -s tests -v
python -m ruff check src tests scripts
python scripts/smoke.py --output-dir runs/new-offline-smoke
kw run --story examples/logistics-demo.json --output-dir runs/new-demo
kw replace-voice --job-dir runs/new-demo --output-dir runs/new-voice \
  --provider edge --voice zh-CN-XiaoxiaoNeural
python scripts/scan_repository.py --tracked
python -m build
```

所有运行目录必须保持私有并被Git忽略。技术QA、原文、图文对应、听感与授权分别检查，不合并成含糊的“全部通过”。
