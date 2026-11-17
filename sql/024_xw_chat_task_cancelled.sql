-- 任务可被 Java API 结束：pending/running → cancelled
USE `hermes-hq-test`;

ALTER TABLE xw_chat_task
  MODIFY COLUMN status VARCHAR(32) NOT NULL DEFAULT 'pending'
  COMMENT 'pending,running,done,failed,cancelled';
