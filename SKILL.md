---
name: swatch-wipe-look
description: >-
  将单张人像或穿搭照片制作成 1080×1920 60fps 抖音爆款「Pantone 色卡扫屏染色变装」动态视频（MP4）。
  采用满画幅高级杂志风：一条实体 Pantone 色卡幕布（带色彩条、色号与扫屏光刃）自上而下横扫全屏，
  实时呈现极具解压感的 Before/After 分屏“刷染”变装（服装色彩 + 妆容唇色 + 环境光调同步联动），
  左上角定格实体色票，底部同步点亮彩色色块指示槽。要求 Agent 先一次性输出全部 4 条独立 Prompt 再单轮批量出齐 4 张不同色系图
  （1 条 Prompt 严格出 1 张，绝不对单个颜色生成 4 张重复图），可选接 I2V 活体微动，由内置 60fps 排版脚本直出纯动效音轨（无 BGM）成片与质检图。
  当用户想要制作“色卡变装 / Pantone 色卡扫屏 / 四季色彩测试 / 口红美妆试色 / 同款多色穿搭”视频时触发本 Skill。
license: "MIT"
---

# Swatch Wipe Look（Pantone 色卡扫屏染色变装）

**工作流本质：** Agent 先一次性规划并输出全部 **4 条完整独立色系 Prompt**，再单轮批量调用**生图/改图模型**出齐 4 张像素对齐的不同色系氛围大片（可选叠加 **I2V 生视频**活体微动），最后运行包内独立排版脚本 [`scripts/render.py`](./scripts/render.py) 输出 60fps Pantone 色卡拉帘实时分屏染色成片。

---

## 执行前硬约束（CRITICAL — 严格遵守！）

1. **必须有真实用户底图**：严禁无底图空跑；未收到照片时先请用户上传。
2. **先一次性输出全部 4 条独立 Prompt，再单轮批量出齐 4 张不同色系图（严禁单色出 4 张重复候选 / 严禁分多轮中断！）**：
   - 在发起任何生图调用前，必须**一次性把全部 4 个色系的完整独立 Prompt（Prompt 1 ~ Prompt 4）全部写齐输出**，绝不能只写第 1 个颜色就急着调生图。
   - **严格 1 个色系 = 1 张图，共出 4 张不同色系（绝不对同一个颜色生成 4 张候选图！）**：
     - 若生图工具支持并发多调用或 `prompts[]` 数组传参：在同一轮一次性提交全部 4 条不同 Prompt，且每条显式指定 **`n = 1` / `count = 1`（单张输出）**；
     - 若生图工具单次强制/默认输出 4 张组图（如端内 Seedream 组图模式）且每轮仅允许发 1 次调用：绝不要只传入 1 个颜色让它重复出 4 张！必须将 4 条不同色系 Prompt 组织为清晰的**「4 张互不相同组图指令（图1=抹茶绿；图2=树莓红；图3=冰川蓝；图4=摩卡棕，4张分别对应4种不同颜色，严禁重复同一色系）」**一次性生成 4 张不同图。
   - **禁止生完第 1 个颜色就停下来问用户“是否继续生成剩余颜色”**；拿到全部 4 张不同色系图后立即自动合成 MP4。
3. **像素级锁死构图与版型**：分屏拉帘扫屏对人脸和衣领偏移极为敏感，每条 Prompt 必须锁定原图站姿与构图，且 `manifest.json` 中每步 `color`（HEX）需贴合画面主色。
4. **交付前必查 `qa_contact_sheet.jpg`**：重点检查 `WIPE SPLIT` 分屏帧的上下接缝对齐与色卡文字完整无裁切。

---

## 标准 5 步执行流

### Step 1：审图定 4 色配方 + 一次性输出全部 4 条完整 Prompt
从 [`references/prompts.md`](./references/prompts.md) 选择对应赛道 4 色卡（默认：`抹茶绿` / `树莓红` / `冰川蓝` / `摩卡棕`，或按用户指定色系定制），**先一次性完整输出 Prompt 1 ~ Prompt 4**。

### Step 2：单轮批量调用生图模型一次出齐 4 张不同色系图
按「执行前硬约束第 2 条」单轮批量出齐 4 张同比例（`3:4` 或 `9:16`）且互不相同的色系大片，保存至 `variants/01.jpg`..`04.jpg`。

### Step 3：可选调用生视频模型（I2V 杂志呼吸微动）
若当前 Agent 挂载了生视频模型（Seedance / Kling / Wan / Vidu / Veo）：
- **Tier 1（压轴微动）**：对最后 1 个压轴色系调用 1 次 I2V（3–4s），生成微风拂发与面料光影呼吸流动 `variants/finale.mp4`，填入最后一步 `"video"` 字段。
- **Tier 3（无生视频工具）**：跳过本步。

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
    {"label": "冰川蓝", "code": "GLACIER · 14-4214",  "color": "#5A93D1", "image": "variants/03.jpg"},
    {"label": "摩卡棕", "code": "MOCHA · 19-1118",    "color": "#6E4735", "image": "variants/04.jpg"}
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
打开 `qa_contact_sheet.jpg` 确认分屏扫描线整齐、Pantone 色票清晰、底部 4 颗色块槽正常点亮，交付 `output.mp4`、`cover.jpg` 及评论区色彩测试文案。
