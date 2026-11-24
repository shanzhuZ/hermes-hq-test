-- Excel 批量公开资料核查：批次主表 + 人员明细表
-- 在 hermes-hq-test 库执行
-- 接口契约对齐 hermes-xa /api/report/batch/*

USE `hermes-hq-test`;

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
