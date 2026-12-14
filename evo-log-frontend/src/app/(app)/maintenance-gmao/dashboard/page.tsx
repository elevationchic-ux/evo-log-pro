'use client';

import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useRouter } from 'next/navigation';
import {
  Wrench, AlertTriangle, CheckCircle2, Clock, BarChart3,
  Truck, Zap, Calendar, Plus, Eye, Activity, TrendingDown,
  Shield, RefreshCw, FileText, Settings
} from 'lucide-react';
import { toast } from 'sonner';
import { apiClient } from '@/lib/api-client';

// Tableau de bord GMAO - 100% données réelles :
//   flotte      <- GET /api/v1/parc/vehicules
//   OT          <- GET /api/v1/maintenance
//   MTBF/MTTR   <- GET /api/v1/maintenance-gmao-avance/analytics/mtbf-mttr/{id}
//   TCO partiel<- GET /api/v1/maintenance-gmao-avance/analytics/tco/{id}
// Aucune disponibilité/prochaine échéance n'est inventée : les champs non
// mesurables en base sont absents ou affichés « - ».

interface Vehicule {
  id: number;
  immatriculation: string;
  marque?: string | null;
  modele?: string | null;
  type_vehicule?: string | null;
  statut?: string | null;
  kilometrage?: number | null;
}

interface Ordre {
  id: number;
  ordre_id?: string;
  vehicule_id?: number | null;
  vehicule?: string | null;
  type_maintenance?: string | null;
  statut?: string | null;
  priorite?: string | null;
  description?: string | null;
  pieces?: string | null;
  technicien?: string | null;
  date_debut?: string | null;
  date_fin?: string | null;
  kilometrage?: number | null;
  cout_estime_xaf?: number | null;
}

interface MtbfData {
  pannes_enregistrees?: number;
  mtbf_jours?: number | null;
  mtbf_heures?: number | null;
  mttr_heures?: number | null;
  disponibilite_pct?: number | null;
  disponibilite_methode?: string;
  erreur?: string;
}

interface TcoData {
  couts?: {
    maintenance_cumule_xaf?: number | null;
    amortissement_mensuel_xaf?: number | null;
    carburant?: number | null;
    pneumatiques?: number | null;
    assurance_et_taxes?: number | null;
  };
  total_connu_mensuel_xaf?: number;
  note?: string;
  erreur?: string;
}

