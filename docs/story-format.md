# 分镜JSON

必填字段：`title`、`slug`、`caption`、`visuals_module`、`visual_theme`、`shots`。`slug`严格为1–80位ASCII字母、数字、下划线或短横线，以字母/数字开头；失败不自动修复。

主题白名单：

- `explain_visuals` / `down_jacket`：羽绒服。
- `logistics_visuals` / `logistics`：物流。
- `enso_visuals` / `enso_winter`：厄尔尼诺与寒潮，5镜。
- `sky_visuals` / `sky_colors`：蓝天与日落的散射过程，6镜。
- `straw_visuals` / `straw_refraction`：吸管与折射，6镜。

每镜包含`scene`、`headline`、非空短句数组`sentences`，可包含`eyebrow`、`sources`与`source_note`。不强制固定镜数，但至少两镜。末句保留“关注我不迷路”。`accent`、`eyebrow_color`与水印是可选视觉设置，不替代内容变化。

## 来源登记

`source_registry`是数组。每条记录包含：

- `id`：唯一正整数，供镜头`sources`引用。
- `title`、`url`、`retrieved_at`：原始来源标题、公开URL与检索时间。
- `evidence`：真实检索到的支持性正文。
- `quote`：逐字引文，必须出现在`evidence`里。

脚本验证结构、未登记引用和逐字引文，不独立确认来源真实、权威或旁白事实正确。检索、日期、统计对象及适用范围必须由作者核查。不得将凭证、签名或私人URL写进来源。

`examples/logistics-demo.json`只讲画面示意，不含时效新闻数字，也不需要外部事实引用。把它当作生成链路示例，不当成热点或账号运营结论。

## 新题材

新增专属模块、主题配对及场景注册表，增加非法主题、安全区、中文标签和局部动画测试；用真实主题模块合成小尺寸视频并抽帧核验后，才加入可用主题。不能让story任意指定Python导入路径。
