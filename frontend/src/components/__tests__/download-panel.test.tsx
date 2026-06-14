import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { DownloadPanel } from "@/components/download-panel";
import type { JobStatus } from "@/lib/api";

function fakeJob(id = "the-job-id"): JobStatus {
  return {
    id,
    state: "done",
    progress: 1.0,
    model: "medium",
    language: null,
    language_detected: "zh",
    original_filename: "hello.mp4",
    outputs: {
      srt: `/api/jobs/${id}/output/srt`,
      txt: `/api/jobs/${id}/output/txt`,
      json: `/api/jobs/${id}/output/json`,
    },
  };
}

describe("<DownloadPanel>", () => {
  it("renders three download links pointing at the jobs API", () => {
    const job = fakeJob("the-job-id");
    render(<DownloadPanel job={job} />);

    expect(
      screen.getByRole("link", { name: /SRT/ }).getAttribute("href"),
    ).toBe("/api/jobs/the-job-id/output/srt");
    expect(
      screen.getByRole("link", { name: /TXT/ }).getAttribute("href"),
    ).toBe("/api/jobs/the-job-id/output/txt");
    expect(
      screen.getByRole("link", { name: /JSON/ }).getAttribute("href"),
    ).toBe("/api/jobs/the-job-id/output/json");
  });
});
