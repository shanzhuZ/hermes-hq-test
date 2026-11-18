package com.hermeshq.task.service;

/**
 * 对外 API 状态/类型与 hermes-xa 对齐。
 * <p>
 * DB 仍用 pending/running/done/skipped/failed/cancelled；
 * 树/节点 JSON 对外把 {@code done} 映射为 {@code completed}，文案用「结论明确」等。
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

    /** 与 xa TaskTreeQueryService.statusLabel 一致。 */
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

    /**
     * skill_name → xa taskType。
     * collect→account_collect，expand→account_expand，
     * verification→account_verify，person→account_report。
     */
    public static String toTaskType(String skillName) {
        String s = skillName == null ? "" : skillName.trim();
        if (TaskCreateService.SKILL_COLLECT.equals(s)
                || "account-intelligence-collect".equals(s)) {
            return "account_collect";
        }
        if (TaskCreateService.SKILL_EXPAND.equals(s)
                || "account-intelligence-expand".equals(s)) {
            return "account_expand";
        }
        if (TaskCreateService.SKILL_VERIFY.equals(s)
                || "account-intelligence-verification".equals(s)) {
            return "account_verify";
        }
        if (TaskCreateService.SKILL_PERSON.equals(s)
                || "person-public-profile".equals(s)) {
            return "account_report";
        }
        return s.isEmpty() ? "account_collect" : s;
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
