// src/app/(app)/admin/audit/system-health/page.tsx - Audit System Health Monitor
// Affiche les sondes REELLES de GET /api/v1/admin/system-health :
// chaque valeur est mesuree par la requete courante ou signalee
// NON_CONFIGURE / NON_MESURE - aucune donnee fabriquee.
'use client'

import { useCallback, useEffect, useState } from 'react'
import { apiClient } from '@/lib/api-client'
import { TCodeSearch } from '@/components/ui/TCodeSearch'

interface ServiceHealth {
  service: string
  category: string
  status: string
  responseMs?: number | null
  uptimeSeconds?: number | null
  sizeMb?: number | null
  endpoint?: string | null
  actif?: boolean
  derniereSynchronisation?: string | null
  measured?: boolean
  lastCheck?: string
}

interface HealthEvent {
  id: number
  timestamp?: string | null
  level: string
  service: string
  method?: string | null
  status_code?: number | null
  message: string
  process_seconds?: number | null
  ip?: string | null
}

interface HealthPayload {
  status: string
  timestamp: string
  measured_at_ms: number
  services: ServiceHealth[]
  metrics: Record<string, number | null>
  events: HealthEvent[]
  notes: string[]
}

const STATUS_STYLE: Record<string, string> = {
  OK: 'bg-emerald-500/15 text-emerald-600 border-emerald-500/30',
  CONFIGURE: 'bg-blue-500/15 text-blue-600 border-blue-500/30',
  DOWN: 'bg-red-500/15 text-red-600 border-red-500/30',
  ERREUR: 'bg-red-500/15 text-red-600 border-red-500/30',
  NON_CONFIGURE: 'bg-amber-500/15 text-amber-600 border-amber-500/30',
  NON_MESURE: 'bg-slate-500/15 text-slate-500 border-slate-500/30',
  INCONNU: 'bg-slate-500/15 text-slate-500 border-slate-500/30',
  DEGRADE: 'bg-amber-500/15 text-amber-600 border-amber-500/30',
  OPERATIONNEL: 'bg-emerald-500/15 text-emerald-600 border-emerald-500/30',
};

function fmtUptime(seconds?: number | null): string {
  if (seconds == null) return '-'
  const d = Math.floor(seconds / 86400)
  const h = Math.floor((seconds % 86400) / 3600)
  const m = Math.floor((seconds % 3600) / 60)
  if (d > 0) return `${d}j ${h}h`
  if (h > 0) return `${h}h ${m}min`
  return `${m}min`
}

function fmtDate(iso?: string | null): string {
  if (!iso) return '-'
  const d = new Date(iso)
  return isNaN(d.getTime()) ? '-' : d.toLocaleString('fr-FR')
}

