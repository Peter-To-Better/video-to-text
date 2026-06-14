import { DownloadPanel } from "@/components/download-panel";
import { JobProgress } from "@/components/job-progress";
import { useJob } from "@/hooks/use-job";

interface JobViewProps {
  jobId: string;
  onReset: () => void;
}

export function JobView({ jobId, onReset }: JobViewProps) {
  const query = useJob(jobId);
  const job = query.data;

  if (query.isLoading) {
    return <div className="text-slate-500">載入工作狀態⋯</div>;
  }
  if (query.isError) {
    return (
      <div className="space-y-4">
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          無法取得工作狀態：{(query.error as Error).message}
        </div>
        <button
          type="button"
          onClick={onReset}
          className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          回到上傳頁
        </button>
      </div>
    );
  }
  if (!job) {
    return (
      <div className="space-y-4">
        <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-700">
          找不到該工作，可能已超過保留時間。
        </div>
        <button
          type="button"
          onClick={onReset}
          className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          回到上傳頁
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <JobProgress job={job} />
      {job.state === "done" && <DownloadPanel job={job} />}
      {(job.state === "done" || job.state === "failed") && (
        <button
          type="button"
          onClick={onReset}
          className="rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          上傳新檔案
        </button>
      )}
    </div>
  );
}
