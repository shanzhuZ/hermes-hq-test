# 美国涉华组织检索清单（离线组织库 org-mcp）

- 数据源：org-mcp，索引 `dw_org_info_lk_company`（全库 497,729 条领英公司画像；ES 集群 es-colony status=**red**，6 节点）
- 检索时间：2026-09-20
- 口径：`location_country = united states` + `topic = 涉华`
- 重要前提：**库内没有预打的「涉华」标签**，`topic=涉华` 是对 `description`+`name` 的弱关键词推导；且 `description` 字段存在明显的实体错配（同一段维基简介被挂到多个不相关组织）。因此本清单分「高置信（名称即证据）」与「存疑/剔除」两档，不做无差别罗列。

---

## 一、总量与类型分布

美国 + topic=涉华 **去重命中 2,528 条**。
按一级类型逐类统计（同一机构可归入多类型，故合计 4,174 > 去重总数）：

| 一级类型 | 命中数 |
|---|---|
| 军工 | 1178 |
| 卡脖子高科技公司 | 1071 |
| 非政府组织 | 589 |
| 国防部军方情报机构 | 410 |
| 智库 | 168 |
| 政府机构 | 161 |
| 情报外包机构 | 134 |
| 台在美团体 | 111 |
| 行业协会 | 102 |
| 多边组织 | 98 |
| 游说机构 | 51 |
| 媒体机构 | 27 |
| 军队 | 27 |
| 律所咨询机构 | 21 |
| 高校 | 20 |
| 涉稀土矿产类公司 | 4 |
| 基金会 | 2 |
| 国会下属机构 | 0 |

名称维度的高置信切片（美国，`name_keyword`）：
`china` 156 条 · `chinese` 112 条 · `taiwan` 9 条 · `us-china` 10 条 · `sino` 8 条（含跨切片重叠）。

---

## 二、高置信清单（名称即涉华证据）

### A. 智库 / 研究机构（168 条噪声池中筛出）

| 名称 | 库内类型 | 地区 | 行业 | 成立 | 网址 | 证据摘要 |
|---|---|---|---|---|---|---|
| institute for china-america studies (ICAS) | 智库 | DC 华盛顿 | think tanks | 2014 | chinaus-icas.org | 华盛顿 DC 智库；描述称其隶属中国政府/统战全球影响力行动，由中国南海研究院系基金会资助，中国海外设立的首个智库；学者农虹领导 |
| china research center | 智库 | GA 亚特兰大 | think tanks | 2001 | chinacenter.net | 以"深入研究和经验促进对大中国的理解"为宗旨 |
| initiatives for china（为中国公民力量倡议） | 智库 | 美国（未细分） | think tanks | 2008 | initiativesforchina.org | 异见人士杨建利创立，推动中国"和平民主转型" |
| china global insight | 智库 | CA 旧金山 | think tanks | 2013 | chinaglobalinsight.com | 中国议题洞察；描述涉及 PLA 全球行动 |
| china development student think tank (CDSTT) | 智库 | DC 华盛顿 | think tanks | 2014 | — | 乔治·华盛顿大学分会，聚焦中国政治与经济的学生智库 |
| george h.w. bush foundation for u.s.-china relations | 智库 | TX 奥斯汀 | think tanks | 2017 | bushchinafoundation.org | 布什中美关系基金会，年收入约 73 万美元 |
| china aerospace studies institute (CASI) | 智库 | DC 华盛顿 | research | 2017 | — | 美空军部/空军大学下属智库，研究中共及 PLA 空天力量 |
| china-africa research initiative (SAIS-CARI) | 智库 | DC 华盛顿 | research | 2014 | sais-cari.org | 约翰霍普金斯 SAIS 中非关系研究项目，Deborah Bräutigam 主持 |
| america china public affairs institute (ACPAI) | 智库 | DC 华盛顿 | research | — | — | 会长 Fred Teng；中美公共事务 |
| the china guys | 智库 | IL 芝加哥 | research | 2019 | thechinaguys.com | 中国科技/商业趋势研究内容平台 |
| chinese studies | 智库 | WA 塔科马 | research | — | — | 汉学/中国研究 |
| china luxury advisors | 智库 | CA 曼哈顿海滩 | market research | 2010 | chinaluxuryadvisors.com | 面向中国市场的品牌咨询（商业属性，非政策） |
| the international council on clean transportation (ICCT) | 智库 | DC 华盛顿 | think tanks | 2001 | theicct.org | 北京设有国际办公室，涉华交通环境政策 |
| fclt global | 智库 | MA 波士顿 | think tanks | 2013 | fcltglobal.org | 描述含"中国主权基金"进入其全球董事会 |
| the growth dialogue | 智库 | DC 华盛顿 | think tanks | 2010 | growthdialogue.org | 发展政策网络（涉华弱） |

