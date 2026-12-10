package com.hermeshq.task.controller;

import com.hermeshq.task.service.HistoryQueryService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 任务历史：列表 + 详情 + 删除（契约对齐 hermes-xa）。
 */
@RestController
@RequestMapping("/api/history")
public class HistoryApiController {

    @Autowired
    private HistoryQueryService historyQueryService;

    /**
     * 历史任务分页。
     * <p>
     * query: page, pageSize, taskType/skillName（collect|expand|verify|report|…）,
     * status（pending|running|completed|cancelled|failed；completed 对应库内 done）,
     * userId/user_id（可选，按登录用户筛选）
     */
    @GetMapping("/tasks")
    public ResponseEntity<?> listTasks(
            @RequestParam(value = "page", defaultValue = "1") int page,
            @RequestParam(value = "pageSize", defaultValue = "20") int pageSize,
            @RequestParam(value = "skillName", required = false) String skillName,
            @RequestParam(value = "taskType", required = false) String taskType,
            @RequestParam(value = "status", required = false) String status,
            @RequestParam(value = "userId", required = false) String userId,
            @RequestParam(value = "user_id", required = false) String userIdSnake) {
        try {
            String skill = skillName != null && !skillName.trim().isEmpty() ? skillName : taskType;
            String uid = userId != null && !userId.trim().isEmpty() ? userId : userIdSnake;
            return ResponseEntity.ok(historyQueryService.listTasks(page, pageSize, skill, status, uid));
        } catch (ResponseStatusException e) {
            return error(e);
        } catch (Exception e) {
            return error(HttpStatus.INTERNAL_SERVER_ERROR, "list_history_tasks_failed", e.getMessage());
        }
    }

    @GetMapping("/tasks/{taskId}")
    public ResponseEntity<?> getTaskDetail(@PathVariable String taskId) {
        try {
            return ResponseEntity.ok(historyQueryService.getTaskDetail(taskId));
        } catch (ResponseStatusException e) {
            return error(e);
        } catch (Throwable e) {
            e.printStackTrace();
            String detail = e.getClass().getName() + ": " + e.getMessage();
            if (e.getCause() != null) {
                detail = detail + " | cause=" + e.getCause().getClass().getName()
                        + ": " + e.getCause().getMessage();
            }
            return error(HttpStatus.INTERNAL_SERVER_ERROR, "get_history_task_failed", detail);
        }
    }

    /**
     * 删除历史任务或 Excel 批次。
     * <ul>
     *   <li>{@code taskId} 为普通任务：各类 skill 均可删；pending/running 先停止再删</li>
     *   <li>{@code taskId} 为 Excel {@code batchId}：停止批内全部进行中子任务后整批删除</li>
     *   <li>不存在 → 404</li>
     * </ul>
     */
    @DeleteMapping("/tasks/{taskId}")
    public ResponseEntity<?> deleteHistoryTask(@PathVariable String taskId) {
        try {
            return ResponseEntity.ok(historyQueryService.deleteHistoryTask(taskId));
        } catch (ResponseStatusException e) {
            return error(e);
        } catch (Exception e) {
            return error(HttpStatus.INTERNAL_SERVER_ERROR, "delete_history_task_failed", e.getMessage());
        }
    }

    private ResponseEntity<Map<String, Object>> error(ResponseStatusException e) {
        HttpStatus status = e.getStatus();
        String reason = e.getReason() == null ? status.getReasonPhrase() : e.getReason();
        return error(status, reason, reason);
    }

    private ResponseEntity<Map<String, Object>> error(HttpStatus status, String error, String detail) {
        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("error", error);
        body.put("detail", detail);
        return ResponseEntity.status(status).body(body);
    }
}
