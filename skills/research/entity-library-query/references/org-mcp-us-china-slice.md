# 组织库「美国 + 涉华」实测切片（org-mcp / dw_org_info_lk_company）

实测日期 2026-09-20。索引 `dw_org_info_lk_company`，全库 **497,729** 条；集群 `es-colony`（192.168.3.135:9200），
**status=red**，6 节点。19 个一级类型。条件：`location_country=united states` + `topic=涉华`。

`topic` 为 `description`+`name` 弱推导（返回体 `meta.topic_derived=true`、`note` 明确写「非库内预打标签」）。

## 1. 逐类型分布（size=1 速取 total_hits；可多类型归属，故相加 > 去重总数）

去重总量 **2,528**；逐类型相加 **4,174**。

| 类型 | total_hits | 类型 | total_hits |
|---|---|---|---|
| 军工 | 1178 | 游说机构 | 51 |
| 卡脖子高科技公司 | 1071 | 媒体机构 | 27 |
| 非政府组织 | 589 | 军队 | 27 |
| 国防部军方情报机构 | 410 | 律所咨询机构 | 21 |
| 智库 | 168 | 高校 | 20 |
| 政府机构 | 161 | 涉稀土矿产类公司 | 4 |
| 情报外包机构 | 134 | 基金会 | 2 |
| 台在美团体 | 111 | 国会下属机构 | 0 |
| 行业协会 | 102 | | |
| 多边组织 | 98 | | |

解释：4,174 与 2,528 的差额来自同一机构挂多个 `org_types`（如 `US-China Education Trust` 同时是
`国防部军方情报机构` + `多边组织`）。**两个数都要交付，不要只给一个。**

## 2. 名称切片（无 org_type 限制，美国口径）

| name_keyword | total_hits | 噪声情况 |
|---|---|---|
| china | 156 | top 20 中约 1/3 是真涉华机构，其余为中餐馆/小镇/错配条目 |
| chinese | 112 | 同上，中餐馆/中文学校占比高 |
| us-china | 10 | **全部为真机构**（USCBC、USCET、USCC 相关、US-China Policy Foundation…） |
| taiwan | 9 | **全部为真涉台机构**；用 `exclude_ids` 取完了 9 条 |
| sino | 8 | **全部为真**（Sino Industries、Sino-American Business Connections、AFRO-SINO Chamber、Tufts SURGE…） |

结论：`us-china` / `sino` / `taiwan` 是高纯度切片（可全取）；`china` / `chinese` 需要逐条筛。

## 3. 类型 × 行业词 的精度杠杆（同词不同类差异极大）

| 条件 | total_hits | 结果质量 |
|---|---|---|
| `org_type=智库` + `topic=涉华`（裸） | 168 | 差：top 5 全是错配（`insearch group`←iResearch 简介、`unity clinical research`、`bai lab`←白语条目、`shanghai chinese restaurant`） |
| `org_type=智库` + `topic=涉华` + `industry_keywords=["think tanks"]` | 24 | **好**：ICAS、China Research Center、Initiatives for China、China Global Insight、CDSTT、Bush China Foundation |
| `org_type=智库` + `topic=涉华` + `industry_keywords=["international affairs"]` | **0** | 行业词不属于该类 → 该词是 `多边组织`/`国防部军方情报机构` 那批的行业值 |
| `org_type=政府机构` + `topic=涉华` + `industry_keywords=["government administration"]` | 88 | 极差：88 条里仅 `tennessee china development center` 一条真相关 |
| `org_type=非政府组织` + `topic=涉华` + `industry_keywords=["international affairs"]` | **0** | 同上，词表不匹配 |
| `org_type=媒体机构` + `topic=涉华`（裸） | 27 | **意外地好**：中文媒体/涉华英文媒体为主（China Daily USA、侨报、The Wire China、US-China Today） |

**取用建议**：`智库+think tanks` 与 `媒体机构+裸 topic` 是两个高性价比组合；`政府机构`、`军工`、
`卡脖子高科技公司`、`情报外包机构` 这几类即使加行业词也基本无效，只能靠 `name_keyword` 或外部名单。

## 4. 头部机构缺口（lookup_org_by_name 实测）