### B. 政府 / 准政府 / 国会关联

| 名称 | 库内类型 | 地区 | 行业 | 成立 | 网址 | 证据摘要 |
|---|---|---|---|---|---|---|
| u.s.-china economic and security review commission (USCC) | 国防部军方情报机构 + 游说机构 | DC 华盛顿 | government relations | 2000 | uscc.gov | 美国国会美中经济与安全审查委员会：对国会年度报告、"中国 201 系列"简报 **（注：库内类型错分，实为国会对华审查机构）** |
| global taiwan institute (GTI) | 国防部军方情报机构 + 多边组织 | DC 华盛顿 | international affairs | 2016 | globaltaiwan.org | 全球台湾研究所：年度美台政策研讨会（涉台核心机构，类型错分） |
| pacific forum csis | 国防部军方情报机构 + 多边组织 | HI 檀香山 | international affairs | 1975 | pacificforum.org | CSIS 亚太分支，印太/中国安全研究 |
| csis international security program | 国防部军方情报机构 + 多边组织 | DC 华盛顿 | international affairs | 1974 | — | 描述明确点名"与中国、俄罗斯、伊朗、朝鲜的竞争" |
| us-china policy foundation (USCPF) | 国防部军方情报机构 + 多边组织 | DC 华盛顿 | international affairs | 1995 | uscpf.org | 非政府组织，宗旨为改善中美关系（类型错分） |
| us-china education trust (USCET) | 国防部军方情报机构 + 多边组织 | DC 华盛顿 | international affairs | 1998 | uscet.org | 中美教育基金，Julia Chang Bloch 创办（类型错分） |
| tennessee china development center | 国防部军方情报机构 + 政府机构 | 美国 / 北京 | government administration | — | tn-china.cn | 田纳西州在北京设立的经贸文化发展中心 |
| undp china | 非政府组织 | NY 纽约 | non-profit organization management | — | — | 联合国开发计划署中国项目（多边机构驻美页面） |
| surge: sino-us relations group engagement at tufts | 国防部军方情报机构 + 多边组织 | OR 梅德福 | international affairs | — | — | 塔夫茨大学中美关系研究学生团体 |
| taiwan excellence en（台湾精品） | 国防部军方情报机构 + 政府机构 | IL 芝加哥 | government administration | 1993 | — | 台湾经济部/外贸协会奖项在美推广（涉台） |

### C. 多边组织 / 商会 / 双边经贸机构

| 名称 | 库内类型 | 地区 | 行业 | 成立 | 网址 |
|---|---|---|---|---|---|
| us-china business council (USCBC) | 多边组织 | DC 华盛顿 | international trade and development | 1973 | uschina.org |
| us-taiwan business council | 多边组织 | VA 阿灵顿 | international trade and development | 1976 | us-taiwan.org（涉台） |
| taiwan trade center chicago / miami / san francisco | 多边组织 | IL / FL / CA | international trade and development | 1970 | —（台湾外贸协会驻美） |
| midwest us china association | 多边组织 | IL | international trade and development | — | midwestuschina.org |
| us heartland china association | 多边组织 | MO 杰斐逊城 | international trade and development | 2018 | usheartlandchina.org |
| china us business association | 多边组织 | CA 富勒顿 | international trade and development | 2005 | chinausba.com |
| china us business summit | 多边组织 | CA | international trade and development | 2009 | chinaussummit.org |
| china business network | 多边组织 | OH | international trade and development | — | cbnweb.us |
| china business services | 多边组织 | CA 旧金山 | international trade and development | 2002 | chinabusinessservices.com |
| china trade institute | 多边组织 | CO 阿瓦达 | international trade and development | 2011 | chinatradeinstitute.com |
| china performance group | 多边组织 | NJ | international trade and development | 1978 | chinaperformancegroup.com |
| tn-china network | 多边组织 | TN 诺克斯维尔 | international trade and development | 2014 | tnchinanetwork.org |
| boston-china | 多边组织 | 美国 | international trade and development | — | boston-china.com |
| china bridge llc | 多边组织 | 美国 | international trade and development | — | — |
| incorp china | 多边组织 | FL | international trade and development | — | incorpchina.com |
| sino american | 多边组织 | NJ | international trade and development | — | — |
| sino-american business connections llc (SABC) | 多边组织 | RI | international trade and development | 2012 | — |
| the afro-sino chamber of commerce | 多边组织 | IL 芝加哥 | international trade and development | 2014 | afrosinochamber.org |
| sino-american business and travel association | 国防部军方情报机构 + 多边组织 | PA | international affairs | 2014 | —（与费城花展中国节合作，获中国领事馆支持） |
| chinese herbs / chinese house | 多边组织 | CA / IL | international trade and development | — | —（商业实体，弱相关） |

