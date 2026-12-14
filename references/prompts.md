# Swatch Wipe Look · Pantone 色卡配方与 Prompt 手册（默认 4 图单轮批量出齐）

> **批量出图格式要求**：调用生图模型前，必须先一次性完整输出全部 4 条独立色系 Prompt（图1~图4），随后单轮批量出齐 4 张不同颜色图（**1 条 Prompt 严格只出 1 张，绝不对单个颜色重复出 4 张**）。若使用单次固定出 4 张的组图模型（如 Seedream 5.0 组图），须把 4 种不同色系写入同一组图指令（图1=抹茶绿；图2=树莓红；图3=冰川蓝；图4=摩卡棕），严禁重复输出同一色系。

## 1. 推荐 4 色组合预设（单轮一次批量出 4 图）

### 预设 A：高质感穿搭四色测评（通用默认）
| label | code | color | 视觉重绘描述 `{COLOR_SPEC}` |
| :--- | :--- | :--- | :--- |
| `抹茶绿` | `MATCHA · 16-0228` | `#7A9B68` | cozy sage matcha-green knit crewneck sweater, fresh peach-nude natural makeup, subtle crisp botanical-green ambient lighting |
| `树莓红` | `BERRY · 18-1754` | `#B82948` | rich vibrant raspberry-berry red knit cashmere sweater, flattering translucent berry-rose lip tint, warm romantic crimson ambient glow |
| `冰川蓝` | `GLACIER · 14-4214` | `#5A93D1` | soft powdery glacier-blue knit mohair sweater, luminous cool twilight tones brightening the complexion |
| `摩卡棕` | `MOCHA · 19-1118` | `#6E4735` | luxurious deep espresso-mocha brown fine cashmere sweater, chic Maillard warm-cinnamon lip tone, golden-amber film color grading |
*(可选替换色：`香芋紫` `LAVENDER · 16-3815` `#9E82C6` / `曜石黑` `OBSIDIAN · 19-4005` `#24272F`)*

### 预设 B：四季个人色彩诊断（4 色）
- `春季暖亮` (`SPRING · 14-1045`, `#F2A65A`)：奶油杏橘色上衣 + 暖蜜桃元气妆 + 明媚暖阳感
- `夏季柔冷` (`SUMMER · 14-3912`, `#A8B9D8`)：雾霾柔雾蓝上衣 + 玫瑰豆沙冷粉唇 + 清冷柔光感
- `秋季美拉德` (`AUTUMN · 18-1340`, `#9C5233`)：焦糖南瓜琥珀棕上衣 + 肉桂红棕妆 + 复古胶片暖调
- `冬季高冷` (`WINTER · 19-4052`, `#1F3A70`)：克莱因深宝蓝上衣 + 气场冷调正红唇 + 锐利高级冷光

### 预设 C：美妆/口红试色（特写人像适用）
- `白桃乌龙` (`PEACH · 15-1520`, `#E4958A`) / `焦糖红茶` (`CHAI · 18-1441`, `#9E3E33`) / `冰透莓果` (`PLUM · 19-2025`, `#8E294D`) / `复古正红` (`ROUGE · 19-1664`, `#B31B2C`)

---

## 2. 锁脸像素对齐改图 Prompt（并发调用）

- **ZH：**
  `基于参考原图，进行高级 Pantone 同色系氛围换色重绘：将人物上衣/妆容主色替换为【{COLOR_SPEC}】，并温和统一整体画面的氛围色温与环境反光。100% 绝对锁死人物原本的真实五官、微笑表情、发型、姿势动作、服装剪裁轮廓、机位构图与背景布局严丝合缝不变，确保上下分屏扫过时零像素位移。无文字、无水印。`
- **EN：**
  `Perform a Pantone Color-System editorial restyle on the reference photo in {COLOR_SPEC}. Strictly lock 100% of the subject's exact real face, smile, hair, leaning pose, garment silhouette, camera framing, and background layout pixel-for-pixel so a vertical split-screen wipe aligns with zero shift. Zero text, zero watermark.`

---

## 3. 可选生视频 Prompt（I2V 杂志微动）

- `严格从输入图片首帧无缝启动，固定时尚杂志机位不切镜。人物保持真实五官完全不变，微风极轻微地拂动几缕发丝，针织面料光泽与环境色温随呼吸细腻流转，眼神自然温柔看向镜头。`

---

## 4. 爆款发布文案与评论钩子

- `给点颜色瞧瞧🎨 一张照片实测 4 个 Pantone 色卡，评论区帮我诊断我到底是冷皮还是暖皮，最显白的是第几个颜色？#色卡变装 #个人色彩测试 #穿搭色系`
