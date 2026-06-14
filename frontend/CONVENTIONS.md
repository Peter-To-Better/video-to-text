# Frontend conventions

These rules are enforced by ESLint where possible (`unicorn/filename-case`, `react-hooks/exhaustive-deps`, `max-lines-per-function`) and reviewed manually otherwise. See `openspec/config.yaml` for the project-level statement.

## 1. File names — kebab-case

Every file in `src/` uses kebab-case, including component files. Export names inside the file stay PascalCase.

**Do**
```
src/components/upload-zone.tsx       → export function UploadZone()
src/components/job-progress.tsx      → export function JobProgress()
src/hooks/use-job.ts                 → export function useJob()
src/lib/format-duration.ts           → export function formatDuration()
```

**Don't**
```
src/components/UploadZone.tsx
src/components/JobProgress.tsx
src/hooks/useJob.ts
```

Why: consistent with URL conventions, avoids macOS case-only `git mv` bugs, grep-friendly.

## 2. Minimize `useEffect`

Before adding a `useEffect`, work through this checklist in order:

1. **Can you derive it in render?** A value computed from props/state belongs in render, not in an effect that mirrors it into state.
2. **Can `useMemo` cache it?** Expensive derived values get `useMemo`; nothing else needs to be cached.
3. **Is it triggered by a user action?** Then it belongs in the event handler, not in an effect.
4. **Are you synchronising React with an external system?** (DOM API, network subscription, focus, `localStorage`.) That is the canonical correct use of `useEffect`.

**Do**
```tsx
// Derive in render.
function JobProgress({ job }: { job: JobStatus }) {
  const percent = Math.round((job.progress ?? 0) * 100);
  return <progress value={percent} max={100} />;
}

// Synchronise with localStorage — external system → useEffect is right.
useEffect(() => {
  if (jobId) localStorage.setItem("jobId", jobId);
  else localStorage.removeItem("jobId");
}, [jobId]);
```

**Don't**
```tsx
// Effect mirroring derived state — should be in render.
const [percent, setPercent] = useState(0);
useEffect(() => {
  setPercent(Math.round((job.progress ?? 0) * 100));
}, [job.progress]);

// Effect fetching data — use TanStack Query.
useEffect(() => {
  fetch(`/api/jobs/${jobId}`).then(/* ... */);
}, [jobId]);
```

## 3. Prefer `useMemo`

Use `useMemo` for non-trivial computations and for stabilising object / array references that flow into child components or other hooks' deps. Pair with `useCallback` for function references passed to memoised children.

**Do**
```tsx
const options = useMemo(
  () => [
    { value: "", label: "自動偵測" },
    { value: "zh", label: "中文" },
    { value: "en", label: "英文" },
  ],
  [],
);

const downloadUrls = useMemo(
  () => ({
    srt: `/api/jobs/${jobId}/output/srt`,
    txt: `/api/jobs/${jobId}/output/txt`,
    json: `/api/jobs/${jobId}/output/json`,
  }),
  [jobId],
);
```

**Don't**
```tsx
// Memoising a primitive — React already compares this cheaply.
const percent = useMemo(() => Math.round(progress * 100), [progress]);
```

## 4. Decompose components

Target ~150 lines per component file (`max-lines-per-function: warn`). Split when:

- The component renders multiple distinct concerns. The app's single page is `<UploadView>` + `<JobView>` + `<DownloadPanel>` — not one monolithic `<App>`.
- The component owns more than one independent state machine.
- Logic could be reused — extract into a custom hook in a `use-*.ts` file.

**Do**
```
App (page shell, localStorage sync only)
├── UploadView (file + options state, submit handling)
│   ├── UploadZone (drag-and-drop UI)
│   └── JobOptions (model + language form)
└── JobView (job state, derived progress display)
    ├── JobProgress (state label, progress bar, error text)
    └── DownloadPanel (three download buttons)
```

**Don't**
```
App (file state, options state, mutation, polling, progress, downloads, localStorage, all 400 lines of it)
```
