---
name: meihuayishu
description: Use this skill when the user asks for 梅花易数, 观梅数, 起卦, 报数起卦, 年月日时起卦, 字占, 物数占, 声音占, 外应方位占, or asks to interpret a 梅花易数 result. It provides a deterministic Python engine for trigram/hexagram calculation, body-use analysis, five-element relations, lunar calendar conversion, and concise LLM interpretation context.
---

# 梅花易数测算 Skill

## 何时使用
当用户请求梅花易数、观梅数、起卦、报数起卦、年月日时起卦、字占、物数占、声音占、外应方位占，或要求对某个梅花易数结果做解读时，使用本 skill。

本 skill 的核心原则：**确定性内容全部交给脚本，模型只做解释**。不要手算上下卦、动爻、互卦、变卦、体用、生克、旺衰、64 卦名称或爻位。必须先调用 `scripts/meihua_engine.py` 取得结构化结果，再基于输出解读。

## 能力边界
脚本负责：
- 周易卦数：乾一、兑二、离三、震四、巽五、坎六、艮七、坤八。
- 以八除取卦，整除取八；以六除取动爻，整除取六。
- 年月日时起卦、报数起卦、字占、一字左右笔画占、物数占、声音占、物卦方位占。
- 本卦、动爻、变卦、互卦。
- 体用判定：动卦为用，静卦为体。
- 五行生克、体用关系、互卦/变卦对体关系。
- 农历转换与时辰地支，支持 1900-2049 年。
- 从 `data/yijing64_clean.json` 中提取本卦、动爻、变卦摘要。
- 生成可直接给大模型解读的 `llm_context`。

模型负责：
- 把脚本输出转成自然语言。
- 结合用户问题语境做“理”的解释。
- 说明不确定性，不做绝对承诺。
- 在现实决策、健康、法律、财务等场景中保持审慎。

## 文件说明
- `scripts/meihua_engine.py`：确定性测算引擎。
- `scripts/solar_to_lunar.py`：公历转农历与干支。
- `data/yijing64_clean.json`：清洗好的 64 卦资料。
- `examples/sample_guamei.json`：观梅占同款年月日时起卦示例。

## 基本命令
所有命令都在 skill 根目录执行。

### 1. 年月日时起卦
用户给出农历年支、月、日、时支时：

```bash
python scripts/meihua_engine.py divine \
  --method time \
  --year-branch 辰 --month 12 --day 17 --hour-branch 申 \
  --question "用户问题" \
  --topic general \
  --format context
```

用户只给公历时间时，脚本会转换为农历：

```bash
python scripts/meihua_engine.py divine \
  --method time \
  --solar "2026-07-01 15:30" \
  --question "用户问题" \
  --topic career \
  --format json
```

未给时间时，脚本会使用当前时间和默认时区 `Asia/Singapore`。

### 2. 报数起卦
```bash
python scripts/meihua_engine.py divine \
  --method numbers \
  --numbers "12 34 5" \
  --question "用户问题" \
  --topic wealth \
  --format context
```

规则：
- 1 个数：按物数/声音占例，数字为上卦，数字加时数为下卦与动爻。
- 2 个数：第一数为上卦，第二数为下卦，两数相加取动爻。
- 3 个数：第一数为上卦，第二数为下卦，第三数取动爻。

### 3. 字占
```bash
python scripts/meihua_engine.py divine \
  --method text \
  --text "今日动静如何" \
  --topic general \
  --format context
```

四到十字若可判断平上去入，可传入 `--tone-seq`：

```bash
python scripts/meihua_engine.py divine \
  --method text \
  --text "今日动静如何" \
  --tone-seq "1,4,3,3,1,1" \
  --format json
```

### 4. 一字左右笔画占
```bash
python scripts/meihua_engine.py divine \
  --method stroke \
  --stroke-left 7 --stroke-right 8 \
  --question "用户问题" \
  --format context
```

### 5. 物数占 / 声音占
```bash
python scripts/meihua_engine.py divine \
  --method object \
  --object-count 2 \
  --hour-branch 申 \
  --question "用户问题" \
  --format context
```

```bash
python scripts/meihua_engine.py divine \
  --method sound \
  --sound-count 5 \
  --hour-branch 酉 \
  --question "用户问题" \
  --format context
```

### 6. 物卦方位占 / 后天端法
给出物数或物象数、方位、时支：

```bash
python scripts/meihua_engine.py divine \
  --method object \
  --object-count 1 \
  --direction 巽方 \
  --hour-branch 卯 \
  --question "用户问题" \
  --format context
```

## topic 参数
`--topic` 会控制本次上下文中注入的专项断法，避免大段规则浪费上下文。

支持：
- `general`：通用
- `career`：事业/工作/求名/考试
- `wealth`：求财/交易/投资
- `relationship`：感情/婚姻
- `health`：疾病/身体
- `travel`：出行/行人
- `lost_item`：失物

也支持常见中文别名，如：求财、工作、事业、感情、婚姻、疾病、出行、失物。

## 输出格式
`--format json`：完整结构化 JSON，适合程序消费。

`--format context`：只输出 `llm_context`，适合直接交给大模型解读。

`--format markdown`：人类可读报告，并包含 `llm_context`。

## 解读流程
拿到脚本输出后，按以下顺序解读：
1. 先给结论倾向，不说绝对。
2. 说明起卦链路：数字如何得上卦、下卦、动爻。
3. 说明本卦、动爻、变卦、互卦。
4. 说明体用：体代表谁/什么，用代表谁/什么。
5. 说明五行生克：用生体、体生用、体克用、用克体、比和。
6. 参考互卦为中间过程，变卦为后续趋势。
7. 使用本次相关类象做映射，不要加载或背诵全量类象。
8. 最后给建议和应期倾向；应期不明确时说明不确定。

## 禁止事项
- 不要跳过脚本直接手算。
- 不要把整部《梅花易数》或完整 64 卦资料塞入上下文。
- 不要把玄学结果说成确定事实。
- 不要替代医疗、法律、投资等专业建议。
