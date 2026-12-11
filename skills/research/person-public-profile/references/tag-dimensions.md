# 成报前人物画像打标（test.json）

供问答按字段过滤人物。工具：`xw_submit_tags(profile=...)` → 表 `xw_tag_person_profile`。

**顺序**：采集结束 → **先打标** → 再 `phase_done(report)` 并输出成报正文。禁止先出成报再打标（成报 `stop` 易导致 tag 被会话收尾跳过）。

## 规则

- **整份提交**：一次传入完整 `profile` 对象（缺省字段入库前补 `[]` / 空串）。
- **依据**：已采公开证据（及拟写入成报的事实）；打标阶段禁止新检索。
- **无依据**：数组填 `[]`；`social_links` 未认定账号填 `""`；禁止硬猜。
- **固定选项**：见下表「固定枚举」字段，取值必须落在选项内。

## 字段

### 一、基础人物属性

| 字段 | 类型 | 说明 |
|------|------|------|
| `status` | string[] | 固定：活跃、低活跃、不活跃、未知 |
| `country_region` | string[] | 公开资料明确的国家/地区；勿凭姓名推测 |
| `industry` | string[] | 行业，可多选 |
| `work_skills` | string[] | 工作技能，须有履历依据 |
| `education_experience` | string[] | 院校/专业/留学等 |
| `education_level` | string[] | 固定：高中及以下、大专、本科、硕士、博士、未知 |
| `age_generation` | string[] | 如 80后；不可凭照片推测 |

### 二、公开内容及社交特征

| 字段 | 类型 | 说明 |
|------|------|------|
| `public_expression` | string[] | 固定：积极正面、中立客观、批评性、未知 |
| `personality_traits` | string[] | 须有公开行为依据 |
| `social_interaction_style` | string[] | 如经常分享、主动互动、互动较少、未知 |
| `social_activity` | string[] | 固定：高、中、低、未知（近90天动态） |
| `interests` | string[] | 兴趣爱好 |

### 三、职业背景及商业资源

| 字段 | 类型 | 说明 |
|------|------|------|
| `career_background` | string[] | 创业者/高管/律师等 |
| `business_resources` | string[] | 本人公开创办/经营/参与管理的机构等 |
| `public_needs` | string[] | 公开需求及关注方向 |
| `business_intent` | string[] | 仅明确公开证据的合作意向 |
| `network_experience` | string[] | 公开合作/任职/校友等；禁止私人通讯录 |
| `social_professional_level` | string[] | 以公开职位为依据 |

### 四、社交平台

`social_links` 固定键（不可增删）：`instagram` / `facebook` / `linkedin` / `tiktok` / `youtube` / `x`。  
找到本人公开账号填完整 URL；否则 `""`。

### 五、调研证据

```json
"research_evidence": {
  "source_urls": ["https://..."],
  "last_verified": "2026-12-10",
  "confidence": "high"
}
```

`confidence`：`high` / `medium` / `low`。

## 调用示例

```json
{
  "profile": {
    "status": ["活跃"],
    "country_region": ["葡萄牙", "中国澳门"],
    "industry": ["法律"],
    "work_skills": ["法律服务"],
    "education_experience": [],
    "education_level": ["未知"],
    "age_generation": ["70后"],
    "public_expression": ["未知"],
    "personality_traits": [],
    "social_interaction_style": ["互动较少"],
    "social_activity": ["未知"],
    "interests": [],
    "career_background": ["专业人士", "律师"],
    "business_resources": [],
    "public_needs": [],
    "business_intent": ["暂无明确需求"],
    "network_experience": [],
    "social_professional_level": ["专业人士"],
    "social_links": {
      "instagram": "",
      "facebook": "",
      "linkedin": "",
      "tiktok": "",
      "youtube": "",
      "x": ""
    },
    "research_evidence": {
      "source_urls": ["https://jtm.com.mo/local/breves-1239/"],
      "last_verified": "2026-12-10",
      "confidence": "medium"
    }
  }
}
```
