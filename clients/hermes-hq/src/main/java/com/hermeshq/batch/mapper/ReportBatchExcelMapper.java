package com.hermeshq.batch.mapper;

import org.apache.ibatis.annotations.Param;

import java.util.List;
import java.util.Map;

/**
 * Excel 批量公开资料核查：批次主表 + 人员明细。
 */
public interface ReportBatchExcelMapper {

    int insertBatch(@Param("batchId") String batchId,
                    @Param("fileName") String fileName,
                    @Param("status") String status,
                    @Param("totalCount") int totalCount,
                    @Param("successCount") int successCount,
                    @Param("failedCount") int failedCount);

    int updateBatchCounts(@Param("batchId") String batchId,
                          @Param("successCount") int successCount,
                          @Param("failedCount") int failedCount,
                          @Param("status") String status);

    /** 整批终态：写 status + finished_at（仅未完结批次） */
    int updateBatchFinished(@Param("batchId") String batchId,
                            @Param("status") String status);

    /** 由任意子 taskId 反查 batch_id */
    String selectBatchIdByTaskId(@Param("taskId") String taskId);

    /** 由子 taskId 取人员姓名（导出 Word 文件名用） */
    String selectPersonNameByTaskId(@Param("taskId") String taskId);

    int insertPerson(@Param("batchId") String batchId,
                     @Param("fileName") String fileName,
                     @Param("rowId") String rowId,
                     @Param("taskId") String taskId,
                     @Param("sessionId") String sessionId,
                     @Param("personName") String personName,
                     @Param("personJson") String personJson,
                     @Param("submitOk") int submitOk,
                     @Param("submitError") String submitError);

    Map<String, Object> selectBatchById(@Param("batchId") String batchId);

    List<Map<String, Object>> selectPersonsByBatchId(@Param("batchId") String batchId);

    /** Excel 批次总数（供 /api/dialogues/types 的 excel Tab）。 */
    long countBatches();

    List<Map<String, Object>> selectBatchesPage(@Param("offset") int offset,
                                               @Param("limit") int limit);

    /** 按多个 batchId 批量查人员（历史列表一次带出明细）。 */
    List<Map<String, Object>> selectPersonsByBatchIds(@Param("batchIds") List<String> batchIds);

    /** 删除批次下全部人员明细。 */
    int deletePersonsByBatchId(@Param("batchId") String batchId);

    /** 删除批次主表行。 */
    int deleteBatchById(@Param("batchId") String batchId);
}
