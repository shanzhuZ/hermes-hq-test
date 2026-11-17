package com.hermeshq.task.controller;

import com.hermeshq.task.mapper.XwTaskMapper;
import com.hermeshq.task.service.TaskCreateService;
import com.hermeshq.task.service.TaskEndService;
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
    private XwTaskMapper xwTaskMapper;

    /**
     * 新建任务（前端主入口）。
     * <p>
     * body: message（必填）, skillName/taskType（可选 collect|person）, hermesSessionId（可选）, taskId（可选）
     */
    @PostMapping("/tasks/start")
    public ResponseEntity<Map<String, Object>> startTask(@RequestBody Map<String, Object> req) {
        String message = firstNonBlank(req, "message", "input");
        String skill = firstNonBlank(req, "skillName", "skill_name", "taskType", "task_type");
        String hermesSessionId = firstNonBlank(req, "hermesSessionId", "hermes_session_id", "sessionId", "session_id");
        String taskId = firstNonBlank(req, "taskId", "task_id");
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
                    skill.isEmpty() ? null : skill);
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
        body.put("skillName", task.get("skill_name"));
        body.put("status", task.get("status"));
        body.put("statusLabel", TaskTreeQueryService.statusLabel(String.valueOf(task.get("status"))));
        body.put("currentPhase", task.get("current_phase"));
        body.put("startedAt", task.get("started_at"));
        body.put("finishedAt", task.get("finished_at"));
        body.put("treeUrl", "/api/tasks/" + taskId + "/tree");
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
