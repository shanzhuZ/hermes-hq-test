# 成报前人物画像打标（test.json）

供问答按字段过滤人物。工具：`xw_submit_tags(profile=...)` → 表 `xw_tag_person_profile`。

**顺序**：采集结束 → **先打标** → 再 `phase_done(report)` 并输出成报正文。禁止先出成报再打标（成报 `stop` 易导致 tag 被会话收尾跳过）。

## 规则

- **整份提交**：一次传入完整 `profile` 对象（缺省字段入库前补 `[]` / 空对象）。
- **`person_name` 必填**：调研目标主名称（如 `Jensen Huang` / `黄仁勋`），用于任务列表短标题与成报附属画像。
- **依据**：已采公开证据（及拟写入成报的事实）；打标阶段禁止新检索。
- **无依据**：数组填 `[]`；`social_links` 未认定账号填 `{"url":"","source_urls":[],"note":"","confidence":""}`；禁止硬猜。
- **有取值必须带佐证**：数组每条是对象，须含 `value` + 合格佐证。空数组 `[]` 不需要佐证。
- **固定选项**：见下表「固定枚举」字段，`value` 必须落在选项内。
- **佐证质量（强制）**：
  - 有链接时：`note` 至少约 40 字，须写清「链接里看到了什么」（可含原文短摘），禁止只写「发文多次强调产品」。
  - 无链接时：`note` 至少约 80 字，写明出处、时间、原文要点。
  - **行为/表达类**（`status` / `public_expression` / `personality_traits` / `social_interaction_style` / `social_activity` / `interests` / `public_needs` / `business_intent`）：`source_urls` 须至少 **2 条具体内容链**（帖文/报道 permalink），**不能只贴主页**（如 `https://x.com/handle`）；`note` 至少约 60 字并与这些链接对应。
  - `未知` / `暂无明确需求`：允许较短说明，可不凑内容链。

## 取值条目形状（TaggedValue）

```json
{
  "value": "产品导向",
  "source_urls": [
    "https://x.com/sundarpichai/status/2125311868168515603",
    "https://x.com/sundarpichai/status/2122741728247738688",
    "https://x.com/sundarpichai/status/2123529356089946543"
  ],
  "note": "三条帖均围绕产品发布与用户效率：强调 Neon/API 用量、Gemini Tasks 免费扩量、量子/上下文等技术落地，而非个人生活向内容。",
  "confidence": "medium"
}
```

| 键 | 必填 | 说明 |
|----|------|------|
| `value` | 是 | 标签取值 |
| `source_urls` | 行为类至少 2 条内容链；其它可 1+ 或改用长 note | 优先 permalink，勿只填主页 |
| `note` | 几乎总是需要 | 具体依据说明/原文摘录，禁止几个字空话 |
| `confidence` | 否 | `high` / `medium` / `low` |

**反例（会拒）**：

```json
{
  "value": "产品导向",
  "source_urls": ["https://x.com/sundarpichai"],
  "note": "发文多次强调产品与用户体验"
}
```

**禁止**再传纯字符串数组，例如 `"industry": ["互联网"]` 会被拒绝。

## 字段

### 一、基础人物属性

| 字段 | 类型 | 说明 |
|------|------|------|
| `status` | TaggedValue[] | 固定：活跃、低活跃、不活跃、未知 |
| `country_region` | TaggedValue[] | 公开资料明确的国家/地区；勿凭姓名推测 |
| `industry` | TaggedValue[] | 行业，可多选 |
| `work_skills` | TaggedValue[] | 工作技能，须有履历依据 |
| `education_experience` | TaggedValue[] | 院校/专业/留学等 |
| `education_level` | TaggedValue[] | 固定：高中及以下、大专、本科、硕士、博士、未知 |
| `age_generation` | TaggedValue[] | 如 80后；不可凭照片推测 |

### 二、公开内容及社交特征

| 字段 | 类型 | 说明 |
|------|------|------|
| `public_expression` | TaggedValue[] | 固定：积极正面、中立客观、批评性、未知 |
| `personality_traits` | TaggedValue[] | 须有公开行为依据 |
| `social_interaction_style` | TaggedValue[] | 如经常分享、主动互动、互动较少、未知 |
| `social_activity` | TaggedValue[] | 固定：高、中、低、未知（近90天动态） |
| `interests` | TaggedValue[] | 兴趣爱好 |

