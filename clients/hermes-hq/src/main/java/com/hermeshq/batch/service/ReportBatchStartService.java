package com.hermeshq.batch.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.hermeshq.batch.mapper.ReportBatchExcelMapper;
import com.hermeshq.task.service.TaskCreateService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * 批量公开资料核查：按人员列表循环下发独立写报任务，并落库批次/人员明细。
 * 返回结构对齐 hermes-xa。
 */
@Service
public class ReportBatchStartService {

    private static final Logger log = LoggerFactory.getLogger(ReportBatchStartService.class);

    private static final ObjectMapper JSON = new ObjectMapper();

    /** 单次批量上限，避免一次打爆 Gateway */
    public static final int MAX_BATCH_SIZE = 50;

    @Autowired
    private TaskCreateService taskCreateService;

    @Autowired
    private ReportBatchExcelService reportBatchExcelService;

    @Autowired
    private ReportBatchExcelMapper reportBatchExcelMapper;

    /**
     * @param fileName Excel 文件名（可空，空则 unknown.xlsx）
     * @param persons  前端确认后的人员列表（可含 selected=false 的行，将被跳过）
     * @param userId   登录用户 ID（写入每个子任务 xw_chat_task.user_id；可空）
     */
    public Map<String, Object> startBatch(String fileName, List<Map<String, Object>> persons) throws Exception {
        return startBatch(fileName, persons, null);
    }

    public Map<String, Object> startBatch(String fileName, List<Map<String, Object>> persons, String userId)
            throws Exception {
        if (persons == null || persons.isEmpty()) {
            throw new IllegalArgumentException("persons 不能为空");
        }
        String uid = TaskCreateService.normalizeUserId(userId);

        List<Map<String, Object>> selected = new ArrayList<Map<String, Object>>();
        for (Map<String, Object> p : persons) {
            if (p == null) {
                continue;
            }
            if (isSelected(p) && hasName(p)) {
                selected.add(p);
            }
        }
        if (selected.isEmpty()) {
            throw new IllegalArgumentException("没有可下发的人员（需勾选且姓名非空）");
        }
        if (selected.size() > MAX_BATCH_SIZE) {
            throw new IllegalArgumentException("单次最多下发 " + MAX_BATCH_SIZE + " 人，当前 "
                    + selected.size() + " 人");
        }

        String safeFileName = normalizeFileName(fileName);
        String batchId = buildBatchId(safeFileName);

        reportBatchExcelMapper.insertBatch(
                batchId, safeFileName, "running",
                selected.size(), 0, 0);

        List<Map<String, Object>> tasks = new ArrayList<Map<String, Object>>();
        int ok = 0;
        int fail = 0;
        for (Map<String, Object> person : selected) {
            Map<String, Object> item = new LinkedHashMap<String, Object>();
            String rowId = str(person.get("rowId"));
            String name = firstName(person);
            item.put("rowId", rowId);
            item.put("name", name);
            item.put("org", str(person.get("org")));
            item.put("position", str(person.get("position")));
            item.put("batchId", batchId);
            item.put("fileName", safeFileName);
            String taskId = null;
            String sessionId = null;
            boolean submitOk = false;
            String submitError = null;
            try {
                String message = reportBatchExcelService.buildReportMessage(person);
                String payloadJson = reportBatchExcelService.buildPayloadJson(person, message);
                // skill=report → person-public-profile
                Map<String, Object> accepted = taskCreateService.startTask(
                        null, null, message, "report", payloadJson, uid);
                taskId = str(accepted.get("taskId"));
                sessionId = str(accepted.get("sessionId"));
                item.put("ok", Boolean.TRUE);
                item.put("taskId", taskId);
                item.put("sessionId", sessionId);
                item.put("userId", uid);
                item.put("status", accepted.get("status"));
                item.put("message", message);
                item.put("pollTaskUrl", accepted.get("pollTaskUrl"));
                item.put("pollTreeUrl", accepted.get("pollTreeUrl"));
                item.put("thoughtsStreamUrl", "/api/tasks/" + taskId + "/thoughts/stream");
                submitOk = true;
                ok++;
            } catch (Exception e) {
                fail++;
                submitError = e.getMessage() == null ? "submit_failed" : e.getMessage();
                log.warn("批量下发写报失败 name={}: {}", name, submitError);
                item.put("ok", Boolean.FALSE);
                item.put("error", submitError);
            }
            try {
                Map<String, Object> personSnap = new LinkedHashMap<String, Object>(person);
                personSnap.put("taskId", taskId);
                personSnap.put("sessionId", sessionId);
                personSnap.put("submitOk", Boolean.valueOf(submitOk));
                if (submitError != null) {
                    personSnap.put("submitError", submitError);
                }
                reportBatchExcelMapper.insertPerson(
                        batchId,
                        safeFileName,
                        rowId,
                        emptyToNull(taskId),
                        emptyToNull(sessionId),
                        name,
                        JSON.writeValueAsString(personSnap),
                        submitOk ? 1 : 0,
                        submitError);
            } catch (Exception e) {
                log.warn("写入 report_batch_excel_persons 失败 batchId={} name={}: {}",
                        batchId, name, e.getMessage());
            }
            tasks.add(item);
        }

        try {
            reportBatchExcelMapper.updateBatchCounts(batchId, ok, fail, "running");
        } catch (Exception e) {
            log.warn("更新批次计数失败 batchId={}: {}", batchId, e.getMessage());
        }

        Map<String, Object> out = new LinkedHashMap<String, Object>();
        out.put("batchId", batchId);
        out.put("fileName", safeFileName);
        out.put("userId", uid);
        out.put("total", Integer.valueOf(selected.size()));
        out.put("success", Integer.valueOf(ok));
        out.put("failed", Integer.valueOf(fail));
        out.put("status", "running");
        out.put("tasks", tasks);
        out.put("message", "已尝试下发 " + selected.size() + " 个公开资料核查任务（成功 "
                + ok + "，失败 " + fail + "）");
        return out;
    }

