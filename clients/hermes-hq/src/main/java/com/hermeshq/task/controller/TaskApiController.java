package com.hermeshq.task.controller;

import com.hermeshq.gateway.HermesGatewayClient;
import com.hermeshq.task.mapper.XwTaskMapper;
import com.hermeshq.task.service.ApiStatusCompat;
import com.hermeshq.task.service.ApiTimeCompat;
import com.hermeshq.task.service.TaskCreateService;
import com.hermeshq.task.service.TaskEndService;
import com.hermeshq.task.service.TaskFinalAnswerQueryService;
import com.hermeshq.task.service.TaskNodeDetailQueryService;
import com.hermeshq.task.service.TaskStepDataQueryService;
import com.hermeshq.task.service.TaskTreeQueryService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 任务主 API：新建、概要、停止、进度树。
 */
@RestController
@RequestMapping("/api")
public class TaskApiController {

    @Autowired
    private TaskCreateService taskCreateService;

    @Autowired
    private TaskEndService taskEndService;

    @Autowired
    private TaskTreeQueryService taskTreeQueryService;

    @Autowired
    private TaskFinalAnswerQueryService taskFinalAnswerQueryService;

    @Autowired
    private TaskNodeDetailQueryService taskNodeDetailQueryService;

    @Autowired
    private TaskStepDataQueryService taskStepDataQueryService;

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private HermesGatewayClient hermesGatewayClient;

    /**
     * 新对话：向 Hermes 申请 session_id（对齐 xa）。
     * <p>
     * 可选；{@code /tasks/start}、{@code /collect/start} 无 session 时也会自动建。
     * 返回的 {@code sessionId} 即 Gateway session，可原样传给 start 的 sessionId / hermesSessionId。
     */
    @PostMapping("/conversations")
    public ResponseEntity<Map<String, Object>> createConversation() {
        try {
            String sessionId = hermesGatewayClient.createSession();
            Map<String, Object> body = new LinkedHashMap<String, Object>();
            body.put("sessionId", sessionId);
            return ResponseEntity.status(HttpStatus.CREATED).body(body);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "gateway_create_session_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.BAD_GATEWAY).body(err);
        }
    }

    /**
     * 新建任务（前端主入口）。
     * <p>
     * body: message（必填）, skillName/taskType（可选）, hermesSessionId（可选）, taskId（可选）,
     * userId/user_id（可选，登录返回的用户 ID，写入 xw_chat_task.user_id）,
     * payload / payloadJson / extra（可选，原样写入 user_input.payload_json，供前端渲染提问）
     */
    @PostMapping("/tasks/start")
    public ResponseEntity<Map<String, Object>> startTask(@RequestBody Map<String, Object> req) {
        String message = firstNonBlank(req, "message", "input");
        String skill = firstNonBlank(req, "skillName", "skill_name", "taskType", "task_type");
        String hermesSessionId = firstNonBlank(req, "hermesSessionId", "hermes_session_id", "sessionId", "session_id");
        String taskId = firstNonBlank(req, "taskId", "task_id");
        String userId = firstNonBlank(req, "userId", "user_id");
        String personName = firstNonBlank(req, "personName", "person_name", "name");
        String payloadJson = TaskCreateService.toPayloadJson(req);
        if (message.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "message_required");
            return ResponseEntity.badRequest().body(err);
        }
        try {
            Map<String, Object> body = taskCreateService.startTask(
                    hermesSessionId.isEmpty() ? null : hermesSessionId,
                    taskId.isEmpty() ? null : taskId,
                    message,
                    skill.isEmpty() ? null : skill,
                    payloadJson,
                    userId.isEmpty() ? null : userId,
                    personName.isEmpty() ? null : personName);
            return ResponseEntity.status(HttpStatus.ACCEPTED).body(body);
        } catch (IllegalStateException e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", e.getMessage());
            return ResponseEntity.status(HttpStatus.CONFLICT).body(err);
        } catch (IllegalArgumentException e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", e.getMessage());
            return ResponseEntity.badRequest().body(err);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "task_start_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    /** 兼容 xa 命名：POST /api/collect/start */
    @PostMapping("/collect/start")
    public ResponseEntity<Map<String, Object>> collectStart(@RequestBody Map<String, Object> req) {
        if (!req.containsKey("skillName") && !req.containsKey("skill_name")
                && !req.containsKey("taskType") && !req.containsKey("task_type")) {
            req.put("skillName", "collect");
        }
        return startTask(req);
    }

    @GetMapping("/tasks/{taskId}")
    public ResponseEntity<Map<String, Object>> getTask(@PathVariable String taskId) {
        Map<String, Object> task = xwTaskMapper.selectTaskById(taskId);
        if (task == null || task.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "task_not_found");
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(err);
        }
        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("taskId", task.get("task_id"));
        body.put("sessionId", task.get("session_id"));
        body.put("hermesSessionId", task.get("hermes_session_id"));
        body.put("userId", task.get("user_id"));
        body.put("skillName", task.get("skill_name"));
        body.put("personName", task.get("person_name") == null ? "" : String.valueOf(task.get("person_name")));
        String dbStatus = task.get("status") == null ? "" : String.valueOf(task.get("status"));
        String apiStatus = ApiStatusCompat.toApiStatus(dbStatus);
        if ("cancelled".equals(dbStatus) || "failed".equals(dbStatus)) {
            apiStatus = dbStatus;
        }
        body.put("taskType", ApiStatusCompat.toTaskType(
                task.get("skill_name") == null ? "" : String.valueOf(task.get("skill_name"))));
        body.put("status", apiStatus);
        body.put("statusLabel", ApiStatusCompat.statusLabel(apiStatus));
        body.put("currentPhase", task.get("current_phase"));
        body.put("startedAt", ApiTimeCompat.format(task.get("started_at")));
        body.put("finishedAt", ApiTimeCompat.format(task.get("finished_at")));
        body.put("treeUrl", "/api/tasks/" + taskId + "/tree");
        body.put("finalAnswerUrl", "/api/tasks/" + taskId + "/final-answer");
        return ResponseEntity.ok(body);
    }

