package com.hermeshq.task.controller;

import com.hermeshq.task.service.HistoryQueryService;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 任务历史：列表 + 详情。
 */
@RestController
@RequestMapping("/api/history")
public class HistoryApiController {

    @Autowired
    private HistoryQueryService historyQueryService;

    /**
     * 历史任务分页。
     * <p>
     * query: page, pageSize, skillName（collect|person|完整 skill）, status（pending|running|done|failed|cancelled）
     */
    @GetMapping("/tasks")
    public ResponseEntity<Map<String, Object>> listTasks(
            @RequestParam(value = "page", defaultValue = "1") int page,
            @RequestParam(value = "pageSize", defaultValue = "20") int pageSize,
            @RequestParam(value = "skillName", required = false) String skillName,
            @RequestParam(value = "taskType", required = false) String taskType,
            @RequestParam(value = "status", required = false) String status) {
        String skill = skillName != null && !skillName.trim().isEmpty() ? skillName : taskType;
        return ResponseEntity.ok(historyQueryService.listTasks(page, pageSize, skill, status));
    }

    @GetMapping("/tasks/{taskId}")
    public ResponseEntity<?> getTaskDetail(@PathVariable String taskId) {
        try {
            return ResponseEntity.ok(historyQueryService.getTaskDetail(taskId));
        } catch (ResponseStatusException e) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", e.getReason());
            return ResponseEntity.status(e.getStatus()).body(err);
        }
    }
}