export default function SystemHealthMonitorPage() {
  const [data, setData] = useState<HealthPayload | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [severityFilter, setSeverityFilter] = useState('ALL')

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await apiClient.get('/api/v1/admin/system-health')
      setData(res.data)
    } catch {
      setError('Sonde de santé indisponible (droits administrateur requis).')
      setData(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const events = (data?.events || []).filter(e =>
    severityFilter === 'ALL' || e.level === severityFilter
  )

  const metrics = data?.metrics || {}
  const kpis = [
    { label: 'Requêtes auditées (total)', value: metrics.requests_total },
    { label: 'Requêtes dernière heure', value: metrics.requests_last_hour },
    { label: 'Erreurs 5xx cumulées', value: metrics.errors_5xx },
    { label: 'Erreurs 4xx cumulées', value: metrics.errors_4xx },
    { label: 'Taux d\'erreur', value: metrics.error_rate_percent != null ? `${metrics.error_rate_percent} %` : null },
    { label: 'Latence moy. traitement', value: metrics.avg_process_seconds != null ? `${metrics.avg_process_seconds} s` : null },
    { label: 'Latence max traitement', value: metrics.max_process_seconds != null ? `${metrics.max_process_seconds} s` : null },
    { label: 'Utilisateurs actifs', value: metrics.active_users },
    { label: 'Taille pool connexions', value: metrics.db_pool_max },
  ]

  return (
    <>
      <style jsx global>{`
        body { font-family: 'Inter', sans-serif; }
        .material-symbols-outlined {
          font-variation-settings: 'FILL' 0, 'wght' 400, 'GRAD' 0, 'opsz' 24;
        }
      `}</style>
      <div className="bg-surface-container-low text-on-surface font-body-md antialiased overflow-hidden flex">
        <div className="flex-1 flex flex-col h-screen">
          <main className="flex-1 overflow-y-auto p-gutter bg-surface-container-low flex flex-col gap-gutter max-w-max-width mx-auto w-full">
            {/* Breadcrumbs & Header */}
            <div className="mb-2">
              <div className="flex items-center text-label-sm font-label-sm text-outline mb-2">
                <span>Paramètres</span>
                <span className="material-symbols-outlined text-[14px] mx-1">chevron_right</span>
                <span>Système</span>
                <span className="material-symbols-outlined text-[14px] mx-1">chevron_right</span>
                <span className="text-primary font-semibold">Audit: Santé & Logs</span>
              </div>
              <div className="flex justify-between items-end">
                <div>
                  <h2 className="font-headline-lg text-headline-lg text-on-surface">System Health Audit</h2>
                  {data && (
                    <p className="text-body-sm text-on-surface-variant mt-1">
                      Sonde exécutée le {fmtDate(data.timestamp)} en {data.measured_at_ms} ms
                    </p>
                  )}
                </div>
                <div className="flex gap-2 items-center">
                  {data && (
                    <span className={`px-3 py-1.5 rounded border text-body-sm font-semibold ${STATUS_STYLE[data.status] || ''}`}>
                      {data.status}
                    </span>
                  )}
                  <button
                    onClick={load}
                    disabled={loading}
                    className="px-3 py-1.5 bg-primary text-on-primary rounded text-body-sm font-body-sm shadow-sm hover:bg-on-primary-fixed-variant transition-colors flex items-center gap-2 disabled:opacity-50"
                  >
                    <span className={`material-symbols-outlined text-[18px] ${loading ? 'animate-spin' : ''}`}>refresh</span>
                    Actualiser
                  </button>
                </div>
              </div>
            </div>

            {error && (
              <div className="bg-error-container border border-error/30 text-on-error-container rounded-lg p-4 text-body-sm">
                {error}
              </div>
            )}

            {loading && !data && (
              <div className="bg-surface-container-lowest border border-outline-variant rounded-lg p-8 text-center text-on-surface-variant">
                Sonde en cours…
              </div>
            )}

            {data && (
              <>
                {/* Services */}
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-gutter">
                  {data.services.map((s, i) => (
                    <div key={i} className="bg-surface-container-lowest border border-outline-variant rounded-lg p-4 shadow-sm">
                      <div className="flex justify-between items-start mb-3">
                        <div className="min-w-0">
                          <h3 className="font-title-md text-title-md text-on-surface truncate">{s.service}</h3>
                          <p className="font-body-sm text-body-sm text-on-surface-variant">{s.category}</p>
                        </div>
                        <span className={`px-2 py-0.5 rounded border text-[11px] font-bold uppercase tracking-wider shrink-0 ml-2 ${STATUS_STYLE[s.status] || STATUS_STYLE.INCONNU}`}>
                          {s.status}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-2 text-body-sm">
                        <div>
                          <span className="block text-label-sm text-outline uppercase">Latence</span>
                          <span className="font-data-tabular">{s.responseMs != null ? `${s.responseMs} ms` : 'non mesurée'}</span>
                        </div>
                        <div>
                          <span className="block text-label-sm text-outline uppercase">Disponibilité</span>
                          <span className="font-data-tabular">{fmtUptime(s.uptimeSeconds)}</span>
                        </div>
                        {s.sizeMb != null && (
                          <div>
                            <span className="block text-label-sm text-outline uppercase">Taille</span>
                            <span className="font-data-tabular">{s.sizeMb} Mo</span>
                          </div>
                        )}
                        <div>
                          <span className="block text-label-sm text-outline uppercase">Dernier contrôle</span>
                          <span className="font-data-tabular">{fmtDate(s.lastCheck)}</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Métriques réelles (table d'audit) */}
                <div className="bg-surface-container-lowest border border-outline-variant rounded-lg p-4 shadow-sm">
                  <h3 className="font-title-lg text-title-lg text-on-surface mb-4">Métriques applicatives (journal d'audit)</h3>
                  <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
                    {kpis.map((k, i) => (
                      <div key={i} className="bg-surface-container p-3 rounded border border-outline-variant">
                        <span className="block text-label-sm font-label-sm text-outline uppercase">{k.label}</span>
                        <span className="font-title-lg text-title-lg">{k.value ?? '-'}</span>
                      </div>
                    ))}
                  </div>
                  {metrics.cpu_percent == null && metrics.memory_used_mb == null && (
                    <p className="text-label-sm text-outline mt-3">
                      CPU, RAM et connexions actives appartiennent à l'orchestrateur d'exécution et ne sont pas exposés par l'application.
                    </p>
                  )}
                </div>

                {/* Flux d'événements réels */}
                <div className="bg-surface-container-lowest border border-outline-variant rounded-lg shadow-sm flex-1 flex flex-col overflow-hidden">
                  <div className="p-4 border-b border-outline-variant flex justify-between items-center bg-surface">
                    <h3 className="font-title-lg text-title-lg text-on-surface flex items-center gap-2">
                      <span className="material-symbols-outlined text-[20px]">list_alt</span>
                      Flux d'événements (requêtes en erreur)
                    </h3>
                    <div className="relative">
                      <span className="material-symbols-outlined absolute left-2 top-1/2 -translate-y-1/2 text-outline text-[16px]">filter_list</span>
                      <select
                        value={severityFilter}
                        onChange={(e) => setSeverityFilter(e.target.value)}
                        className="pl-8 pr-6 py-1 bg-surface-container border border-outline-variant rounded text-body-sm font-body-sm focus:outline-none appearance-none cursor-pointer"
                      >
                        <option value="ALL">Severity: ALL</option>
                        <option value="ERROR">Severity: ERROR</option>
                        <option value="WARN">Severity: WARN</option>
                      </select>
                    </div>
                  </div>
                  <div className="overflow-x-auto flex-1">
                    <table className="w-full text-left border-collapse">
                      <thead className="bg-surface-container-high font-label-md text-label-md text-on-surface-variant sticky top-0">
                        <tr>
                          <th className="py-2 px-4 border-b border-outline-variant font-medium w-44">Timestamp</th>
                          <th className="py-2 px-4 border-b border-outline-variant font-medium w-20">Niveau</th>
                          <th className="py-2 px-4 border-b border-outline-variant font-medium w-32">Route</th>
                          <th className="py-2 px-4 border-b border-outline-variant font-medium">Message</th>
                          <th className="py-2 px-4 border-b border-outline-variant font-medium w-24">HTTP</th>
                          <th className="py-2 px-4 border-b border-outline-variant font-medium w-20">Durée</th>
                        </tr>
                      </thead>
                      <tbody className="font-data-tabular text-data-tabular">
                        {events.length === 0 ? (
                          <tr>
                            <td colSpan={6} className="py-8 px-4 text-center text-on-surface-variant">
                              Aucune requête en erreur enregistrée.
                            </td>
                          </tr>
                        ) : (
                          events.map((e) => (
                            <tr key={e.id} className="border-b border-outline-variant hover:bg-surface-container-low transition-colors">
                              <td className="py-3 px-4 text-outline whitespace-nowrap">{fmtDate(e.timestamp)}</td>
                              <td className="py-3 px-4">
                                <span className={`px-2 py-0.5 rounded text-[11px] font-bold tracking-wider uppercase border ${e.level === 'ERROR' ? 'bg-error-container text-error border-error/30' : 'bg-tertiary-fixed-dim text-on-tertiary-fixed-variant border-tertiary/30'}`}>
                                  {e.level}
                                </span>
                              </td>
                              <td className="py-3 px-4 text-on-surface-variant font-mono text-[11px]">
                                {e.method} {e.service}
                              </td>
                              <td className="py-3 px-4 font-medium max-w-md truncate" title={e.message}>{e.message}</td>
                              <td className="py-3 px-4 text-outline">{e.status_code ?? '-'}</td>
                              <td className="py-3 px-4 text-outline">{e.process_seconds != null ? `${e.process_seconds}s` : '-'}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>

                {/* Notes d'honnêteté remontées par le backend */}
                <div className="bg-surface-container p-4 rounded-lg border border-outline-variant">
                  <h4 className="font-label-md text-label-md text-on-surface-variant uppercase mb-2">Limites de mesure</h4>
                  <ul className="list-disc list-inside text-body-sm text-on-surface-variant space-y-1">
                    {data.notes.map((n, i) => <li key={i}>{n}</li>)}
                  </ul>
                </div>
              </>
            )}
          </main>
        </div>
      </div>
    </>
  )
}
