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
 * 进度树 JSON（字段/状态文案对齐 hermes-xa {@code GET /api/tasks/{id}/tree}）。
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

        String skill = stringVal(task.get("skill_name"));
        String taskType = ApiStatusCompat.toTaskType(skill);
        List<Map<String, Object>> phases = xwTaskMapper.selectPhasesByTaskId(taskId);
        List<Map<String, Object>> nodes = buildHierarchy(taskId, phases);

        String personName = stringVal(task.get("person_name"));
        String rootTitle;
        if (!personName.isEmpty() && skill != null && skill.contains("person-public-profile")) {
            rootTitle = "人物公开资料核查：" + personName;
        } else {
            rootTitle = stringVal(task.get("user_message"));
            if (rootTitle.length() > 200) {
                rootTitle = rootTitle.substring(0, 200);
            }
        }
        if (rootTitle.isEmpty()) {
            rootTitle = "用户提问";
        }

        Map<String, Object> root = new LinkedHashMap<String, Object>();
        root.put("id", "user_query");
        root.put("type", "query");
        root.put("title", rootTitle);
        root.put("status", "completed");
        root.put("statusLabel", "结论明确");
        root.put("detailRef", "/api/tasks/" + taskId + "/nodes/user_query");

        Map<String, Object> summary = null;
        String answer = stringVal(task.get("answer_markdown"));
        boolean hasAnswer = !answer.isEmpty();
        if (hasAnswer) {
            summary = new LinkedHashMap<String, Object>();
            summary.put("id", "summary");
            summary.put("type", "summary");
            summary.put("title", ApiStatusCompat.summaryTitle(taskType));
            summary.put("status", "completed");
            summary.put("statusLabel", "结论明确");
            if (answer.length() > 300) {
                summary.put("preview", answer.substring(0, 300) + "…");
            } else {
                summary.put("preview", answer);
            }
            // xa：detailRef 指向 nodes/summary（内部再读成报）
            summary.put("detailRef", "/api/tasks/" + taskId + "/nodes/summary");
        }

        // xa：01/02/03 见 summary 即可停轮询
        boolean pollDone = hasAnswer;

        String dbStatus = stringVal(task.get("status"));
        String apiStatus = ApiStatusCompat.toApiStatus(dbStatus);
        // 任务级：done→completed；cancelled/failed 保持
        if ("cancelled".equals(dbStatus) || "failed".equals(dbStatus)) {
            apiStatus = dbStatus;
        } else if ("done".equals(dbStatus)) {
            apiStatus = "completed";
        }

        Map<String, Object> tree = new LinkedHashMap<String, Object>();
        tree.put("taskId", taskId);
        tree.put("taskType", taskType);
        tree.put("sessionId", task.get("session_id"));
        tree.put("status", apiStatus);
        tree.put("currentPhase", mapCurrentPhase(task.get("current_phase")));
        tree.put("crossPlatform", inferCrossPlatform(skill, phases));
        tree.put("root", root);
        tree.put("nodes", nodes);
        tree.put("summary", summary);
        tree.put("pollDone", Boolean.valueOf(pollDone));
        // 兼容本仓调试字段（xa 无）
        tree.put("skillName", skill);
        tree.put("hermesSessionId", task.get("hermes_session_id"));
        tree.put("statusLabel", ApiStatusCompat.statusLabel(apiStatus));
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
                // 内部规划壳不进树（xa 无 planning 节点）
                if ("planning".equals(code)) {
                    continue;
                }
                String st = ApiStatusCompat.toApiStatus(stringVal(row.get("status")));
                String parent = nullToEmpty(row.get("parent_code"));
                Map<String, Object> node = new LinkedHashMap<String, Object>();
                node.put("id", code);
                node.put("type", "step");
                node.put("stepKey", code);
                node.put("stepNode", null);
                node.put("parentStepKey", parent.isEmpty() ? null : parent);
                node.put("title", stringVal(row.get("phase_name")).isEmpty()
                        ? code : stringVal(row.get("phase_name")));
                node.put("sourceTag", null);
                node.put("status", st);
                node.put("statusLabel", ApiStatusCompat.statusLabel(st));
                node.put("message", stringVal(row.get("message")));
                node.put("progressPct", null);
                node.put("startedAt", ApiTimeCompat.formatOrEmpty(row.get("started_at")));
                node.put("finishedAt", ApiTimeCompat.formatOrEmpty(row.get("finished_at")));
                node.put("detailRef", "/api/tasks/" + taskId + "/nodes/" + code);
                node.put("thoughtPreview", null);
                node.put("children", new ArrayList<Map<String, Object>>());
                byCode.put(code, node);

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
            for (Map<String, Object> node : byCode.values()) {
                Object parentObj = node.get("parentStepKey");
                String parent = parentObj == null ? "" : stringVal(parentObj);
                if (parent.isEmpty() || !byCode.containsKey(parent)) {
                    roots.add(node);
                }
            }
        }
        return roots;
    }

    /** 历史列表等仍可用。 */
    public static String statusLabel(String status) {
        return ApiStatusCompat.statusLabel(status);
    }

    private static Boolean inferCrossPlatform(String skill, List<Map<String, Object>> phases) {
        if (phases != null) {
            for (Map<String, Object> p : phases) {
                String code = stringVal(p.get("phase_code")).toLowerCase();
                if ("maigret".equals(code) || code.contains("cross")) {
                    return Boolean.TRUE;
                }
            }
        }
        // 01/02 默认跨平台语义；03 多种子也不依赖 maigret
        if (TaskCreateService.SKILL_COLLECT.equals(skill)
                || TaskCreateService.SKILL_EXPAND.equals(skill)) {
            return Boolean.TRUE;
        }
        return Boolean.FALSE;
    }

    private static Object mapCurrentPhase(Object raw) {
        String s = stringVal(raw);
        if ("done".equals(s)) {
            return "completed";
        }
        return raw;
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
