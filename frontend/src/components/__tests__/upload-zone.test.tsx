import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { UploadZone } from "@/components/upload-zone";

describe("<UploadZone>", () => {
  it("renders the drag-and-drop instruction in Chinese", () => {
    render(<UploadZone file={null} onFileChange={() => {}} />);
    expect(screen.getByText(/拖到這裡/)).toBeInTheDocument();
  });

  it("rejects an unsupported file format with an alert and does not call onFileChange", () => {
    // The client no longer enforces a size cap — that moved to a server-side
    // disk-aware check. Client-side rejection still applies to bad formats.
    const onFileChange = vi.fn();
    const alertSpy = vi.spyOn(window, "alert").mockImplementation(() => {});

    render(<UploadZone file={null} onFileChange={onFileChange} />);

    const txt = new File([new Blob(["hello"], { type: "text/plain" })], "notes.txt", {
      type: "text/plain",
    });

    const input = document.querySelector("input[type='file']") as HTMLInputElement;
    fireEvent.change(input, { target: { files: [txt] } });

    expect(alertSpy).toHaveBeenCalled();
    const alertText = alertSpy.mock.calls.flat().join(" ");
    expect(alertText).toMatch(/不支援的檔案格式/);
    expect(onFileChange).not.toHaveBeenCalled();

    alertSpy.mockRestore();
  });
});
