---
name: swatch-wipe-look
description: >-
  将单张人像或穿搭照片制作成 1080×1920 60fps 抖音爆款「Pantone 色卡扫屏染色变装」动态视频（MP4）。
  采用满画幅高级杂志风：一条实体 Pantone 色卡幕布（带色彩条、色号与扫屏光刃）自上而下横扫全屏，
  实时呈现极具解压感的 Before/After 分屏“刷染”变装（服装色彩 + 妆容唇色 + 环境光调同步联动），
  左上角定格实体色票，底部同步点亮彩色色块指示槽。结合 Agent 生图模型（锁脸全色系重绘）与可选生视频模型
  （I2V 活体微动），由内置 60fps 排版脚本直出成片与质检图。
  当用户想要制作“色卡变装 / Pantone 色卡扫屏 / 四季色彩测试 / 口红美妆试色 / 同款多色穿搭”视频时触发本 Skill。
license: "MIT"
---

# Swatch Wipe Look（Pantone 色卡扫屏染色变装）

**工作流本质：** Agent 用 Prompt 并发调用**生图/改图模型**产出严格像素对齐的多色系氛围大片（可选叠加 **I2V 生视频**活体微动），再调用包内独立排版脚本 [`scripts/render.py`](./scripts/render.py) 渲染 60fps Pantone 色卡拉帘实时分屏染色成片。

## 适用场景与核心卖点

- **极强解压分屏（Live Split-Screen Wipe）**：色卡幕布扫过人物身体的瞬间，上方已变成新色系、下方仍是上一套色系，比普通硬切高级 10 倍。
- **天然适配四大商业赛道**：四季个人色彩测试（春/夏/秋/冬型人）、同款多色服装测评、口红/腮红美妆试色、家居/美甲色卡对比。
- **像素对齐硬保障**：内置有界相位相关自动纠偏（`align: "auto"`），确保分屏扫线滑过脸部与衣领时严丝合缝零错位。

---

## 执行前硬约束

1. **必须有真实用户底图**：严禁无底图空跑；未收到照片时先请用户上传。
2. **必须像素级锁死构图与版型**：分屏拉帘扫屏对人脸和衣领偏移极为敏感，改图 Prompt 必须强调只换色系与妆容氛围光调，严禁改变站姿或裁切缩放。
3. **色卡 HEX 值与画面主色一致**：`manifest.json` 中每步的 `color`（HEX）务必贴合该图实际的服装/妆容主色调，扫屏视觉才高度统一。
4. **交付前必查 `qa_contact_sheet.jpg`**：重点检查 `WIPE SPLIT` 分屏帧的上下接缝对齐与色卡文字完整无裁切。

---

## 标准 5 步执行流

### Step 1：审图与规划 4–5 组色卡配方
从 [`references/prompts.md`](./references/prompts.md) 选择对应赛道色卡（默认高级穿搭 5 色：`抹茶绿` / `树莓红` / `冰川蓝` / `香芋紫` / `摩卡棕`，或按用户指定色系定制）。

### Step 2：并发调用生图 / 改图模型生成锁脸色系变体
以用户原图为统一参考输入，并发调用生图模型生成 4–5 张与原图同比例（推荐 `3:4` 或 `9:16`）的色系氛围大片，保存至 `variants/01.jpg`..`05.jpg`。

### Step 3：可选调用生视频模型（I2V 杂志呼吸微动）
若当前 Agent 挂载了生视频模型（Seedance / Kling / Wan / Vidu / Veo）：
- **推荐档位（Tier 1 压轴微动）**：对最后 1 个压轴色系调用 1 次 I2V（3–4s），生成微风拂发与面料光影呼吸流动 `variants/finale.mp4`，填入最后一步 `"video"` 字段。
- **旗舰档位（Tier 2 全活体）**：为每个色系并发生成 2–3s 固定机位微动片段；扫屏结束瞬间自动无缝切入活体画面。
- **无生视频工具（Tier 3）**：跳过本步。

### Step 4：写 `manifest.json` 并一键渲染 60fps MP4

```json
{
  "base": "portrait_base.jpg",
  "beat_sec": 2.10,
  "hold_outro_sec": 2.8,
  "fps": 60,
  "align": "auto",
  "audio": "sfx-only",
  "steps": [
    {"label": "抹茶绿", "code": "MATCHA · 16-0228",   "color": "#7A9B68", "image": "variants/01.jpg"},
    {"label": "树莓红", "code": "BERRY · 18-1754",    "color": "#B82948", "image": "variants/02.jpg"},
    {"label": "香芋紫", "code": "LAVENDER · 16-3815", "color": "#9E82C6", "image": "variants/03.jpg"},
    {"label": "摩卡棕", "code": "MOCHA · 19-1118",    "color": "#6E4735", "image": "variants/04.jpg", "video": "variants/finale.mp4"}
  ]
}
```

运行独立渲染脚本：
```bash
python ".agents/skills/swatch-wipe-look/scripts/render.py" \
  --manifest "output_dir/manifest.json" \
  --out "output_dir"
```
- `audio` 默认 `"sfx-only"`（仅保留 Pantone 色卡横扫风声与定格清脆提示音，不含背景音乐，方便在抖音/剪映中自由配乐）；如确需混入自带音乐，可传入本地 `.mp3`/`.wav`/`.m4a` 路径，设为 `"mute"` 则完全静音。

### Step 5：质检交付
打开 `qa_contact_sheet.jpg` 确认分屏扫描线整齐、Pantone 色票清晰、底部色块槽正常点亮，交付 `output.mp4`、`cover.jpg` 及评论区色彩测试文案。
