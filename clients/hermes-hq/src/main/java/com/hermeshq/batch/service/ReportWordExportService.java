package com.hermeshq.batch.service;

import com.hermeshq.batch.mapper.ReportBatchExcelMapper;
import com.hermeshq.task.mapper.XwTaskMapper;
import com.hermeshq.task.service.TaskFinalAnswerQueryService;
import org.apache.poi.xwpf.usermodel.ParagraphAlignment;
import org.apache.poi.xwpf.usermodel.XWPFDocument;
import org.apache.poi.xwpf.usermodel.XWPFParagraph;
import org.apache.poi.xwpf.usermodel.XWPFRun;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

import java.io.ByteArrayOutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/**
 * 历史成报批量导出 Word：支持多 taskId + 多 Excel batchId，每人一个 docx，打成 ZIP。
 * 入参/出参对齐 hermes-xa {@code POST /api/report/export/word}。
 */
@Service
public class ReportWordExportService {

    private static final Logger log = LoggerFactory.getLogger(ReportWordExportService.class);

    /** 与批量状态查询上限对齐 */
    public static final int MAX_EXPORT_SIZE = 50;

    private static final Pattern NAME_FROM_MESSAGE = Pattern.compile("姓名[：:]\\s*([^，,\\n]+)");

    @Autowired
    private XwTaskMapper xwTaskMapper;

    @Autowired
    private ReportBatchExcelMapper reportBatchExcelMapper;

    @Autowired
    private TaskFinalAnswerQueryService taskFinalAnswerQueryService;

    /**
     * 生成 ZIP 字节（含各人 docx）。
     */
    public ZipExportResult buildWordZip(List<String> taskIds, List<String> batchIds) throws Exception {
        Map<String, String> nameHint = new LinkedHashMap<String, String>();
        List<String> ids = expandTaskIds(taskIds, batchIds, nameHint);
        if (ids.isEmpty()) {
            boolean hasBatch = batchIds != null && !batchIds.isEmpty();
            if (hasBatch) {
                throw new IllegalArgumentException("批次下没有有效 taskId，请确认 batchIds 正确且人员已成功下发："
                        + String.valueOf(batchIds));
            }
            throw new IllegalArgumentException("taskIds 与 batchIds 不能同时为空");
        }
        if (ids.size() > MAX_EXPORT_SIZE) {
            throw new IllegalArgumentException("单次最多导出 " + MAX_EXPORT_SIZE
                    + " 个任务，当前合并后 " + ids.size() + " 个");
        }

        int skippedCount = 0;
        List<DocEntry> docs = new ArrayList<DocEntry>();

        for (String tid : ids) {
            Map<String, Object> task = xwTaskMapper.selectTaskById(tid);
            if (task == null || task.isEmpty()) {
                skippedCount++;
                continue;
            }
            String content = resolveSummaryContent(tid);
            if (content.isEmpty()) {
                skippedCount++;
                continue;
            }
            String personName = resolvePersonName(tid, nameHint, task);
            String safeBase = safeFileName(personName);
            String shortId = tid.length() > 8 ? tid.substring(0, 8) : tid;
            String entryName = safeBase + "_" + shortId + ".docx";
            byte[] docx = buildDocx(personName, content);
            docs.add(new DocEntry(entryName, docx));
        }

        if (docs.isEmpty()) {
            throw new IllegalArgumentException("没有可导出的成报（所选任务均无 summary 终稿）");
        }

        String zipName = "reports_" + new SimpleDateFormat("yyyyMMdd_HHmmss").format(new Date()) + ".zip";

        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        ZipOutputStream zos = new ZipOutputStream(bos);
        try {
            for (DocEntry d : docs) {
                zos.putNextEntry(new ZipEntry(d.fileName));
                zos.write(d.bytes);
                zos.closeEntry();
            }
            zos.finish();
        } finally {
            try {
                zos.close();
            } catch (Exception ignore) {
                // ignore
            }
        }

        log.info("成报 Word 导出完成 zip={} exported={} skipped={}",
                zipName, Integer.valueOf(docs.size()), Integer.valueOf(skippedCount));
        return new ZipExportResult(zipName, bos.toByteArray(), docs.size(), skippedCount);
    }

    /**
     * 仅导出业务成报（type=summary）；cancelled / user_input / pending 跳过。
     */
    private String resolveSummaryContent(String taskId) {
        try {
            Map<String, Object> answer = taskFinalAnswerQueryService.getFinalAnswer(taskId);
            if (answer == null || answer.isEmpty()) {
                return "";
            }
            if (!"summary".equals(str(answer.get("type")))) {
                return "";
            }
            return str(answer.get("content"));
        } catch (Exception e) {
            log.debug("读取成报失败 taskId={}: {}", taskId, e.toString());
            return "";
        }
    }

