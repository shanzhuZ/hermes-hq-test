-- 调研目标人名：任务列表短标题 + 打标画像
USE `hermes-hq-test`;

ALTER TABLE xw_chat_task
  ADD COLUMN person_name VARCHAR(128) NOT NULL DEFAULT ''
  COMMENT '调研目标主名称（列表短标题用）' AFTER skill_name;

CREATE INDEX idx_task_person_name ON xw_chat_task (person_name);

ALTER TABLE xw_tag_person_profile
  ADD COLUMN person_name VARCHAR(128) NOT NULL DEFAULT ''
  COMMENT '调研目标主名称' AFTER task_id;

CREATE INDEX idx_profile_person_name ON xw_tag_person_profile (person_name);