const norm = (s?: string | null) => (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');

const statutVehicle = (s?: string | null): string => {
  const v = norm(s);
  if (v === 'disponible') return 'DISPONIBLE';
  if (v === 'en_usage' || v === 'en usage') return 'EN USAGE';
  if (v === 'en_maintenance' || v === 'en maintenance') return 'EN MAINTENANCE';
  if (v === 'hors_service' || v === 'hors service') return 'HORS SERVICE';
  if (v === 'reserve') return 'RÉSERVÉ';
  return (s || 'INCONNU').toUpperCase();
};

const statutOrdre = (s?: string | null): string => {
  const v = norm(s);
  if (v === 'termine' || v === 'terminee') return 'TERMINÉ';
  if (v === 'en_cours' || v === 'en cours') return 'EN COURS';
  if (v === 'attente_pieces' || v === 'attente pieces') return 'ATTENTE PIÈCES';
  if (v === 'annule' || v === 'annulee') return 'ANNULÉ';
  return 'PLANIFIÉ';
};

const statutColors: Record<string, string> = {
  'DISPONIBLE': 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
  'EN USAGE': 'bg-blue-500/10 text-blue-400 border-blue-500/30',
  'EN MAINTENANCE': 'bg-amber-500/10 text-amber-400 border-amber-500/30',
  'HORS SERVICE': 'bg-red-500/10 text-red-400 border-red-500/30',
  'RÉSERVÉ': 'bg-slate-500/10 text-slate-400 border-slate-500/30',
  'PLANIFIÉ': 'bg-blue-500/10 text-blue-400 border-blue-500/30',
  'EN COURS': 'bg-purple-500/10 text-purple-400 border-purple-500/30',
  'ATTENTE PIÈCES': 'bg-amber-500/10 text-amber-400 border-amber-500/30',
  'TERMINÉ': 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30',
  'ANNULÉ': 'bg-red-500/10 text-red-400 border-red-500/30',
};

const fmtXaf = (v?: number | null) =>
  v == null ? 'N/A' : `${Number(v).toLocaleString('fr-FR')} XAF`;

const fmtDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleDateString('fr-FR') : 'N/A';

export default function MaintenanceGMAODashboardPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [selectedEngin, setSelectedEngin] = useState<number | null>(null);
  const [tab, setTab] = useState<'dashboard' | 'preventive' | 'corrective'>('dashboard');

  const { data: vehicules = [], isLoading: loadingFleet } = useQuery<Vehicule[]>({
    queryKey: ['gmao-vehicules'],
    queryFn: async () => {
      const res = await apiClient.get('/api/v1/parc/vehicules', { params: { limit: 200 } });
      const d = res.data;
      return Array.isArray(d) ? d : (d?.items || []);
    },
  });

  const { data: ordres = [], isLoading: loadingOrdres } = useQuery<Ordre[]>({
    queryKey: ['gmao-ordres'],
    queryFn: async () => {
      const res = await apiClient.get('/api/v1/maintenance', { params: { limit: 200 } });
      const d = res.data;
      return Array.isArray(d) ? d : (d?.items || []);
    },
  });

 // KPIs flotte par véhicule : OT correctives ouvertes = alertes réelles.
  const openCorrectivesByVeh = new Map<number, Ordre[]>();
  const isOpen = (o: Ordre) => !['TERMINE', 'ANNULÉ'].includes(statutOrdre(o.statut));
  for (const o of ordres) {
    if (o.vehicule_id == null || !isOpen(o)) continue;
    const t = norm(o.type_maintenance);
    if (!t.includes('correct') && !t.includes('curatif') && !t.includes('panne')) continue;
    const arr = openCorrectivesByVeh.get(o.vehicule_id) || [];
    arr.push(o);
    openCorrectivesByVeh.set(o.vehicule_id, arr);
  }

  const fleet = vehicules.map(v => ({
    id: v.id,
    immat: v.immatriculation,
    model: [v.marque, v.modele, v.type_vehicule].filter(Boolean).join(' ') || 'N/A',
    statut: statutVehicle(v.statut),
    km: v.kilometrage ?? null,
    alertes: (openCorrectivesByVeh.get(v.id) || []).map(o =>
      `${o.ordre_id || `OT-${o.id}`}: ${o.description || o.type_maintenance || 'corrective'}`),
  }));

  const preventivePlans = ordres.filter(o => {
    const t = norm(o.type_maintenance);
    return t.includes('prev') && isOpen(o);
  });
  const correctiveOrders = ordres.filter(o => {
    const t = norm(o.type_maintenance);
    return (t.includes('correct') || t.includes('curatif') || t.includes('panne'));
  });

 // KPIs globaux réels
  const globalKpis = [
    { label: 'Véhicules suivis', value: String(fleet.length), icon: Truck, color: 'text-emerald-400', bg: 'bg-emerald-500/10 border-emerald-500/20' },
    { label: 'En maintenance', value: String(fleet.filter(f => f.statut === 'EN MAINTENANCE').length), icon: Wrench, color: 'text-amber-400', bg: 'bg-amber-500/10 border-amber-500/20' },
    { label: 'OT correctifs ouverts', value: String(correctiveOrders.filter(isOpen).length), icon: AlertTriangle, color: 'text-red-400', bg: 'bg-red-500/10 border-red-500/20' },
    { label: 'PM planifiés', value: String(preventivePlans.length), icon: Calendar, color: 'text-blue-400', bg: 'bg-blue-500/10 border-blue-500/20' },
  ];

  const selected = fleet.find(f => f.id === selectedEngin) || null;

 // Fiabilité du véhicule sélectionné (endpoint réel MTBF/MTTR + TCO partiel).
  const { data: mtbf } = useQuery<MtbfData>({
    queryKey: ['gmao-mtbf', selectedEngin],
    enabled: selectedEngin != null,
    queryFn: async () => {
      const res = await apiClient.get(`/api/v1/maintenance-gmao-avance/analytics/mtbf-mttr/${selectedEngin}`, { params: { periode_mois: 12 } });
      return res.data;
    },
  });
  const { data: tco } = useQuery<TcoData>({
    queryKey: ['gmao-tco', selectedEngin],
    enabled: selectedEngin != null,
    queryFn: async () => {
      const res = await apiClient.get(`/api/v1/maintenance-gmao-avance/analytics/tco/${selectedEngin}`);
      return res.data;
    },
  });

 // Prochaine échéance réelle : OT planifié le plus proche (toute nature).
  const prochainOt = ordres
    .filter(o => o.vehicule_id === selectedEngin && isOpen(o) && o.date_debut)
    .sort((a, b) => String(a.date_debut).localeCompare(String(b.date_debut)))[0];

 // Clôture réelle d'un OT via PUT /api/v1/maintenance/{id}.
  const cloturerMutation = useMutation({
    mutationFn: async (id: number) => {
      await apiClient.put(`/api/v1/maintenance/${id}`, { statut: 'termine' });
    },
    onSuccess: () => {
      toast.success('Ordre de travail clôturé.');
      queryClient.invalidateQueries({ queryKey: ['gmao-ordres'] });
    },
    onError: () => toast.error("La clôture de l'ordre de travail a échoué."),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-black text-white flex items-center gap-2">
            <Wrench className="w-6 h-6 text-amber-400" /> Maintenance GMAO  Parc Véhicules & Engins
          </h1>
          <p className="text-xs text-slate-400 mt-0.5">Préventive planifiée · Corrective OT · MTBF/MTTR · TCO · Certification MINTT/MINTP</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => router.push('/maintenance')} className="px-4 py-2.5 bg-slate-800 border border-slate-700 text-slate-200 font-bold text-xs rounded-xl flex items-center gap-2">
            <Plus className="w-4 h-4" /> Ordre de Travail
          </button>
          <button onClick={() => router.push('/maintenance-gmao/planification')} className="px-4 py-2.5 bg-gradient-to-r from-amber-500 to-yellow-400 text-slate-950 font-black text-xs rounded-xl flex items-center gap-2 shadow-lg">
            <Calendar className="w-4 h-4" /> Planifier PM
          </button>
        </div>
      </div>

      {/* Global KPIs */}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-3">
        {globalKpis.map((kpi, i) => {
          const Icon = kpi.icon;
          return (
            <div key={i} className={`${kpi.bg} border rounded-2xl p-4`}>
              <div className="flex items-center gap-2 mb-2">
                <Icon className={`w-4 h-4 ${kpi.color}`} />
                <span className="text-xs text-slate-400 truncate">{kpi.label}</span>
              </div>
              <div className={`text-2xl font-black font-mono ${kpi.color}`}>{kpi.value}</div>
            </div>
          );
        })}
      </div>

      {/* Tabs */}
      <div className="flex gap-2">
        {[
          { id: 'dashboard', label: 'État de la Flotte' },
          { id: 'preventive', label: 'Plans Maintenance' },
          { id: 'corrective', label: 'Ordres de Travail' },
        ].map(t => (
          <button key={t.id} onClick={() => setTab(t.id as any)} className={`px-4 py-2 rounded-xl text-xs font-bold transition-all ${tab === t.id ? 'bg-amber-500/10 text-amber-300 border border-amber-500/30' : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-slate-200'}`}>
            {t.label}
          </button>
        ))}
      </div>

      {/* Fleet Tab */}
      {tab === 'dashboard' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* List */}
          <div className="space-y-2">
            {loadingFleet && <div className="text-xs text-slate-500 p-4">Chargement de la flotte…</div>}
            {!loadingFleet && fleet.length === 0 && (
              <div className="text-xs text-slate-500 p-4 bg-slate-900/60 border border-slate-800 rounded-2xl">
                Aucun véhicule au parc.
              </div>
            )}
            {fleet.map(v => (
              <button key={v.id} onClick={() => setSelectedEngin(v.id)} className={`w-full text-left p-4 rounded-2xl border transition-all ${selectedEngin === v.id ? 'bg-amber-500/10 border-amber-500/40' : 'bg-slate-900/80 border-slate-800 hover:border-slate-700'}`}>
                <div className="flex items-center gap-2 mb-1">
                  <span className="text-xs font-black text-white font-mono">{v.immat}</span>
                  <span className={`text-[11px] font-bold px-1.5 py-0.5 rounded border ${statutColors[v.statut] || statutColors['DISPONIBLE']}`}>{v.statut}</span>
                </div>
                <div className="text-[11px] text-slate-400">{v.model}</div>
                {v.km != null && <div className="text-[11px] font-mono text-slate-500 mt-0.5">{v.km.toLocaleString('fr-FR')} km</div>}
                {v.alertes.length > 0 && (
                  <div className="mt-1 flex items-center gap-1 text-[11px] text-amber-400">
                    <AlertTriangle className="w-3 h-3" /> {v.alertes.length} OT correctif{v.alertes.length > 1 ? 's' : ''} ouvert{v.alertes.length > 1 ? 's' : ''}
                  </div>
                )}
              </button>
            ))}
          </div>

          {/* Detail */}
          <div className="lg:col-span-2">
            {selected ? (
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 sm:p-6 shadow-xl space-y-5">
                <div className="flex items-center justify-between">
                  <div>
                    <h2 className="text-lg font-black text-white font-mono">{selected.immat}</h2>
                    <p className="text-xs text-slate-400">{selected.model}</p>
                  </div>
                  <span className={`text-[11px] font-bold px-3 py-1 rounded-full border ${statutColors[selected.statut] || statutColors['DISPONIBLE']}`}>{selected.statut}</span>
                </div>

                {/* KPIs réels : MTBF/MTTR backend + TCO partiel */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {[
                    { label: 'Km Total', value: selected.km != null ? selected.km.toLocaleString('fr-FR') + ' km' : 'N/A', icon: Activity },
                    { label: 'MTBF', value: mtbf?.mtbf_heures != null ? `${mtbf.mtbf_heures} h` : 'N/A', icon: Shield },
                    { label: 'MTTR', value: mtbf?.mttr_heures != null ? `${mtbf.mttr_heures} h` : 'N/A', icon: Wrench },
                    { label: 'Disponibilité', value: mtbf?.disponibilite_pct != null ? `${mtbf.disponibilite_pct}%` : 'N/A', icon: CheckCircle2 },
                  ].map((m, i) => {
                    const Icon = m.icon;
                    return (
                      <div key={i} className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-center">
                        <Icon className="w-4 h-4 text-amber-400 mx-auto mb-1" />
                        <div className="text-sm font-black text-white font-mono">{m.value}</div>
                        <div className="text-[11px] text-slate-500">{m.label}</div>
                      </div>
                    );
                  })}
                </div>
                {mtbf?.disponibilite_methode && (
                  <p className="text-[11px] text-slate-500">{mtbf.disponibilite_methode}</p>
                )}

                {/* Alertes = OT correctives réellement ouvertes */}
                {selected.alertes.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-bold text-slate-300 uppercase">Alertes Maintenance</div>
                    {selected.alertes.map((alert: string, i: number) => (
                      <div key={i} className="flex items-center gap-2 p-3 bg-amber-500/5 border border-amber-500/20 rounded-xl text-xs text-amber-300">
                        <AlertTriangle className="w-4 h-4 shrink-0" /> {alert}
                      </div>
                    ))}
                  </div>
                )}

                {/* Échéances réelles */}
                <div className="p-4 bg-blue-500/5 border border-blue-500/20 rounded-xl space-y-1">
                  <div className="text-xs font-bold text-blue-300 mb-1">Prochaines Échéances</div>
                  {prochainOt ? (
                    <div className="text-[11px] text-slate-300">
                      Prochain OT : <strong className="font-mono text-amber-300">{prochainOt.ordre_id || `OT-${prochainOt.id}`}</strong> le {fmtDate(prochainOt.date_debut)} ({prochainOt.type_maintenance || 'maintenance'})
                    </div>
                  ) : (
                    <div className="text-[11px] text-slate-400">Aucun OT planifié pour ce véhicule.</div>
                  )}
                  <div className="text-[11px] text-slate-300 mt-0.5">
                    Maintenance cumulée : <strong className="font-mono text-amber-300">{fmtXaf(tco?.couts?.maintenance_cumule_xaf)}</strong>
                  </div>
                  {tco?.note && <div className="text-[11px] text-slate-500 mt-1">{tco.note}</div>}
                </div>
              </div>
            ) : (
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl flex items-center justify-center h-full">
                <div className="text-center text-slate-500 py-12">
                  <Wrench className="w-10 h-10 mx-auto mb-3 opacity-30" />
                  <p className="text-sm">Sélectionnez un engin</p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Preventive Plans */}
      {tab === 'preventive' && (
        <div className="space-y-3">
          {loadingOrdres && <div className="text-xs text-slate-500 p-4">Chargement…</div>}
          {!loadingOrdres && preventivePlans.length === 0 && (
            <div className="text-xs text-slate-500 p-6 bg-slate-900/60 border border-slate-800 rounded-2xl text-center">
              Aucun plan de maintenance préventive ouvert.
            </div>
          )}
          {preventivePlans.map((pm) => (
            <div key={pm.id} className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-xs font-black text-amber-300">{pm.ordre_id || `OT-${pm.id}`}</span>
                    <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${statutColors[statutOrdre(pm.statut)] || statutColors['PLANIFIÉ']}`}>{statutOrdre(pm.statut)}</span>
                  </div>
                  <div className="text-sm font-bold text-white">{pm.description || pm.type_maintenance || 'Maintenance préventive'}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    Véhicule : <strong className="text-slate-200">{pm.vehicule || `#${pm.vehicule_id}`}</strong> · Planifié : {fmtDate(pm.date_debut)}{pm.kilometrage ? ` · à ${pm.kilometrage.toLocaleString('fr-FR')} km` : ''}{pm.technicien ? ` · Tech : ${pm.technicien}` : ''}
                  </div>
                  {pm.pieces && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {String(pm.pieces).split(',').map((p, i) => (
                        <span key={i} className="text-[11px] font-mono bg-slate-800 border border-slate-700 text-slate-400 px-2 py-0.5 rounded">{p.trim()}</span>
                      ))}
                    </div>
                  )}
                </div>
                <button
                  onClick={() => cloturerMutation.mutate(pm.id)}
                  disabled={cloturerMutation.isPending}
                  className="px-4 py-2 bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 font-bold text-xs rounded-xl hover:bg-emerald-500/20 shrink-0 disabled:opacity-50"
                >
                  Clôturer PM
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Corrective OTs */}
      {tab === 'corrective' && (
        <div className="space-y-3">
          {loadingOrdres && <div className="text-xs text-slate-500 p-4">Chargement…</div>}
          {!loadingOrdres && correctiveOrders.length === 0 && (
            <div className="text-xs text-slate-500 p-6 bg-slate-900/60 border border-slate-800 rounded-2xl text-center">
              Aucun ordre de travail correctif.
            </div>
          )}
          {correctiveOrders.map((ot) => (
            <div key={ot.id} className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 shadow">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div>
                  <div className="flex items-center gap-2 mb-1">
                    <span className="font-mono text-xs font-black text-amber-300">{ot.ordre_id || `OT-${ot.id}`}</span>
                    <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${statutColors[statutOrdre(ot.statut)] || statutColors['PLANIFIÉ']}`}>{statutOrdre(ot.statut)}</span>
                  </div>
                  <div className="text-sm font-bold text-white">{ot.description || ot.type_maintenance || 'Intervention corrective'}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">
                    Véhicule : <strong className="text-slate-200">{ot.vehicule || `#${ot.vehicule_id}`}</strong> · Début : {fmtDate(ot.date_debut)}{ot.technicien ? ` · Tech : ${ot.technicien}` : ''}{ot.cout_estime_xaf != null ? ` · ${fmtXaf(ot.cout_estime_xaf)}` : ''}
                  </div>
                  {ot.pieces && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {String(ot.pieces).split(',').map((p, i) => (
                        <span key={i} className="text-[11px] font-mono bg-red-500/5 border border-red-500/20 text-red-400 px-2 py-0.5 rounded">{p.trim()}</span>
                      ))}
                    </div>
                  )}
                </div>
                {isOpen(ot) && (
                  <button
                    onClick={() => cloturerMutation.mutate(ot.id)}
                    disabled={cloturerMutation.isPending}
                    className="px-4 py-2 bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 font-bold text-xs rounded-xl hover:bg-emerald-500/20 shrink-0 disabled:opacity-50"
                  >
                    Clôturer OT
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
