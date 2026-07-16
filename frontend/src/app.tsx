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
      <header className="border-b border-niu bg-niu">
        <div className="mx-auto max-w-2xl px-4 py-3">
          <div className="flex items-center gap-4">
            <img
              src="https://www.niu.edu.tw/var/file/69/1069/img/1143/mlogo.png"
              alt="國立宜蘭大學"
              className="h-12 w-auto brightness-0 invert"
            />
            <div className="border-l border-white/30 pl-4">
              <h1 className="text-base font-semibold text-white">影片轉字幕系統</h1>
              <p className="text-xs text-white/70">
                使用 Whisper 將影片或音訊轉成 SRT / TXT / JSON 字幕檔
              </p>
            </div>
          </div>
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
