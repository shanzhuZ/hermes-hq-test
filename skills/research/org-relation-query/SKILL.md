---
name: org-relation-query
description: 离线组织库自然语言查询：一级/二级类型、入库业务标签（涉华/涉台/半导体等）、国家地区、多轮筛选；可与人员库按公司名衔接。触发词：组织查询、涉华智库、美国智库、军工企业、非政府组织、台在美团体、FAPA、业务标签、二级类型、org-relation-query。
version: 0.2.0
author: hermes-xw
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [organization, osint, think-tank, multi-turn, elasticsearch, biz-tags]
    related_skills: [person-relation-tag-query]
---

# 组织智能查询（V1.1）

面向离线组织库（`org-mcp` / 索引 `dw_org_info_lk_company`，约 50 万）。  

**三级标签均在库内：**
1. `org_types` / `org_type_primary` — 一级类型（入库文件名）
2. `org_type_l2` — 二级类型（规则预打，`tag_method=rule_v1`）
3. `biz_tags` — 业务标签（规则预打；约 45% 文档有标签）

V1 **无**组织—组织关系边、事件库；组织—人员靠 `identity-mcp` 按公司名衔接。

## When to Use

- 美国涉华智库 / 军工 / 高校 / NGO / 台在美团体 / 基金会等组织发现
- 按一级/二级类型、业务标签、国家、行业筛选与多轮收窄
- 「这些组织里再筛…」「排除某类型」

不要用于：母子机构/资助/合作边精确关系图、国会听证/报告事件时间轴（未入库）。

## 工具（Hermes 名带前缀）

主工具：`mcp_org_mcp_search_orgs`（实际可能是 `mcp__org_mcp__search_orgs`，以 tool_search 为准）  
类型与标签概览：`list_org_types`（含 L2 top、biz_tags top）  
精确：`lookup_org_by_name` / `lookup_org_by_id`  
健康：`org_cluster_health`  
人员衔接：`mcp_identity_mcp_search_by_company` / `search_persons`

### search_orgs 关键参数

| 参数 | 含义 |
|------|------|
| `org_type` / `org_types` | 一级类型：智库、高校、军工、军队、非政府组织、台在美团体、基金会、政府机构、国防部军方情报机构、国会下属机构、情报外包机构、卡脖子高科技公司、涉稀土矿产类公司、游说机构、行业协会、媒体机构、律所咨询机构、多边组织、宗教类组织 |
| `org_type_l2` / `org_type_l2s` | 二级类型（OR）：如 安全智库、国际关系智库、律所、芯片、NGO |
| `biz_tag` / `biz_tags` | **推荐**：入库业务标签强过滤。单标签用 `biz_tag`；多标签 AND 用 `biz_tags`。取值：涉华、涉台、涉港、涉疆、涉藏、南海议题、半导体/科技竞争、关键矿产、经贸议题、人权议题、军事安全议题，及 涉华-政治/经济/科技/军事/外交/人权/台湾 |
| `topic` / `topics` | 议题别名 → 映射到 `biz_tags`（如 `china_related`→涉华、`半导体`→半导体/科技竞争）。**默认只打标签字段** |
| `topic_fallback_text` | `true` 才额外弱匹配 description/name（噪声大，慎用） |
| `location_country` | 国家，如 `united states` |
| `location_region` | 州/省 |
| `name_keyword` | 名称关键词 |
| `industry_keywords` | 行业词（库内多为英文） |
| `description_keywords` | 自定义简介弱匹配 |
| `exclude_org_types` | 排除一级类型 |
| `include_ids` / `exclude_ids` | 二次筛选（≤200） |
| `founded_from` / `founded_to` | 成立年份 |
| `size` | ≤20 |

返回注意：
- `evidence_brief`：含 L2 + biz_tags，交付前核对  
- `is_sample=true`：非全量截断样本  
- 标签为规则预打，非人工精标；无标签≠一定无涉华，只是未命中规则词

## 宽查询处理

「美国所有涉华智库」：

1. 硬条件：`org_type=智库` + `location_country=united states` + `biz_tag=涉华`（优先于裸 topic）  
2. 仍 `is_sample`：列出本批，说明非全量；可加 `org_type_l2` / 地区 / `name_keyword`  
3. 不要裸跑仅 `biz_tag=涉华` 或仅 `topic=涉华`

## 多轮策略（重要）

| 用户意图 | 做法 |
|----------|------|
| **条件收窄**（再筛涉台、再筛科技…）且上轮 `is_sample` | **全库重查**合并条件，**不要**默认 `include_ids` |
| **指代名单**（「其中这些」「上面 20 个里」） | 才用 `include_ids` |
| 池内不足 size | 全库同条件 + `exclude_ids` 已返回 id 补满 |

禁止把首轮采样 20 条当成全集再筛空。

## 检索策略

1. 不确定类型/标签时先 `list_org_types`（看 L1 / L2 top / biz_tags top）。  
2. 具名组织（Brookings、FAPA、Lockheed）→ `lookup_org_by_name`。  
3. 群体发现 → `search_orgs`：**类型 + 国家 + biz_tag** 优先；需要更细则加 `org_type_l2`。  
4. **议题**：优先 `biz_tag`；`topic` 仅作别名入口。需要补召回才 `topic_fallback_text=true`。  
5. **军事安全议题**命中面很宽（军工/军队类默认标签多），查询时尽量叠加 `org_type` + 国家。  
6. **组织→人员**：选定组织名 → identity `search_by_company(company_name=..., country=...)`。  
7. **组织关系/事件**：说明 V1 未入库。

## 输出格式（组织画像卡片）

每条尽量包含：

`名称 | 一级类型 | 二级类型 | 业务标签 | 国家 | 行业 | 规模 | 成立年 | 网站 | org_id | evidence_brief`

结构：

1. 结论一句  
2. 符合条件的组织列表（有标签/证据）  
3. 存疑/排除（可选；规则漏标可说明）  
4. 范围说明：是否采样、条件、`tag_method=rule_v1`、下一步  

## 示例

**美国涉华智库**  
→ `search_orgs(org_type="智库", location_country="united states", biz_tag="涉华", size=20)`

**美国安全类智库**  
→ `search_orgs(org_type="智库", org_type_l2="安全智库", location_country="united states")`

**台在美团体 + 涉台**  
→ `search_orgs(org_type="台在美团体", biz_tag="涉台")`；具名先 `lookup_org_by_name("FAPA")`

**军工再筛半导体相关**  
→ R1: `org_type=军工, location_country=united states`  
→ R2 全库收窄: 同上 + `biz_tag="半导体/科技竞争"`（或 `topic="半导体"`）

**涉华 + 涉台（AND）**  
→ `biz_tags=["涉华","涉台"]` + 类型/国家

**某智库有哪些人**  
→ 先锁定组织名 → `search_by_company(company_name=..., country="united states")`
