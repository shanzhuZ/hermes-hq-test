-- hermes-hq-test 对话接口表（session / task）+ 过程入库
-- 库名按项目：hermes-hq-test
CREATE DATABASE IF NOT EXISTS `hermes-hq-test` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE `hermes-hq-test`;

CREATE TABLE IF NOT EXISTS xw_chat_session (
  session_id          VARCHAR(64)  NOT NULL PRIMARY KEY COMMENT '业务会话ID',
  hermes_session_id   VARCHAR(128) NOT NULL COMMENT 'Hermes /api/sessions 的 id',
  title               VARCHAR(256) NULL,
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_hermes_session (hermes_session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='对话会话';

CREATE TABLE IF NOT EXISTS xw_chat_task (
  task_id             VARCHAR(64)  NOT NULL PRIMARY KEY COMMENT '一次提问/一次 skill 执行',
  session_id          VARCHAR(64)  NOT NULL,
  user_id             VARCHAR(64)  NULL COMMENT '登录用户ID（hermes_xa_login_info.user_id）',
  skill_name          VARCHAR(64)  NOT NULL COMMENT 'person-public-profile',
  person_name         VARCHAR(128) NOT NULL DEFAULT '' COMMENT '调研目标主名称（列表短标题用）',
  status              VARCHAR(32)  NOT NULL DEFAULT 'pending' COMMENT 'pending,running,done,failed,cancelled',
  user_message        MEDIUMTEXT   NOT NULL,
  answer_markdown     MEDIUMTEXT   NULL,
  error_message       TEXT         NULL,
  hermes_run_id       VARCHAR(128) NULL COMMENT '若走 /v1/runs 可填',
  current_phase       VARCHAR(64)  NULL COMMENT '当前粗阶段码',
  started_at          DATETIME     NULL,
  finished_at         DATETIME     NULL,
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_session_created (session_id, created_at),
  KEY idx_user_created (user_id, created_at),
  KEY idx_task_person_name (person_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='会话内单次任务';

CREATE TABLE IF NOT EXISTS xw_chat_message (
  id                  BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  session_id          VARCHAR(64)  NOT NULL,
  task_id             VARCHAR(64)  NULL,
  role                VARCHAR(16)  NOT NULL COMMENT 'user,assistant,system',
  content             MEDIUMTEXT   NOT NULL,
  payload_json        JSON         NULL COMMENT '前端传入的原始请求 JSON（原样存储，渲染提问用）',
  msg_type            VARCHAR(32)  NOT NULL DEFAULT 'text' COMMENT 'user_input,answer,error',
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_session_id (session_id, id),
  KEY idx_task_id (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='会话消息（历史）';

CREATE TABLE IF NOT EXISTS xw_task_phase (
  id                  BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  task_id             VARCHAR(64)  NOT NULL,
  phase_code          VARCHAR(64)  NOT NULL,
  phase_name          VARCHAR(128) NULL,
  parent_code         VARCHAR(64)  NULL COMMENT '父阶段 phase_code；顶层为空',
  seq                 INT          NOT NULL DEFAULT 0,
  status              VARCHAR(32)  NOT NULL DEFAULT 'pending' COMMENT 'pending,running,done,skipped,failed',
  message             VARCHAR(512) NULL,
  started_at          DATETIME     NULL,
  finished_at         DATETIME     NULL,
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_task_phase (task_id, phase_code),
  KEY idx_task_seq (task_id, seq),
  KEY idx_task_parent (task_id, parent_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='任务阶段（可含子节点）';

CREATE TABLE IF NOT EXISTS xw_tool_event (
  id                  BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  task_id             VARCHAR(64)  NOT NULL,
  tool_call_id        VARCHAR(64)  NOT NULL COMMENT '幂等键',
  tool_name           VARCHAR(128) NOT NULL,
  mcp_server          VARCHAR(128) NULL,
  tool_args           MEDIUMTEXT   NULL,
  tool_output         MEDIUMTEXT   NULL,
  status              VARCHAR(32)  NOT NULL DEFAULT 'success' COMMENT 'success,error,started',
  duration_ms         INT          NULL,
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_tool_call (tool_call_id),
  KEY idx_task_created (task_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='工具调用审计';

CREATE TABLE IF NOT EXISTS xw_task_hit (
  id                  BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  task_id             VARCHAR(64)  NOT NULL,
  skill_name          VARCHAR(64)  NULL,
  hit_type            VARCHAR(32)  NOT NULL DEFAULT 'other' COMMENT 'profile,post,candidate,search,document,other',
  platform            VARCHAR(64)  NULL,
  title               VARCHAR(512) NULL,
  summary             VARCHAR(1024) NULL,
  dedupe_key          VARCHAR(191) NOT NULL,
  payload_json        MEDIUMTEXT   NOT NULL COMMENT '[{label,value},...] 展示字段',
  source_tool         VARCHAR(128) NULL,
  tool_event_id       VARCHAR(64)  NULL COMMENT '对应 xw_tool_event.tool_call_id',
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uk_task_dedupe (task_id, dedupe_key),
  KEY idx_task_type (task_id, hit_type),
  KEY idx_platform (platform)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='归一化可查询命中';

CREATE TABLE IF NOT EXISTS xw_ingest_event (
  event_id            VARCHAR(64)  NOT NULL PRIMARY KEY,
  task_id             VARCHAR(64)  NOT NULL,
  event_type          VARCHAR(64)  NOT NULL,
  created_at          DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_task (task_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='历史 HTTP 回调幂等（可选）';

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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='人物成报结构化标签（旧版 EAV，新任务改写 xw_tag_person_profile）';

CREATE TABLE IF NOT EXISTS xw_tag_person_profile (
  id                         BIGINT       NOT NULL AUTO_INCREMENT PRIMARY KEY,
  task_id                    VARCHAR(64)  NOT NULL COMMENT '关联 xw_chat_task.task_id',
  person_name                VARCHAR(128) NOT NULL DEFAULT '' COMMENT '调研目标主名称',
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
  KEY idx_created (created_at),
  KEY idx_profile_person_name (person_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='人物成报画像标签（test.json 结构）';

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

CREATE TABLE IF NOT EXISTS report_batch_excel (
  batch_id       VARCHAR(160)  NOT NULL COMMENT '唯一ID：excel名_时间戳',
  file_name      VARCHAR(512)  NOT NULL COMMENT 'Excel 文件名',
  status         VARCHAR(32)   NOT NULL DEFAULT 'running'
      COMMENT '任务状态：pending/running/completed/failed/partial',
  total_count    INT           NOT NULL DEFAULT 0 COMMENT '计划下发人数',
  success_count  INT           NOT NULL DEFAULT 0 COMMENT '下发成功人数',
  failed_count   INT           NOT NULL DEFAULT 0 COMMENT '下发失败人数',
  uploaded_at    DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3) COMMENT '上传/下发时间',
  finished_at    DATETIME(3)   NULL COMMENT '完事时间（整批收口后填写）',
  created_at     DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  updated_at     DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
                                 ON UPDATE CURRENT_TIMESTAMP(3),
  PRIMARY KEY (batch_id),
  KEY idx_uploaded (uploaded_at),
  KEY idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Excel批量公开资料核查-批次';

CREATE TABLE IF NOT EXISTS report_batch_excel_persons (
  id             BIGINT        NOT NULL AUTO_INCREMENT,
  batch_id       VARCHAR(160)  NOT NULL COMMENT '所属批次唯一ID',
  file_name      VARCHAR(512)  NOT NULL COMMENT 'Excel 文件名',
  row_id         VARCHAR(64)   NULL COMMENT '前端行号',
  task_id        VARCHAR(64)   NULL COMMENT '子任务 taskId（下发失败可空）',
  session_id     VARCHAR(128)  NULL COMMENT '子任务 sessionId',
  person_name    VARCHAR(256)  NULL COMMENT '姓名',
  person_json    JSON          NULL COMMENT '人员完整信息（含 fields 等）',
  submit_ok      TINYINT(1)    NOT NULL DEFAULT 0 COMMENT '是否下发成功',
  submit_error   VARCHAR(500)  NULL COMMENT '下发失败原因',
  created_at     DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  PRIMARY KEY (id),
  KEY idx_batch (batch_id),
  KEY idx_task (task_id),
  KEY idx_batch_name (batch_id, person_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Excel批量公开资料核查-人员明细';

-- 工具映射业务表见 sql/020_collect_tool_ingest.sql（collect_profiles / collect_posts / cross_platform_candidates）
-- 打标迁移见 sql/022_xw_person_tag.sql
-- 前端展示层见 sql/023_collect_display_records.sql（step_key=phase_code）
-- 图片资产见 sql/025_collect_images.sql（HBase/本地原图 + OCR/Vision）
-- 问答多轮见 sql/027_xw_qa_turn.sql
-- Excel 批量写报见 sql/028_xw_batch_excel.sql（report_batch_excel）

