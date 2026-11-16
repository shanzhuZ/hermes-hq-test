-- 阶段树：支持运行中追加子节点（parent_code）
USE `hermes-hq-test`;

ALTER TABLE xw_task_phase
  ADD COLUMN parent_code VARCHAR(64) NULL COMMENT '父阶段 phase_code；顶层为空' AFTER phase_name;

ALTER TABLE xw_task_phase
  ADD KEY idx_task_parent (task_id, parent_code);
