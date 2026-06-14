import { useEffect, useState } from "react";
import { JobView } from "@/components/job-view";
import { UploadView } from "@/components/upload-view";

const LOCAL_STORAGE_KEY = "video-to-text:jobId";

function readStoredJobId(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(LOCAL_STORAGE_KEY);
}

export function App() {
  const [jobId, setJobId] = useState<string | null>(() => readStoredJobId());

  // Sync to localStorage — the canonical correct use of useEffect: keeping
  // React state in sync with an external system (browser storage).
  useEffect(() => {
    if (jobId) {
      window.localStorage.setItem(LOCAL_STORAGE_KEY, jobId);
    } else {
      window.localStorage.removeItem(LOCAL_STORAGE_KEY);
    }
  }, [jobId]);

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-2xl px-4 py-4">
          <h1 className="text-lg font-semibold text-slate-900">影片轉字幕</h1>
          <p className="text-xs text-slate-500">
            使用開源 Whisper 將影片或音訊轉成 SRT / TXT / JSON 字幕檔
          </p>
        </div>
      </header>
      <main className="px-4 py-8">
        {jobId ? (
          <JobView jobId={jobId} onReset={() => setJobId(null)} />
        ) : (
          <UploadView onSubmitted={setJobId} />
        )}
      </main>
    </div>
  );
}
