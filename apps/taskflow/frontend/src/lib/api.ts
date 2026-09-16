export type ReadyState = {
  status: 'ready' | 'unavailable'
  database: 'up' | 'down'
}

/** Consulta a sonda de readiness da API. Lança em erro de rede. */
export async function fetchReadiness(signal?: AbortSignal): Promise<ReadyState> {
  const response = await fetch('/readyz', { signal })
  // 503 é resposta legítima da sonda (banco fora), não um erro de transporte.
  if (!response.ok && response.status !== 503) {
    throw new Error(`Resposta inesperada da API: ${response.status}`)
  }
  return (await response.json()) as ReadyState
}
