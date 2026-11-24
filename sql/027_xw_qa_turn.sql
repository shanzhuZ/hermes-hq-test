-- 问答多轮：同 session 追问；每轮独立 task_id + status
USE `hermes-hq-test`;

CREATE TABLE IF NOT EXISTS xw_qa_turn (
  id              BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  session_id      VARCHAR(64)  NOT NULL COMMENT '业务会话ID，同会话多轮共用',
  task_id         VARCHAR(64)  NOT NULL COMMENT '本轮提问唯一ID（同会话每次提问新生成）',
  question        MEDIUMTEXT   NOT NULL COMMENT '用户提问',
  asked_at        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '提问时间',
  answer          MEDIUMTEXT   NULL     COMMENT '模型完整回答；未结束可为空',
  finished_at     DATETIME     NULL     COMMENT '回答结束时间',
  status          VARCHAR(32)  NOT NULL DEFAULT 'pending'
                  COMMENT 'pending,running,done,failed,cancelled',
  UNIQUE KEY uk_task (task_id),
  KEY idx_session_asked (session_id, asked_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='问答多轮：一轮一 task_id';
