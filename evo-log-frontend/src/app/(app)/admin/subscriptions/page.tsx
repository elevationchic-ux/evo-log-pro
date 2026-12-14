'use client'

import React, { useState, useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { CreditCard, TrendingUp, DollarSign, RefreshCw, Download } from 'lucide-react'
import apiClient from '@/lib/api-client'

const subscriptionsAPI = {
  getSubscriptions: async () => {
    return apiClient.get('/api/v1/tenant/subscriptions')
  },
  getPlans: async () => {
    return apiClient.get('/api/v1/tenant/plans')
  }
}

export default function SubscriptionsPage() {
  const [mounted, setMounted] = useState(false)

  useEffect(() => {
    setMounted(true)
  }, [])

  const { data: subscriptions } = useQuery({
    queryKey: ['subscriptions'],
    queryFn: async () => {
      const res = await subscriptionsAPI.getSubscriptions()
      return res.data || []
    },
    enabled: mounted,
  })

  const { data: plans } = useQuery({
    queryKey: ['plans'],
    queryFn: async () => {
      const res = await subscriptionsAPI.getPlans()
      return res.data || []
    },
    enabled: mounted,
  })

  if (!mounted) return null

  const totalRevenue = subscriptions?.reduce((sum: number, s: any) => sum + (Number(s.amount) || 0), 0) || 0

  const exportCsv = () => {
    const header = "Entreprise;Plan;Montant;Devise;Statut;Debut;Fin\n"
    const rows = (subscriptions || []).map((s: any) =>
      [s.company, s.plan, s.amount, s.currency || 'XAF', s.status, s.start_date, s.end_date]
        .map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(";")
    ).join("\n")
    const blob = new Blob(["﻿" + header + rows], { type: "text/csv;charset=utf-8" })
    const a = document.createElement("a")
    a.href = URL.createObjectURL(blob)
    a.download = `abonnements-${new Date().toISOString().slice(0, 10)}.csv`
    a.click()
    URL.revokeObjectURL(a.href)
  }

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-slate-100">Gestion des Abonnements</h1>
          <p className="text-slate-400 mt-1">Plans, facturation et revenus SAAS</p>
        </div>
        <button
          onClick={exportCsv}
          disabled={!subscriptions || subscriptions.length === 0}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          <Download className="w-4 h-4" />
          Exporter Rapport
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="bg-slate-900 p-6 rounded-lg shadow-sm border border-slate-700">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-slate-400">Montant total contracté</p>
              <p className="text-2xl font-bold text-slate-100">{(totalRevenue / 1000000).toFixed(1)}M FCFA</p>
            </div>
            <DollarSign className="w-8 h-8 text-green-600" />
          </div>
        </div>
        <div className="bg-slate-900 p-6 rounded-lg shadow-sm border border-slate-700">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-slate-400">Abonnements Actifs</p>
              <p className="text-2xl font-bold text-green-600">{subscriptions?.filter((s: any) => s.status === 'active').length}</p>
            </div>
            <CreditCard className="w-8 h-8 text-blue-600" />
          </div>
        </div>
        <div className="bg-slate-900 p-6 rounded-lg shadow-sm border border-slate-700">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm text-slate-400">En Retard</p>
              <p className="text-2xl font-bold text-red-600">{subscriptions?.filter((s: any) => s.status === 'past_due').length}</p>
            </div>
            <TrendingUp className="w-8 h-8 text-red-600" />
          </div>
        </div>
      </div>

      <div className="bg-slate-900 rounded-lg shadow-sm border border-slate-700 p-6">
        <h2 className="text-lg font-semibold text-slate-100 mb-4">Plans d'Abonnement</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {plans?.map((plan: any) => (
            <div key={plan.id} className="border border-slate-700 rounded-lg p-6">
              <h3 className="text-xl font-bold text-slate-100 mb-2">{plan.nom}</h3>
              <p className="text-3xl font-bold text-blue-600 mb-4">{Number(plan.prix_mensuel).toLocaleString('fr-FR')} FCFA<span className="text-sm text-slate-400">/mois</span></p>
              <ul className="space-y-2 text-sm text-slate-400">
                <li>· {plan.max_users} utilisateurs</li>
                <li>· {plan.max_storage_mb} MB stockage</li>
                <li>· Support prioritaire</li>
              </ul>
            </div>
          ))}
        </div>
      </div>

      <div className="bg-slate-900 rounded-lg shadow-sm border border-slate-700 p-6">
        <h2 className="text-lg font-semibold text-slate-100 mb-4">
          Abonnements souscrits ({subscriptions?.length || 0})
        </h2>
        {!subscriptions || subscriptions.length === 0 ? (
          <p className="text-sm text-slate-400">Aucun abonnement enregistré.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-slate-400 border-b border-slate-700">
                <tr>
                  <th className="py-2 pr-4">Entreprise</th>
                  <th className="py-2 pr-4">Plan</th>
                  <th className="py-2 pr-4">Montant</th>
                  <th className="py-2 pr-4">Statut</th>
                  <th className="py-2 pr-4">Fin</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {subscriptions.map((s: any) => (
                  <tr key={s.id}>
                    <td className="py-2 pr-4 text-slate-100">{s.company}</td>
                    <td className="py-2 pr-4 text-slate-300">{s.plan}</td>
                    <td className="py-2 pr-4 text-slate-300">
                      {s.amount != null ? `${Number(s.amount).toLocaleString('fr-FR')} ${s.currency || 'XAF'}` : '-'}
                    </td>
                    <td className="py-2 pr-4">
                      <span className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        s.status === 'active' ? 'bg-green-500/15 text-green-300' :
                        s.status === 'trial' ? 'bg-blue-500/15 text-blue-300' :
                        'bg-red-500/15 text-red-300'
                      }`}>
                        {s.status || '-'}
                      </span>
                    </td>
                    <td className="py-2 pr-4 text-slate-400">{s.end_date || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
