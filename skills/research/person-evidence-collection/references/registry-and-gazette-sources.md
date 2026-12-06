# 无个人社媒人物：注册名录、政府文书与本地语长访（实战配方）

适用：核查对象是**协会型/专业型人物**（律师、医师、社团会长、侨领），没有个人 X/FB/IG，LinkedIn 只有档案没有发文；且信息以**非英语本地语**（葡语、西语等）为主。
实战来源：2026-11 澳门葡人社团主席核查（对象：葡萄牙裔澳门律师，无个人社媒），下述路径把「全名 + 中文名 + 职务链 + 照片 + 年龄 + 公开引语」全部落到可点击 URL。

## 1. 双语姓名互相解锁（先做，收益最大）

- 只有中文名 → 政府授勋名录/场刊可拿到**葡文全名**；只有葡文名 → 中文报道给**中文名**。
- 有效检索串（实测）：
  - `"<葡文全名>"`（带引号，全名取自公报/场刊）→ 命中 Boletim Oficial、Diário da República、授勋名单、总统/总督府档案
  - `"<中文名>" 澳門 勳章`、`"<中文名>" 澳門 <职务>`
  - `"<姓名>" "<机构葡文名>"`、`"<姓名>" <职务> <年份>`
- 异译是常态而非矛盾：同一实体/职务会同时出现「葡萄牙之家 / 葡人之家协会」「presidente da direcção / 大会主席」。报告里作**一句异译说明**，不要当成两个人或两个职位。

## 2. 澳门：授勋名录 + 场刊 + 公报（一手，给全名与职务清单）

- 获奖名单：`https://www.gov.mo/honours-awards/`（按年份/奖项列出得奖人与葡文全名）
- 场刊 PDF：`https://www.gov.mo/honours-awards/sites/awards/files/<年>_授勳場刊.pdf`，个人小传常在分册 `513-<年>_授勳場刊_部分<N>.pdf`
- 小传内容（葡文段）：全名、现职、曾任职务、参与起草的法规 —— 直接可写「身份核验」章
- 奖项落地文件：`https://bo.dsaj.gov.mo/bo/i/<年>/<期>/ordem<号>.asp?printer=1`（行政命令原文，可引「授予 XX 勋章」）
- 法规/公告检索：`https://search.bo.dsaj.gov.mo/`（按人名、文书类型、年份）
- 坑：场刊 PDF 文本层里**中文标题常乱码、葡文段落干净**。全名与职务取葡文段；中文名从中文名单页或中文报道取。

## 3. 葡萄牙：Diário da República + 侨务委员会纪要

- `diariodarepublica.pt` 可查 alvará（律师/公证人执业许可）、授勋与荣誉名单。旧式 `dr/detalhe/<slug>/<id>` 链接常 404 → 用站内搜或 `site:diariodarepublica.pt "<全名>"`
- `conselhodascomunidades.pt` 的会议纪要 PDF 会点名各社团负责人（如「Casa de Portugal em Macau (CPM), Presidente Dra. X」）——「职务+机构」的一手互证，且同场列出其他社团会长，可直接补「人脉资源」章。

## 4. 专业注册名录：一页出五件事（含合法照片 URL）

澳门律师公会（AAM）示例：

- 个人页 `https://aam.org.mo/pt-pt/attorney/<slug>/`：姓名、`Cédula n.º`（执业证号）、`Notário n.º`（公证人号）、办公地址、电话/传真、`Início da Actividade`（开业日，可作执业起算点）、**标准照 URL**（可作报告照片位来源并注明「名录｜URL」）
- 执业场所页 `/wplawyer-attorney-offices/<slug>/`：同一地址下全部律师名单 → 「人脉」章写「同所同仁」，**不要**据同姓推断亲属
- 同类可套用：香港律师会/大律师公会、葡萄牙 Ordem dos Advogados、各地医学会与会计师公会

## 5. 本地语长访：纪年式事实的最佳来源

澳门葡文媒体：JTM（jtm.com.mo）、Ponto Final（pontofinal-macau.com，旧档 pontofinalmacau.wordpress.com）、Hoje Macau、Plataforma Media、TDM、Macau Magazine；葡葡/国际：Observador（含 Lusa 稿）、Renascença、24noticias。

优先找两类稿：

1. **周年/任期节点专访**（「20 anos como líder」「nono mandato」「25 anos」）：出生与年龄、家庭、求学、移居年份、历任职务、性格与治理风格，一篇顶十章。
2. **政策争议稿**（官僚主义、资助削减、语言/传译、教师居留）：给「公开表达」章的原文引语与日期。

长访正文常被 `web_extract` 头尾截断，中段按 `## 小标题` 定位二次取；关键是留住**带引号的原文**与发布日期。

## 6. 年龄三角互证（不要写死）

同一个人的年龄读数常随报道年份漂移。实测三源：2023-01「78 anos」→ 2025-07 自述「já fiz 80 anos」→ 2026-06「82」 ⇒ 推定约生 1944 年。
写法：「约生于 19XX 年（据 A 年报道 X 岁、B 年自述、C 年报道 Y 岁互洽）；确切出生日期与出生地未核实」。**单源不写生年。**

## 7. LinkedIn 的最小可用采法（无发文也照样有用）

- 只抓**规范主页 URL**（`linkedin.com/in/<slug>/`）。`/recent-activity/all/` 这类子页会被数据商直接拒绝，返回「does not serve this URL … request a record's own page」；换 slug、加参数、重试都无效——这是数据源限制，不是账号不存在。
- 主页常只回 4 个字段：自述职业、所在地、学历机构与起止年份。价值在**交叉核验学历时间线**，不能用来写现任职务。
- **自述所在地 ≠ 现居地**：本例填葡萄牙 Mação，本人长期居澳门。只作「自述」字段，别与任职地混写。
- 无帖文时：报告写「该主页无公开发文」，公开表达改由媒体访谈/通稿/视频支撑；**不要**因此写成「无公开表达」。
- 平台视频（YouTube/TDM/协会频道）是这类人物的主要发声渠道；拿不到字幕时，用媒体转写稿替代，别硬引视频内容。

## 8. maigret 候选的最快排除判据

结果里自带 `ids.fullname` / `ids.image`：`@ameliaantonio` → YouTube「Antonio Monteiro」、TikTok「Becky G（0 视频）」→ 直接 `excluded`，不必逐站采主页。
只有 fullname 与目标一致/强相关时，才进入「采主页」这一步；否则按「同名或占位账号，已排除」写进报告与展示卡片。