| 查询 | 结果 |
|---|---|
| `"Center for Strategic and International Studies"`（全名） | **0 命中** |
| `"National Committee on United States-China Relations"`（全名） | **0 命中** |
| `"csis"` | 3 条：`Pacific Forum CSIS`、`CSIS International Security Program`（子页）、`CSIS: Charles Security and Investigation Solutions LLC`（无关安防公司） |
| `"brookings"` | 11 条**全是南达科他州/俄勒冈州地名机构**（Brookings Register、City of Brookings、Brookings County、Brookings Police Dept、Brookings Food Pantry…），智库本体不在 |

→ 主力涉华智库（Brookings / CSIS 总部 / Carnegie / NBR / NCUSCR 等）**不在库内或无法按名命中**。
交付时必须显式披露该缺口，并用外部知识补名单；不可声称库内已覆盖。

## 5. 字段陷阱的原始证据

- **description 跨实体错配**：一段 `Poly Technologies (保利科技)` 简介同时出现在 `prl-technologies`（FL）与
  `poly6-technologies-inc-`（MA）；一段 `iResearch 艾瑞咨询` 简介同时出现在 `insearch-group`、`ips-research-co`、
  `iresearch`；一段 `Tsinghua University` 简介挂在 `tgs, inc.`；`首都博物馆` 简介挂在 `capital museum`
  （佛州政府机构）；`Standard Chinese 普通话` 简介挂在电信公司 `stanacard`。
- **org_type 错分**：`u.s.-china economic and security review commission`(USCC)、`us-china policy foundation`、
  `us-china education trust`、`global taiwan institute`、`surge: sino-us relations group engagement at tufts`
  → 库内均为「国防部军方情报机构」；`uscet / gti / uscpf` 同时挂「多边组织」。州级经贸机构
  （`michigan china innovation center`、`california china summit`、`our chinese daughters foundation`）挂「台在美团体」。
- **国家字段错**：`china unicom`、`china netcom`、`china electronics`(CETC) 的 `location_country` 均为 `united states`
  且无 `location_region`。
- **缩写碰撞**：`PRC, LLC`（Irving, CA 外包公司，员工 588）因缩写入涉华池；`postal regulatory commission`(PRC) 同理。

## 6. 噪声反例清单（用于交付第三节）

餐饮：south china restaurant(VA)、china king super buffet(MI)、china rose restaurant(ME)、chopstick chinese cuisine(NY)、
kublai khan / yen yen / honeymoon / shanghai / fortune / china fair / china one / china gourmet 等中餐馆。
地名：china grove（德州/北卡小镇，含 middle school、fire dept）、china spring（德州学区）、shandong china（TX 公司）。
影视文化：`chinese restaurant`（湖南卫视《中餐厅》）、`angel love`（台剧）、`better days`（电影）、
`keys of the kingdom`（1944 电影）、`m a o`、`blaming china`（书）、`chinese basketball association` 简介误挂。

## 7. 本次交付的清单骨架（可复用的分组）

1. 总量与类型分布（上表）
2. 高置信清单分组：A 智库/研究机构 · B 政府/准政府/国会关联 · C 多边组织/商会/双边经贸 · D NGO/高校/基金会/律所 · E 媒体机构 · F 企业与经贸实体（含被误标为美国的中国国企）· G 涉台
3. 剔除/存疑 + 判定规则
4. 能力边界（无分页 / 弱标签 / 描述错配 / 类型错分 / 头部缺库 / 集群 red）
5. 下一步：切片扩样、外部补头部、`identity-mcp.search_by_company` 衔接人员

代表性真机构样本（供比对）：ICAS (chinaus-icas.org)、China Aerospace Studies Institute、SAIS-CARI、
US-China Business Council (uschina.org, 1973)、US-Taiwan Business Council (us-taiwan.org, 1976)、
The Dui Hua Foundation (duihua.org)、USCC (uscc.gov)、Global Taiwan Institute (globaltaiwan.org)、
China Daily USA、The Wire China、Harvard China Forum、Yale-China Association (1901)、China Silicon Valley、
US Heartland China Association、Taiwan Trade Center (Chicago/Miami/San Francisco, 1970)。
