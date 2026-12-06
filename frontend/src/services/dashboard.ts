import { apiClient } from "@/services/api";
import type {
  DashboardSummary,
  ProviderConfig,
  ProviderConfigUpdate,
} from "@/types/dashboard";

export async function fetchDashboardSummary(): Promise<DashboardSummary> {
  const { data } = await apiClient.get<DashboardSummary>("/dashboard/summary");
  return data;
}

export async function fetchProviderConfig(): Promise<ProviderConfig> {
  const { data } = await apiClient.get<ProviderConfig>(
    "/settings/provider-config"
  );
  return data;
}

export async function updateProviderConfig(
  payload: ProviderConfigUpdate
): Promise<ProviderConfig> {
  const { data } = await apiClient.patch<ProviderConfig>(
    "/settings/provider-config",
    payload
  );
  return data;
}