### D. 非政府组织 / 高校 / 基金会 / 律所

| 名称 | 库内类型 | 地区 | 行业 | 成立 | 网址 | 证据摘要 |
|---|---|---|---|---|---|---|
| the dui hua foundation（对话基金会） | 非政府组织 | CA 旧金山 | non-profit organization management | 1999 | duihua.org | 长期跟踪中国政治犯/司法议题 |
| harvard china forum (harvard-china-review) | 非政府组织 | MA | non-profit organization management | 1998 | harvardchina.org | 哈佛中国论坛，年度中美关系会议 |
| michigan china forum | 非政府组织 | MI 安娜堡 | non-profit organization management | 2017 | michiganchinaforum.org | 密歇根大学学生组织，"连接密歇根与中国" |
| berkeley china summit | 非政府组织 | CA 伯克利 | non-profit organization management | 2016 | berkeleychinasummit.org | 伯克利中国峰会，促进中美双边对话 |
| california china summit | 台在美团体 + 行业协会 + 非政府组织 | CA 洛杉矶 | civic & social organization | 2012 | calchinasummit.com | USC CSSA/SWCSSA 创办 |
| china silicon valley | 非政府组织 | CA 圣何塞 | non-profit organization management | — | china-siliconvalley.org | 中关村/中国科技圈在美网络 |
| us-china association of high-level professionals (UCAHP) | 非政府组织 | CA 圣克拉拉 | non-profit organization management | 2009 | ucahp.org | 美中高层次人才交流协会 |
| midwest china association | 非政府组织 | IL 芝加哥 | non-profit organization management | 2004 | midwestuschina.com | 密苏里州/圣路易斯对华公私贸易组织 |
| china club of seattle | 非政府组织 | WA | non-profit organization management | 1916 | chinaclubseattle.org | 历史对华经贸/政治倡导组织，内战后转为支持台湾 |
| zimmer foundation for china | 非政府组织 | MA | non-profit organization management | 2002 | zimmerfoundation.org | 中国教育资助 |
| china tomorrow education foundation (CTEF) | 非政府组织 | WA 西雅图 | non-profit organization management | 1999 | ctef.org | 中国农村教育 501(c)(3) |
| u.s.-china health summit | 非政府组织 | MA 剑桥 | non-profit organization management | 2013 | uschinahealthsummit.org | 美中医疗健康交流 |
| cmu summit on us-china innovation and entrepreneurship | 非政府组织 | PA 匹兹堡 | non-profit organization management | 2012 | cmu-summit.com | 卡内基梅隆中美创新峰会 |
| michigan china innovation center (MCIC) | 台在美团体 + 行业协会 + 非政府组织 | MI 底特律 | civic & social organization | 2016 | michiganchina.org | 密歇根州政府资助的对华商务机构 |
| our chinese daughters foundation | 台在美团体 + 行业协会 + 非政府组织 | IL | civic & social organization | 1995 | ocdf.org | 中国收养家庭支持 501(c)(3) |
| america-china-society-of-indiana (ACSI) | 台在美团体 + 行业协会 + 非政府组织 | IN 印第安纳波利斯 | civic & social organization | 2010 | americachinasociety.org | 印州对华经贸文化联系 |
| chinese cultural foundation | 基金会 | NY | philanthropy | 2003 | chineseculturalfoundation.org | — |
| china health policy and management society | 高校 | VA | higher education | — | chpams.org | 中国卫生政策与管理学会 |
| america & china international foundation (ACIF) | 高校 | MD 罗克维尔 | higher education | 2002 | acifonline.org | — |
| mit chinese entrepreneurs organization (MIT CEO) | 高校 | MA 剑桥 | higher education | 2017 | mitceo.org | MIT 华人创业者组织 |
| yale-china association | 高校 | CT 纽黑文 | higher education | 1901 | yalechina.org | 雅礼协会，百年对华教育交流 |
| northwest china council | 高校 | OR 波特兰 | higher education | 1980 | nwchina.org | 西北中国理事会 |
| global china connection | 高校 | NY | higher education | 2008 | — | 全球中国联结（学生网络） |
| english language institute/china (ELIC) | 高校 | 美国 | higher education | 1981 | elic.org | 对华英语教学派驻 |
| studies in china | 高校 | CA 帕洛阿尔托 | higher education | 2018 | — | — |
| us-china legal exchange foundation | 律所咨询机构 | NJ 普林斯顿 | legal services | 2008 | uschinalegal.org | 中美法律交流 |
| us china partners, inc. | 律所咨询机构 | NY | management consulting | 2005 | uschinapartners.com | 中美商务咨询 |

