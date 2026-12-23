# 贡献与优化

这是一个可以独立运行的Python执行器和Hermes技能仓库。模型不是运行依赖；工具权限、TTS依赖、字体和Chrome登录态需要按实际环境准备。

修改前阅读`docs/workflow-contract.md`及`SECURITY.md`。使用一个小的RED→GREEN→REFACTOR循环，先证明目标缺陷或新增行为，再写最小实现。新主题要有专属视觉模块、自动化契约测试、真实小尺寸合成和抽帧审查。

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -e '.[edge,publish,dev]'
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m ruff check src tests
```

CI不登录、不上传、不发布，也不测试真实网络TTS。真实平台变更先做只读演练，发布需要单独授权。

每个PR说明：修改的接缝、RED测试、GREEN结果、真实核验范围、未检查项和兼容性。同步更新技能、文档、版本及CHANGELOG。不要提交账号快照、生成媒体、个人绝对路径或凭证。
