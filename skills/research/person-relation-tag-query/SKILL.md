---
name: person-relation-tag-query
description: 离线人员库自然语言查询：涉华/涉台/涉港标签推导、经历条件、多轮二次筛选。触发词：涉华人员、涉台人员、涉港人员、人员关系查询、业务标签查询、在华教育经历、在华工作经历、person-relation-tag-query。
version: 0.2.0
author: hermes-xw
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [identity, osint, personnel, china-related, multi-turn, elasticsearch]
    related_skills: []
---

# 人员关系与业务标签智能查询（V1）

面向离线领英身份库（`identity-mcp` / 索引 `dw_identity_info_lk_country_wise_new_all`）的自然语言人员筛选。  
**不做入库打标**；涉华/涉台/涉港仅在查询时推导。多轮结果集记在会话中，不落库。

## When to Use

- 查询涉华 / 涉台 / 涉港人员
- 按在华（港/台）工作或教育经历筛选
- 组合国家、公司、学校、行业、职位条件
- 「其中…再筛选…排除…」等二次追问

不要用于：电商商品审查；「曾访问中国」访华记录；多人共同经历交集；人→机构→其他人多级关联（V1 不做，需说明）。

## 工具（Hermes 名带前缀）

主工具：`mcp_identity_mcp_search_persons`（实际名可能是 `mcp__identity_mcp__search_persons`，以 `tool_search`/`tool_describe` 为准）  
详情：`mcp_identity_mcp_get_by_unique_id`  
精确查人：`lookup_by_linkedin` / `lookup_by_name` 等。

### search_persons 关键参数

| 参数 | 含义 |
|------|------|
| `biz_tag` | `china_related`/`涉华`、`taiwan_related`/`涉台`、`hongkong_related`/`涉港` |
| `work_country` / `edu_country` | 工作/求学国家，英文小写如 `china`、`hong kong`、`taiwan` |
| `location_country` | **仅匹配现居** `location_country` |
| `include_countries_history` | `true` 才并入历史 `countries[]` |
| `company_keyword` / `school_keyword` | 公司或学校名 |
| `industry_keywords` / `title_keywords` | 口语→库内英文词；**行业默认只打当前 `industry` 字段** |
| `include_experience_industry` | `true` 才扩展到经历段 industry（易误配，慎用） |
| `exclude_*_keywords` | 弱 NOT，勿过度依赖 |
| `exclude_edu_country` | **硬排除**该国教育（如 `china`），用于「涉华但非在华教育」 |
| `exclude_retired` | `true` 排除职位含 retired 的人 |
| `include_ids` / `exclude_ids` | 二次筛选白名单/黑名单（≤200） |
| `strict` | 关弱信号；仅 biz_tag 会被拒绝 |
| `size` | **最大 20**（MCP 已封顶） |

返回注意：
- `education_brief` / `experience_brief` / `evidence_flags`：交付前逐条核对。  
  - `edu_in_target` / `work_in_target` → 可进「符合」  
  - `work_in_target_retired_suspect` → 退休段 country 常伪填，标存疑  
- `is_sample=true` = 全量过大截断样本，**不等于全是噪声**；有硬证据仍要清晰列出。  
- `include_ids` 是白名单：其它条件只在池内筛；`total_hits` 可能仍是宽估计，以 `returned` / `meta.candidate_pool_size` 为准。  
- 需要更大池：多次 `size=20` 分批，不要指望一次拉 50。

## 宽查询处理

用户只说「涉华人员」等极宽条件时，**不要裸跑仅 biz_tag**：

1. **优先澄清**（短问 + 可解析选项）：现居国家 / 经历+国家 / 圈层+国家 / 姓名清单。  
2. 用户说「你决定」→ 默认 `biz_tag=涉华` + `location_country=united states`，明示默认口径；列出符合项并标注非全量。  
3. 硬过滤加 `strict=true`。

## 检索策略

