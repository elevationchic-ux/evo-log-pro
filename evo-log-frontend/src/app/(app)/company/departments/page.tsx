'use client'

import React, { useState, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Building2, Plus, Users, Layers, X } from 'lucide-react'
import apiClient from '@/lib/api-client'
import { useAuth } from '@/components/layout/AuthProvider'

export default function CompanyDepartmentsPage() {
  const { user } = useAuth()
  const companyId = user?.companyId ?? null
  const queryClient = useQueryClient()
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [form, setForm] = useState({ nom: '', code: '', description: '' })
  const [msg, setMsg] = useState<string | null>(null)

  const { data: departments, isLoading } = useQuery({
    queryKey: ['company-departments', companyId],
    queryFn: async () => {
      if (companyId === null) return []
      const res = await apiClient.get(`/api/v1/tenant/companies/${companyId}/departments`)
      return res.data || []
    },
    enabled: companyId !== null,
  })

  const createMutation = useMutation({
    mutationFn: async () => {
      if (companyId === null) throw new Error('Aucune société active')
      const res = await apiClient.post('/api/v1/tenant/departments', {
        company_id: companyId,
        code: form.code.trim().toUpperCase(),
        nom: form.nom.trim(),
        description: form.description.trim(),
      })
      return res.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['company-departments', companyId] })
      setIsModalOpen(false)
      setForm({ nom: '', code: '', description: '' })
      setMsg('Département créé.')
    },
    onError: () => setMsg('Création impossible (droits insuffisants ou données invalides).'),
  })

  const parentName = (id?: number | null) =>
    departments?.find((d: any) => d.id === id)?.nom || null

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-slate-100">Gestion des Départements</h1>
          <p className="text-slate-400 mt-1">Organiser les départements de votre entreprise</p>
        </div>
        <button
          onClick={() => setIsModalOpen(true)}
          disabled={companyId === null}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
        >
          <Plus className="w-4 h-4" />
          Nouveau Département
        </button>
      </div>

      {msg && <p className="text-sm text-blue-300">{msg}</p>}
      {isLoading && <p className="text-sm text-slate-400">Chargement…</p>}
      {companyId === null && (
        <p className="text-sm text-amber-300">Aucune société active : impossible de charger les départements.</p>
      )}

      <div className="bg-slate-900 rounded-lg shadow-sm border border-slate-700 p-6">
        <h2 className="text-lg font-semibold text-slate-100 mb-4">
          Départements ({departments?.length || 0})
        </h2>
        {departments && departments.length === 0 && !isLoading && (
          <p className="text-sm text-slate-400">Aucun département pour le moment.</p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {departments?.map((dept: any) => (
            <div key={dept.id} className="border border-slate-700 rounded-lg p-6">
              <div className="flex items-center justify-between mb-4">
                <div className="flex items-center gap-3">
                  <div className="p-3 bg-purple-500/15 rounded-lg">
                    <Building2 className="w-6 h-6 text-purple-600" />
                  </div>
                  <div>
                    <h3 className="font-semibold text-slate-100">{dept.nom}</h3>
                    <p className="text-sm text-slate-400">
                      {dept.code}
                      {dept.manager_id ? ` • Manager #${dept.manager_id}` : ''}
                      {!dept.is_active ? ' • Inactif' : ''}
                    </p>
                  </div>
                </div>
              </div>
              {dept.description && (
                <p className="text-sm text-slate-400 mb-3">{dept.description}</p>
              )}
              <div className="flex items-center gap-4 text-sm text-slate-400">
                {dept.parent_id && (
                  <span>• Parent : {parentName(dept.parent_id) || `#${dept.parent_id}`}</span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>

      {isModalOpen && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-[100]">
          <div className="bg-slate-900 rounded-lg shadow-xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-6">
              <h2 className="text-xl font-semibold text-slate-100">Nouveau Département</h2>
              <button onClick={() => setIsModalOpen(false)} className="text-gray-400 hover:text-slate-200">
                <X className="w-6 h-6" />
              </button>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                createMutation.mutate()
              }}
              className="space-y-4"
            >
              <div>
                <label className="block text-sm font-medium text-slate-200 mb-1">Nom *</label>
                <input
                  required
                  value={form.nom}
                  onChange={(e) => setForm({ ...form, nom: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-600 rounded-lg focus:ring-2 focus:ring-blue-500"
                  placeholder="Ex : Logistique"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-200 mb-1">Code *</label>
                <input
                  required
                  value={form.code}
                  onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
                  className="w-full px-3 py-2 border border-slate-600 rounded-lg focus:ring-2 focus:ring-blue-500"
                  placeholder="LOG"
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-200 mb-1">Description</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-600 rounded-lg focus:ring-2 focus:ring-blue-500"
                  rows={3}
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 border border-slate-600 rounded-lg hover:bg-slate-800"
                >
                  Annuler
                </button>
                <button
                  type="submit"
                  disabled={createMutation.isPending}
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50"
                >
                  {createMutation.isPending ? 'Création…' : 'Créer'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
