import { useMemo } from "react";

interface JobOptionsProps {
  model: "medium" | "large-v3";
  language: string;
  onModelChange: (model: "medium" | "large-v3") => void;
  onLanguageChange: (lang: string) => void;
  disabled?: boolean;
}

export function JobOptions({
  model,
  language,
  onModelChange,
  onLanguageChange,
  disabled,
}: JobOptionsProps) {
  const languageOptions = useMemo(
    () => [
      { value: "", label: "自動偵測" },
      { value: "zh", label: "中文" },
      { value: "en", label: "英文" },
      { value: "ja", label: "日文" },
      { value: "ko", label: "韓文" },
      { value: "es", label: "西班牙文" },
      { value: "fr", label: "法文" },
      { value: "de", label: "德文" },
    ],
    [],
  );

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <label className="block">
        <span className="text-sm font-medium text-slate-700">轉錄模型</span>
        <select
          className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none"
          value={model}
          onChange={(e) => onModelChange(e.target.value as "medium" | "large-v3")}
          disabled={disabled}
        >
          <option value="medium">medium（預設，快）</option>
          <option value="large-v3">large-v3（較慢，準確度高）</option>
        </select>
        <p className="mt-1 text-xs text-slate-500">
          含英文術語的中文內容建議使用 large-v3
        </p>
      </label>

      <label className="block">
        <span className="text-sm font-medium text-slate-700">語言</span>
        <select
          className="mt-1 block w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none"
          value={language}
          onChange={(e) => onLanguageChange(e.target.value)}
          disabled={disabled}
        >
          {languageOptions.map((opt) => (
            <option key={opt.value || "auto"} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs text-slate-500">指定語言可加速轉錄</p>
      </label>
    </div>
  );
}
