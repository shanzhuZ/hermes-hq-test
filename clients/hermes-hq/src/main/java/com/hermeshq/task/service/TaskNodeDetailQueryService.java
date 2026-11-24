package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 单节点元数据（对齐 xa {@code GET /api/tasks/{taskId}/nodes/{nodeId}}）。
 */
@Service
public class TaskNodeDetailQueryService {

    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private TaskFinalAnswerQueryService taskFinalAnswerQueryService;

    public Map<String, Object> getNodeDetail(String taskId, String nodeId) {
        String tid = trim(taskId);
        String nid = trim(nodeId);
        Map<String, Object> task = xwTaskMapper.selectTaskById(tid);
        if (task == null || task.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "task_not_found");
            err.put("taskId", tid);
            err.put("nodeId", nid);
            return err;
        }

        if ("user_query".equals(nid)) {
            Map<String, Object> userInput = null;
            try {
                userInput = xwTaskMapper.selectUserInput(tid);
            } catch (Exception ignored) {
                // 旧库无 payload_json 列时回退到 task.user_message
            }
            Map<String, Object> out = new LinkedHashMap<String, Object>();
            out.put("nodeId", nid);
            out.put("type", "query");
            if (userInput != null && !userInput.isEmpty()) {
                Object content = userInput.get("content");
                if (content == null || String.valueOf(content).trim().isEmpty()) {
                    content = task.get("user_message");
                }
                out.put("content", content);
                out.put("payload", parseJson(userInput.get("payload_json")));
                out.put("createdAt", ApiTimeCompat.formatOrEmpty(userInput.get("created_at")));
            } else {
                out.put("content", stringVal(task.get("user_message")));
                out.put("payload", null);
                out.put("createdAt", ApiTimeCompat.formatOrEmpty(task.get("created_at")));
            }
            return out;
        }
        if ("summary".equals(nid)) {
            Map<String, Object> answer = taskFinalAnswerQueryService.getFinalAnswer(tid);
            Map<String, Object> out = new LinkedHashMap<String, Object>();
            out.put("nodeId", nid);
            out.put("type", "summary");
            out.put("content", answer.get("content"));
            out.put("createdAt", ApiTimeCompat.formatOrEmpty(answer.get("createdAt")));
            out.put("reportTags", answer.get("reportTags"));
            return out;
        }
        if (nid.startsWith("tool_")) {
            long toolId;
            try {
                toolId = Long.parseLong(nid.substring(5));
            } catch (Exception e) {
                return nodeNotFound(nid);
            }
            Map<String, Object> row;
            try {
                row = xwTaskMapper.selectToolEventById(tid, toolId);
            } catch (Exception e) {
                return nodeNotFound(nid);
            }
            if (row == null || row.isEmpty()) {
                return nodeNotFound(nid);
            }
            Map<String, Object> out = new LinkedHashMap<String, Object>();
            out.put("nodeId", nid);
            out.put("type", "tool");
            out.put("toolName", row.get("tool_name"));
            out.put("status", row.get("status"));
            out.put("durationMs", row.get("duration_ms"));
            out.put("executedAt", ApiTimeCompat.formatOrEmpty(row.get("created_at")));
            out.put("toolArgs", parseJson(row.get("tool_args")));
            out.put("toolOutput", parseJson(row.get("tool_output")));
            return out;
        }

        Map<String, Object> row = xwTaskMapper.selectPhaseByCode(tid, nid);
        if (row == null || row.isEmpty()) {
            return nodeNotFound(nid);
        }
        String st = ApiStatusCompat.toApiStatus(stringVal(row.get("status")));
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("nodeId", nid);
        out.put("type", "step");
        out.put("stepKey", row.get("phase_code"));
        out.put("title", stringVal(row.get("phase_name")).isEmpty()
                ? row.get("phase_code") : row.get("phase_name"));
        out.put("sourceTag", null);
        out.put("status", st);
        out.put("statusLabel", ApiStatusCompat.statusLabel(st));
        out.put("message", row.get("message"));
        out.put("payload", null);
        out.put("startedAt", ApiTimeCompat.formatOrEmpty(row.get("started_at")));
        out.put("finishedAt", ApiTimeCompat.formatOrEmpty(row.get("finished_at")));
        return out;
    }

    private static Map<String, Object> nodeNotFound(String nodeId) {
        Map<String, Object> err = new LinkedHashMap<String, Object>();
        err.put("error", "node_not_found");
        err.put("nodeId", nodeId);
        return err;
    }

    private static Object parseJson(Object raw) {
        if (raw == null) {
            return null;
        }
        if (!(raw instanceof String) && !(raw instanceof byte[])) {
            return raw;
        }
        String text;
        if (raw instanceof byte[]) {
            text = new String((byte[]) raw);
        } else {
            text = ((String) raw).trim();
        }
        if (text.isEmpty()) {
            return null;
        }
        try {
            return JSON.readValue(text, Object.class);
        } catch (Exception e) {
            return text;
        }
    }

    private static String trim(String s) {
        return s == null ? "" : s.trim();
    }

    private static String stringVal(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }

}
