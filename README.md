# 快手原创视频统一工作流

面向Hermes Agent的原创短视频工作流：选题与事实核查 → 分镜 → 主题动画与配音 → 字幕和合成 → 技术核验 → 用户审核 → 授权后发布 → 数据复盘。

它由一套可安装的技能和独立Python执行器组成。模型负责判断、文案和调度，Pillow/FFmpeg/TTS及平台适配器负责执行；不把账号登录态或某个模型写进仓库。

**当前为本地预览版，不是全流程验收版。** 制作、换声和技术核验已实际运行；平台登录检测仍有加载态误报，指标报告的混合时区同距择早也有已复现缺陷。独立审查尚未全部通过，暂不作正式提交或远程上传。已知问题见`docs/known-issues.md`，验收范围见`docs/validation.md`。

## 安装

要求Python 3.9+、带libx264的ffmpeg、中文字体。macOS可使用本机Say；Linux可用Edge或已准备的逐句音频资产。平台操作需要Playwright与真实Chrome的本机CDP登录态。

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -e '.[edge,publish,dev]'
.venv/bin/kw doctor
```

没有安装包时也能使用：

```bash
PYTHONPATH=src python3 -m kuaishou_workflow --help
```

[环境准备](docs/setup.md)说明字体、可选依赖与Chrome。不会下载Playwright Chromium，也不会自动登录。

## 制作一条视频

```bash
# 验证本条方案，不生成、不发布
kw run --story examples/logistics-demo.json --output-dir runs/demo --dry-run

# 实际制作、完整解码和抽帧，停在人工审核
kw run --story examples/logistics-demo.json --output-dir runs/demo

# 指定中文Edge声线
kw run --story examples/logistics-demo.json --output-dir runs/demo-xiaoxiao \
  --provider edge --voice zh-CN-XiaoxiaoNeural --edge-rate '+8%'
```

任务目录包括`video.mp4`、`video.png`、`video.srt`、`video.json`、`story.json`、`copy.md`、`job.json`和`qa/verification.json`。已有产物不会被覆盖，`run`不发布。新任务目录自动设为`0700`；若使用已有空目录，它也必须为`0700`，否则在写入前拒绝，不替用户修改目录权限。

`--size 270x480 --fps 4`可做小尺寸演练；正式成片默认1080×1920、30fps、H.264＋AAC。首帧即完整封面。技术QA与人工画面审查、试听和事实检查分开记录。

## 换配音

```bash
kw replace-voice --job-dir runs/demo --output-dir runs/demo-new-voice \
  --provider edge --voice zh-CN-XiaoxiaoNeural
```

保留分镜、原文和主题模块，按新音频实际句长重建字幕与时间轴。原片不覆盖、旧审批不继承。资产模式使用`--provider assets --assets <voice_assets.json>`；缺句、错句或无效音频就停止。

## 审核与发布

只有账号本人完成画面、实际试听、事实检查并明确授权本次发布后，才执行：

```bash
kw approve --job-dir runs/demo --user-confirmation '用户本次的明确确认' \
  --visual-checked --listened --facts-checked
kw publish --job-dir runs/demo
```

示例确认文本不是授权；助手不得自行把未完成检查设为通过。审批绑定所有产物、QA、文案和发布设置。修改任何内容都需重新核验和审核。

首版发布设置显式固定为：立即发布、所有人可见、AI生成声明、不展示同城、禁止下载、禁止同框。页面不能逐项写入并回读时停止。

发布前先持久化提交意图，再点击一次；超时、崩溃或审核中不能再次提交：

```bash
kw reconcile --job-dir runs/demo
kw status --job-dir runs/demo
```

只有唯一准确作品卡片状态为“已发布”才报告成功。登录、滑块、短信和人脸验证由用户本人或安全凭证工具处理；不破解、不导出cookie、不逆向平台签名。

## 数据复盘

```bash
kw snapshot --output runs/data/snapshot.json
kw report --snapshots runs/data/snapshot.json --age-hours 24
```

快照来自近期作品列表，不是全量数据；缺指标保留null。报告按发布年龄窗口选样本，排除冷启动或不同龄数据，保留样本数和限制，不承诺流量提升。

## 安装Hermes技能

```bash
.venv/bin/python scripts/install_skill.py
# 或显式选择一个Hermes home（不要误改其他profile）
.venv/bin/python scripts/install_skill.py --hermes-home "${HERMES_HOME:-$HOME/.hermes}"
```

安装器只复制已审查的`skills/kuaishou-workflow`，生成本机私有路径配置；已有同名技能默认拒绝覆盖。安装不安排cron、不登录、不发布。

技能可以使用包装器：

```bash
python3 skills/kuaishou-workflow/scripts/kw.py --repo "$PWD" run \
  --story examples/logistics-demo.json --output-dir runs/demo --dry-run
```

## 优化与维护

- [流程契约](docs/workflow-contract.md)：状态、产物与发布闸门。
- [分镜格式](docs/story-format.md)：主题、短句与来源登记。
- [渲染和配音](docs/rendering.md)：视觉模块、音频与跨平台边界。
- [发布适配器](docs/publishing.md)：单次提交、精确回读和人工身份闸门。
- [指标口径](docs/metrics.md)：缺失数据与同龄比较。
- [优化流程](docs/optimizing.md)：一变量实验、TDD、版本与PR。
- [GitHub上传交接](docs/github-handoff.md)：本人授权、私有仓库与远程读回。
- [本地验收范围](docs/validation.md)：哪些实际运行过，哪些仍未验证。
- [贡献说明](CONTRIBUTING.md)和[安全规则](SECURITY.md)。

```bash
python -m unittest discover -s tests -v
python -m ruff check src tests scripts
python -m build
```

GitHub Actions只运行离线测试和技术合成，不接触快手账号。真实网络TTS和实际发布不属于CI通过所证明的范围。

## GitHub与隐私

仓库默认私有；上传需要账号本人完成GitHub授权。只提交代码、技能、示例、测试和文档，`runs/`、成片、账号数据、Chrome profile、cookie、凭证和`*.local.json`都被排除。当前本地安装路径只存在私有运行配置中。

本机JSON审批是操作闸门，不是不可伪造的身份签名。有本机写权限的人可以改记录；敏感环境须另加操作系统权限与人工前台确认。

## 首版边界

已注册的主题是羽绒服和物流；新题材需要专属视觉模块及真实合成核验。快手DOM会变化，登录和身份验证可能阻塞发布。技能与脚本可随模型切换继续存在，但不保证任意模型的工具调度能力同等稳定。
