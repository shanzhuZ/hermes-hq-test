package com.hermeshq.task.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.gateway.HermesGatewayClient;
import com.hermeshq.task.mapper.XwTaskMapper;
import com.hermeshq.task.util.PersonNameUtil;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * 新建任务：Gateway 建 Hermes session → 预写 xw_* → 异步 chat/stream。
 * <p>
 * 节点计划仍由模型 {@code xw_submit_plan} 写入；此处只保证有可关联的 task 壳，
 * 与 xw-ingest {@code ensure_active_task_for_session} 键模型一致（hermes_session_id）。
 */
@Service
public class TaskCreateService {

    public static final String SKILL_COLLECT = "account-intelligence-collect";
    public static final String SKILL_EXPAND = "account-intelligence-expand";
    public static final String SKILL_VERIFY = "account-intelligence-verification";
    public static final String SKILL_PERSON = "person-public-profile";

    private static final ObjectMapper JSON = new ObjectMapper();

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private HermesGatewayClient hermesGatewayClient;

    /**
     * @param hermesSessionId 已有 Hermes session；空则新建
     * @param taskId          可空，自动生成 task_ + uuid
     * @param message         用户输入
     * @param skillOrType     skill 名或简写 collect/expand/verify/person/01/02/03
     * @param payloadJson     前端原始请求 JSON（可空），写入 user_input.payload_json 供提问渲染
     * @param userId          登录用户 ID（hermes_xa_login_info.user_id；可空）
     */
    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> startTask(String hermesSessionId, String taskId, String message, String skillOrType)
            throws Exception {
        return startTask(hermesSessionId, taskId, message, skillOrType, null, null, null);
    }

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> startTask(String hermesSessionId, String taskId, String message,
                                         String skillOrType, String payloadJson)
            throws Exception {
        return startTask(hermesSessionId, taskId, message, skillOrType, payloadJson, null, null);
    }

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> startTask(String hermesSessionId, String taskId, String message,
                                         String skillOrType, String payloadJson, String userId)
            throws Exception {
        return startTask(hermesSessionId, taskId, message, skillOrType, payloadJson, userId, null);
    }

    @Transactional(rollbackFor = Exception.class)
    public Map<String, Object> startTask(String hermesSessionId, String taskId, String message,
                                         String skillOrType, String payloadJson, String userId,
                                         String personName)
            throws Exception {
        String msg = message == null ? "" : message.trim();
        if (msg.isEmpty()) {
            throw new IllegalArgumentException("message_required");
        }
        String skill = resolveSkill(skillOrType, msg);

        String hermesSid = hermesSessionId == null ? "" : hermesSessionId.trim();
        boolean newConversation = hermesSid.isEmpty();
        if (newConversation) {
            hermesSid = hermesGatewayClient.createSession();
        } else {
            Map<String, Object> active = xwTaskMapper.selectActiveTaskByHermesSession(hermesSid);
            if (active != null && !active.isEmpty()) {
                throw new IllegalStateException("session_has_active_task");
            }
        }

        String tid = taskId == null || taskId.trim().isEmpty()
                ? "task_" + UUID.randomUUID().toString().replace("-", "")
                : taskId.trim();
        String sessionId = "sess_" + UUID.randomUUID().toString().replace("-", "");
        String payload = normalizePayloadJson(payloadJson);
        Object payloadObj = null;
        try {
            if (payload != null && !payload.isEmpty()) {
                payloadObj = JSON.readValue(payload, Object.class);
            }
        } catch (Exception ignore) {
            payloadObj = null;
        }
        String pname = PersonNameUtil.resolve(personName, msg, payloadObj);
        String title;
        if (!pname.isEmpty() && SKILL_PERSON.equals(skill)) {
            title = "人物公开资料核查：" + pname;
        } else {
            title = msg.length() > 80 ? msg.substring(0, 80) : msg;
        }
        String gatewayMessage = buildGatewayMessage(skill, msg);
        String uid = normalizeUserId(userId);

        xwTaskMapper.insertSession(sessionId, hermesSid, title);
        xwTaskMapper.insertTask(tid, sessionId, uid, skill, msg, pname);
        xwTaskMapper.insertUserMessage(sessionId, tid, msg, payload);

        hermesGatewayClient.submitChatAsync(hermesSid, tid, gatewayMessage);

        Map<String, Object> body = new LinkedHashMap<String, Object>();
        body.put("sessionId", sessionId);
        body.put("hermesSessionId", hermesSid);
        body.put("taskId", tid);
        body.put("skillName", skill);
        body.put("personName", pname);
        body.put("userId", uid);
        body.put("status", "pending");
        body.put("newConversation", Boolean.valueOf(newConversation));
        body.put("pollTreeUrl", "/api/tasks/" + tid + "/tree");
        body.put("pollTaskUrl", "/api/tasks/" + tid);
        return body;
    }

    /** 空串 → null，便于库内 NULL。 */
    public static String normalizeUserId(String userId) {
        if (userId == null) {
            return null;
        }
        String s = userId.trim();
        return s.isEmpty() ? null : s;
    }

