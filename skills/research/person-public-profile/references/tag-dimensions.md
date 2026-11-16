# 成报后结构化打标（筛选维度）

供问答接口按维度过滤人物。工具：`xw_submit_tags` → 表 `xw_person_tag`。

## 规则

- **受控码**：只能用下表 `dimension_code`，禁止自造。
- **取值**：`yes` / `no` / `unknown`。
- **证据不足**（通讯录、App 下载、未公开行程等）→ 必须 `unknown`，`evidence` 可写「公开资料未见」；禁止硬猜。
- **置信度**：`high` / `medium` / `low`。
- 建议一次提交**覆盖全部维度**（多数可为 unknown）。

## 受控维度

| dimension_code | 含义 |
|----------------|------|
| `ethnicity_foreign_non_chinese` | 主体民族：外籍非华人 |
| `personality_extrovert` | 性格外向（多平台自拍/日常/活动等） |
| `platform_consulting_trade_law_media` | 自带平台：咨询/贸易/律所/媒体等 |
| `motive_political` | 动机·zz：公开反体制等线索 |
| `motive_economic` | 动机·经济：公开资产/收入/涉赌借贷等 |
| `motive_emotional` | 动机·情感：公开婚恋异常或交友线索 |
| `link_a_social_or_travel_or_edu` | 涉A总括：社交/出行/学历任一公开线索 |
| `link_a_travel_5y` | 涉A：近5年赴A公开行程 |
| `link_a_edu_sais` | 涉A学历：Johns Hopkins SAIS |
| `link_a_edu_kennedy` | 涉A学历：Harvard Kennedy School |
| `link_a_edu_gwu` | 涉A学历：George Washington University |
| `link_a_edu_american` | 涉A学历：American University |
| `status_high` | 层次较高：学历/地位/收入 |
| `age_80s` | 年纪较轻：80后（公开出生年） |

## 调用示例

```json
{
  "tags": [
    {
      "dimension_code": "ethnicity_foreign_non_chinese",
      "value": "yes",
      "confidence": "high",
      "evidence": "南非出生，现持美加等多国籍",
      "source_url": "https://en.wikipedia.org/wiki/Elon_Musk"
    },
    {
      "dimension_code": "link_a_travel_5y",
      "value": "unknown",
      "confidence": "low",
      "evidence": "公开资料未见"
    }
  ]
}
```