1. **群体筛选** → `search_persons`，条件宜少而硬。  
2. **稀有身份 / 民选政客 / 明星** → 库内覆盖极差；**不要指望 title 关键词群体检索**。可靠路径：  
   - 外部知识或联网搜索生成候选姓名 → `lookup_by_name` / `lookup_by_linkedin` 逐个核验；  
   - 或放宽为「政界/外交/国会助理圈层」并诚实说明。  
3. **歧义词** → 避免 `representative`/`senator`/`member` 裸词；用完整机构短语；跑偏则换策略。  
4. **关键词精简** → 一次 2～4 个高信号词。  
5. **自检（强制）**  
   - 看 `evidence_flags` + brief：有硬证据 → 「符合条件的结果」并写证据。  
   - `industry` 字段与口语「高科技」不符 → 剔除或标存疑（即使被关键词命中）。  
   - 仅当几乎无人有硬证据才判策略失败。

## 多轮固定三连

不要每轮重跑宽条件：

1. R1：`biz_tag` + `location_country`，`size=20`，**记下全部 unique_id**  
2. R2：`include_ids=R1` + `edu_country=china`（或其它收窄）  
3. R3：`include_ids=R2` + `industry_keywords=…`  

每轮把 id 原样带入下一轮。池外的人不会出现——终值是样本下界，不是全量。

## 排除（NOT）怎么做

| 意图 | 推荐做法 |
|------|----------|
| 涉华 AND NOT 在华教育 | `biz_tag`+国家 + `exclude_edu_country=china`；或池内差集 `include_ids=A−B` |
| NOT 退休 | `exclude_retired=true`；或正向探测 retired → `exclude_ids` |
| A AND NOT B（任意） | 正向取 B 的 id → `exclude_ids` / 差集 `include_ids` |
| 弱 exclude_*_keywords | 不可靠，仅辅助 |

**退休伪信号**：大量 `title=retired` 经历段被赋 `country=china`，公司却是 Cigna/美国邮局等。→ 勿把「retired + country=china」当在华履历；看 company 是否真中企，或看 `work_in_target_retired_suspect`。

**弱信号误伤（已收紧）**：学校名含 chinese 的美院校（如 Traditional Chinese Medicine）不再靠 `chinese` 弱信号命中；仍须看 `education_brief.country`。

## 查询规则摘要

1. 标签为推导：在华工作 OR 在华求学（非 strict 另含公司/校名弱信号，已去掉 chinese）。  
2. 宽条件必须组合国家/行业/机构。  
3. 高科技 → `computer software` / `internet` / `semiconductors` / `information technology and services`（可按需加减）；交付时仍核对 `industry` 字段。  
4. 「不要政客改高管」→ **替换**条件，不是 AND 叠加。  
5. V1 不做：共同经历、多级关联、曾访问。  
6. 公众人物空结果 → 说明覆盖限制 + 建议姓名清单或联网补名单再核验。

## 输出格式

1. **结论一句**  
2. **符合条件的结果**（有硬证据才进）：`姓名 | 职位 | 公司 | 现居 | 证据 | unique_id | linkedin`  
3. **存疑/排除**（可选，短）  
4. **范围说明**：是否 `is_sample`、本批条数、非全量、下一步  

禁止：有 `edu_in_target`/`work_in_target` 却整篇只写「采样噪声不可交付」。

## 示例

**宽查询** → 先澄清或默认涉华+美国，列出符合项。  

**在华教育+美国** → `edu_country=china, location_country=united states, size=20`  

**在华教育+高通** → `edu_country=china, company_keyword=qualcomm`（现居按用户是否要求另加）  

**涉华美国政客** → 群体检索若全是助理/学生 → 诚实说明；对已知议员姓名 `lookup_by_name`；需要「华裔/对华议题政客」则联网/外部名单再核验。  

**多轮** → R1 涉华美国人 → R2 include_ids+在华教育 → R3 include_ids+高科技。  

**排除** → `exclude_edu_country=china` 或 `exclude_retired=true`。
