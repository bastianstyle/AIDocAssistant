import axios from "axios";

import { apiClient } from "@/services/api";
import type { DatabaseHealthResponse, HealthResponse } from "@/types/health";

export async function fetchApiHealth(): Promise<HealthResponse> {
  const { data } = await apiClient.get<HealthResponse>("/health");
  return data;
}

export async function fetchDatabaseHealth(): Promise<DatabaseHealthResponse> {
  try {
    const { data } = await apiClient.get<DatabaseHealthResponse>("/health/database");
    return data;
  } catch (error) {
    if (axios.isAxiosError(error) && error.response?.data) {
      return error.response.data as DatabaseHealthResponse;
    }
    throw error;
  }
}
