package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.batch.mapper.ReportBatchExcelMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import com.hermeshq.task.util.PersonNameUtil;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.annotation.Lazy;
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
 * <p>
 * 删除：支持普通 taskId 与 Excel 批次 batchId；pending/running 先停止再删。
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

    @Autowired
    private TaskEndService taskEndService;

    @Autowired
    private ReportBatchExcelMapper reportBatchExcelMapper;

    /** 代理自引用，保证内部调用仍走 @Transactional */
    @Autowired
    @Lazy
    private HistoryQueryService self;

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
     * 删除历史任务 / Excel 批次及其 MySQL 关联数据。
     * <ul>
     *   <li>path 为 Excel {@code batchId}：停止该批全部进行中子任务后，删子任务 + 批次表</li>
     *   <li>path 为普通 {@code taskId}：进行中则先停止，再删关联数据（各类 skill 均可）</li>
     * </ul>
     */
    public Map<String, Object> deleteHistoryTask(String taskId) {
        if (taskId == null || taskId.trim().isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "taskId_required");
        }
        String id = taskId.trim();

        Map<String, Object> batch = null;
        try {
            batch = reportBatchExcelMapper.selectBatchById(id);
        } catch (Exception e) {
            log.warn("查 Excel 批次失败 id={}: {}", id, e.toString());
        }
        if (batch != null && !batch.isEmpty()) {
            return deleteExcelBatch(id, batch);
        }

        Map<String, Object> task = xwTaskMapper.selectTaskById(id);
        if (task == null || task.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "task_not_found");
        }

        boolean stopped = stopIfActive(id, task);
        Map<String, Object> deleted = self.deleteTaskRelatedData(id);

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("ok", Boolean.TRUE);
        body.put("taskId", id);
        body.put("kind", "task");
        body.put("stopped", Boolean.valueOf(stopped));
        body.put("deleted", deleted);
        // 本系统未接本地 video_bytes 目录删除，与 xa 字段对齐固定 false
        body.put("videoFilesDeleted", Boolean.FALSE);
        return body;
    }

    /**
     * 按 Excel 唯一 batchId：先停批内全部 pending/running 子任务，再删子任务与批次行。
     */
    private Map<String, Object> deleteExcelBatch(String batchId, Map<String, Object> batchRow) {
        List<Map<String, Object>> persons;
        try {
            persons = reportBatchExcelMapper.selectPersonsByBatchId(batchId);
        } catch (Exception e) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR,
                    "excel_batch_persons_query_failed: " + e.getMessage());
        }
        if (persons == null) {
            persons = new ArrayList<Map<String, Object>>();
        }

        List<String> childTaskIds = new ArrayList<String>();
        List<String> stoppedTaskIds = new ArrayList<String>();
        for (Map<String, Object> pr : persons) {
            if (pr == null) {
                continue;
            }
            String childTid = stringVal(firstVal(pr, "task_id", "taskId")).trim();
            if (childTid.isEmpty() || childTaskIds.contains(childTid)) {
                continue;
            }
            childTaskIds.add(childTid);
            Map<String, Object> childTask = xwTaskMapper.selectTaskById(childTid);
            if (childTask == null || childTask.isEmpty()) {
                continue;
            }
            if (stopIfActive(childTid, childTask)) {
                stoppedTaskIds.add(childTid);
            }
        }

        Map<String, Object> tasksDeleted = self.deleteExcelBatchData(batchId, childTaskIds);

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("ok", Boolean.TRUE);
        body.put("taskId", batchId);
        body.put("batchId", batchId);
        body.put("kind", "excel");
        body.put("fileName", firstVal(batchRow, "file_name", "fileName"));
        body.put("stopped", Boolean.valueOf(!stoppedTaskIds.isEmpty()));
        body.put("stoppedTaskIds", stoppedTaskIds);
        body.put("childTaskIds", childTaskIds);
        body.put("deleted", tasksDeleted);
        body.put("videoFilesDeleted", Boolean.FALSE);
        return body;
    }

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> deleteExcelBatchData(String batchId, List<String> childTaskIds) {
        Map<String, Object> agg = newEmptyDeletedCounts();
        int taskRows = 0;
        if (childTaskIds != null) {
            for (String tid : childTaskIds) {
                if (tid == null || tid.trim().isEmpty()) {
                    continue;
                }
                // 已在外层事务中，直接删子表（勿再走代理嵌套）
                Map<String, Object> one = deleteTaskRelatedDataInternal(tid.trim());
                mergeDeletedCounts(agg, one);
                Object t = one.get("task");
                if (t instanceof Number) {
                    taskRows += ((Number) t).intValue();
                }
            }
        }
        int persons = 0;
        int batch = 0;
        try {
            persons = reportBatchExcelMapper.deletePersonsByBatchId(batchId);
        } catch (Exception e) {
            log.warn("删除 Excel 人员明细失败 batchId={}: {}", batchId, e.toString());
        }
        try {
            batch = reportBatchExcelMapper.deleteBatchById(batchId);
        } catch (Exception e) {
            log.warn("删除 Excel 批次失败 batchId={}: {}", batchId, e.toString());
        }
        agg.put("excelPersons", Integer.valueOf(persons));
        agg.put("excelBatch", Integer.valueOf(batch));
        agg.put("task", Integer.valueOf(taskRows));
        return agg;
    }

    /**
     * pending/running 先走停止接口；已终态则跳过。停止失败（竞态）不阻断删除。
     */
    private boolean stopIfActive(String taskId, Map<String, Object> taskRow) {
        String dbStatus = stringVal(taskRow.get("status")).trim().toLowerCase(Locale.ROOT);
        if (!"pending".equals(dbStatus) && !"running".equals(dbStatus)) {
            return false;
        }
        try {
            taskEndService.endTask(taskId);
            return true;
        } catch (ResponseStatusException e) {
            log.info("删除前停止任务跳过 taskId={} reason={}", taskId, e.getReason());
            return false;
        } catch (Exception e) {
            log.warn("删除前停止任务失败 taskId={}: {}", taskId, e.toString());
            return false;
        }
    }

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> deleteTaskRelatedData(String tid) {
        return deleteTaskRelatedDataInternal(tid);
    }

    private Map<String, Object> deleteTaskRelatedDataInternal(String tid) {
        Map<String, Object> deleted = new LinkedHashMap<String, Object>();
        deleted.put("personProfile", Integer.valueOf(safeDelete("personProfile", tid)));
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
        int taskN = 0;
        try {
            taskN = xwTaskMapper.deleteTaskById(tid);
        } catch (Exception e) {
            log.warn("删除任务主表失败 taskId={}: {}", tid, e.toString());
        }
        deleted.put("task", Integer.valueOf(taskN));
        return deleted;
    }

    private static Map<String, Object> newEmptyDeletedCounts() {
        Map<String, Object> deleted = new LinkedHashMap<String, Object>();
        deleted.put("personProfile", Integer.valueOf(0));
        deleted.put("personTags", Integer.valueOf(0));
        deleted.put("taskHits", Integer.valueOf(0));
        deleted.put("ingestEvents", Integer.valueOf(0));
        deleted.put("toolEvents", Integer.valueOf(0));
        deleted.put("phases", Integer.valueOf(0));
        deleted.put("messages", Integer.valueOf(0));
        deleted.put("displayRecords", Integer.valueOf(0));
        deleted.put("images", Integer.valueOf(0));
        deleted.put("posts", Integer.valueOf(0));
        deleted.put("profiles", Integer.valueOf(0));
        deleted.put("crossPlatformCandidates", Integer.valueOf(0));
        deleted.put("task", Integer.valueOf(0));
        deleted.put("excelPersons", Integer.valueOf(0));
        deleted.put("excelBatch", Integer.valueOf(0));
        return deleted;
    }

    private static void mergeDeletedCounts(Map<String, Object> agg, Map<String, Object> one) {
        if (agg == null || one == null) {
            return;
        }
        for (Map.Entry<String, Object> e : one.entrySet()) {
            String k = e.getKey();
            // task / excel* 由批次删除外层单独累计
            if ("task".equals(k) || "excelPersons".equals(k) || "excelBatch".equals(k)) {
                continue;
            }
            int a = toInt(agg.get(k));
            int b = toInt(e.getValue());
            agg.put(k, Integer.valueOf(a + b));
        }
    }

    private static int toInt(Object o) {
        if (o instanceof Number) {
            return ((Number) o).intValue();
        }
        if (o == null) {
            return 0;
        }
        try {
            return Integer.parseInt(String.valueOf(o).trim());
        } catch (Exception e) {
            return 0;
        }
    }

    private int safeDelete(String kind, String taskId) {
        try {
            if ("personProfile".equals(kind)) {
                return xwTaskMapper.deletePersonProfileByTaskId(taskId);
            }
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
        String personName = stringVal(row.get("person_name"));
        if (personName.isEmpty()) {
            personName = PersonNameUtil.fromMessage(question);
        }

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
        item.put("personName", personName);
        // 列表短标题：有人名时避免整段提示词被前端截断成「人物公开资料核查」
        item.put("question", PersonNameUtil.listQuestion(skill, personName, question, PREVIEW_LEN));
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
