package com.hermeshq.task.service;

import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 将 xw_task_phase 聚合成进度树（支持 parent_code 子节点）。
 */
@Service
public class TaskTreeQueryService {

    @Autowired
    private XwTaskMapper xwTaskMapper;

    public Map<String, Object> buildTaskTree(String taskId) {
        Map<String, Object> task = xwTaskMapper.selectTaskById(taskId);
        if (task == null || task.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<String, Object>();
            err.put("error", "task_not_found");
            err.put("taskId", taskId);
            return err;
        }

        List<Map<String, Object>> phases = xwTaskMapper.selectPhasesByTaskId(taskId);
        List<Map<String, Object>> nodes = buildHierarchy(taskId, phases);

        String rootTitle = stringVal(task.get("user_message"));
        if (rootTitle.length() > 200) {
            rootTitle = rootTitle.substring(0, 200);
        }
        if (rootTitle.isEmpty()) {
            rootTitle = "用户提问";
        }

        Map<String, Object> root = new LinkedHashMap<String, Object>();
        root.put("id", "user_query");
        root.put("type", "query");
        root.put("title", rootTitle);
        root.put("status", "done");
        root.put("statusLabel", statusLabel("done"));

        Map<String, Object> summary = null;
        String answer = stringVal(task.get("answer_markdown"));
        boolean hasAnswer = !answer.isEmpty();
        if (hasAnswer) {
            summary = new LinkedHashMap<String, Object>();
            summary.put("id", "summary");
            summary.put("type", "summary");
            summary.put("title", "成报");
            summary.put("status", "done");
            summary.put("statusLabel", statusLabel("done"));
            if (answer.length() > 300) {
                summary.put("preview", answer.substring(0, 300) + "…");
            } else {
                summary.put("preview", answer);
            }
        }

        String taskStatus = stringVal(task.get("status"));
        boolean pollDone = "done".equals(taskStatus) || "failed".equals(taskStatus)
                || "cancelled".equals(taskStatus) || hasAnswer;

        Map<String, Object> tree = new LinkedHashMap<String, Object>();
        tree.put("taskId", taskId);
        tree.put("sessionId", task.get("session_id"));
        tree.put("hermesSessionId", task.get("hermes_session_id"));
        tree.put("skillName", task.get("skill_name"));
        tree.put("status", taskStatus);
        tree.put("statusLabel", statusLabel(taskStatus));
        tree.put("currentPhase", task.get("current_phase"));
        tree.put("root", root);
        tree.put("nodes", nodes);
        tree.put("summary", summary);
        tree.put("pollDone", Boolean.valueOf(pollDone));
        return tree;
    }

    private List<Map<String, Object>> buildHierarchy(String taskId, List<Map<String, Object>> phases) {
        Map<String, Map<String, Object>> byCode = new LinkedHashMap<String, Map<String, Object>>();
        Map<String, List<Map<String, Object>>> children = new HashMap<String, List<Map<String, Object>>>();

        if (phases != null) {
            for (Map<String, Object> row : phases) {
                String code = stringVal(row.get("phase_code"));
                if (code.isEmpty()) {
                    continue;
                }
                Map<String, Object> node = new LinkedHashMap<String, Object>();
                node.put("id", code);
                node.put("type", "step");
                node.put("phaseCode", code);
                node.put("title", stringVal(row.get("phase_name")).isEmpty()
                        ? code : stringVal(row.get("phase_name")));
                node.put("parentCode", nullToEmpty(row.get("parent_code")));
                node.put("seq", row.get("seq"));
                String st = stringVal(row.get("status"));
                node.put("status", st);
                node.put("statusLabel", statusLabel(st));
                node.put("message", stringVal(row.get("message")));
                node.put("children", new ArrayList<Map<String, Object>>());
                node.put("detailRef", "/api/tasks/" + taskId + "/phases/" + code);
                byCode.put(code, node);

                String parent = nullToEmpty(row.get("parent_code"));
                if (!children.containsKey(parent)) {
                    children.put(parent, new ArrayList<Map<String, Object>>());
                }
                children.get(parent).add(node);
            }
        }

        for (Map.Entry<String, Map<String, Object>> e : byCode.entrySet()) {
            String code = e.getKey();
            List<Map<String, Object>> kids = children.get(code);
            if (kids != null) {
                e.getValue().put("children", kids);
            }
        }

        List<Map<String, Object>> roots = children.get("");
        if (roots == null) {
            roots = new ArrayList<Map<String, Object>>();
            // parent_code 指向不存在父节点时，作为顶层兜底
            for (Map<String, Object> node : byCode.values()) {
                String parent = stringVal(node.get("parentCode"));
                if (parent.isEmpty() || !byCode.containsKey(parent)) {
                    roots.add(node);
                }
            }
        }
        return roots;
    }

    public static String statusLabel(String status) {
        if ("pending".equals(status)) {
            return "待执行";
        }
        if ("running".equals(status)) {
            return "进行中";
        }
        if ("done".equals(status) || "completed".equals(status)) {
            return "已完成";
        }
        if ("skipped".equals(status)) {
            return "已跳过";
        }
        if ("failed".equals(status)) {
            return "失败";
        }
        if ("cancelled".equals(status)) {
            return "已取消";
        }
        return status == null ? "" : status;
    }

    private static String stringVal(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }

    private static String nullToEmpty(Object o) {
        if (o == null) {
            return "";
        }
        String s = String.valueOf(o).trim();
        return "null".equalsIgnoreCase(s) ? "" : s;
    }
}
