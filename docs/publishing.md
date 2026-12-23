# 安全快手发布适配器

## 授权与运行边界

制作、上传 GitHub、发布快手是三种不同授权。上传本项目不代表可以上传视频或点击快手发布。本适配器的自动测试不执行真实上传；实际只读核验只访问登录态与 profile 近期作品。

`KuaishouClient(cdp='http://127.0.0.1:9222', timeout_s=180)` 使用 Playwright 同步 API，连接已存在的真实 Chrome。CDP 只允许显式端口的本机 HTTP 根地址：`127.0.0.1`、`localhost` 或 loopback IP（如 `[::1]`）；构造时拒绝远程地址、其他 scheme、用户信息、路径、query、fragment 和无效端口，且校验早于任何浏览器活动。它不启动浏览器、不创建 Chrome profile、不复制旧账号 state，不读取/保存 cookie、登录密码、短信验证码或签名。每次操作只新建自己的 page，结束后只关闭该 page，再停止 Playwright 连接；绝不调用用户浏览器的 `browser.close()`。`timeout_s` 必须是有限正数，表示每个页面操作的等待上限。

平台登录、身份验证、验证码或反爬闸门需要本人处理。可见滑块/验证码组件、安全提示、身份验证对话框或未知活跃大面积遮罩均按 `verification_required` fail closed；即使遮罩未盖住发布按钮也会停止。DOM 不确定、控件多匹配或遮罩拦截时停止；不移除验证遮罩、不强制点击、不猜凭证，也不重构页面的签名请求。

## 只读接口

```python
from kuaishou_workflow.kuaishou import KuaishouClient

client = KuaishouClient()
login = client.check_login()
# 仅在已确认登录后查询，标题必须为完整、准确的单行字符串。
result = client.status("作品的完整标题", caption="本条完整正文")
```

- `check_login() -> dict`：`logged_in`、`reason`、`challenge`、`checked_at`。理由为 `authenticated`、`needs_login`、`verification_required` 或 `unconfirmed`。没有登录表单操作或账号信息输出。
- `status(title, caption=None) -> dict`：恰好返回 `title`、`status`、`published`、`work_id`、`url`、`checked_at`。时间为带 `Z` 的 UTC ISO 时间；缺少标识或真实公开作品链接时返回 `None`，不根据作品 ID 拼造 URL。
- 作品来自未筛选内容管理页 `.video-item`。只匹配 `.video-item__detail__row__title` 的**第一行精确相等**，不做前缀、关键词或两字短词匹配。有正文时再核对完整正文，允许 contenteditable 导致的空段/换行差异，但不删除正文内部空格来凑匹配。
- `caption` 可只包含正文，也可包含以同一标题开头的完整发布文本；只包含正文时按 `title + '\n\n' + caption` 核对。标题和正文共用一个标题元素的情况也支持。
- 状态只从唯一准确作品卡片读取。`已发布 | 411播放` 会提取真实状态词，**只有状态精确等于 `已发布` 才有 `published=True`**。审核中返回真实 `审核中` 和 `False`。整个 body 或顶部筛选标签含有“已发布”不是证据。
- 找不到作品报 `WorkNotFoundError`；这只证明当前载入列表没有准确卡片，不证明全账号不存在。多匹配报 `AmbiguousWorkError`，状态/标识冲突报 `UnsafeStateError`。缺少可靠字符串 ID 时不把 JavaScript 已舍入的大整数当准确 ID。
- 新作品关键词索引可能滞后，因此不依赖站内搜索判成功，更不能因未找到就再次上传。

## 发布契约

`publish(video, title, caption, settings, before_submit) -> dict` 只应由审核通过的 `release.publish_job` 调用。它会返回一次独立准确作品回读的 `status`；上层还必须再调用 `status(title, caption=caption)`，以新的只读结果判定任务状态。

本版只接受以下六个字段，必须全部显式给出且类型和值一致：

```python
settings = {
    "visibility": "public",
    "publish_time": "now",
    "ai_generated": True,
    "allow_download": False,
    "allow_remix": False,
    "same_city": False,
}
```

安全边界如下：

1. 在浏览器操作前校验本地非空视频、准确单行标题、显式正文、六个设置及同步 `before_submit` 回调。不支持静默补默认设置。
2. 新 page 上通过真实上传按钮、`expect_file_chooser()` 和 `set_files()` 上传。只观察页面自行签名的上传完成响应，不发送自造 API、fetch、DataTransfer 或合成 change。
3. 响应回调只保留对象引用，主流程再读 JSON；要求平台真实 `upload/isolation/finish` 的 HTTP 200、整数 `result=1` 和 `fileId`。不记录 token、签名、请求头或原始响应。
4. 同时等待“重新上传”标记、无上传/处理中状态、唯一发布按钮 computed opacity 为 `1`。不单凭按钮提前变亮就提交。
5. 写正文并回读；设置“所有人可见”“立即发布”，显式关闭下载/同框/同城；用作者声明的真正 combobox 选择“内容为AI生成”，逐项回读。发布页已有上传素材/草稿时禁止覆盖。
6. 滚动后再次核验登录/人工验证闸、正文、所有设置和就绪状态，并用 hit-test 确认发布按钮没有被遮挡。
7. **真实鼠标点击前调用 `before_submit()` 一次**，由上层锁定任务、再次核验审批绑定并原子写入提交意图。异常、显式 `False` 或 awaitable 会停止；不得用异步回调替代同步审批锁。随后只进行一次 `page.mouse.click()`。
8. 独立新 page 回读准确作品，不把提交响应或跳页当发布成功。不确定时不自动重试上传或点击。

实例内会记住已经尝试上传的同一文件/标题/正文并拒绝再次上传；这不是跨进程防重复机制。跨进程锁、人工审批、原文件哈希及 `submit-intent.json` 由 `release` 层负责。**任何上传/提交异常都应使上层进入 `uncertain`，唯一安全恢复动作是 `reconcile_job`/`status` 只读回查。**

`SubmissionUncertainError` 表示真实点击已尝试、或点击后准确作品仍未确认。它不表示失败，也不允许重发。页面/连接异常会脱敏，不输出可能含签名的 Playwright 原始错误。

## 可重复核验

```bash
TMPDIR="${TMPDIR:-$HOME/.cache/kuaishou-workflow}" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  python3 -m unittest discover -s tests -p 'test_kuaishou*.py' -v

# 必须显式 opt-in；只读登录/profile，不访问发布页。
TMPDIR="${TMPDIR:-$HOME/.cache/kuaishou-workflow}" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src \
  python3 tests/test_kuaishou_smoke.py --live-read-only --timeout 30
```

单元测试使用 DOM 结果 seam、Node 小型 DOM seam 和本地文件 fixture；不会连接真实 Chrome 或发布。只读 smoke 保存 `runs/platform-smoke/check-login.json`、`snapshot.json`、`report.json`、`summary.json`，目录权限 `0700`、文件 `0600`，并验证原有标签未关闭、没有遗留自己的标签、Chrome 仍可连接。`runs/` 必须保持 Git 忽略，不提交账号数据。

当前适配器的真实上传/发布尚未在本项目执行；历史脚本验证只能提供接口参考，不代表本项目已获得发布授权或通过真实发布验收。

当前只读复测还存在保守误报：已知加载层的父级`body`类名在转换期间可能消失，严格结构白名单会提前返回`verification_required`。自然等待该层消失后可读到已登录，但默认接口还未稳定等待到此状态。此问题不通过移除遮罩或强制点击解决；在后续回归修复和真实只读复测完成前，不把本版平台腿标为验收通过。
