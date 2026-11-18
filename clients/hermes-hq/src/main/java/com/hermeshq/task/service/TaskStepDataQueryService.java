package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 步骤展示数据（对齐 xa {@code GET /api/tasks/{taskId}/steps/{stepKey}/data}）。
 */
@Service
public class TaskStepDataQueryService {

    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    public Map<String, Object> getStepData(String taskId, String stepKey) {
        String tid = trim(taskId);
        String sk = trim(stepKey);
        Map<String, Object> task = xwTaskMapper.selectTaskById(tid);
        if (task == null || task.isEmpty()) {
            return notFound("task_not_found", tid, sk);
        }

        Map<String, Object> phase = xwTaskMapper.selectPhaseByCode(tid, sk);
        List<Map<String, Object>> displayProbe = safeDisplay(tid, sk);
        if ((phase == null || phase.isEmpty())
                && (displayProbe == null || displayProbe.isEmpty())) {
            return notFound("step_not_found", tid, sk);
        }

        String status = phase == null
                ? "completed"
                : ApiStatusCompat.toApiStatus(stringVal(phase.get("status")));
        String title = phase == null ? sk : stringVal(phase.get("phase_name"));
        if (title.isEmpty()) {
            title = sk;
        }
        String message = phase == null ? "" : stringVal(phase.get("message"));

        String dataType = resolveDataTypeFromRows(displayProbe, sk);
        List<Map<String, Object>> records = loadDisplayRecords(displayProbe);

        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("taskId", tid);
        out.put("stepKey", sk);
        out.put("title", title);
        out.put("status", status);
        out.put("statusLabel", ApiStatusCompat.statusLabel(status));
        out.put("message", message);
        out.put("dataType", dataType);
        out.put("recordCount", Integer.valueOf(records.size()));
        out.put("records", records);
        return out;
    }

    private List<Map<String, Object>> safeDisplay(String taskId, String stepKey) {
        try {
            return xwTaskMapper.selectDisplayRecordsByStepKey(taskId, stepKey);
        } catch (Exception e) {
            return new ArrayList<Map<String, Object>>();
        }
    }

    private List<Map<String, Object>> loadDisplayRecords(List<Map<String, Object>> rows) {
        if (rows == null || rows.isEmpty()) {
            return new ArrayList<Map<String, Object>>();
        }
        // 若已有业务卡片，过滤 tool_event 的 schema 兜底脏数据（对齐 xa「只看展示层业务 records」）
        boolean hasBiz = false;
        for (Map<String, Object> row : rows) {
            String dt = stringVal(row.get("data_type"));
            String src = stringVal(row.get("source_table"));
            if (!"other".equals(dt) || !"tool_event".equals(src)) {
                if (!dt.isEmpty() && !"other".equals(dt)) {
                    hasBiz = true;
                    break;
                }
                if ("collect_profiles".equals(src) || "collect_posts".equals(src)
                        || "cross_platform_candidates".equals(src)
                        || "manual".equals(src)) {
                    hasBiz = true;
                    break;
                }
            }
        }

        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> row : rows) {
            String dt = stringVal(row.get("data_type"));
            String src = stringVal(row.get("source_table"));
            if (hasBiz && "tool_event".equals(src) && ("other".equals(dt) || dt.isEmpty())) {
                continue;
            }
            Map<String, Object> item = new LinkedHashMap<String, Object>();
            // xa records 字段
            item.put("id", row.get("id"));
            item.put("recordTitle", row.get("record_title"));
            item.put("platform", row.get("platform"));
            item.put("accountId", row.get("account_id"));
            item.put("fields", parseDisplayFields(row.get("display_fields")));
            out.add(item);
        }
        return out;
    }

    private static String resolveDataTypeFromRows(List<Map<String, Object>> rows, String stepKey) {
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                String dt = stringVal(row.get("data_type"));
                if (!dt.isEmpty() && !"other".equals(dt)) {
                    return dt;
                }
            }
        }
        String sk = stepKey == null ? "" : stepKey.toLowerCase();
        if (sk.contains("profile") || "seed".equals(sk) || "maigret".equals(sk)) {
            return "collect_profiles";
        }
        if (sk.contains("post")) {
            return "collect_posts";
        }
        if (sk.contains("stream") || sk.contains("image") || sk.contains("ocr")) {
            return "image_analysis";
        }
        if (sk.contains("verify") || sk.contains("confirm") || sk.contains("match")) {
            return "verdict";
        }
        return "other";
    }

    @SuppressWarnings("unchecked")
    private static Object parseDisplayFields(Object raw) {
        if (raw == null) {
            return new ArrayList<Object>();
        }
        if (raw instanceof List) {
            return raw;
        }
        if (raw instanceof byte[]) {
            try {
                return JSON.readValue((byte[]) raw, List.class);
            } catch (Exception e) {
                return new ArrayList<Object>();
            }
        }
        String text = String.valueOf(raw).trim();
        if (text.isEmpty()) {
            return new ArrayList<Object>();
        }
        try {
            return JSON.readValue(text, List.class);
        } catch (Exception e) {
            return new ArrayList<Object>();
        }
    }

    private static Map<String, Object> notFound(String error, String taskId, String stepKey) {
        Map<String, Object> err = new LinkedHashMap<String, Object>();
        err.put("error", error);
        err.put("taskId", taskId);
        err.put("stepKey", stepKey);
        return err;
    }

    private static String trim(String s) {
        return s == null ? "" : s.trim();
    }

    private static String stringVal(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }
}
