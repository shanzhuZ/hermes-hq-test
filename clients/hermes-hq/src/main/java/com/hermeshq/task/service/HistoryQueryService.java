package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 任务历史列表 / 详情 / 删除（按 xw_chat_task 维度；字段对齐 hermes-xa）。
 */
@Service
public class HistoryQueryService {

    private static final Logger log = LoggerFactory.getLogger(HistoryQueryService.class);

    private static final int PREVIEW_LEN = 200;
    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private TaskFinalAnswerQueryService taskFinalAnswerQueryService;

    public Map<String, Object> listTasks(int page, int pageSize, String skillName, String status) {
        return listTasks(page, pageSize, skillName, status, null);
    }

    public Map<String, Object> listTasks(int page, int pageSize, String skillName, String status, String userId) {
        if (page < 1) {
            page = 1;
        }
        if (pageSize < 1) {
            pageSize = 20;
        }
        if (pageSize > 200) {
            pageSize = 200;
        }

        String skill = resolveSkillFilter(skillName);
        String dbStatus = normalizeHistoryStatusFilter(status);
        String apiStatus = dbStatus == null ? null : ApiStatusCompat.toApiStatus(dbStatus);
        String uid = TaskCreateService.normalizeUserId(userId);

        int total = xwTaskMapper.countHistoryTasks(skill, dbStatus, uid);
        int offset = (page - 1) * pageSize;
        List<Map<String, Object>> rows = xwTaskMapper.selectHistoryTasks(skill, dbStatus, uid, offset, pageSize);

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
            body.put("taskType", ApiStatusCompat.toTaskTypeLabel(skill));
            body.put("skillName", skill);
        }
        if (apiStatus != null) {
            body.put("status", apiStatus);
            body.put("statusLabel", ApiStatusCompat.historyStatusLabel(apiStatus));
        }
        if (uid != null) {
            body.put("userId", uid);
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
        body.put("question", buildQuestion(taskId, task, userInput));
        try {
            body.put("report", taskFinalAnswerQueryService.getFinalAnswer(taskId));
        } catch (Exception e) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "detail_report_failed: " + e.getMessage());
        }
        body.put("treeUrl", "/api/tasks/" + taskId + "/tree");
        body.put("finalAnswerUrl", "/api/tasks/" + taskId + "/final-answer");
        try {
            body.put("phases", sanitizePhaseTimes(xwTaskMapper.selectPhasesByTaskId(taskId)));
        } catch (Exception e) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "detail_phases_failed: " + e.getMessage());
        }
        return body;
    }

    /** phases 原样行里的时间字段去掉 T（兼容 snake_case / camelCase 键）。 */
    private static List<Map<String, Object>> sanitizePhaseTimes(List<Map<String, Object>> phases) {
        if (phases == null || phases.isEmpty()) {
            return phases;
        }
        List<Map<String, Object>> out = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> row : phases) {
            if (row == null) {
                continue;
            }
            Map<String, Object> copy = new LinkedHashMap<String, Object>(row);
            String started = ApiTimeCompat.format(firstVal(row, "started_at", "startedAt"));
            String finished = ApiTimeCompat.format(firstVal(row, "finished_at", "finishedAt"));
            String created = ApiTimeCompat.format(firstVal(row, "created_at", "createdAt"));
            String updated = ApiTimeCompat.format(firstVal(row, "updated_at", "updatedAt"));
            copy.put("started_at", started);
            copy.put("startedAt", started);
            copy.put("finished_at", finished);
            copy.put("finishedAt", finished);
            copy.put("created_at", created);
            copy.put("createdAt", created);
            copy.put("updated_at", updated);
            copy.put("updatedAt", updated);
            out.add(copy);
        }
        return out;
    }

    private static Object firstVal(Map<String, Object> row, String k1, String k2) {
        Object v = row.get(k1);
        return v != null ? v : row.get(k2);
    }

    /**
     * 删除历史任务及其 MySQL 关联数据（对齐 xa DELETE /api/history/tasks/{taskId}）。
     * 允许状态：completed(done) / failed / running / cancelled；pending 返回 409。
     */
    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> deleteHistoryTask(String taskId) {
        if (taskId == null || taskId.trim().isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "taskId_required");
        }
        String tid = taskId.trim();
        Map<String, Object> task = xwTaskMapper.selectTaskById(tid);
        if (task == null || task.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "task_not_found");
        }

        String apiStatus = ApiStatusCompat.toApiStatus(stringVal(task.get("status")));
        if (!isDeletableHistoryStatus(apiStatus)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "task_status_not_deletable");
        }

        Map<String, Object> deleted = new LinkedHashMap<String, Object>();
        deleted.put("personTags", Integer.valueOf(safeDelete("personTags", tid)));
        deleted.put("taskHits", Integer.valueOf(safeDelete("taskHits", tid)));
        deleted.put("ingestEvents", Integer.valueOf(safeDelete("ingestEvents", tid)));
        deleted.put("toolEvents", Integer.valueOf(safeDelete("toolEvents", tid)));
        deleted.put("phases", Integer.valueOf(safeDelete("phases", tid)));
        deleted.put("messages", Integer.valueOf(safeDelete("messages", tid)));
        deleted.put("displayRecords", Integer.valueOf(safeDelete("displayRecords", tid)));
        deleted.put("images", Integer.valueOf(safeDelete("images", tid)));
        deleted.put("posts", Integer.valueOf(safeDelete("posts", tid)));
        deleted.put("profiles", Integer.valueOf(safeDelete("profiles", tid)));
        deleted.put("crossPlatformCandidates", Integer.valueOf(safeDelete("crossPlatform", tid)));
        deleted.put("task", Integer.valueOf(xwTaskMapper.deleteTaskById(tid)));

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("ok", Boolean.TRUE);
        body.put("taskId", tid);
        body.put("deleted", deleted);
        // 本系统未接本地 video_bytes 目录删除，与 xa 字段对齐固定 false
        body.put("videoFilesDeleted", Boolean.FALSE);
        return body;
    }

    private int safeDelete(String kind, String taskId) {
        try {
            if ("personTags".equals(kind)) {
                return xwTaskMapper.deletePersonTagsByTaskId(taskId);
            }
            if ("taskHits".equals(kind)) {
                return xwTaskMapper.deleteTaskHitsByTaskId(taskId);
            }
            if ("ingestEvents".equals(kind)) {
                return xwTaskMapper.deleteIngestEventsByTaskId(taskId);
            }
            if ("toolEvents".equals(kind)) {
                return xwTaskMapper.deleteToolEventsByTaskId(taskId);
            }
            if ("phases".equals(kind)) {
                return xwTaskMapper.deletePhasesByTaskId(taskId);
            }
            if ("messages".equals(kind)) {
                return xwTaskMapper.deleteMessagesByTaskId(taskId);
            }
            if ("displayRecords".equals(kind)) {
                return xwTaskMapper.deleteDisplayRecordsByTaskId(taskId);
            }
            if ("images".equals(kind)) {
                return xwTaskMapper.deleteCollectImagesByTaskId(taskId);
            }
            if ("posts".equals(kind)) {
                return xwTaskMapper.deleteCollectPostsByTaskId(taskId);
            }
            if ("profiles".equals(kind)) {
                return xwTaskMapper.deleteCollectProfilesByTaskId(taskId);
            }
            if ("crossPlatform".equals(kind)) {
                return xwTaskMapper.deleteCrossPlatformCandidatesByTaskId(taskId);
            }
        } catch (Exception e) {
            log.warn("历史删除子表跳过 kind={} taskId={}: {}", kind, taskId, e.toString());
            return 0;
        }
        return 0;
    }

    private Map<String, Object> toListItem(Map<String, Object> row) {
        String tid = stringVal(row.get("task_id"));
        String dbStatus = stringVal(row.get("status"));
        String apiStatus = ApiStatusCompat.toApiStatus(dbStatus);
        String skill = stringVal(row.get("skill_name"));
        String answer = stringVal(row.get("answer_markdown"));
        String question = stringVal(row.get("user_message"));

        Map<String, Object> item = new LinkedHashMap<String, Object>();
        item.put("taskId", tid);
        item.put("sessionId", row.get("session_id"));
        item.put("hermesSessionId", row.get("hermes_session_id"));
        item.put("userId", row.get("user_id"));
        item.put("skillName", skill);
        // 对齐 xa：中文业务名 + 前端短码
        item.put("taskType", ApiStatusCompat.toTaskTypeLabel(skill));
        item.put("taskTypeCode", ApiStatusCompat.toTaskTypeCode(skill));
        item.put("status", apiStatus);
        item.put("statusLabel", ApiStatusCompat.historyStatusLabel(apiStatus));
        item.put("currentPhase", row.get("current_phase"));
        item.put("question", preview(question, PREVIEW_LEN));
        item.put("payload", parseJson(row.get("payload_json")));
        item.put("hasAnswer", Boolean.valueOf(!answer.isEmpty()));
        item.put("answerPreview", preview(answer, PREVIEW_LEN));
        item.put("createdAt", ApiTimeCompat.format(row.get("created_at")));
        item.put("startedAt", ApiTimeCompat.format(row.get("started_at")));
        item.put("finishedAt", ApiTimeCompat.format(row.get("finished_at")));
        item.put("detailUrl", "/api/history/tasks/" + tid);
        return item;
    }

    private Map<String, Object> buildQuestion(String taskId, Map<String, Object> task, Map<String, Object> userInput) {
        Map<String, Object> q = new LinkedHashMap<String, Object>();
        if (userInput == null || userInput.isEmpty()) {
            q.put("content", stringVal(task.get("user_message")));
            q.put("payload", null);
            q.put("createdAt", ApiTimeCompat.format(task.get("created_at")));
            return q;
        }
        Object content = userInput.get("content");
        if (content == null || String.valueOf(content).trim().isEmpty()) {
            content = task.get("user_message");
        }
        q.put("content", content);
        q.put("payload", parseJson(userInput.get("payload_json")));
        q.put("createdAt", ApiTimeCompat.format(userInput.get("created_at")));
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

    /**
     * taskType/skillName → 库内 skill_name；无法识别则 400。
     */
    private static String resolveSkillFilter(String skillName) {
        if (skillName == null || skillName.trim().isEmpty()) {
            return null;
        }
        String raw = skillName.trim();
        String skill = TaskCreateService.resolveSkill(raw, "");
        if (TaskCreateService.SKILL_COLLECT.equals(skill)
                || TaskCreateService.SKILL_EXPAND.equals(skill)
                || TaskCreateService.SKILL_VERIFY.equals(skill)
                || TaskCreateService.SKILL_PERSON.equals(skill)) {
            return skill;
        }
        // 再认一次库内 task_type / 短码
        String code = ApiStatusCompat.toTaskTypeCode(raw);
        if ("collect".equals(code)) {
            return TaskCreateService.SKILL_COLLECT;
        }
        if ("expand".equals(code)) {
            return TaskCreateService.SKILL_EXPAND;
        }
        if ("verify".equals(code)) {
            return TaskCreateService.SKILL_VERIFY;
        }
        if ("report".equals(code)) {
            return TaskCreateService.SKILL_PERSON;
        }
        throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid_taskType");
    }

    /** 前端 completed 等 → 库内 done；非法 → 400。 */
    private static String normalizeHistoryStatusFilter(String status) {
        if (status == null || status.trim().isEmpty()) {
            return null;
        }
        String s = status.trim().toLowerCase(Locale.ROOT);
        if ("pending".equals(s) || "running".equals(s) || "completed".equals(s)
                || "done".equals(s) || "cancelled".equals(s) || "failed".equals(s)) {
            return ApiStatusCompat.toDbStatus(s);
        }
        throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "invalid_status");
    }

    /** 允许删除：completed / failed / running / cancelled（对齐 xa）。 */
    private static boolean isDeletableHistoryStatus(String apiStatus) {
        return "completed".equals(apiStatus)
                || "failed".equals(apiStatus)
                || "running".equals(apiStatus)
                || "cancelled".equals(apiStatus);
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
