import { useMemo } from "react";
import type { JobStatus } from "@/lib/api";

interface DownloadPanelProps {
  job: JobStatus;
}

const FORMAT_LABELS: { fmt: "srt" | "txt" | "json"; label: string; hint: string }[] = [
  { fmt: "srt", label: "下載 SRT", hint: "通用字幕格式" },
  { fmt: "txt", label: "下載 TXT", hint: "純文字逐字稿" },
  { fmt: "json", label: "下載 JSON", hint: "含 timestamp，方便程式處理" },
];

export function DownloadPanel({ job }: DownloadPanelProps) {
  // Stabilise the URL tuple — the same `urls` object is passed to children on
  // every render while jobId is unchanged.
  const urls = useMemo(
    () => ({
      srt: `/api/jobs/${job.id}/output/srt`,
      txt: `/api/jobs/${job.id}/output/txt`,
      json: `/api/jobs/${job.id}/output/json`,
    }),
    [job.id],
  );

  return (
    <div className="space-y-3">
      <h3 className="text-lg font-semibold text-slate-900">下載字幕</h3>
      <div className="grid gap-3 sm:grid-cols-3">
        {FORMAT_LABELS.map(({ fmt, label, hint }) => (
          <a
            key={fmt}
            href={urls[fmt]}
            className="flex flex-col rounded-md border border-slate-200 bg-white p-4 text-center shadow-sm hover:bg-slate-50"
          >
            <span className="font-medium text-slate-900">{label}</span>
            <span className="mt-1 text-xs text-slate-500">{hint}</span>
          </a>
        ))}
      </div>
    </div>
  );
}