    /** 查看任务节点（进度树，前端主轮询）。 */
    @GetMapping("/tasks/{taskId}/tree")
    public ResponseEntity<Map<String, Object>> getTaskTree(@PathVariable String taskId) {
        Map<String, Object> body = taskTreeQueryService.buildTaskTree(taskId);
        if (body.containsKey("error") && "task_not_found".equals(body.get("error"))) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(body);
        }
        return ResponseEntity.ok(body);
    }

    /**
     * 模型最终成报全文（对齐 xa）。
     * <p>
     * 有终稿时 {@code type=summary}、{@code ready=true}；未入库 {@code type=pending}；已停止 {@code type=cancelled}。
     */
    @GetMapping("/tasks/{taskId}/final-answer")
    public ResponseEntity<Map<String, Object>> getFinalAnswer(@PathVariable String taskId) {
        Map<String, Object> answer = taskFinalAnswerQueryService.getFinalAnswer(taskId);
        if (answer.containsKey("error") && "task_not_found".equals(answer.get("error"))) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(answer);
        }
        return ResponseEntity.ok(answer);
    }

    /**
     * 单个节点元数据（对齐 xa）。
     * <p>
     * {@code nodeId}=user_query / summary / tool_{id} / phase_code。
     * 展示卡片请调 {@code GET /api/tasks/{taskId}/steps/{stepKey}/data}。
     */
    @GetMapping("/tasks/{taskId}/nodes/{nodeId}")
    public ResponseEntity<Map<String, Object>> getNodeDetail(
            @PathVariable String taskId,
            @PathVariable String nodeId) {
        Map<String, Object> detail = taskNodeDetailQueryService.getNodeDetail(taskId, nodeId);
        if (detail.containsKey("error")) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(detail);
        }
        return ResponseEntity.ok(detail);
    }

    /** 兼容旧 detailRef：/phases/{phaseCode} → 同 nodes。 */
    @GetMapping("/tasks/{taskId}/phases/{phaseCode}")
    public ResponseEntity<Map<String, Object>> getPhaseDetail(
            @PathVariable String taskId,
            @PathVariable String phaseCode) {
        return getNodeDetail(taskId, phaseCode);
    }

    /**
     * 某步骤展示数据（collect_display_records，统一 label-value）。
     */
    @GetMapping("/tasks/{taskId}/steps/{stepKey}/data")
    public ResponseEntity<Map<String, Object>> getStepData(
            @PathVariable String taskId,
            @PathVariable String stepKey) {
        Map<String, Object> data = taskStepDataQueryService.getStepData(taskId, stepKey);
        if (data.containsKey("error")) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND).body(data);
        }
        return ResponseEntity.ok(data);
    }

    /** 停止任务。 */
    @PostMapping("/tasks/{taskId}/end")
    public ResponseEntity<?> endTask(@PathVariable String taskId) {
        try {
            return ResponseEntity.ok(taskEndService.endTask(taskId));
        } catch (ResponseStatusException e) {
            HttpStatus status = e.getStatus();
            String reason = e.getReason() == null ? status.getReasonPhrase() : e.getReason();
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", reason);
            return ResponseEntity.status(status).body(err);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "end_task_failed");
            err.put("detail", e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    private static String firstNonBlank(Map<String, Object> req, String... keys) {
        if (req == null) {
            return "";
        }
        for (String key : keys) {
            Object v = req.get(key);
            if (v == null) {
                continue;
            }
            String s = String.valueOf(v).trim();
            if (!s.isEmpty() && !"null".equalsIgnoreCase(s)) {
                return s;
            }
        }
        return "";
    }
}
