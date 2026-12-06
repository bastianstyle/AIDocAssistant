import { useQuery } from "@tanstack/react-query";

import { fetchApiHealth, fetchDatabaseHealth } from "@/services/health";

export function useApiHealth() {
  return useQuery({
    queryKey: ["health", "api"],
    queryFn: fetchApiHealth,
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

export function useDatabaseHealth() {
  return useQuery({
    queryKey: ["health", "database"],
    queryFn: fetchDatabaseHealth,
    retry: 1,
    refetchOnWindowFocus: false,
  });
}
