-- 成报后结构化打标（供问答按筛选维度过滤）
USE `hermes-hq-test`;

CREATE TABLE IF NOT EXISTS xw_person_tag (
  id                  BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  task_id             VARCHAR(64)  NOT NULL COMMENT '关联 xw_chat_task.task_id',
  dimension_code      VARCHAR(64)  NOT NULL COMMENT '受控维度码',
  value               VARCHAR(16)  NOT NULL COMMENT 'yes/no/unknown',
  confidence          VARCHAR(16)  NOT NULL DEFAULT 'low' COMMENT 'high/medium/low',
  evidence            VARCHAR(1024) NULL COMMENT '成报摘录或公开依据',
  source_url          VARCHAR(1024) NULL COMMENT '可选来源 URL',
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_task_dim (task_id, dimension_code),
  KEY idx_dim_value (dimension_code, value),
  KEY idx_task (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='人物成报结构化标签';
