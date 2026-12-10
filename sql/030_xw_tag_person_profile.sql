-- 成报后人物画像打标（对齐 test.json 字段 + task_id + 时间）
USE `hermes-hq-test`;

CREATE TABLE IF NOT EXISTS xw_tag_person_profile (
  id                         BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  task_id                    VARCHAR(64)  NOT NULL COMMENT '关联 xw_chat_task.task_id',
  status                     JSON         NOT NULL COMMENT '人物状态 string[]',
  country_region             JSON         NOT NULL COMMENT '国家/地区 string[]',
  industry                   JSON         NOT NULL COMMENT '所属行业 string[]',
  work_skills                JSON         NOT NULL COMMENT '工作技能 string[]',
  education_experience       JSON         NOT NULL COMMENT '教育经历 string[]',
  education_level            JSON         NOT NULL COMMENT '教育程度 string[]',
  age_generation             JSON         NOT NULL COMMENT '年龄及出生年代 string[]',
  public_expression          JSON         NOT NULL COMMENT '对华公开表达特征 string[]',
  personality_traits         JSON         NOT NULL COMMENT '性格特征 string[]',
  social_interaction_style   JSON         NOT NULL COMMENT '社交互动风格 string[]',
  social_activity            JSON         NOT NULL COMMENT '社交活跃度 string[]',
  interests                  JSON         NOT NULL COMMENT '兴趣爱好 string[]',
  career_background          JSON         NOT NULL COMMENT '职业背景 string[]',
  business_resources         JSON         NOT NULL COMMENT '商业资源 string[]',
  public_needs               JSON         NOT NULL COMMENT '公开需求 string[]',
  business_intent            JSON         NOT NULL COMMENT '商业合作意向 string[]',
  network_experience         JSON         NOT NULL COMMENT 'A链路及关联经历 string[]',
  social_professional_level  JSON         NOT NULL COMMENT '社会及职业层级 string[]',
  social_links               JSON         NOT NULL COMMENT '社交平台链接对象',
  research_evidence          JSON         NOT NULL COMMENT '调研证据对象',
  created_at                 DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
  updated_at                 DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
  UNIQUE KEY uk_task (task_id),
  KEY idx_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='人物成报画像标签（test.json 结构）';
