import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { JobProgress } from "@/components/job-progress";
import type { JobState, JobStatus } from "@/lib/api";

function makeJob(overrides: Partial<JobStatus>): JobStatus {
  return {
    id: "abc",
    state: "queued",
    progress: 0,
    model: "medium",
    language: null,
    language_detected: null,
    original_filename: "hello.mp4",
    ...overrides,
  };
}

const expectations: Array<{ state: JobState; label: string }> = [
  { state: "queued", label: "排隊中" },
  { state: "extracting_audio", label: "擷取音訊中" },
  { state: "transcribing", label: "轉錄中" },
  { state: "done", label: "完成" },
  { state: "failed", label: "失敗" },
];

describe("<JobProgress>", () => {
  it.each(expectations)(
    "renders the Chinese label for state $state",
    ({ state, label }) => {
      render(<JobProgress job={makeJob({ state })} />);
      expect(screen.getByRole("heading", { name: label })).toBeInTheDocument();
    },
  );

  it("surfaces the error text when state is failed", () => {
    render(
      <JobProgress
        job={makeJob({ state: "failed", error: "音訊長度超過上限" })}
      />,
    );
    expect(screen.getByText("音訊長度超過上限")).toBeInTheDocument();
  });

  it("forces 100% when state is done regardless of progress field", () => {
    render(<JobProgress job={makeJob({ state: "done", progress: 0.9 })} />);
    expect(screen.getByText("100%")).toBeInTheDocument();
  });
});
