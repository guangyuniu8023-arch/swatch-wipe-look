# swatch-wipe-look

将单张人像或穿搭照片制作成 **1080×1920 · 60fps** 抖音爆款**「Pantone 色卡扫屏染色变装」**竖屏视频（MP4）的 Agent Skill。

## 效果特点
- **实时 Before/After 拉帘分屏染色**：满画幅高级杂志构图，一条实体 Pantone 色卡幕布（含色条、中英色号与光刃扫描线）自上而下横扫全屏，实时刷染服装色彩、妆容唇色与环境氛围光调。
- **完整视觉反馈**：左上角定格实体 Pantone 色票，底部同步点亮彩色色块指示槽。
- **纯动效交互音轨（无背景音乐）**：默认仅保留色卡横扫风声与定格提示音，方便在抖音 / 剪映中自由配热门 BGM。
- **锁脸对齐 + 可选 I2V 活体微动**：内置有界相位相关防偏移对齐，并支持扫屏结束后无缝切入 AI 生视频微动态。

## 目录结构
- [`SKILL.md`](./SKILL.md) — Agent 完整执行协议与质检门禁
- [`references/prompts.md`](./references/prompts.md) — 穿搭五色 / 四季色彩诊断 / 美妆试色 Prompt 预设
- [`scripts/render.py`](./scripts/render.py) — 独立 1080×1920 60fps 合成与质检脚本
- [`requirements.txt`](./requirements.txt) — Python 依赖

## 快速运行
```bash
pip install -r requirements.txt
python scripts/render.py --manifest path/to/manifest.json --out path/to/out
```
输出 `output.mp4`（H.264 `yuv420p` + AAC 纯动效音轨）、`qa_contact_sheet.jpg` 与 `cover.jpg`。
