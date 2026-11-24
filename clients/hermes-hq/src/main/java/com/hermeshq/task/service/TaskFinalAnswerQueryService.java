package com.hermeshq.task.service;

import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 单独查询成报全文（对齐 xa {@code GET /api/tasks/{taskId}/final-answer}）。
 * <p>
 * 优先级：cancelled &gt; answer_markdown（summary）&gt; user_input &gt; pending。
 * 数据源：{@code xw_chat_task.answer_markdown} / status；可选 {@code xw_chat_message}、{@code xw_person_tag}。
 */
@Service
public class TaskFinalAnswerQueryService {

    @Autowired
    private XwTaskMapper xwTaskMapper;

    public Map<String, Object> getFinalAnswer(String taskId) {
        String tid = taskId == null ? "" : taskId.trim();
        Map<String, Object> task = xwTaskMapper.selectTaskById(tid);
        if (task == null || task.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "task_not_found");
            err.put("taskId", tid);
            return err;
        }

        String status = stringVal(task.get("status"));
        String answer = stringVal(task.get("answer_markdown"));
        String userMessage = stringVal(task.get("user_message"));
        String errorMessage = stringVal(task.get("error_message"));

        // 1) 用户停止
        if ("cancelled".equals(status)) {
            String content = errorMessage;
            if (content.isEmpty()) {
                Map<String, Object> cancelledMsg = xwTaskMapper.selectLatestMessageByType(tid, "cancelled");
                if (cancelledMsg != null) {
                    content = stringVal(cancelledMsg.get("content"));
                }
            }
            if (content.isEmpty()) {
                content = "用户结束";
            }
            Map<String, Object> out = base(tid, "cancelled", "cancelled", content, task.get("finished_at"));
            out.put("ready", Boolean.TRUE);
            out.put("message", "用户已结束任务");
            out.put("reportTags", Collections.emptyList());
            return out;
        }

        // 2) 业务成报（answer_markdown；消息表 answer 兜底）
        if (!answer.isEmpty()) {
            Map<String, Object> out = base(tid, "summary", "answer", answer, task.get("finished_at"));
            out.put("ready", Boolean.TRUE);
            out.put("reportTags", loadReportTags(tid));
            return out;
        }
        Map<String, Object> answerMsg = xwTaskMapper.selectLatestMessageByType(tid, "answer");
        if (answerMsg != null && !stringVal(answerMsg.get("content")).isEmpty()) {
            Map<String, Object> out = base(
                    tid,
                    "summary",
                    "answer",
                    stringVal(answerMsg.get("content")),
                    answerMsg.get("created_at"));
            out.put("ready", Boolean.TRUE);
            out.put("reportTags", loadReportTags(tid));
            return out;
        }

        // 3) 仅有提问
        if (!userMessage.isEmpty()) {
            Map<String, Object> out = base(tid, "user_input", "user_input", userMessage, task.get("created_at"));
            out.put("ready", Boolean.TRUE);
            out.put("message", "尚无终稿，当前为用户提问");
            out.put("reportTags", Collections.emptyList());
            return out;
        }

        // 4) 尚未入库
        Map<String, Object> pending = new LinkedHashMap<String, Object>();
        pending.put("taskId", tid);
        pending.put("type", "pending");
        pending.put("msgType", null);
        pending.put("content", null);
        pending.put("createdAt", null);
        pending.put("reportTags", Collections.emptyList());
        pending.put("ready", Boolean.FALSE);
        pending.put("message", "模型终稿尚未入库，请继续轮询 tree 或稍后再试");
        return pending;
    }

    private List<Map<String, Object>> loadReportTags(String taskId) {
        try {
            List<Map<String, Object>> rows = xwTaskMapper.selectPersonTagsByTaskId(taskId);
            if (rows == null || rows.isEmpty()) {
                return Collections.emptyList();
            }
            List<Map<String, Object>> tags = new ArrayList<Map<String, Object>>();
            for (Map<String, Object> row : rows) {
                Map<String, Object> t = new LinkedHashMap<String, Object>();
                t.put("dimensionCode", row.get("dimension_code"));
                t.put("value", row.get("value"));
                t.put("confidence", row.get("confidence"));
                t.put("evidence", row.get("evidence"));
                t.put("sourceUrl", row.get("source_url"));
                tags.add(t);
            }
            return tags;
        } catch (Exception e) {
            // 表不存在或未建时不影响成报正文
            return Collections.emptyList();
        }
    }

    private static Map<String, Object> base(
            String taskId, String type, String msgType, String content, Object createdAt) {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("taskId", taskId);
        out.put("type", type);
        out.put("msgType", msgType);
        out.put("content", content);
        out.put("createdAt", ApiTimeCompat.format(createdAt));
        return out;
    }

    private static String stringVal(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }
}
