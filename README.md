# pollinations-image

Hermes Agent 技能：用 Pollinations Classic 免费接口免 key 出图，并裁掉右下角 `⬢ pollinations.ai` 水印。

安装到 Hermes：`$HERMES_HOME/skills/pollinations-image/`（本目录即技能本体，`SKILL.md` 是入口）。

## 内容

| 文件 | 作用 |
|---|---|
| `SKILL.md` | 技能主文档：两条路线（Classic 免费 / enter 付费）、402 限流诊断、插件自动裁剪补丁、水印裁剪与验收方法 |
| `scripts/dewatermark.py` | 按固定像素带裁水印；多尺度 NCC 模板匹配（0.70–1.50，阈值 0.75）精确定位，置信度不足时裁底部 `max(34px, 3% 高度)`，超 15% 拒绝；支持 `--keep-size` / `--pixels` / `--percent` / `--dry-run` |
| `scripts/verify_no_watermark.py` | 确定性验收：统计右下角底部 20 行的白字边缘跃迁，判断水印带是否已消失 |
| `assets/watermark_template.png` | 141×26 的水印字形模板，用于 NCC 匹配 |
| `references/plugin-autocrop-patch.md` | Hermes `pollinations` 插件的自动裁剪补丁源码与恢复方法 |

## 依赖与用法

`dewatermark.py` 需要 Pillow + numpy：

```sh
python3 -m pip install -i https://pypi.tuna.tsinghua.edu.cn/simple pillow numpy
python3 scripts/dewatermark.py IN.jpg [-o OUT.jpg] [--keep-size] [--dry-run]
python3 scripts/verify_no_watermark.py IN_clean.jpg
```

直接出图（免 key、无需登录）：

```sh
curl -L -o out.jpg "https://image.pollinations.ai/prompt/a%20red%20fox?width=768&height=768&model=sana&seed=42"
```

## 相关项目

- Node 版移植：[dsh-pollinations-image](https://github.com/Wind-LG/dsh-pollinations-image) —— DeepSeek Harness (DSH) 插件，用 `sharp` 实现同一套去水印算法，注册 `pollinations_draw_image` 工具。
