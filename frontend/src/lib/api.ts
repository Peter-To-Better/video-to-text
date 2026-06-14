export type JobState =
  | "queued"
  | "extracting_audio"
  | "transcribing"
  | "done"
  | "failed";

export interface JobStatus {
  id: string;
  state: JobState;
  progress: number;
  model: "medium" | "large-v3";
  language: string | null;
  language_detected: string | null;
  original_filename: string;
  error?: string;
  outputs?: { srt: string; txt: string; json: string };
}

export interface UploadParams {
  file: File;
  model: "medium" | "large-v3";
  language: string;
  onProgress?: (fraction: number) => void;
}

export async function fetchJob(jobId: string): Promise<JobStatus | null> {
  const res = await fetch(`/api/jobs/${jobId}`);
  if (res.status === 404) return null;
  if (!res.ok) throw new Error("查詢工作狀態失敗");
  return (await res.json()) as JobStatus;
}

export function uploadJob(params: UploadParams): Promise<{ job_id: string }> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const form = new FormData();
    form.append("file", params.file);
    form.append("model", params.model);
    if (params.language) form.append("language", params.language);

    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable && params.onProgress) {
        params.onProgress(event.loaded / event.total);
      }
    });

    xhr.addEventListener("load", () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          reject(new Error("回應格式錯誤"));
        }
        return;
      }
      try {
        const body = JSON.parse(xhr.responseText);
        reject(new Error(body.detail ?? `HTTP ${xhr.status}`));
      } catch {
        reject(new Error(`上傳失敗（HTTP ${xhr.status}）`));
      }
    });

    xhr.addEventListener("error", () => reject(new Error("網路錯誤，請重試")));
    xhr.addEventListener("abort", () => reject(new Error("上傳已取消")));

    xhr.open("POST", "/api/jobs");
    xhr.send(form);
  });
}
