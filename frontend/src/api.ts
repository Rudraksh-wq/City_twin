const API_URL: string = import.meta.env.VITE_API_URL ?? "";

export async function fetchHealth(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/api/health`);
    return response.ok;
  } catch {
    return false;
  }
}
