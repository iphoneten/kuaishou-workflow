# 执行与安全边界

统一CLI：doctor、run、verify、replace-voice、approve、publish、reconcile、status、snapshot、report。

只有publish会上传并提交作品。run和replace-voice只生成新任务；verify清除旧审批；status、reconcile、snapshot只读平台或本地状态。技术QA不自动声称人工看过或试听过。

平台只使用真实Chrome的loopback CDP与页面上传器，不导出cookie，不逆向签名，不破解验证码或人脸。记录提交意图后不能盲重试。准确唯一作品卡片“已发布”才是发布成功。

本机JSON审批只是本地操作闸门，不是不可伪造身份签名。有文件写权限的人能改本地记录；敏感环境须另加操作系统权限和人工前台确认。
