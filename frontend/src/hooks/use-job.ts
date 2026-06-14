import { useQuery } from "@tanstack/react-query";
import { fetchJob, type JobStatus } from "@/lib/api";

const POLL_INTERVAL_MS = 1000;

export function useJob(jobId: string | null) {
  return useQuery<JobStatus | null>({
    queryKey: ["job", jobId],
    queryFn: () => (jobId ? fetchJob(jobId) : Promise.resolve(null)),
    enabled: !!jobId,
    // Poll while the job is non-terminal. TanStack Query stops the timer for us
    // when refetchInterval returns false — this is why we don't need useEffect.
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return false;
      return data.state === "done" || data.state === "failed"
        ? false
        : POLL_INTERVAL_MS;
    },
  });
}
