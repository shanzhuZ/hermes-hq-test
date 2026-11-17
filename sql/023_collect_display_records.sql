-- 前端展示层：按 phase_code(=step_key) 查询的 label-value 卡片（对齐 xa 表形，写入靠 current_phase）
-- 执行：对 hermes-hq-test 库跑本脚本（可重复执行）

USE `hermes-hq-test`;

CREATE TABLE IF NOT EXISTS collect_display_records (
  id              BIGINT        NOT NULL AUTO_INCREMENT COMMENT '自增主键',
  task_id         VARCHAR(64)   NOT NULL COMMENT '关联 xw_chat_task.task_id',
  step_key        VARCHAR(64)   NOT NULL COMMENT '步骤键 = 写入时的 phase_code / current_phase',
  data_type       VARCHAR(64)   NOT NULL COMMENT '粗类型：profile/post/candidate/web/verdict/other 等',
  source_table    VARCHAR(64)   NOT NULL COMMENT '来源：业务表名 / tool_event / manual',
  source_ref      VARCHAR(128)  NOT NULL COMMENT '来源主键或稳定引用',
  platform        VARCHAR(32)   NULL     COMMENT '平台，便于过滤',
  account_id      VARCHAR(128)  NULL     COMMENT '平台账号 ID',
  stream_type     VARCHAR(16)   NULL     COMMENT '预留：text/image 等',
  record_title    VARCHAR(256)  NULL     COMMENT '卡片标题',
  display_fields  JSON          NOT NULL COMMENT '展示字段 [{label,value}]',
  created_at      DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '创建时间',
  updated_at      DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3) ON UPDATE CURRENT_TIMESTAMP(3) COMMENT '更新时间',
  PRIMARY KEY (id),
  UNIQUE KEY uk_step_source (task_id, step_key, source_table, source_ref),
  KEY idx_task_type (task_id, data_type),
  KEY idx_task_step (task_id, step_key),
  KEY idx_task_platform (task_id, platform),
  KEY idx_task_account (task_id, account_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='前端展示用记录；业务表双写或仅展示兜底';
