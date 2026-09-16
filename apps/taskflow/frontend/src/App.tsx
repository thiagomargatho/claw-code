import { useEffect, useState } from 'react'

import { fetchReadiness, type ReadyState } from './lib/api'

type Probe = { kind: 'loading' } | { kind: 'ok'; data: ReadyState } | { kind: 'error'; message: string }

export default function App() {
  const [probe, setProbe] = useState<Probe>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    fetchReadiness(controller.signal)
      .then((data) => setProbe({ kind: 'ok', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setProbe({ kind: 'error', message: error instanceof Error ? error.message : 'Falha desconhecida' })
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="min-h-dvh bg-slate-50 px-4 py-10 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="mx-auto w-full max-w-md">
        <h1 className="text-2xl font-semibold tracking-tight">TaskFlow</h1>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Fundação instalada. As telas de tarefas entram a partir da fase 1.3.
        </p>

        <section className="mt-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-sm font-medium text-slate-500 dark:text-slate-400">Estado da API</h2>
          <p className="mt-2 text-base">
            {probe.kind === 'loading' && 'Consultando…'}
            {probe.kind === 'ok' && (
              <span className={probe.data.database === 'up' ? 'text-emerald-600' : 'text-red-600'}>
                {probe.data.database === 'up' ? 'API e banco respondendo' : 'API de pé, banco fora'}
              </span>
            )}
            {probe.kind === 'error' && <span className="text-red-600">API inacessível: {probe.message}</span>}
          </p>
        </section>
      </div>
    </main>
  )
}