    /** excel名_时间戳 → 唯一 batchId */
    public static String buildBatchId(String fileName) {
        String base = normalizeFileName(fileName);
        int dot = base.lastIndexOf('.');
        if (dot > 0) {
            base = base.substring(0, dot);
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < base.length(); i++) {
            char c = base.charAt(i);
            Character.UnicodeBlock block = Character.UnicodeBlock.of(c);
            boolean cjk = block == Character.UnicodeBlock.CJK_UNIFIED_IDEOGRAPHS
                    || block == Character.UnicodeBlock.CJK_COMPATIBILITY_IDEOGRAPHS;
            if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')
                    || (c >= '0' && c <= '9') || c == '_' || c == '-' || cjk) {
                sb.append(c);
            } else if (c == ' ' || c == '.' || c == '（' || c == '）' || c == '(' || c == ')') {
                sb.append('_');
            }
        }
        String namePart = sb.toString();
        if (namePart.isEmpty()) {
            namePart = "excel";
        }
        if (namePart.length() > 80) {
            namePart = namePart.substring(0, 80);
        }
        return namePart + "_" + System.currentTimeMillis();
    }

    private static String normalizeFileName(String fileName) {
        String n = str(fileName);
        if (n.isEmpty()) {
            return "unknown.xlsx";
        }
        int slash = Math.max(n.lastIndexOf('/'), n.lastIndexOf('\\'));
        if (slash >= 0 && slash < n.length() - 1) {
            n = n.substring(slash + 1);
        }
        return n;
    }

    private static boolean isSelected(Map<String, Object> p) {
        Object s = p.get("selected");
        if (s == null) {
            return true;
        }
        if (s instanceof Boolean) {
            return ((Boolean) s).booleanValue();
        }
        String t = String.valueOf(s).trim().toLowerCase(Locale.ROOT);
        return "1".equals(t) || "true".equals(t) || "yes".equals(t) || "y".equals(t);
    }

    private static boolean hasName(Map<String, Object> p) {
        return !firstName(p).isEmpty();
    }

    private static String firstName(Map<String, Object> p) {
        String n = str(p.get("name"));
        if (!n.isEmpty()) {
            return n;
        }
        return str(p.get("姓名"));
    }

    private static String str(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }

    private static String emptyToNull(String s) {
        return s == null || s.isEmpty() ? null : s;
    }
}
