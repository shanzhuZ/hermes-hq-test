# 续期链、日期口径与「职务字段被压扁」的复核记录

配套：[references/portuguese-judicial-and-macau-office-identifiers.md](portuguese-judicial-and-macau-office-identifiers.md)（同族来源图谱）、[references/role-conflict-disambiguation.md](role-conflict-disambiguation.md)（职务冲突）。

本文件补三类**复核时才暴露**的细节：许可续期链怎么串、一手页面的日期以哪个为准、以及任务给的职务被压缩时怎么写。实战来源：2026-12 复核「澳门保安司司长办公室顾问（葡萄牙里斯本行政法院法官）」一单——种子字段写的是 "Secretary for Security / 保安司司长"，实际是该办公室**法律顾问（assessora jurídica）**。

## 1. 续期链：把「某时点在任」升级为「持续在任」

单份许可只证明一个时点。要写「自 YYYY 起持续在任」，必须逐期抄出**续期 + 期限 + 生效日**：

| 日期 | 文书 | 口径（原文关键词） |
|------|------|-------------------|
| 2020-05-04 | 聘用生效 | 首次 `licença especial` 生效；媒体报道时人仍在葡（疫情旅行限制） |
| 2022-06-03 | CSATF 会议决议 | `Deliberado renovar a licença especial ...`（未载期限/生效日） |
| 2024-06-04 | CSATF **Ata n.º 479**，点 13 | `renovar, pelo período de dois anos, com efeitos a partir de 21 de setembro de 2024` |

写法与红线：
- 正文写「最近一次续期自 2024-09-21 起，为期两年」，由「2 年期」推算覆盖至 **2026-09-20**；**该日之后是否续期写「未核实」**。
- **不要**写成「任期至 2026-09-20」——那是推算，不是公告口径。
- 链条断档（隔了两年才找到下一份）时，只写「已核到的续期节点」，不臆测中间年度。

**URL 规律（两种都要试）**
- Ata 直链：`https://cstaf.pt/documentos/ATA%20<n>.pdf`（**不在** /wp-content/uploads 下）
- Súmula 摘要：`https://cstaf.pt/wp-content/uploads/<YYYY>/<MM>/Sessao-de-<DD>-de-<mes>-de-<YYYY>.pdf`
- 坑：Ata PDF 的 metadata `title` 可能是**别的会次**（Ata 479 的 title 写着「Sessão de 21 de janeiro de 2019」）。判日期只看**正文首段**「No dia <DD> de <mês> de <YYYY> ... reuniu」。

## 2. 日期口径：滚动页 / 转发页 / 期号三者不同

`jtm.com.mo/local/breves-<n>/` 是**滚动 Breves 页**，同一页上并存三个日期：

1. 页眉期号（例：`Nº 7541 | Quinta-feira, 10 de Dezembro de 2026`）——抓取当天；
2. 简讯块自带日期（例：`19 May, 2020`）——**这才是事件日期**；
3. 社媒转发/聚合页时间（例：`JTM 18-11-2026`）——转发时间，与事件无关。

引用一律用 (2)。用 (1) 会把 2020 年的聘用写成「今年新闻」；用 (3) 会把旧闻当近期动态。

该简讯的可用原文口径（葡文，可直接摘）：`A juíza Cláudia da Costa Sequeira, do Tribunal Administrativo do círculo de Lisboa, foi contratada pelo Secretário para a Segurança ... para exercer funções de assessora jurídica`，并带「magistrada de 45 anos」，可与葡国年资表交叉推算生年。

## 3. 职务字段被「压扁」时的处置

种子里的 `Secretary for Security, Secretary of RAEM` 实际指「服务于该办公室的顾问」。三步固定动作：

1. 先查**现任主官**（部门官网简历页 / 政府新闻稿）——现任者是另一人，即证明字段错位。
2. 再查当事人与办公室的关系（法律顾问 / 顾问 / 办公室主任 / 发言人）。
3. 报告第七章「身份核验」写三段：姓名链一致 → 职务链冲突（任务字段 vs 公开文书，各自出处）→ 更正结论；正文其余章节按**真实职务**写，不停笔、不改写成「未核实」。

配套红线：机构隶属 ≠ 个人立场。其为澳门特区政府办公室顾问属职务安排，第四章「对华态度」仍写「未核实」，不得据此推断政治立场。

## 4. 检索额度告罄时的一手源保命路径

当内置 `web_search`/`web_extract` 与 `mcp__firecrawl__*` 同时返回 `Payment Required / Insufficient credits` 时，**不要放弃一手源**：

```bash
# 澳门《公报》中文批示摘录页是 Big5，必须先转码再 grep
curl -s --max-time 40 "https://bo.dsaj.gov.mo/bo/ii/2020/17/extractos_cn.asp?printer=1" \
  | iconv -f big5 -t utf-8 | grep -o ".\{0,200\}\(Sequeira\|顧問\).\{0,300\}"
```

- 已知 PDF 直链（cstaf.pt / diariodarepublica.pt / jtm.com.mo）可直接 `curl` + `firecrawl_scrape` 交替；`cstaf.pt` 的 PDF 在额度耗尽后仍可被 `curl` 下载并用本地文本工具读取。
- 无中文名者，公报摘录通常照录**葡文全名**；按姓氏 grep（`Sequeira`）比按职务 grep 命中率高。
- 公报逐周 grep 命中率本来就低（实测 2020 年第 16–30 期无此人记录）：**给 8–10 周预算就停**，转 CSATF/DR/JTM 三条线。
