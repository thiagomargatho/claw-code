import { useEffect, useState } from 'react'

import { fetchReadiness, type ReadyState } from './lib/api'

type Probe =
  | { kind: 'loading' }
  | { kind: 'ok'; data: ReadyState }
  | { kind: 'error'; message: string }

export default function App() {
  const [probe, setProbe] = useState<Probe>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    fetchReadiness(controller.signal)
      .then((data) => setProbe({ kind: 'ok', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setProbe({
          kind: 'error',
          message: error instanceof Error ? error.message : 'Falha desconhecida',
        })
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="min-h-dvh bg-ground px-4 py-10 text-ink">
      <div className="mx-auto w-full max-w-md">
        <h1 className="font-display text-2xl font-bold tracking-tight">
          Task<span className="text-accent-fill">Flow</span>
        </h1>
        <p className="mt-1 text-sm text-muted">
          Fundação instalada. As telas de tarefas entram a partir da fase 1.3.
        </p>

        <section className="mt-6 rounded-xl border border-line bg-surface p-4">
          <h2 className="font-display text-[10px] font-semibold uppercase tracking-[0.09em] text-faint">
            Estado da API
          </h2>
          <p className="mt-2 text-base">
            {probe.kind === 'loading' && <span className="text-muted">Consultando…</span>}
            {probe.kind === 'ok' && (
              <span className={probe.data.database === 'up' ? 'text-ok' : 'text-danger'}>
                {probe.data.database === 'up' ? 'API e banco respondendo' : 'API de pé, banco fora'}
              </span>
            )}
            {probe.kind === 'error' && (
              <span className="text-danger">API inacessível: {probe.message}</span>
            )}
          </p>
        </section>
      </div>
    </main>
  )
}
