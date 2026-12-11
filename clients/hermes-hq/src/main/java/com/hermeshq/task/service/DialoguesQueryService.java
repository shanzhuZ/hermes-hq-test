package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.batch.mapper.ReportBatchExcelMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 对话类型 + 分页列表（对齐 xa {@code /api/dialogues*}）。
 * <p>
 * 列表按 task 折叠一条：cancelled &gt; summary(answer) &gt; user_input。
 */
@Service
public class DialoguesQueryService {

    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private ReportBatchExcelMapper reportBatchExcelMapper;

    public Map<String, Object> listDialogueTypes() {
        Map<String, Long> countByDbType = new HashMap<String, Long>();
        List<Map<String, Object>> groups = xwTaskMapper.countTasksGroupBySkillName();
        if (groups != null) {
            for (Map<String, Object> row : groups) {
                String skill = stringVal(firstVal(row, "skill_name", "skillName"));
                if (skill.isEmpty()) {
                    continue;
                }
                String dbType = ApiStatusCompat.toTaskType(skill);
                long cnt = toLong(firstVal(row, "cnt", "count"));
                Long prev = countByDbType.get(dbType);
                countByDbType.put(dbType, Long.valueOf((prev == null ? 0L : prev.longValue()) + cnt));
            }
        }

        List<Map<String, Object>> types = new ArrayList<Map<String, Object>>();
        types.add(typeItem("collect", "账号信息采集", countByDbType.get("account_collect")));
        types.add(typeItem("expand", "账号扩建", countByDbType.get("account_expand")));
        types.add(typeItem("verify", "账号核查", countByDbType.get("account_verify")));
        types.add(typeItem("report", "画像写报", countByDbType.get("account_report")));
        // Excel 批量：独立表 report_batch_excel 计数（对齐 xa）
        long excelCount = 0L;
        try {
            excelCount = reportBatchExcelMapper.countBatches();
        } catch (Exception ignore) {
            // 表未建时不影响其它类型
        }
        types.add(typeItem("excel", "Excel批量核查", Long.valueOf(excelCount)));

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("types", types);
        return body;
    }

    /**
     * @param taskType 可选：collect/expand/verify/report/excel/custom 或 account_*
     */
    public Map<String, Object> listDialogues(int page, int pageSize, String taskType) {
        if (page < 1) {
            page = 1;
        }
        if (pageSize < 1) {
            pageSize = 20;
        }
        if (pageSize > 200) {
            pageSize = 200;
        }

        // Excel 批量历史：查 report_batch_excel（对齐 xa）
        if (taskType != null && "excel".equalsIgnoreCase(taskType.trim())) {
            return listExcelBatchDialogues(page, pageSize);
        }

        String filterLabel = null;
        List<String> skillNames = null;
        if (taskType != null && !taskType.trim().isEmpty()) {
            String dbType = resolveDbTaskTypeExact(taskType);
            filterLabel = ApiStatusCompat.toTaskTypeLabel(dbType);
            skillNames = skillsForDbType(dbType);
        }

        int total = xwTaskMapper.countDialogues(skillNames);
        int offset = (page - 1) * pageSize;
        List<Map<String, Object>> rows = xwTaskMapper.selectDialoguesPage(skillNames, offset, pageSize);
        List<Map<String, Object>> list = toDialogueItems(rows);

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("page", Integer.valueOf(page));
        body.put("pageSize", Integer.valueOf(pageSize));
        body.put("total", Integer.valueOf(total));
        if (filterLabel != null) {
            body.put("taskType", filterLabel);
        }
        body.put("list", list);
        return body;
    }

