# 渲染与配音

## 模块边界

`registry.load_visuals(module_name, theme)`只从固定包内映射导入专属模块。展示用`APPROVED_VISUALS`不是任意Python导入许可。当前两组：`explain_visuals/down_jacket`、`logistics_visuals/logistics`。

`render.validate_story(story, supported_scenes)`保持旧分镜的接口语义、深复制输入；严格来源登记由外层`story.validate_definition`负责。新任务至少两镜，每镜非空标题、支持的场景和非空短句，末句保留“关注我不迷路”。

## 渲染接口

```python
from kuaishou_workflow.render import render_story

manifest = render_story(story, out, visuals=None, fps=30, size=(1080, 1920),
                        rate=230, voice='Tingting', synthesizer=None,
                        font_path=None, watermark='')
```

- 540×960原创插画流式编码，一次缩放到目标9:16尺寸，不积累整部视频帧。
- 标题和字幕先按真实中文字形测量；最多三行，固定字幕框`(18,730,522,840)`，CTA在`(130,684,410,720)`。无法放入安全区的内容在合成前拒绝，不裁字凑长度。
- 回调`synthesizer(text, path, voice=..., rate=...)`写真实逐句WAV。剪辑取实际PCM帧数/采样率，不相信回调估算时长。
- 每句重新校验1ch、16bit PCM、24000Hz、数据完整、有限非零信号；缺素材或静音不得让配乐掩盖，更不能换声线补齐。
- 输出MP4与同名PNG/SRT/JSON；`video/cover/subtitle/title/caption/story/timeline`锁定本条准确路径和文本。
- 清单还保存`published=False`、声线、provider、`voice_rate`、尺寸、峰值、字体及水印。发布状态以任务`job.json`为准，不修改渲染清单来继承旧审批。
- 拒绝覆盖视频或任何sidecar，包括悬空符号链接。媒体先写临时目录，编码成功后独占创建；失败不留下可被误当成成片的部分bundle。
- ffmpeg错误输出写文件防止管道堵塞；编码失败回收子进程并显示错误。临时目录用TMPDIR，缺省回退用户缓存。

## 配音provider

### Say

`SayNarration()(text, path, voice='Tingting', rate=230)`只在安装了say的macOS可用。先查真实已安装声线，再合成并转PCM；未知声线拒绝，不接受say静默回退成默认声音。`rate`是Say词/分钟，支持100–350。

### Edge

`EdgeNarration(rate='+8%')`使用可选`edge-tts`依赖，明确指定`zh-CN-XiaoxiaoNeural`等Neural声线。Edge语速是有符号百分比，不把Say的230误称为Edge实际语速。失败不自动改用Say；在线可用性必须实际核验。

同步适配器调用公开库的`Communicate(...).save_sync(...)`；异步调用方在线程中使用。生成真实MP3后同样转PCM并校验。配置和错误路径测试不等于线上TTS验收。

### 逐句资产

`AssetNarration(manifest_path)`按索引消费有序素材；重复文本可以有不同演绎，不按字符串字典覆盖。

```json
{
  "provider": "say",
  "voice": "Tingting",
  "voice_rate": 260,
  "assets": [
    {"text": "一件包裹。", "wav": "audio/000.wav"},
    {"text": "关注我不迷路。", "wav": "audio/001.wav"}
  ]
}
```

相对路径以manifest目录解释；旧绝对路径素材可只读使用，新清单优先相对路径。文本、voice必须逐字一致；缺句、耗尽、损坏、静音时停止，不消费失败索引，不回退。未登记语速时保留null，不冒称录音身份能从波形自动鉴定。

## 字体

`fonts.resolve_font`优先显式`font_path`，其次`KW_FONT_PATH`，再找macOS Hiragino或Linux Noto CJK。实际检查基础中文字形，缺失或损坏给出明确提示。字体作用域不修改全局环境；物流静态缓存按字体路径分开，避免换字体后仍复用旧标签。不把系统字体打包上传。

## 核验

```bash
python -m unittest discover -s tests -v
ffmpeg -v error -xerror -i <本条video.mp4> -f null -
```

QA用ffmpeg完整解码与framehash，不强制依赖ffprobe。技术检查和抽帧不代表完整试听、事实核查或平台审核；验收范围见`validation.md`。逐次TDD输出属于私有运行日志，不放入公开文档。
