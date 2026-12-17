# swatch-wipe-look

将单张人像或穿搭照片制作成 **1080×1920 · 60fps** 抖音爆款**「Pantone 色卡扫屏染色变装」**竖屏视频（MP4）的 Agent Skill。

## 效果特点
- **实时 Before/After 拉帘分屏染色**：满画幅高级杂志构图，一条实体 Pantone 色卡幕布（含色条、中英色号与光刃扫描线）自上而下横扫全屏，实时刷染服装色彩、妆容唇色与环境氛围光调。
- **单轮一次出齐 4 张不同色系图**：内置「先一次性输出 4 条独立 Prompt → 并发 `n=1` / Seedream 4 图不同组图 / 2×2 `grid_sheet` 自动切分」三重防呆协议，彻底杜绝单色重复出 4 张。
- **纯 Pillow + NumPy + FFmpeg（零 OpenCV）**：内置纯 NumPy 二维 FFT 相位相关自动防抖对齐，100% 兼容端内沙箱单命令 `--config-json` 执行与本地 `--manifest` 调试。
- **纯动效音轨（无背景音乐）**：默认 `audio: "sfx-only"`，仅保留色卡横扫风声与定格清脆提示音，方便导入抖音 / 剪映自由配热门 BGM。

## 目录结构
- [`SKILL.md`](./SKILL.md) — Agent 完整执行协议、端内沙箱契约与交付门禁
- [`references/prompts.md`](./references/prompts.md) — 穿搭四色 / 四季色彩诊断 / 美妆试色 Prompt 模板（含并发单图、4 图不同组图与 2×2 兜底模板）
- [`scripts/render.py`](./scripts/render.py) — 纯 Pillow+NumPy+FFmpeg 1080×1920 60fps 独立渲染脚本
- [`requirements.txt`](./requirements.txt) — Python 依赖（无 OpenCV）

## 快速运行
```bash
# 单命令 inline JSON 模式（端内沙箱推荐，无需临时文件）
python3 scripts/render.py --out path/to/out --config-json '{"base":"base.jpg","steps":[{"label":"抹茶绿","code":"MATCHA · 16-0228","color":"#7A9B68","image":"01.jpg"},{"label":"树莓红","code":"BERRY · 18-1754","color":"#B82948","image":"02.jpg"},{"label":"冰川蓝","code":"GLACIER · 14-4214","color":"#5A93D1","image":"03.jpg"},{"label":"摩卡棕","code":"MOCHA · 19-1118","color":"#6E4735","image":"04.jpg"}]}'

# 本地 manifest 文件模式
python3 scripts/render.py --manifest path/to/manifest.json --out path/to/out
```
输出严格隔离：`outputs/final.mp4`（唯一可发布成片，H.264 `yuv420p` + AAC 纯动效音轨）、`work/qa_contact_sheet.jpg` 与 `work/cover.jpg`。