    /**
     * Excel 批次列表，字段对齐 xa {@code /api/dialogues?taskType=excel}。
     */
    private Map<String, Object> listExcelBatchDialogues(int page, int pageSize) {
        long total;
        List<Map<String, Object>> rows;
        try {
            total = reportBatchExcelMapper.countBatches();
            int offset = (page - 1) * pageSize;
            rows = reportBatchExcelMapper.selectBatchesPage(offset, pageSize);
        } catch (Exception e) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "excel_batch_list_failed: " + e.getMessage());
        }

        Map<String, List<Map<String, Object>>> personsByBatch =
                new HashMap<String, List<Map<String, Object>>>();
        if (rows != null && !rows.isEmpty()) {
            List<String> batchIds = new ArrayList<String>();
            for (Map<String, Object> row : rows) {
                String bid = stringVal(firstVal(row, "batch_id", "batchId"));
                if (!bid.isEmpty()) {
                    batchIds.add(bid);
                }
            }
            if (!batchIds.isEmpty()) {
                try {
                    List<Map<String, Object>> personRows =
                            reportBatchExcelMapper.selectPersonsByBatchIds(batchIds);
                    if (personRows != null) {
                        for (Map<String, Object> pr : personRows) {
                            String bid = stringVal(firstVal(pr, "batch_id", "batchId"));
                            List<Map<String, Object>> bucket = personsByBatch.get(bid);
                            if (bucket == null) {
                                bucket = new ArrayList<Map<String, Object>>();
                                personsByBatch.put(bid, bucket);
                            }
                            bucket.add(toExcelPersonItem(pr));
                        }
                    }
                } catch (Exception ignore) {
                    // 人员明细失败不挡列表
                }
            }
        }

        List<Map<String, Object>> list = new ArrayList<Map<String, Object>>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                String batchId = stringVal(firstVal(row, "batch_id", "batchId"));
                String fileName = stringVal(firstVal(row, "file_name", "fileName"));
                String status = stringVal(row.get("status"));
                Object totalObj = firstVal(row, "total_count", "totalCount");
                int totalCount = totalObj instanceof Number ? ((Number) totalObj).intValue() : 0;
                List<Map<String, Object>> persons = personsByBatch.get(batchId);
                if (persons == null) {
                    persons = new ArrayList<Map<String, Object>>();
                }

                Map<String, Object> item = new LinkedHashMap<String, Object>();
                item.put("id", batchId);
                item.put("taskId", batchId);
                item.put("batchId", batchId);
                item.put("sessionId", null);
                item.put("role", "user");
                item.put("content", "Excel批量核查：" + fileName + "（" + totalCount + "人）");
                item.put("msgType", "excel_batch");
                item.put("taskType", "Excel批量核查");
                item.put("taskTypeCode", "excel");
                item.put("fileName", fileName);
                item.put("status", status);
                item.put("statusLabel", labelExcelBatchStatus(status));
                item.put("totalCount", Integer.valueOf(totalCount));
                item.put("successCount", firstVal(row, "success_count", "successCount"));
                item.put("failedCount", firstVal(row, "failed_count", "failedCount"));
                Object uploadedAt = firstVal(row, "uploaded_at", "uploadedAt");
                Object finishedAt = firstVal(row, "finished_at", "finishedAt");
                Object createdAt = firstVal(row, "created_at", "createdAt");
                item.put("uploadedAt", ApiTimeCompat.format(uploadedAt));
                item.put("finishedAt", ApiTimeCompat.format(finishedAt));
                item.put("persons", persons);
                Map<String, Object> payload = new LinkedHashMap<String, Object>();
                payload.put("batchId", batchId);
                payload.put("fileName", fileName);
                payload.put("totalCount", Integer.valueOf(totalCount));
                payload.put("successCount", firstVal(row, "success_count", "successCount"));
                payload.put("failedCount", firstVal(row, "failed_count", "failedCount"));
                payload.put("persons", persons);
                item.put("payload", payload);
                item.put("createdAt", ApiTimeCompat.format(uploadedAt != null ? uploadedAt : createdAt));
                list.add(item);
            }
        }

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("page", Integer.valueOf(page));
        body.put("pageSize", Integer.valueOf(pageSize));
        body.put("total", Long.valueOf(total));
        body.put("taskType", "Excel批量核查");
        body.put("list", list);
        return body;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> toExcelPersonItem(Map<String, Object> pr) {
        Map<String, Object> item = new LinkedHashMap<String, Object>();
        item.put("id", firstVal(pr, "id", "id"));
        item.put("batchId", firstVal(pr, "batch_id", "batchId"));
        item.put("fileName", firstVal(pr, "file_name", "fileName"));
        item.put("rowId", firstVal(pr, "row_id", "rowId"));
        item.put("taskId", firstVal(pr, "task_id", "taskId"));
        item.put("sessionId", firstVal(pr, "session_id", "sessionId"));
        item.put("name", firstVal(pr, "person_name", "personName"));
        Object ok = firstVal(pr, "submit_ok", "submitOk");
        boolean submitOk = ok instanceof Number && ((Number) ok).intValue() == 1;
        item.put("submitOk", Boolean.valueOf(submitOk));
        item.put("submitError", firstVal(pr, "submit_error", "submitError"));
        item.put("createdAt", ApiTimeCompat.format(firstVal(pr, "created_at", "createdAt")));
        Object parsed = parseJson(firstVal(pr, "person_json", "personJson"));
        if (parsed instanceof Map) {
            Map<String, Object> person = new LinkedHashMap<String, Object>((Map<String, Object>) parsed);
            item.put("person", person);
            if (item.get("name") == null || stringVal(item.get("name")).isEmpty()) {
                Object n = person.get("name");
                if (n == null) {
                    n = person.get("姓名");
                }
                if (n != null) {
                    item.put("name", n);
                }
            }
            if (person.get("fields") != null) {
                item.put("fields", person.get("fields"));
            }
            if (person.get("headers") != null) {
                item.put("headers", person.get("headers"));
            }
            if (person.get("org") != null) {
                item.put("org", person.get("org"));
            }
            if (person.get("position") != null) {
                item.put("position", person.get("position"));
            }
        } else {
            item.put("person", parsed);
        }
        String tid = stringVal(firstVal(pr, "task_id", "taskId"));
        if (!tid.isEmpty()) {
            item.put("pollTaskUrl", "/api/tasks/" + tid);
            item.put("treeUrl", "/api/tasks/" + tid + "/tree");
            item.put("finalAnswerUrl", "/api/tasks/" + tid + "/final-answer");
        }
        return item;
    }

    private static String labelExcelBatchStatus(String status) {
        if (status == null || status.isEmpty() || "running".equals(status) || "pending".equals(status)) {
            return "进行中";
        }
        if ("completed".equals(status)) {
            return "已完成";
        }
        if ("failed".equals(status)) {
            return "失败";
        }
        if ("partial".equals(status)) {
            return "部分完成";
        }
        return ApiStatusCompat.historyStatusLabel(status);
    }

    private List<Map<String, Object>> toDialogueItems(List<Map<String, Object>> rows) {
        List<Map<String, Object>> list = new ArrayList<Map<String, Object>>();
        if (rows == null) {
            return list;
        }
        for (Map<String, Object> row : rows) {
            list.add(toDialogueItem(row));
        }
        return list;
    }

    /**
     * 折叠优先级：cancelled &gt; summary &gt; user_input（对齐 xa）。
     */
    private Map<String, Object> toDialogueItem(Map<String, Object> row) {
        String taskId = stringVal(firstVal(row, "task_id", "taskId"));
        String sessionId = stringVal(firstVal(row, "session_id", "sessionId"));
        String skill = stringVal(firstVal(row, "skill_name", "skillName"));
        String dbStatus = stringVal(row.get("status"));
        String apiStatus = ApiStatusCompat.toApiStatus(dbStatus);

        Object cancelledId = firstVal(row, "cancelled_id", "cancelledId");
        String cancelledContent = stringVal(firstVal(row, "cancelled_content", "cancelledContent"));
        String errorMessage = stringVal(firstVal(row, "error_message", "errorMessage"));
        String answerMarkdown = stringVal(firstVal(row, "answer_markdown", "answerMarkdown"));
        String answerContent = stringVal(firstVal(row, "answer_content", "answerContent"));
        Object answerId = firstVal(row, "answer_id", "answerId");
        String userMessage = stringVal(firstVal(row, "user_message", "userMessage"));
        String personName = stringVal(firstVal(row, "person_name", "personName"));
        if (personName.isEmpty()) {
            personName = com.hermeshq.task.util.PersonNameUtil.fromMessage(userMessage);
        }
        Object userInputId = firstVal(row, "user_input_id", "userInputId");

        Object id;
        String role;
        String content;
        String msgType;
        Object createdAtRaw;

        boolean cancelled = "cancelled".equals(dbStatus) || cancelledId != null;
        if (cancelled) {
            msgType = "cancelled";
            role = "assistant";
            content = !cancelledContent.isEmpty() ? cancelledContent
                    : (!errorMessage.isEmpty() ? errorMessage : "用户结束");
            id = cancelledId != null ? cancelledId : null;
            createdAtRaw = firstVal(row, "cancelled_created_at", "cancelledCreatedAt");
            if (createdAtRaw == null) {
                createdAtRaw = firstVal(row, "created_at", "createdAt");
            }
        } else if (!answerMarkdown.isEmpty() || !answerContent.isEmpty()) {
            msgType = "summary";
            role = "assistant";
            content = !answerMarkdown.isEmpty() ? answerMarkdown : answerContent;
            id = answerId != null ? answerId : null;
            createdAtRaw = firstVal(row, "answer_created_at", "answerCreatedAt");
            if (createdAtRaw == null) {
                createdAtRaw = firstVal(row, "created_at", "createdAt");
            }
        } else {
            msgType = "user_input";
            role = "user";
            content = userMessage;
            id = userInputId != null ? userInputId : null;
            createdAtRaw = firstVal(row, "user_input_created_at", "userInputCreatedAt");
            if (createdAtRaw == null) {
                createdAtRaw = firstVal(row, "created_at", "createdAt");
            }
        }

        Map<String, Object> item = new LinkedHashMap<String, Object>();
        item.put("id", id);
        item.put("taskId", taskId);
        item.put("sessionId", sessionId);
        item.put("role", role);
        // 对话列表：有人名时用短标题，避免前端只显示「人物公开资料核查」
        if ("user_input".equals(msgType) && !personName.isEmpty()
                && skill != null && skill.contains("person-public-profile")) {
            item.put("content", "人物公开资料核查：" + personName);
        } else {
            item.put("content", content);
        }
        item.put("msgType", msgType);
        item.put("taskType", ApiStatusCompat.toTaskTypeLabel(skill));
        item.put("personName", personName);
        item.put("status", apiStatus);
        item.put("statusLabel", ApiStatusCompat.historyStatusLabel(apiStatus));
        item.put("payload", parseJson(firstVal(row, "payload_json", "payloadJson")));
        item.put("createdAt", ApiTimeCompat.format(createdAtRaw));
        return item;
    }

    /**
     * 前端短码 / 库内 task_type → account_*；无法识别抛 400（不做 collect 回退）。
     */
    private static String resolveDbTaskTypeExact(String taskType) {
        String key = taskType.trim().toLowerCase(Locale.ROOT);
        if ("collect".equals(key) || "account_collect".equals(key)
                || TaskCreateService.SKILL_COLLECT.equals(key)) {
            return "account_collect";
        }
        if ("expand".equals(key) || "account_expand".equals(key)
                || TaskCreateService.SKILL_EXPAND.equals(key)
                || "account-expansion".equals(key)) {
            return "account_expand";
        }
        if ("verify".equals(key) || "account_verify".equals(key)
                || TaskCreateService.SKILL_VERIFY.equals(key)) {
            return "account_verify";
        }
        if ("report".equals(key) || "profile".equals(key) || "account_report".equals(key)
                || TaskCreateService.SKILL_PERSON.equals(key)
                || "account-intelligence-report".equals(key)) {
            return "account_report";
        }
        if ("custom".equals(key) || "account_custom".equals(key)
                || "account-intelligence-custom".equals(key)) {
            return "account_custom";
        }
        throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid_taskType");
    }

    private static List<String> skillsForDbType(String dbType) {
        if ("account_collect".equals(dbType)) {
            return Arrays.asList(
                    TaskCreateService.SKILL_COLLECT,
                    "account_collect");
        }
        if ("account_expand".equals(dbType)) {
            return Arrays.asList(
                    TaskCreateService.SKILL_EXPAND,
                    "account-expansion",
                    "account_expand");
        }
        if ("account_verify".equals(dbType)) {
            return Arrays.asList(
                    TaskCreateService.SKILL_VERIFY,
                    "account_verify");
        }
        if ("account_report".equals(dbType)) {
            return Arrays.asList(
                    TaskCreateService.SKILL_PERSON,
                    "account-intelligence-report",
                    "account_report");
        }
        if ("account_custom".equals(dbType)) {
            return Arrays.asList(
                    "account-intelligence-custom",
                    "account_custom");
        }
        return Collections.emptyList();
    }

    private static Map<String, Object> typeItem(String code, String label, Long count) {
        Map<String, Object> item = new LinkedHashMap<String, Object>();
        item.put("code", code);
        item.put("taskType", label);
        item.put("count", Long.valueOf(count == null ? 0L : count.longValue()));
        return item;
    }

    private static Object parseJson(Object raw) {
        if (raw == null) {
            return null;
        }
        if (raw instanceof Map || raw instanceof List) {
            return raw;
        }
        if (raw instanceof byte[]) {
            try {
                return JSON.readValue((byte[]) raw, Object.class);
            } catch (Exception e) {
                return new String((byte[]) raw);
            }
        }
        String text = String.valueOf(raw).trim();
        if (text.isEmpty() || "null".equalsIgnoreCase(text)) {
            return null;
        }
        try {
            return JSON.readValue(text, Object.class);
        } catch (Exception e) {
            return text;
        }
    }

    private static Object firstVal(Map<String, Object> row, String k1, String k2) {
        Object v = row.get(k1);
        return v != null ? v : row.get(k2);
    }

    private static long toLong(Object cntObj) {
        if (cntObj instanceof Number) {
            return ((Number) cntObj).longValue();
        }
        if (cntObj == null) {
            return 0L;
        }
        try {
            return Long.parseLong(String.valueOf(cntObj).trim());
        } catch (Exception e) {
            return 0L;
        }
    }

    private static String stringVal(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }
}
