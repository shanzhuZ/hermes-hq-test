package com.hermeshq.task.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 单独查询成报全文（对齐 xa {@code GET /api/tasks/{taskId}/final-answer}）。
 * <p>
 * 优先级：cancelled &gt; answer_markdown（summary）&gt; user_input &gt; pending。
 * 数据源：{@code xw_chat_task.answer_markdown} / status；可选 {@code xw_chat_message}、
 * {@code xw_tag_person_profile}。
 */
@Service
public class TaskFinalAnswerQueryService {

    private static final String[] ARRAY_FIELDS = new String[]{
            "status",
            "country_region",
            "industry",
            "work_skills",
            "education_experience",
            "education_level",
            "age_generation",
            "public_expression",
            "personality_traits",
            "social_interaction_style",
            "social_activity",
            "interests",
            "career_background",
            "business_resources",
            "public_needs",
            "business_intent",
            "network_experience",
            "social_professional_level"
    };

    private static final String[] SOCIAL_KEYS = new String[]{
            "instagram", "facebook", "linkedin", "tiktok", "youtube", "x"
    };

    private static final ObjectMapper JSON = new ObjectMapper();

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
            out.put("reportTags", emptyProfile());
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
            out.put("reportTags", emptyProfile());
            return out;
        }

        // 4) 尚未入库
        Map<String, Object> pending = new LinkedHashMap<String, Object>();
        pending.put("taskId", tid);
        pending.put("type", "pending");
        pending.put("msgType", null);
        pending.put("content", null);
        pending.put("createdAt", null);
        pending.put("reportTags", emptyProfile());
        pending.put("ready", Boolean.FALSE);
        pending.put("message", "模型终稿尚未入库，请继续轮询 tree 或稍后再试");
        return pending;
    }

    /**
     * 返回 test.json 形状的画像对象；无数据时返回空模板。
     */
    private Map<String, Object> loadReportTags(String taskId) {
        try {
            Map<String, Object> row = xwTaskMapper.selectPersonProfileByTaskId(taskId);
            if (row == null || row.isEmpty()) {
                return emptyProfile();
            }
            Map<String, Object> profile = new LinkedHashMap<String, Object>();
            profile.put("person_name", stringVal(row.get("person_name")));
            for (String field : ARRAY_FIELDS) {
                profile.put(field, parseTaggedValueList(row.get(field)));
            }
            profile.put("social_links", parseSocialLinks(row.get("social_links")));
            profile.put("research_evidence", parseResearchEvidence(row.get("research_evidence")));
            // 附带任务与时间，便于前端对账
            profile.put("taskId", row.get("task_id"));
            profile.put("createdAt", ApiTimeCompat.format(row.get("created_at")));
            profile.put("updatedAt", ApiTimeCompat.format(row.get("updated_at")));
            return profile;
        } catch (Exception e) {
            // 表不存在或未建时不影响成报正文
            return emptyProfile();
        }
    }

    private static Map<String, Object> emptyProfile() {
        Map<String, Object> profile = new LinkedHashMap<String, Object>();
        profile.put("person_name", "");
        for (String field : ARRAY_FIELDS) {
            profile.put(field, new ArrayList<Object>());
        }
        Map<String, Object> links = new LinkedHashMap<String, Object>();
        for (String k : SOCIAL_KEYS) {
            links.put(k, emptySocialLink());
        }
        profile.put("social_links", links);
        Map<String, Object> evidence = new LinkedHashMap<String, Object>();
        evidence.put("source_urls", new ArrayList<String>());
        evidence.put("last_verified", "");
        evidence.put("confidence", "");
        profile.put("research_evidence", evidence);
        return profile;
    }

    private static Map<String, Object> emptySocialLink() {
        Map<String, Object> link = new LinkedHashMap<String, Object>();
        link.put("url", "");
        link.put("source_urls", new ArrayList<String>());
        link.put("note", "");
        link.put("confidence", "");
        return link;
    }

    private static List<Object> parseTaggedValueList(Object raw) {
        Object parsed = parseJson(raw);
        List<Object> out = new ArrayList<Object>();
        if (!(parsed instanceof List)) {
            return out;
        }
        List<?> list = (List<?>) parsed;
        for (Object item : list) {
            if (item instanceof Map) {
                Map<?, ?> m = (Map<?, ?>) item;
                Map<String, Object> row = new LinkedHashMap<String, Object>();
                Object value = m.get("value");
                if (value == null || String.valueOf(value).trim().isEmpty()) {
                    continue;
                }
                row.put("value", String.valueOf(value).trim());
                row.put("source_urls", parseStringList(m.get("source_urls")));
                Object note = m.get("note");
                row.put("note", note == null ? "" : String.valueOf(note).trim());
                Object conf = m.get("confidence");
                row.put("confidence", conf == null ? "" : String.valueOf(conf).trim());
                out.add(row);
            }
        }
        return out;
    }

    private static List<String> parseStringList(Object raw) {
        Object parsed = parseJson(raw);
        if (parsed == null && raw instanceof List) {
            parsed = raw;
        }
        List<String> out = new ArrayList<String>();
        if (!(parsed instanceof List)) {
            if (raw instanceof String) {
                String s = ((String) raw).trim();
                if (!s.isEmpty()) {
                    out.add(s);
                }
            }
            return out;
        }
        for (Object item : (List<?>) parsed) {
            if (item == null) {
                continue;
            }
            String s = String.valueOf(item).trim();
            if (!s.isEmpty()) {
                out.add(s);
            }
        }
        return out;
    }

    private static Map<String, Object> parseSocialLinks(Object raw) {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        for (String k : SOCIAL_KEYS) {
            out.put(k, emptySocialLink());
        }
        Object parsed = parseJson(raw);
        if (!(parsed instanceof Map)) {
            return out;
        }
        Map<?, ?> map = (Map<?, ?>) parsed;
        for (String k : SOCIAL_KEYS) {
            Object v = map.get(k);
            if (!(v instanceof Map)) {
                continue;
            }
            Map<?, ?> m = (Map<?, ?>) v;
            Map<String, Object> link = emptySocialLink();
            Object url = m.get("url");
            link.put("url", url == null ? "" : String.valueOf(url).trim());
            link.put("source_urls", parseStringList(m.get("source_urls")));
            Object note = m.get("note");
            link.put("note", note == null ? "" : String.valueOf(note).trim());
            Object conf = m.get("confidence");
            link.put("confidence", conf == null ? "" : String.valueOf(conf).trim());
            out.put(k, link);
        }
        return out;
    }

    private static Map<String, Object> parseResearchEvidence(Object raw) {
        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("source_urls", new ArrayList<String>());
        out.put("last_verified", "");
        out.put("confidence", "");
        Object parsed = parseJson(raw);
        if (!(parsed instanceof Map)) {
            return out;
        }
        Map<?, ?> map = (Map<?, ?>) parsed;
        out.put("source_urls", parseStringList(map.get("source_urls")));
        Object lv = map.get("last_verified");
        out.put("last_verified", lv == null ? "" : String.valueOf(lv).trim());
        Object conf = map.get("confidence");
        out.put("confidence", conf == null ? "" : String.valueOf(conf).trim());
        return out;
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
                raw = new String((byte[]) raw, "UTF-8");
            } catch (Exception e) {
                return null;
            }
        }
        String s = String.valueOf(raw).trim();
        if (s.isEmpty()) {
            return null;
        }
        try {
            if (s.startsWith("[")) {
                return JSON.readValue(s, new TypeReference<List<Object>>() {
                });
            }
            if (s.startsWith("{")) {
                return JSON.readValue(s, new TypeReference<Map<String, Object>>() {
                });
            }
        } catch (Exception ignored) {
            return null;
        }
        return null;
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
