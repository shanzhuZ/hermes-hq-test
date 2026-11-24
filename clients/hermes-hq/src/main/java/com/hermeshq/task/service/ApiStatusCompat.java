package com.hermeshq.task.service;

/**
 * 对外 API 状态/类型与 hermes-xa 对齐。
 * <p>
 * DB 仍用 pending/running/done/skipped/failed/cancelled；
 * 树/节点 JSON 对外把 {@code done} 映射为 {@code completed}，文案用「结论明确」等。
 * 历史列表/详情用 xa History 文案：「已完成」等。
 */
public final class ApiStatusCompat {

    private ApiStatusCompat() {
    }

    /** DB status → xa 对外 status（done→completed）。 */
    public static String toApiStatus(String dbStatus) {
        String s = dbStatus == null ? "" : dbStatus.trim();
        if ("done".equals(s)) {
            return "completed";
        }
        if (s.isEmpty()) {
            return "pending";
        }
        return s;
    }

    /**
     * 前端/查询 status → 库内 status（completed→done）。
     * 非法值返回 null（由调用方决定是否 400）。
     */
    public static String toDbStatus(String apiOrDbStatus) {
        if (apiOrDbStatus == null || apiOrDbStatus.trim().isEmpty()) {
            return null;
        }
        String s = apiOrDbStatus.trim().toLowerCase();
        if ("completed".equals(s) || "done".equals(s)) {
            return "done";
        }
        if ("pending".equals(s) || "running".equals(s)
                || "failed".equals(s) || "cancelled".equals(s) || "skipped".equals(s)) {
            return s;
        }
        return null;
    }

    /** 与 xa 进度树 statusLabel 一致（结论明确 / 信息缺失…）。 */
    public static String statusLabel(String statusOrDb) {
        String s = toApiStatus(statusOrDb);
        if ("completed".equals(s)) {
            return "结论明确";
        }
        if ("running".equals(s)) {
            return "进行中";
        }
        if ("failed".equals(s)) {
            return "信息缺失";
        }
        if ("skipped".equals(s)) {
            return "已跳过";
        }
        if ("cancelled".equals(s)) {
            return "已取消";
        }
        return "待执行";
    }

    /** 与 xa 历史列表 statusLabel 一致（已完成 / 失败…）。 */
    public static String historyStatusLabel(String statusOrDb) {
        String s = toApiStatus(statusOrDb);
        if ("pending".equals(s)) {
            return "待开始";
        }
        if ("running".equals(s)) {
            return "进行中";
        }
        if ("completed".equals(s)) {
            return "已完成";
        }
        if ("failed".equals(s)) {
            return "失败";
        }
        if ("cancelled".equals(s)) {
            return "已取消";
        }
        return s;
    }

    /**
     * skill_name → xa 库内 task_type。
     * collect→account_collect，expand→account_expand，
     * verification→account_verify，person→account_report。
     */
    public static String toTaskType(String skillName) {
        String s = skillName == null ? "" : skillName.trim();
        if (TaskCreateService.SKILL_COLLECT.equals(s)
                || "account-intelligence-collect".equals(s)
                || "account_collect".equals(s)) {
            return "account_collect";
        }
        if (TaskCreateService.SKILL_EXPAND.equals(s)
                || "account-intelligence-expand".equals(s)
                || "account_expand".equals(s)
                || "account-expansion".equals(s)) {
            return "account_expand";
        }
        if (TaskCreateService.SKILL_VERIFY.equals(s)
                || "account-intelligence-verification".equals(s)
                || "account_verify".equals(s)) {
            return "account_verify";
        }
        if (TaskCreateService.SKILL_PERSON.equals(s)
                || "person-public-profile".equals(s)
                || "account_report".equals(s)
                || "account-intelligence-report".equals(s)) {
            return "account_report";
        }
        return s.isEmpty() ? "account_collect" : s;
    }

    /** skill / db task_type → 前端短码（collect/expand/verify/report）。 */
    public static String toTaskTypeCode(String skillOrDbType) {
        String db = toTaskType(skillOrDbType);
        if ("account_expand".equals(db)) {
            return "expand";
        }
        if ("account_verify".equals(db)) {
            return "verify";
        }
        if ("account_report".equals(db)) {
            return "report";
        }
        if ("account_collect".equals(db)) {
            return "collect";
        }
        return "";
    }

    /** skill / db task_type → 中文业务名（对齐 xa TaskTypeRegistry）。 */
    public static String toTaskTypeLabel(String skillOrDbType) {
        String db = toTaskType(skillOrDbType);
        if ("account_expand".equals(db)) {
            return "账号扩建";
        }
        if ("account_verify".equals(db)) {
            return "账号核查";
        }
        if ("account_report".equals(db)) {
            return "画像写报";
        }
        if ("account_collect".equals(db)) {
            return "账号信息采集";
        }
        return skillOrDbType == null ? "" : skillOrDbType;
    }

    public static String summaryTitle(String taskType) {
        if ("account_expand".equals(taskType)) {
            return "扩建报告";
        }
        if ("account_verify".equals(taskType)) {
            return "核查报告";
        }
        if ("account_report".equals(taskType)) {
            return "公开资料报告";
        }
        return "采集报告";
    }
}