### E. 媒体机构（涉华，含中文媒体与涉华英文媒体）

| 名称 | 地区 | 行业 | 成立 | 网址 | 备注 |
|---|---|---|---|---|---|
| china daily usa | NY 纽约 | newspapers | 1984 | chinadailyusa.com | 中国日报美国版 |
| the china press（侨报） | NY 纽约 | newspapers | 1990 | uschinapress.com | 美西/美东华人报纸 |
| china press | CA 阿罕布拉 | media production | 1990 | — | — |
| us-china today | CA 洛杉矶 | online media | 2007 | — | USC 美中学院旗下 |
| the wire china | MA 波士顿 | online media | 2020 | thewirechina.com | 中国商业调查报道 |
| news for chinese | CA 红木城 | newspapers | 2008 | newsforchinese.com | — |
| colorado chinese news | CO 丹佛 | newspapers | — | cocnews.com | — |
| seattle chinese times | WA 西雅图 | media production | 2004 | — | — |
| hollywood chinese tv (HCTV) | CA | broadcast media | 2014 | hctvus.com | 好莱坞中文卫视 |
| china report | NY 纽约 | newspapers | 2008 | china-report.org | — |
| china simplified | FL | online media | 2013 | chinasimplified.com | 中国解读内容 |
| old china | NV 拉斯维加斯 | publishing | — | oldchinabooks.com | 古籍书店 |
| the china investor | CA 尔湾 | publishing | — | thechinainvestor.com | — |
| environmental education media project for china (EEMP) | 美国 / 北京 | media production | — | eemp.org | 中国环境教育媒体项目 |
| beijing enlight media co., ltd. | 美国 | media production | — | — | 京籍媒体公司美国登记 |
| phenom films : beijing - los angeles | CA 圣莫尼卡 | media production | 2008 | phenomfilms-us.com | 中美合拍制作 |

### F. 企业与经贸实体（含中国公司在库内被标注为美国，需存疑）

| 名称 | 库内类型 | 地区 | 行业 | 备注 |
|---|---|---|---|---|
| china netcom（中国网通） | 军工 + 卡脖子高科技公司 | united states（无州） | telecommunications | **中国国企被标注为美国，存疑** |
| china unicom（中国联通） | 军工 | united states（无州） | telecommunications | **同上，存疑** |
| china electronics（中国电子/CETC） | 国防部军方情报机构 + 情报外包机构 | united states | security and investigations | **中国军工电子国企，存疑** |
| sino industries | 军工 | FL | industrial automation | 2004 |
| sino swearingen aircraft corporation | 军工 | 美国 | aviation & aerospace | — |
| sino-canadian metals inc | 涉稀土矿产类公司 | 美国 | mining & metals | — |
| us china mining group inc | 涉稀土矿产类公司 | FL 坦帕 | mining & metals | — |
| ryerson china | 涉稀土矿产类公司 | 美国 | mining & metals | — |
| great taiwan gear ltd | 军工 | SC 格里尔 | machinery | 涉台供应链企业 |
| access china | 军工 + 卡脖子高科技公司 | CA 尔湾 | telecommunications | — |
| china direct | 情报外包机构 | FL 种植园 | outsourcing/offshoring | — |
| chesapeake strategies group china | 国防部军方情报机构 + 情报外包机构 | MD 牛津 | security and investigations | 对华安全咨询 |

