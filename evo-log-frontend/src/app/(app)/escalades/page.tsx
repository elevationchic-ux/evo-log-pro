'use client';

import React, { useState, useEffect, useCallback } from 'react';
import {
  AlertTriangle, ArrowUpCircle, CheckCircle2, Clock, Filter,
  Play, Plus, RefreshCw, Settings2, Trash2, UserCheck, XCircle
} from 'lucide-react';
import { apiClient } from '@/lib/api-client';
import { toast } from 'sonner';

interface Escalation {
  id: number;
  domaine: string;
  entite_type: string;
  entite_id: number;
  niveau: number;
  role_cible: string;
  motif: string | null;
  statut: string;
  deadline_at: string | null;
  assigne_a: number | null;
  notifie_le: string | null;
  resolved_at: string | null;
  created_at: string | null;
}

interface Policy {
  id: number;
  domaine: string;
  libelle: string | null;
  description: string | null;
  paliers: { role: string; delai_heures: number }[];
  severite_min: string;
  actif: boolean;
}

interface Resume {
  ouvertes: number;
  par_domaine: Record<string, number>;
}

const STATUTS = ['ouverte', 'prise_en_charge', 'resolue', 'annulee'];
const DOMAINES = ['support_ticket', 'ordre_maintenance', 'conge', 'accident_travail'];
const SEVERITES = ['basse', 'normale', 'haute', 'critique'];

function statutBadge(statut: string) {
  const styles: Record<string, string> = {
    ouverte: 'bg-red-100 text-red-700',
    prise_en_charge: 'bg-amber-100 text-amber-700',
    resolue: 'bg-emerald-100 text-emerald-700',
    annulee: 'bg-gray-100 text-gray-500',
  };
  return styles[statut] || 'bg-gray-100 text-gray-600';
}

