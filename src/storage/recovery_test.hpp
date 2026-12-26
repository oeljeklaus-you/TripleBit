#pragma once

namespace triplebit::detail {

enum class RecoveryStage {
    WalSegmentSynced,
    WalHeadSynced,
    SnapshotBeforeReplace,
    CheckpointInputPinned,
    EditInputPinned,
    DiskReaderReplaySuffix,
    EagerSnapshotDictionary,
    WalReplayPayloadRefill,
    SnapshotIndexVerifyBatch,
    CheckpointStaged,
    CheckpointGuarded,
    CheckpointPublished,
    CheckpointHandoffSynced,
    CheckpointRebasedWalSynced,
    DatasetValidated,
    DatasetGraphEditsStaged,
    DatasetBeforePublish,
    DatasetPublished,
    DatasetCopyBeforePublish,
    DatasetCopyPublished,
    DatasetVacuumUnlinked,
    DatasetWalCompactionStaged,
    DatasetReceiptSegmentStaged,
    DatasetReceiptCompactionStaged,
    DatasetColdVacuumUnlinked,
    ManagedDefaultReplaySuffix,
    DatasetWriteComponentsSynced,
    DatasetRecordedReceiptStaged,
    DatasetReceiptLookup,
    DatasetRecordedHeadStaged,
    DiskRangeValueProbe,
    DiskRangeValueDecode,
    DiskConstantLookup,
    DiskConstantReuse,
    DiskOptionalSubjectReuse,
    DatasetStatisticsStaged,
    DatasetStatisticsCollectBlock,
    DatasetStatisticsBeforePublish,
    DatasetStatisticsOverlayProbe,
    DiskOverlayLookup,
    DiskOverlayIteration,
    DiskOverlayBucketProbe,
    DiskWriteTermCacheHit,
    DiskWriteTermCacheMiss,
    DiskLexicalProbeReuse,
    DiskWriteLexicalCacheEnabled,
    DatasetHealthWalHeader,
    DatasetGraphListWalStat,
    ShaclShapeRow,
    ShaclFocusCheck,
    DatasetReceiptLookupComplete,
    DiskScanDegreeReuse,
    DiskDegreeUpperRead,
    DiskDegreeUpperReuse,
    DatasetCopyWalCheckpoint,
    ShaclNodeChildValue,
};

// An in-process test may stop its child at a precise publication boundary.
inline thread_local void (*recovery_test_hook)(RecoveryStage) = nullptr;

inline void observe_recovery_stage(RecoveryStage stage) {
    if (recovery_test_hook) recovery_test_hook(stage);
}

}  // namespace triplebit::detail