    /** collect / expand / verify / 01 / 02 / 03 / person 等映射到业务 skill。 */
    public static String resolveSkill(String skillOrType, String message) {
        String raw = skillOrType == null ? "" : skillOrType.trim().toLowerCase();
        if (raw.isEmpty()) {
            String m = message == null ? "" : message;
            if (m.contains("账号扩建") || m.contains("02扩建")
                    || m.contains("account-intelligence-expand")
                    || m.contains("account-expansion")) {
                return SKILL_EXPAND;
            }
            if (m.contains("账号核查") || m.contains("03核查")
                    || m.contains("account-intelligence-verification")
                    || m.contains("account-verification")) {
                return SKILL_VERIFY;
            }
            if (m.contains("账号信息采集") || m.contains("账号采集") || m.contains("01采集")
                    || m.contains("account-intelligence-collect")) {
                return SKILL_COLLECT;
            }
            if (m.contains("人物公开资料") || m.contains("person-public-profile")) {
                return SKILL_PERSON;
            }
            return SKILL_COLLECT;
        }
        if ("collect".equals(raw) || "01".equals(raw) || "account_collect".equals(raw)
                || SKILL_COLLECT.equals(raw)) {
            return SKILL_COLLECT;
        }
        if ("expand".equals(raw) || "02".equals(raw) || "account_expand".equals(raw)
                || "account-expansion".equals(raw) || SKILL_EXPAND.equals(raw)) {
            return SKILL_EXPAND;
        }
        if ("verify".equals(raw) || "verification".equals(raw) || "03".equals(raw)
                || "account_verify".equals(raw) || "account-verification".equals(raw)
                || SKILL_VERIFY.equals(raw)) {
            return SKILL_VERIFY;
        }
        if ("person".equals(raw) || "profile".equals(raw) || "report".equals(raw)
                || SKILL_PERSON.equals(raw)) {
            return SKILL_PERSON;
        }
        return skillOrType.trim();
    }

    private static String buildGatewayMessage(String skill, String message) {
        if (SKILL_COLLECT.equals(skill)) {
            return "账号信息采集（01）。请严格按 account-intelligence-collect 执行："
                    + "先 xw_set_skill(skill_name=account-intelligence-collect)，再 xw_submit_plan（可 parent_code 套壳），各阶段 xw_phase_done。"
                    + "禁止 terminal / web_search / browser。\n\n" + message;
        }
        if (SKILL_EXPAND.equals(skill)) {
            return "账号扩建（02）。请严格按 account-intelligence-expand 执行："
                    + "先 xw_set_skill(skill_name=account-intelligence-expand)，再 xw_submit_plan（可 parent_code 套壳），各阶段 xw_phase_done。"
                    + "主页与发文同批采集；成报四节，首行 ## 一、账号扩建收集；第四节仅 HIGH+种子。"
                    + "禁止 terminal / web_search / browser。\n\n" + message;
        }
        if (SKILL_VERIFY.equals(skill)) {
            return "账号核查（03）。请严格按 account-intelligence-verification 执行："
                    + "先 xw_set_skill(skill_name=account-intelligence-verification)，再 xw_submit_plan（可 parent_code 套壳），各阶段 xw_phase_done。"
                    + "多种子主页+发文+双流比对；禁止 maigret / terminal / web_search / browser。"
                    + "成报三节，首行 ## 一、账号基础信息。\n\n" + message;
        }
        if (SKILL_PERSON.equals(skill)) {
            return "人物公开资料核查。请严格按 person-public-profile 执行："
                    + "先 xw_set_skill(skill_name=person-public-profile)，再 xw_submit_plan（可 parent_code 套壳），各阶段 xw_phase_done。\n\n"
                    + message;
        }
        return message;
    }

    /**
     * 只取前端单独传入的 JSON 字段（payload / payloadJson / extra），不组装整份请求体。
     * 值为 Map/List 时序列化；已是字符串则原样入库。
     */
    public static String toPayloadJson(Map<String, Object> req) {
        if (req == null || req.isEmpty()) {
            return null;
        }
        Object raw = req.get("payload");
        if (raw == null) {
            raw = req.get("payloadJson");
        }
        if (raw == null) {
            raw = req.get("payload_json");
        }
        if (raw == null) {
            raw = req.get("extra");
        }
        if (raw == null) {
            return null;
        }
        if (raw instanceof String) {
            String text = ((String) raw).trim();
            return text.isEmpty() ? null : text;
        }
        if (raw instanceof Map || raw instanceof List) {
            try {
                return JSON.writeValueAsString(raw);
            } catch (Exception e) {
                return String.valueOf(raw);
            }
        }
        try {
            return JSON.writeValueAsString(raw);
        } catch (Exception e) {
            String text = String.valueOf(raw).trim();
            return text.isEmpty() ? null : text;
        }
    }

    private static String normalizePayloadJson(String payloadJson) {
        if (payloadJson == null) {
            return null;
        }
        String text = payloadJson.trim();
        return text.isEmpty() ? null : text;
    }
}
