-- 任务归属用户：登录 ES hermes_xa_login_info.user_id
-- 在 hermes-hq-test 库执行

USE `hermes-hq-test`;

ALTER TABLE xw_chat_task
  ADD COLUMN user_id VARCHAR(64) NULL COMMENT '登录用户ID（hermes_xa_login_info.user_id）' AFTER session_id,
  ADD KEY idx_user_created (user_id, created_at);
