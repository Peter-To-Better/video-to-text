import { useState } from "react";
import { JobOptions } from "@/components/job-options";
import { UploadZone } from "@/components/upload-zone";
import { useUploadJob } from "@/hooks/use-upload-job";

interface UploadViewProps {
  onSubmitted: (jobId: string) => void;
}

export function UploadView({ onSubmitted }: UploadViewProps) {
  const [file, setFile] = useState<File | null>(null);
  const [model, setModel] = useState<"medium" | "large-v3">("medium");
  const [language, setLanguage] = useState<string>("");
  const [progress, setProgress] = useState<number>(0);
  const upload = useUploadJob();

  const isUploading = upload.isPending;
  const errorMessage = upload.isError ? (upload.error as Error).message : null;

  const handleSubmit = () => {
    if (!file) return;
    setProgress(0);
    upload.mutate(
      {
        file,
        model,
        language,
        onProgress: (p) => setProgress(p),
      },
      {
        onSuccess: (res) => onSubmitted(res.job_id),
      },
    );
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <UploadZone file={file} onFileChange={setFile} disabled={isUploading} />
      <JobOptions
        model={model}
        language={language}
        onModelChange={setModel}
        onLanguageChange={setLanguage}
        disabled={isUploading}
      />

      {isUploading && (
        <div className="space-y-2">
          <div className="flex justify-between text-sm text-slate-600">
            <span>上傳中⋯</span>
            <span>{Math.round(progress * 100)}%</span>
          </div>
          <progress
            className="h-2 w-full"
            value={Math.round(progress * 100)}
            max={100}
          />
        </div>
      )}

      {errorMessage && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {errorMessage}
        </div>
      )}

      <button
        type="button"
        onClick={handleSubmit}
        disabled={!file || isUploading}
        className="block w-full rounded-md bg-blue-600 px-4 py-3 font-medium text-white shadow hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300"
      >
        {isUploading ? "上傳中⋯" : "開始轉錄"}
      </button>
    </div>
  );
}
