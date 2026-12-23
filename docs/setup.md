# 快速上手前置检查

- Python 3.9或更高；推荐3.11。
- `ffmpeg`在PATH，包含libx264与AAC。核验器直接用ffmpeg完成完整解码，不强制另装ffprobe。
- 中文字体：macOS优先Hiragino Sans GB；Linux安装Noto Sans CJK。`KW_FONT_PATH`可明确指定字体文件。
- `say`配音只在macOS可用；Edge需要可选依赖和网络；音频资产provider可以离线使用。
- 发布需要可选Playwright、真实Chrome和本机loopback CDP；不需要下载Playwright内置Chromium。
- 所有登录由用户本人处理，项目不保存验证码或导出cookie。

## 安装

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --upgrade pip setuptools wheel
.venv/bin/python -m pip install -e '.[edge,publish,dev]'
.venv/bin/kw doctor
```

若已有完整依赖，可以用`PYTHONPATH=src python3 -m kuaishou_workflow`直接运行，不依赖某个模型的Python解释器路径。

## 真Chrome

只使用专属profile，不能把调试端口暴露到公网。下面是macOS启动范例，命令不会替你登录：

```bash
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --remote-debugging-port=9222 --remote-debugging-address=127.0.0.1 \
  --user-data-dir="$HOME/.local/share/kuaishou-workflow/chrome" \
  --no-first-run --no-default-browser-check --window-size=1280,900
```

已有CDP实例时优先复用，不重复启动、关闭用户浏览器或复制旧cookie。`kw status --check-login`只读探测，不能推断永久有效期。是否失效以当前页面为准，不把Chrome进程退出等同于登录失效。