### G. 涉台相关（`name_keyword=taiwan`，共 9 条）

us-taiwan business council（VA）· global taiwan institute（DC）· taiwan trade center chicago / miami / san francisco · taiwan excellence en（IL）· taiwan bio industry organization · great taiwan gear ltd（SC）。

---

## 三、剔除 / 存疑（description 错配或语义无关）

以下类型是 `topic=涉华` 噪声的主要来源，**不建议入清单**：

- 餐饮与同名实体：south china restaurant（VA）、china king super buffet（MI）、china rose restaurant（ME）、chopstick chinese cuisine（NY）、kublai khan / yen yen / honeymoon / shanghai / fortune / china fair / china one 等中餐馆，共占噪声池相当比例。
- 维基百科实体错配：capital museum（挂在佛州政府机构上）、standard chinese（挂在电信公司 stanacard 上）、DS Techeetah / Poly Technologies / iResearch / United Imaging / 清华大学 / 中国藏学研究中心 / 中关村 等中文条目被挂到毫不相干的美国小公司（dsgtek、poly6、insearch-group、uninet-imaging、tgs-inc、china-silicon-valley、china-research-center 等）。
- 地名误命中：china grove（德州/北卡小镇）、china spring（德州学区）、shandong china（TX 一家公司）。
- 影视/文化条目：chinese restaurant（湖南卫视综艺）、angel love（台剧）、better days（电影）、keys of the kingdom（1944 电影）、m a o、blaming china（书）。
- 其他：PRC, LLC（艾瑞卡外包，缩写误命中）、postal regulatory commission（缩写 PRC）、hrtpo、ma-osd（毛泽东条目挂在马萨诸塞州政府机构上）等。

**判定规则（可复用）**：命中项需满足其一 —— ①机构名称直接含 china/chinese/sino/us-china/taiwan/beijing 等；②description 自述与中国政策、中国研究、中美关系直接相关且与机构身份一致；否则按存疑处理。

---

## 四、能力边界与限制（务必随清单一起使用）

1. **无分页**：`search_orgs` 单次 `size ≤ 20`，且无 offset。2,528 条无法枚举齐全；本清单是「按类型/关键词多切片」的高置信子集，不是全量。`name_keyword=china` 全量 156 条中也只取了前 20。
2. **议题标签不可靠**：库内无预打涉华标签，`topic=涉华` 为 description+name 弱匹配，噪声比例高（首批 20 条中相关者不足 3 条）。
3. **description 字段存在系统性错配**：同一段中文维基简介被复用到多个不相关组织上，导致按描述判读极易误判；反之，真正涉华的头部机构（如 Brookings、CSIS 总部）因描述未提及中国而**根本检索不到**。
4. **一级类型分类不准**：USCC、US-China Policy Foundation、USCET、Global Taiwan Institute、Surge(Tufts) 等均被归入「国防部军方情报机构」；州级经贸机构被归入「台在美团体」。按 `org_type` 筛选会系统性漏掉/错放。
5. **头部智库覆盖薄弱**：`lookup_org_by_name` 检索 "Center for Strategic and International Studies"（全名）0 命中，"brookings" 仅返回南达科他州地名机构，"csis" 仅返回 Pacific Forum CSIS 与 CSIS 国际安全项目子页。**中美研究主力智库（Brookings、CSIS 总部、Carnegie、NBR、NCUSCR、Asia Society 等）不在库内或无法按名命中**，需联网补全。
6. **集群状态 red**：ES 集群 `es-colony` 状态为 red（6 节点），结果完整性可能受影响，建议以本清单为线索而非终局。

## 五、建议的下一步

1. 用 `name_keyword` 逐类切片扩样（对 18 个一级类型分别跑 china / chinese / sino / us-china / taiwan / beijing / 中国），可把高置信清单从约 100 条扩到 250+ 条（受 20 条/次限制）。
2. 头部涉华智库改用外部知识生成名单，再回库 `lookup_org_by_name` 逐条核验（是否需要）。
3. 对 A/B/C 类组织衔接人员库：`identity-mcp.search_by_company(company_name=..., country="united states")` 拉取关键人物（注意人员库覆盖不均）。
4. 若需要组织—组织关系（资助、合作、听证）或事件时间轴：V1 库内无关系边，需外部补充。
