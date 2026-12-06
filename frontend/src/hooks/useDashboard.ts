import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchDashboardSummary,
  fetchProviderConfig,
  updateProviderConfig,
} from "@/services/dashboard";
import type { ProviderConfigUpdate } from "@/types/dashboard";

export function useDashboardSummary() {
  return useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: fetchDashboardSummary,
  });
}

export function useProviderConfig() {
  return useQuery({
    queryKey: ["settings", "provider-config"],
    queryFn: fetchProviderConfig,
  });
}

export function useUpdateProviderConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: ProviderConfigUpdate) =>
      updateProviderConfig(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["settings", "provider-config"],
      });
      void queryClient.invalidateQueries({
        queryKey: ["dashboard", "summary"],
      });
    },
  });
}
