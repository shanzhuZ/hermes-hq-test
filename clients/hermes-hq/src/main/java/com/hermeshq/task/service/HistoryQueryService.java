package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 任务历史列表 / 详情（按 xw_chat_task 维度）。
 */
@Service
public class HistoryQueryService {

    private static final int PREVIEW_LEN = 200;
    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private TaskFinalAnswerQueryService taskFinalAnswerQueryService;

    public Map<String, Object> listTasks(int page, int pageSize, String skillName, String status) {
        if (page < 1) {
            page = 1;
        }
        if (pageSize < 1) {
            pageSize = 20;
        }
        if (pageSize > 200) {
            pageSize = 200;
        }
        String skill = normalizeSkillFilter(skillName);
        String st = status == null ? "" : status.trim();
        if (st.isEmpty()) {
            st = null;
        }

        int total = xwTaskMapper.countHistoryTasks(skill, st);
        int offset = (page - 1) * pageSize;
        List<Map<String, Object>> rows = xwTaskMapper.selectHistoryTasks(skill, st, offset, pageSize);

        List<Map<String, Object>> list = new ArrayList<Map<String, Object>>();
        if (rows != null) {
            for (Map<String, Object> row : rows) {
                list.add(toListItem(row));
            }
        }

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("page", Integer.valueOf(page));
        body.put("pageSize", Integer.valueOf(pageSize));
        body.put("total", Integer.valueOf(total));
        if (skill != null) {
            body.put("skillName", skill);
        }
        if (st != null) {
            body.put("status", st);
            body.put("statusLabel", TaskTreeQueryService.statusLabel(st));
        }
        body.put("list", list);
        return body;
    }

    public Map<String, Object> getTaskDetail(String taskId) {
        Map<String, Object> task = xwTaskMapper.selectTaskById(taskId);
        if (task == null || task.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "task_not_found");
        }
        Map<String, Object> userInput = null;
        try {
            userInput = xwTaskMapper.selectUserInput(taskId);
        } catch (Exception ignored) {
            // 旧库无 payload_json 列时仍可返回其它字段
        }
        if (userInput != null && !userInput.isEmpty()) {
            task.put("payload_json", userInput.get("payload_json"));
        }
        Map<String, Object> body = toListItem(task);
        body.put("userMessage", stringVal(task.get("user_message")));
        body.put("answerMarkdown", stringVal(task.get("answer_markdown")));
        body.put("errorMessage", stringVal(task.get("error_message")));
        // 与 xa 一致：详情 question 为对象 {content,payload,createdAt}；列表仍是预览字符串
        body.put("question", buildQuestion(taskId, task, userInput));
        // 与 xa 历史详情一致：内嵌完整成报（同 final-answer）
        body.put("report", taskFinalAnswerQueryService.getFinalAnswer(taskId));
        body.put("treeUrl", "/api/tasks/" + taskId + "/tree");
        body.put("finalAnswerUrl", "/api/tasks/" + taskId + "/final-answer");
        body.put("phases", xwTaskMapper.selectPhasesByTaskId(taskId));
        return body;
    }

    private Map<String, Object> toListItem(Map<String, Object> row) {
        String tid = stringVal(row.get("task_id"));
        String status = stringVal(row.get("status"));
        String answer = stringVal(row.get("answer_markdown"));
        String question = stringVal(row.get("user_message"));

        Map<String, Object> item = new LinkedHashMap<String, Object>();
        item.put("taskId", tid);
        item.put("sessionId", row.get("session_id"));
        item.put("hermesSessionId", row.get("hermes_session_id"));
        item.put("skillName", row.get("skill_name"));
        item.put("status", status);
        item.put("statusLabel", TaskTreeQueryService.statusLabel(status));
        item.put("currentPhase", row.get("current_phase"));
        item.put("question", preview(question, PREVIEW_LEN));
        item.put("payload", parseJson(row.get("payload_json")));
        item.put("hasAnswer", Boolean.valueOf(!answer.isEmpty()));
        item.put("answerPreview", preview(answer, PREVIEW_LEN));
        item.put("createdAt", row.get("created_at"));
        item.put("startedAt", row.get("started_at"));
        item.put("finishedAt", row.get("finished_at"));
        item.put("detailUrl", "/api/history/tasks/" + tid);
        return item;
    }

    private Map<String, Object> buildQuestion(String taskId, Map<String, Object> task, Map<String, Object> userInput) {
        Map<String, Object> q = new LinkedHashMap<String, Object>();
        if (userInput == null || userInput.isEmpty()) {
            q.put("content", stringVal(task.get("user_message")));
            q.put("payload", null);
            q.put("createdAt", task.get("created_at"));
            return q;
        }
        Object content = userInput.get("content");
        if (content == null || String.valueOf(content).trim().isEmpty()) {
            content = task.get("user_message");
        }
        q.put("content", content);
        q.put("payload", parseJson(userInput.get("payload_json")));
        q.put("createdAt", userInput.get("created_at"));
        return q;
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

    private static String normalizeSkillFilter(String skillName) {
        if (skillName == null || skillName.trim().isEmpty()) {
            return null;
        }
        return TaskCreateService.resolveSkill(skillName, "");
    }

    private static String preview(String text, int max) {
        if (text == null || text.isEmpty()) {
            return "";
        }
        if (text.length() <= max) {
            return text;
        }
        return text.substring(0, max) + "…";
    }

    private static String stringVal(Object o) {
        return o == null ? "" : String.valueOf(o);
    }
}