export default function EscaladesPage() {
  const [tab, setTab] = useState<'dossiers' | 'policies'>('dossiers');
  const [escalations, setEscalations] = useState<Escalation[]>([]);
  const [resume, setResume] = useState<Resume>({ ouvertes: 0, par_domaine: {} });
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statutFilter, setStatutFilter] = useState('ouverte');
  const [domaineFilter, setDomaineFilter] = useState('');
  const [actionId, setActionId] = useState<number | null>(null);
  const [scanning, setScanning] = useState(false);
  const [showPolicyForm, setShowPolicyForm] = useState(false);

  // Formulaire policy
  const [form, setForm] = useState({
    domaine: 'support_ticket', libelle: '', severite_min: 'normale',
    paliers: [{ role: 'ADMIN', delai_heures: 24 }],
  });

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [escRes, resRes, polRes] = await Promise.allSettled([
        apiClient.get('/api/v1/escalades', {
          params: {
            statut: statutFilter || undefined,
            domaine: domaineFilter || undefined,
            limit: 200,
          },
        }),
        apiClient.get('/api/v1/escalades/resume'),
        apiClient.get('/api/v1/escalades/policies'),
      ]);
      if (escRes.status === 'fulfilled') setEscalations(escRes.value.data || []);
      if (resRes.status === 'fulfilled') setResume(resRes.value.data || { ouvertes: 0, par_domaine: {} });
      if (polRes.status === 'fulfilled') setPolicies(polRes.value.data || []);
    } catch (e) {
      setError('Impossible de charger les escalades');
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [statutFilter, domaineFilter]);

  useEffect(() => { fetchAll(); }, [fetchAll]);

  const prendreEnCharge = async (id: number) => {
    setActionId(id);
    try {
      await apiClient.post(`/api/v1/escalades/${id}/prendre-en-charge`, {});
      await fetchAll();
    } catch (e: any) { toast.error(e?.response?.data?.detail || 'Action impossible.'); }
    finally { setActionId(null); }
  };

  const resoudre = async (id: number) => {
    setActionId(id);
    try {
      await apiClient.post(`/api/v1/escalades/${id}/resoudre`, {});
      await fetchAll();
    } catch (e: any) { toast.error(e?.response?.data?.detail || 'Action impossible.'); }
    finally { setActionId(null); }
  };

  const lancerScan = async () => {
    setScanning(true);
    try {
      await apiClient.post('/api/v1/escalades/scan');
      await fetchAll();
    } catch (e: any) { toast.error(e?.response?.data?.detail || 'Action impossible.'); }
    finally { setScanning(false); }
  };

  const installerDefaults = async () => {
    try {
      await apiClient.post('/api/v1/escalades/policies/defaults');
      await fetchAll();
    } catch (e: any) { toast.error(e?.response?.data?.detail || 'Action impossible.'); }
  };

  const supprimerPolicy = async (id: number) => {
    if (!confirm('Supprimer definitivement cette policy d\'escalade ?')) return;
    try {
      await apiClient.delete(`/api/v1/escalades/policies/${id}`);
      await fetchAll();
    } catch (e: any) { toast.error(e?.response?.data?.detail || 'Action impossible.'); }
  };

  const creerPolicy = async () => {
    try {
      await apiClient.post('/api/v1/escalades/policies', {
        domaine: form.domaine,
        libelle: form.libelle || null,
        paliers: form.paliers.filter(p => p.role && p.delai_heures > 0),
        severite_min: form.severite_min,
        actif: true,
      });
      setShowPolicyForm(false);
      setForm({ domaine: 'support_ticket', libelle: '', severite_min: 'normale', paliers: [{ role: 'ADMIN', delai_heures: 24 }] });
      await fetchAll();
    } catch (e: any) { toast.error(e?.response?.data?.detail || 'Action impossible.'); }
  };

  const setPalier = (i: number, field: 'role' | 'delai_heures', value: string | number) => {
    const paliers = [...form.paliers];
    paliers[i] = { ...paliers[i], [field]: value };
    setForm({ ...form, paliers });
  };

  return (
    <div className="p-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <ArrowUpCircle className="w-7 h-7 text-red-500" />
            Escalades
          </h1>
          <p className="text-sm text-gray-500 mt-1">
            Actions en retard escaladées automatiquement par domaine et niveau
          </p>
        </div>
        <div className="flex gap-2">
          <button onClick={fetchAll}
            className="p-2 rounded-lg border hover:bg-gray-50" title="Rafraîchir">
            <RefreshCw className="w-4 h-4" />
          </button>
          <button onClick={lancerScan} disabled={scanning}
            className="flex items-center gap-2 px-3 py-2 rounded-lg bg-indigo-600 text-white text-sm disabled:opacity-50">
            <Play className="w-4 h-4" /> {scanning ? 'Scan…' : 'Scan immédiat'}
          </button>
        </div>
      </div>

      {/* Compteurs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="rounded-xl border p-4 bg-red-50">
          <div className="text-3xl font-bold text-red-600">{resume.ouvertes}</div>
          <div className="text-xs text-red-700 mt-1">Escalades ouvertes</div>
        </div>
        {DOMAINES.map(d => (
          <div key={d} className="rounded-xl border p-4">
            <div className="text-2xl font-bold">{resume.par_domaine[d] || 0}</div>
            <div className="text-xs text-gray-500 mt-1 capitalize">{d.replace(/_/g, ' ')}</div>
          </div>
        ))}
      </div>

      {/* Onglets */}
      <div className="flex gap-2 border-b">
        {(['dossiers', 'policies'] as const).map(t => (
          <button key={t}
            onClick={() => setTab(t)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${
              tab === t ? 'border-indigo-600 text-indigo-600' : 'border-transparent text-gray-500'
            }`}>
            {t === 'dossiers' ? 'Dossiers' : 'Politiques d\'escalade'}
          </button>
        ))}
      </div>

      {tab === 'dossiers' && (
        <div className="space-y-4">
          <div className="flex gap-3 items-center">
            <Filter className="w-4 h-4 text-gray-400" />
            <select value={statutFilter} onChange={e => setStatutFilter(e.target.value)}
              className="border rounded-lg px-3 py-1.5 text-sm">
              <option value="">Tous statuts</option>
              {STATUTS.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
            <select value={domaineFilter} onChange={e => setDomaineFilter(e.target.value)}
              className="border rounded-lg px-3 py-1.5 text-sm">
              <option value="">Tous domaines</option>
              {DOMAINES.map(d => <option key={d} value={d}>{d.replace(/_/g, ' ')}</option>)}
            </select>
          </div>

          {loading ? (
            <div className="text-center py-12 text-gray-400">Chargement…</div>
          ) : error ? (
            <div className="text-center py-12 text-red-500">{error}</div>
          ) : escalations.length === 0 ? (
            <div className="text-center py-12 text-gray-400">
              <CheckCircle2 className="w-10 h-10 mx-auto mb-2 text-emerald-400" />
              Aucune escalade - tout est sous contrôle
            </div>
          ) : (
            <div className="space-y-3">
              {escalations.map(e => (
                <div key={e.id} className="rounded-xl border p-4 flex items-start justify-between gap-4">
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold capitalize">{e.domaine.replace(/_/g, ' ')}</span>
                      <span className="text-xs px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700">
                        niveau {e.niveau}
                      </span>
                      <span className={`text-xs px-2 py-0.5 rounded-full ${statutBadge(e.statut)}`}>
                        {e.statut.replace(/_/g, ' ')}
                      </span>
                      <span className="text-xs text-gray-500">
                        › {e.role_cible}
                      </span>
                    </div>
                    <div className="text-sm text-gray-600 mt-1">
                      {e.entite_type} #{e.entite_id}
                      {e.motif && <span className="text-gray-400"> - {e.motif}</span>}
                    </div>
                    <div className="text-xs text-gray-400 mt-1 flex items-center gap-3">
                      <span className="flex items-center gap-1"><Clock className="w-3 h-3" />
                        créé {e.created_at ? new Date(e.created_at).toLocaleString('fr-FR') : '-'}
                      </span>
                      {e.deadline_at && (
                        <span className="flex items-center gap-1">
                          <AlertTriangle className="w-3 h-3" />
                          échéance {new Date(e.deadline_at).toLocaleString('fr-FR')}
                        </span>
                      )}
                    </div>
                  </div>
                  {e.statut !== 'resolue' && e.statut !== 'annulee' && (
                    <div className="flex gap-2 shrink-0">
                      {e.statut === 'ouverte' && (
                        <button onClick={() => prendreEnCharge(e.id)} disabled={actionId === e.id}
                          className="flex items-center gap-1 px-3 py-1.5 text-xs rounded-lg bg-amber-100 text-amber-700 hover:bg-amber-200 disabled:opacity-50">
                          <UserCheck className="w-3.5 h-3.5" /> Prendre en charge
                        </button>
                      )}
                      <button onClick={() => resoudre(e.id)} disabled={actionId === e.id}
                        className="flex items-center gap-1 px-3 py-1.5 text-xs rounded-lg bg-emerald-100 text-emerald-700 hover:bg-emerald-200 disabled:opacity-50">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Résoudre
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'policies' && (
        <div className="space-y-4">
          <div className="flex gap-2">
            <button onClick={() => setShowPolicyForm(!showPolicyForm)}
              className="flex items-center gap-2 px-3 py-2 rounded-lg bg-indigo-600 text-white text-sm">
              <Plus className="w-4 h-4" /> Nouvelle politique
            </button>
            <button onClick={installerDefaults}
              className="flex items-center gap-2 px-3 py-2 rounded-lg border text-sm hover:bg-gray-50">
              <Settings2 className="w-4 h-4" /> Installer les politiques par défaut
            </button>
          </div>

          {showPolicyForm && (
            <div className="rounded-xl border p-4 space-y-3 bg-gray-50">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <select value={form.domaine}
                  onChange={e => setForm({ ...form, domaine: e.target.value })}
                  className="border rounded-lg px-3 py-2 text-sm">
                  {DOMAINES.map(d => <option key={d} value={d}>{d.replace(/_/g, ' ')}</option>)}
                </select>
                <input value={form.libelle} placeholder="Libellé (optionnel)"
                  onChange={e => setForm({ ...form, libelle: e.target.value })}
                  className="border rounded-lg px-3 py-2 text-sm" />
                <select value={form.severite_min}
                  onChange={e => setForm({ ...form, severite_min: e.target.value })}
                  className="border rounded-lg px-3 py-2 text-sm">
                  {SEVERITES.map(s => <option key={s} value={s}>Sévérité min : {s}</option>)}
                </select>
              </div>
              <div className="space-y-2">
                <div className="text-xs font-semibold text-gray-500 uppercase">Paliers (rôle › délai cumulé en heures)</div>
                {form.paliers.map((p, i) => (
                  <div key={i} className="flex gap-2 items-center">
                    <input value={p.role} placeholder="Rôle cible (ex. CHEF_MAGASIN)"
                      onChange={e => setPalier(i, 'role', e.target.value)}
                      className="border rounded-lg px-3 py-1.5 text-sm flex-1" />
                    <input type="number" min={0.5} step={0.5} value={p.delai_heures}
                      onChange={e => setPalier(i, 'delai_heures', parseFloat(e.target.value) || 0)}
                      className="border rounded-lg px-3 py-1.5 text-sm w-32" />
                    <span className="text-xs text-gray-400">h</span>
                    {form.paliers.length > 1 && (
                      <button onClick={() => setForm({ ...form, paliers: form.paliers.filter((_, j) => j !== i) })}
                        className="text-red-400 hover:text-red-600"><XCircle className="w-4 h-4" /></button>
                    )}
                  </div>
                ))}
                <button onClick={() => setForm({ ...form, paliers: [...form.paliers, { role: '', delai_heures: 48 }] })}
                  className="text-xs text-indigo-600 hover:underline">+ Ajouter un palier</button>
              </div>
              <button onClick={creerPolicy}
                className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm">Créer la politique</button>
            </div>
          )}

          {policies.length === 0 ? (
            <div className="text-center py-12 text-gray-400">Aucune politique installée</div>
          ) : (
            <div className="space-y-3">
              {policies.map(p => (
                <div key={p.id} className="rounded-xl border p-4">
                  <div className="flex items-center justify-between">
                    <div>
                      <span className="font-semibold capitalize">{p.domaine.replace(/_/g, ' ')}</span>
                      {p.libelle && <span className="text-gray-500 ml-2">- {p.libelle}</span>}
                      <span className="ml-2 text-xs px-2 py-0.5 rounded-full bg-gray-100">
                        sévérité ≥ {p.severite_min}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`text-xs px-2 py-0.5 rounded-full ${p.actif ? 'bg-emerald-100 text-emerald-700' : 'bg-gray-100 text-gray-500'}`}>
                        {p.actif ? 'active' : 'inactive'}
                      </span>
                      <button onClick={() => supprimerPolicy(p.id)}
                        className="text-red-400 hover:text-red-600" title="Supprimer">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {p.paliers.map((pal, i) => (
                      <span key={i} className="text-xs bg-indigo-50 text-indigo-700 px-2 py-1 rounded-lg">
                        N{i + 1} : {pal.role} après {pal.delai_heures}h
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