### 三、职业背景及商业资源

| 字段 | 类型 | 说明 |
|------|------|------|
| `career_background` | TaggedValue[] | 创业者/高管/律师等 |
| `business_resources` | TaggedValue[] | 本人公开创办/经营/参与管理的机构等 |
| `public_needs` | TaggedValue[] | 公开需求及关注方向 |
| `business_intent` | TaggedValue[] | 仅明确公开证据的合作意向 |
| `network_experience` | TaggedValue[] | 公开合作/任职/校友等；禁止私人通讯录 |
| `social_professional_level` | TaggedValue[] | 以公开职位为依据 |

### 四、社交平台

`social_links` 固定键（不可增删）：`instagram` / `facebook` / `linkedin` / `tiktok` / `youtube` / `x`。

每键形状：

```json
{
  "url": "https://x.com/handle",
  "source_urls": ["https://x.com/handle"],
  "note": "主账号认定",
  "confidence": "high"
}
```

- 未认定：`{"url":"","source_urls":[],"note":"","confidence":""}`
- **有 `url` 时**须提供 `source_urls` 或 `note`；禁止只传 URL 字符串。

### 五、调研总览（整份）

```json
"research_evidence": {
  "source_urls": ["https://..."],
  "last_verified": "2026-12-11",
  "confidence": "high"
}
```

`confidence`：`high` / `medium` / `low`。字段级佐证以各 TaggedValue 为准；本对象为整份可信度总览。

## 调用示例

```json
{
  "profile": {
    "person_name": "示例人物",
    "status": [
      {
        "value": "活跃",
        "source_urls": ["https://x.com/example"],
        "note": "近90天持续发帖",
        "confidence": "high"
      }
    ],
    "country_region": [
      {
        "value": "葡萄牙",
        "source_urls": ["https://jtm.com.mo/local/breves-1239/"],
        "confidence": "medium"
      }
    ],
    "industry": [
      {
        "value": "法律",
        "source_urls": ["https://jtm.com.mo/local/breves-1239/"],
        "note": "公开报道称其为律师"
      }
    ],
    "work_skills": [
      {
        "value": "法律服务",
        "source_urls": ["https://jtm.com.mo/local/breves-1239/"]
      }
    ],
    "education_experience": [],
    "education_level": [
      {"value": "未知", "note": "公开资料未见学历", "source_urls": []}
    ],
    "age_generation": [
      {"value": "70后", "note": "公开报道出生年代", "source_urls": ["https://example.com/bio"]}
    ],
    "public_expression": [
      {"value": "未知", "note": "未见对华表态", "source_urls": []}
    ],
    "personality_traits": [],
    "social_interaction_style": [
      {"value": "互动较少", "note": "公开账号互动稀少", "source_urls": []}
    ],
    "social_activity": [
      {"value": "未知", "note": "未见近90天动态样本", "source_urls": []}
    ],
    "interests": [],
    "career_background": [
      {"value": "专业人士", "source_urls": ["https://jtm.com.mo/local/breves-1239/"]},
      {"value": "律师", "source_urls": ["https://jtm.com.mo/local/breves-1239/"]}
    ],
    "business_resources": [],
    "public_needs": [],
    "business_intent": [
      {"value": "暂无明确需求", "note": "未见公开合作意向表述", "source_urls": []}
    ],
    "network_experience": [],
    "social_professional_level": [
      {"value": "专业人士", "source_urls": ["https://jtm.com.mo/local/breves-1239/"]}
    ],
    "social_links": {
      "instagram": {"url": "", "source_urls": [], "note": "", "confidence": ""},
      "facebook": {"url": "", "source_urls": [], "note": "", "confidence": ""},
      "linkedin": {"url": "", "source_urls": [], "note": "", "confidence": ""},
      "tiktok": {"url": "", "source_urls": [], "note": "", "confidence": ""},
      "youtube": {"url": "", "source_urls": [], "note": "", "confidence": ""},
      "x": {"url": "", "source_urls": [], "note": "", "confidence": ""}
    },
    "research_evidence": {
      "source_urls": ["https://jtm.com.mo/local/breves-1239/"],
      "last_verified": "2026-12-11",
      "confidence": "medium"
    }
  }
}
```
