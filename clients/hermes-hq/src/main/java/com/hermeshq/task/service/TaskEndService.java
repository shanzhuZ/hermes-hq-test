package com.hermeshq.task.service;

import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * 停止任务：xw_chat_task pending/running → cancelled；未完成阶段 skipped。
 * Gateway 读流发现 cancelled 后断开 SSE。
 */
@Service
public class TaskEndService {

    private static final String END_MESSAGE = "用户结束";

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> endTask(String taskId) {
        if (taskId == null || taskId.trim().isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "taskId_required");
        }
        String tid = taskId.trim();
        Map<String, Object> task = xwTaskMapper.selectTaskById(tid);
        if (task == null || task.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "task_not_found");
        }
        Object stObj = task.get("status");
        String status = stObj == null ? "" : String.valueOf(stObj).trim();
        if (!"pending".equals(status) && !"running".equals(status)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "task_status_not_endable");
        }

        int n = xwTaskMapper.markTaskCancelled(tid, END_MESSAGE);
        if (n <= 0) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "task_status_not_endable");
        }
        xwTaskMapper.skipOpenPhases(tid);

        Object sidObj = task.get("session_id");
        String sessionId = sidObj == null ? "" : String.valueOf(sidObj).trim();
        if (!sessionId.isEmpty()) {
            xwTaskMapper.insertCancelledMessage(sessionId, tid, END_MESSAGE);
        }

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("ok", Boolean.TRUE);
        body.put("taskId", tid);
        body.put("status", "cancelled");
        body.put("statusLabel", "已取消");
        return body;
    }
}
