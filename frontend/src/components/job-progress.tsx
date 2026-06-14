import type { JobState, JobStatus } from "@/lib/api";

const STATE_LABELS: Record<JobState, string> = {
  queued: "排隊中",
  extracting_audio: "擷取音訊中",
  transcribing: "轉錄中",
  done: "完成",
  failed: "失敗",
};

// Module-level lookup table — no `useMemo` needed because a string lookup is
// already cheaper than the cost of memoising a primitive (see CONVENTIONS.md).
function stateLabel(state: JobState): string {
  return STATE_LABELS[state] ?? "處理中";
}

interface JobProgressProps {
  job: JobStatus;
}

export function JobProgress({ job }: JobProgressProps) {
  const percent = Math.round((job.progress ?? 0) * 100);
  const isFailed = job.state === "failed";

  return (
    <div className="space-y-3">
      <div className="flex items-baseline justify-between">
        <h2 className="text-xl font-semibold text-slate-900">
          {stateLabel(job.state)}
        </h2>
        <span className="text-sm text-slate-500">
          {job.state === "done" ? "100%" : `${percent}%`}
        </span>
      </div>
      <progress
        className="h-2 w-full"
        value={job.state === "done" ? 100 : percent}
        max={100}
      />
      {isFailed && job.error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {job.error}
        </div>
      )}
      <div className="text-sm text-slate-500">
        檔名：{job.original_filename}
        {job.language_detected && (
          <span className="ml-3">語言：{job.language_detected}</span>
        )}
      </div>
    </div>
  );
}
