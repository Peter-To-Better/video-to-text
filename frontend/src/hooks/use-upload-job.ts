import { useMutation } from "@tanstack/react-query";
import { uploadJob, type UploadParams } from "@/lib/api";

export function useUploadJob() {
  return useMutation({
    mutationFn: (params: UploadParams) => uploadJob(params),
  });
}