    /**
     * 合并 taskIds + batchIds 展开人员，去重保序；batch 展开时填充 nameHint。
     */
    List<String> expandTaskIds(List<String> taskIds, List<String> batchIds, Map<String, String> nameHint) {
        List<String> ids = new ArrayList<String>();
        if (taskIds != null) {
            for (String raw : taskIds) {
                if (raw == null) {
                    continue;
                }
                String tid = raw.trim();
                if (tid.isEmpty() || ids.contains(tid)) {
                    continue;
                }
                ids.add(tid);
            }
        }
        if (batchIds != null && !batchIds.isEmpty()) {
            List<String> bids = new ArrayList<String>();
            for (String raw : batchIds) {
                if (raw == null) {
                    continue;
                }
                String bid = raw.trim();
                if (!bid.isEmpty() && !bids.contains(bid)) {
                    bids.add(bid);
                }
            }
            if (!bids.isEmpty()) {
                List<Map<String, Object>> persons = new ArrayList<Map<String, Object>>();
                for (String bid : bids) {
                    try {
                        List<Map<String, Object>> one = reportBatchExcelMapper.selectPersonsByBatchId(bid);
                        if (one != null && !one.isEmpty()) {
                            persons.addAll(one);
                        } else {
                            log.warn("导出展开批次无人员明细 batchId={}", bid);
                        }
                    } catch (Exception e) {
                        log.warn("导出展开批次失败 batchId={}: {}", bid, e.toString());
                    }
                }
                for (Map<String, Object> p : persons) {
                    if (p == null) {
                        continue;
                    }
                    String tid = firstStr(p, "task_id", "taskId");
                    if (tid.isEmpty()) {
                        continue;
                    }
                    String pname = firstStr(p, "person_name", "personName");
                    if (!pname.isEmpty() && nameHint != null && !nameHint.containsKey(tid)) {
                        nameHint.put(tid, pname);
                    }
                    if (!ids.contains(tid)) {
                        ids.add(tid);
                    }
                }
                if (ids.isEmpty() && !persons.isEmpty()) {
                    log.warn("导出展开批次有 {} 条人员行但无 taskId，请检查字段名", Integer.valueOf(persons.size()));
                }
            }
        }
        return ids;
    }

    private String resolvePersonName(String taskId, Map<String, String> nameHint, Map<String, Object> task) {
        if (nameHint != null && nameHint.containsKey(taskId)) {
            String n = nameHint.get(taskId);
            if (n != null && !n.trim().isEmpty()) {
                return n.trim();
            }
        }
        try {
            String n = reportBatchExcelMapper.selectPersonNameByTaskId(taskId);
            if (n != null && !n.trim().isEmpty()) {
                return n.trim();
            }
        } catch (Exception ignore) {
            // 表不存在等忽略
        }
        try {
            Map<String, Object> ui = xwTaskMapper.selectUserInput(taskId);
            if (ui != null && ui.get("content") != null) {
                String content = String.valueOf(ui.get("content"));
                Matcher m = NAME_FROM_MESSAGE.matcher(content);
                if (m.find()) {
                    String n = m.group(1).trim();
                    if (!n.isEmpty()) {
                        return n;
                    }
                }
            }
        } catch (Exception ignore) {
            // ignore
        }
        if (task != null && task.get("user_message") != null) {
            Matcher m = NAME_FROM_MESSAGE.matcher(String.valueOf(task.get("user_message")));
            if (m.find()) {
                String n = m.group(1).trim();
                if (!n.isEmpty()) {
                    return n;
                }
            }
        }
        return "report";
    }

    private byte[] buildDocx(String title, String content) throws Exception {
        XWPFDocument doc = new XWPFDocument();
        try {
            XWPFParagraph titleP = doc.createParagraph();
            titleP.setAlignment(ParagraphAlignment.CENTER);
            XWPFRun titleRun = titleP.createRun();
            titleRun.setBold(true);
            titleRun.setFontSize(16);
            titleRun.setFontFamily("微软雅黑");
            titleRun.setText(title == null || title.trim().isEmpty() ? "成报" : title.trim());

            String[] lines = content.replace("\r\n", "\n").replace('\r', '\n').split("\n", -1);
            for (String line : lines) {
                XWPFParagraph p = doc.createParagraph();
                XWPFRun run = p.createRun();
                run.setFontFamily("微软雅黑");
                run.setFontSize(11);
                String text = line;
                if (text.startsWith("### ")) {
                    run.setBold(true);
                    run.setFontSize(12);
                    text = text.substring(4).trim();
                } else if (text.startsWith("## ")) {
                    run.setBold(true);
                    run.setFontSize(13);
                    text = text.substring(3).trim();
                } else if (text.startsWith("# ")) {
                    run.setBold(true);
                    run.setFontSize(14);
                    text = text.substring(2).trim();
                }
                run.setText(text);
            }

            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            doc.write(bos);
            return bos.toByteArray();
        } finally {
            try {
                doc.close();
            } catch (Exception ignore) {
                // ignore
            }
        }
    }

    private static String safeFileName(String name) {
        String n = name == null ? "" : name.trim();
        if (n.isEmpty()) {
            n = "report";
        }
        n = n.replaceAll("[\\\\/:*?\"<>|\\r\\n\\t]", "_");
        if (n.length() > 60) {
            n = n.substring(0, 60);
        }
        return n;
    }

    private static String str(Object o) {
        return o == null ? "" : String.valueOf(o).trim();
    }

    private static String firstStr(Map<String, Object> row, String k1, String k2) {
        if (row == null) {
            return "";
        }
        String a = str(row.get(k1));
        if (!a.isEmpty()) {
            return a;
        }
        return str(row.get(k2));
    }

    private static final class DocEntry {
        final String fileName;
        final byte[] bytes;

        DocEntry(String fileName, byte[] bytes) {
            this.fileName = fileName;
            this.bytes = bytes;
        }
    }

    /** 导出结果：文件名 + ZIP 字节 */
    public static final class ZipExportResult {
        private final String fileName;
        private final byte[] zipBytes;
        private final int exportedCount;
        private final int skippedCount;

        public ZipExportResult(String fileName, byte[] zipBytes, int exportedCount, int skippedCount) {
            this.fileName = fileName;
            this.zipBytes = zipBytes;
            this.exportedCount = exportedCount;
            this.skippedCount = skippedCount;
        }

        public String getFileName() {
            return fileName;
        }

        public byte[] getZipBytes() {
            return zipBytes;
        }

        public int getExportedCount() {
            return exportedCount;
        }

        public int getSkippedCount() {
            return skippedCount;
        }
    }
}
