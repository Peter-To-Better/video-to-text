import type { ReactNode } from "react";
import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { DownloadPanel } from "@/components/download-panel";
import { JobOptions } from "@/components/job-options";
import { JobProgress } from "@/components/job-progress";
import { UploadZone } from "@/components/upload-zone";
import type { JobStatus } from "@/lib/api";

const CJK_REGEX = /[㐀-鿿]/;

function withQueryClient(node: ReactNode) {
  const client = new QueryClient();
  return (
    <QueryClientProvider client={client}>{node}</QueryClientProvider>
  );
}

function jobFixture(): JobStatus {
  return {
    id: "x",
    state: "queued",
    progress: 0,
    model: "medium",
    language: null,
    language_detected: null,
    original_filename: "hello.mp4",
  };
}

describe("zh-TW string guard", () => {
  it("UploadZone renders Chinese text", () => {
    const { container } = render(
      withQueryClient(<UploadZone file={null} onFileChange={() => {}} />),
    );
    expect(container.textContent ?? "").toMatch(CJK_REGEX);
  });

  it("JobOptions renders Chinese text", () => {
    const { container } = render(
      <JobOptions
        model="medium"
        language=""
        onModelChange={() => {}}
        onLanguageChange={() => {}}
      />,
    );
    expect(container.textContent ?? "").toMatch(CJK_REGEX);
  });

  it("JobProgress renders Chinese text", () => {
    const { container } = render(<JobProgress job={jobFixture()} />);
    expect(container.textContent ?? "").toMatch(CJK_REGEX);
  });

  it("DownloadPanel renders Chinese text", () => {
    const done = { ...jobFixture(), state: "done" as const };
    const { container } = render(<DownloadPanel job={done} />);
    expect(container.textContent ?? "").toMatch(CJK_REGEX);
  });
});
