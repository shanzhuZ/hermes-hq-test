-- collect_profiles / collect_posts 增加调研目标人名，便于按人检索采集结果
USE `hermes-hq-test`;

ALTER TABLE collect_profiles
  ADD COLUMN name VARCHAR(128) NOT NULL DEFAULT ''
  COMMENT '调研目标主名称（来自 xw_chat_task.person_name）' AFTER task_id;

CREATE INDEX idx_profiles_name ON collect_profiles (name);

ALTER TABLE collect_posts
  ADD COLUMN name VARCHAR(128) NOT NULL DEFAULT ''
  COMMENT '调研目标主名称（来自 xw_chat_task.person_name）' AFTER task_id;

CREATE INDEX idx_posts_name ON collect_posts (name);

-- 回填：按任务表已有人名
UPDATE collect_profiles p
JOIN xw_chat_task t ON t.task_id = p.task_id
SET p.name = t.person_name
WHERE (p.name IS NULL OR p.name = '')
  AND t.person_name IS NOT NULL AND t.person_name <> '';

UPDATE collect_posts p
JOIN xw_chat_task t ON t.task_id = p.task_id
SET p.name = t.person_name
WHERE (p.name IS NULL OR p.name = '')
  AND t.person_name IS NOT NULL AND t.person_name <> '';
