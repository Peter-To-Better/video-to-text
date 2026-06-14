import { useCallback, useMemo } from "react";
import { useDropzone, type FileRejection } from "react-dropzone";

// No client-side size cap: the server enforces a disk-aware budget and returns
// a 413 with a clear zh-TW message if free space is too low. Letting the
// browser start the upload is more user-friendly than guessing at limits.
const ACCEPTED_EXTENSIONS = [
  ".mp4",
  ".mov",
  ".mkv",
  ".webm",
  ".mp3",
  ".wav",
  ".m4a",
];

interface UploadZoneProps {
  file: File | null;
  onFileChange: (file: File | null) => void;
  disabled?: boolean;
}

export function UploadZone({ file, onFileChange, disabled }: UploadZoneProps) {
  const accept = useMemo(
    () => ({
      "video/*": [".mp4", ".mov", ".mkv", ".webm"],
      "audio/*": [".mp3", ".wav", ".m4a"],
    }),
    [],
  );

  const onDrop = useCallback(
    (accepted: File[], rejected: FileRejection[]) => {
      if (rejected.length > 0) {
        // Surface the first rejection cause in a simple alert. A toast library would
        // be over-engineering for the MVP single-file flow.
        const code = rejected[0]?.errors[0]?.code;
        if (code === "file-invalid-type") {
          alert(`不支援的檔案格式。可用：${ACCEPTED_EXTENSIONS.join("、")}`);
        } else {
          alert("檔案無法接受，請重新選擇");
        }
        return;
      }
      const next = accepted[0];
      if (next) onFileChange(next);
    },
    [onFileChange],
  );

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept,
    multiple: false,
    disabled,
    onDrop,
  });

  return (
    <div
      {...getRootProps()}
      className={[
        "rounded-2xl border-2 border-dashed p-10 text-center transition cursor-pointer",
        isDragActive
          ? "border-blue-500 bg-blue-50"
          : "border-slate-300 bg-white hover:border-slate-400",
        disabled ? "opacity-50 cursor-not-allowed" : "",
      ].join(" ")}
    >
      <input {...getInputProps()} />
      {file ? (
        <div className="space-y-1">
          <div className="font-medium text-slate-900">{file.name}</div>
          <div className="text-sm text-slate-500">
            {(file.size / 1_048_576).toFixed(1)} MB
          </div>
          <div className="text-xs text-slate-400">點此或拖曳更換檔案</div>
        </div>
      ) : (
        <div className="space-y-2">
          <div className="text-lg font-medium text-slate-700">
            把影片或音訊檔案拖到這裡，或點此選擇
          </div>
          <div className="text-sm text-slate-500">
            支援 {ACCEPTED_EXTENSIONS.join("、")}
          </div>
        </div>
      )}
    </div>
  );
}
