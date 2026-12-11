# Crustdata 领英简历（linkedin_resume）取证工作流

用于人物核查/person-public-profile 场景中，经已认定的本人领英 URL 获取结构化履历（经历、教育、技能）并入库 ES。

## 前置条件

- 已认定本人「linkedin.com/in/...」主页 URL（含 `lnkd.in` 短链解析后）。
- 如任务有 `linkedin_resume` 阶段则在其下执行；若无，可用 `xw_add_phase_steps(parent_code=...)` 追加。

## 工具确认

| 步骤 | 工具 |
|------|------|
| 1 | `tool_describe` 确认 MCP 实名，常见名：`mcp__crustdata__crustdata_people_enrich_v2` |
| 2 | 传 `professional_network_profile_urls`（数组，max 25） + `fields`：至少含 `basic_profile`、`experience`、`education`、`skills`（可选 `professional_network`） |
| 3 | 默认**不**调 contact enrich（邮箱/电话），除非任务明确要求 |

## 调用示例（关键入参）

```json
{
  "params": {
    "professional_network_profile_urls": ["https://www.linkedin.com/in/satyanadella"],
    "fields": ["basic_profile", "experience", "education", "skills", "professional_network"]
  }
}
```

## 返回体关键字段

| 路径 | 说明 |
|------|------|
| `matches[0].person_data.basic_profile` | name, headline, current_title, summary, location, profile_picture_permalink (S3) |
| `matches[0].person_data.experience.employment_details` | current / past 两组，各含 title, name(公司), start_date, end_date, seniority_level, description |
| `matches[0].person_data.education.schools` | 数组：school, degree, field_of_study, start_year, end_year |
| `matches[0].person_data.skills` | 技能列表（名人常空——不公开技能则空数组） |
| `matches[0].person_data.professional_network` | connections（连接数）, followers（关注者） |
| `matches[0].person_data.social_handles` | twitter_identifier.slug 等，但名人不一定绑定 |
| `matches[0].confidence_score` | 直接 URL lookup 恒为 1.0 |

## ES 入库：xw_submit_linkedin_resume

**有数据才调**，无数据/not_found/error 不调。

```json
{
  "linkedin_url": "https://www.linkedin.com/in/satyanadella",
  "enrich_result": <Crustdata 返回体的完整 JSON 数组>
}
```

入库后写入 `hq_crustdata_linkedin_resume` 索引，自动带当前 `taskId`。

填 `enrich_result` 时的注意事项：

- 值就是 Crustdata 返回的**数组本身**（`[{"matched_on":...,"matches":[...]}]`），不要嵌套或包裹。
- 建议保留整个回传体，不要主动截断——后端做字段解析。
- 可在入库前做一轮字段筛选以控制体积，但非必须。

## 照片 S3 URL 的特殊处理

Crustdata `basic_profile.profile_picture_permalink` 指向 **S3 私有对象 URL**（`https://crustdata-media.s3.us-east-2.amazonaws.com/...`），**不能**直接用作成报文首照片。

正确做法：
1. 从 enrich 获知人物身份
2. 改用**公开官方来源**的照片，优先级：
   - 雇主官网高管人物页
   - Wikipedia 条目（`upload.wikimedia.org`，CC 许可）
   - 新闻机构官方发布照片（如 Microsoft News 页）
3. 经 `mcp__image_analysis__analyze_image` 或 `vision_analyze` 确认是否为人物正面肖像
4. 仅当 `likeness_verdict=likely_self` 且 URL 为公开 http(s) 才用作成报照片

## 数据流向（enrich → report + tag）

`experience`（current + past）→ career_background、work_skills、business_resources
`education.schools` → education_experience、education_level
`basic_profile.headline` → social_professional_level
`basic_profile.location` → country_region
`professional_network` → social_activity（关注者量级大 → `高`）

这些字段会在打标阶段写入 `xw_submit_tags(profile=...)`。

## Pitfalls

- **S3 照片 URL 不可直接用于成报**：见上节，必换成公开 http(s) 来源。
- **skills 常为空**：高知名度人物（特别是 CXO）的 LinkedIn 技能列表常不公开；返回空数组属正常，不是失败。
- **名人领英可能返回 not_found**：极高层级公众人物（如 Tim Cook、Satya Nadella 等）的 LinkedIn 主页可能不在 Crustdata 公开数据集中，`match_status: "not_found"` 是预期行为而非错误。处理路径：identity-mcp 泄露数据中可能查到同名记录（linkedin_username + job_title），但非结构化 enrich，不应调用 xw_submit_linkedin_resume；履历信息改由 Wikipedia、公司官网等公开网页补充。
- **confidence_score 1.0≠真实性保证**：直接 URL lookup 只说明此领英 URL 存在且匹配用户名，仍需交叉验证（headline、公司名、教育详情）才能确认是本人。
- **实时 vs 缓存**：默认用缓存数据集。如任务要求最新数据（如离职/入职刚发生），设 `realtime: true`（限速 10 req/min，企业级）。
- **enrich_result 体积大**：`xw_submit_linkedin_resume` 入参是完整 JSON 数组，长度大时压缩传，不要截断必要字段。

## 完整阶段示例（配合 person-public-profile）

```
account_confirm → linkedin_resume → person_image → public_web → tag → report
          ↓               ↓
   已认定领英URL     Crustdata enrich
                         ↓
                 xw_submit_linkedin_resume
                         ↓
            冻结字段供成报与打标
```

无领英时直接跳过此节点，**不要**为凑数硬搜领英。
