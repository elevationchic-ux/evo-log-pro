'use client';

import React, { useEffect, useState, useMemo } from 'react';
import { transportAPI, apiClient, tiersAPI } from '@/lib/api-client';
import { Mission } from '@/types';
import { ModuleLayout } from '@/components/layout/ModuleLayout';
import { Truck, MapPin, Calendar, Package, Search, Filter, FilterX } from 'lucide-react';
import { CardSkeletonLoader } from '@/components/ui/Loaders';
import { toast } from 'sonner';

export default function MissionsPage() {
  const [missions, setMissions] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

 // Filters State
  const [searchTerm, setSearchTerm] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dateFilter, setDateFilter] = useState('');

 // Création réelle via POST /api/v1/transport/missions (MissionCreate).
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [camions, setCamions] = useState<any[]>([]);
  const [chauffeurs, setChauffeurs] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [form, setForm] = useState({
    reference: '', type_mission: '', point_depart: '', point_arrivee: '',
    date_debut_prevue: '', date_fin_prevue: '', distance_km: '',
    cout_estime: '', numero_bl: '', camion_id: '', conducteur_id: '',
    client_id: '', notes: '',
  });

  const setF = (k: string, v: string) => setForm(f => ({ ...f, [k]: v }));

  useEffect(() => {
    loadMissions();
  }, []);

  useEffect(() => {
    if (!isCreateOpen) return;
    transportAPI.getCamions({ limit: 200 }).then(r => {
      const d = r.data; setCamions(Array.isArray(d) ? d : (d?.items || []));
    }).catch(() => setCamions([]));
    transportAPI.getChauffeurs({ limit: 200 }).then(r => {
      const d = r.data; setChauffeurs(Array.isArray(d) ? d : (d?.items || []));
    }).catch(() => setChauffeurs([]));
    tiersAPI.getClients({ limit: 200 }).then(r => {
      const d = r.data; setClients(Array.isArray(d) ? d : (d?.items || []));
    }).catch(() => setClients([]));
  }, [isCreateOpen]);

  const submitMission = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.reference.trim()) return;
    setIsSubmitting(true);
    try {
      const payload: Record<string, unknown> = {
        reference: form.reference.trim(),
        type_mission: form.type_mission || null,
        point_depart: form.point_depart || null,
        point_arrivee: form.point_arrivee || null,
        date_debut_prevue: form.date_debut_prevue || null,
        date_fin_prevue: form.date_fin_prevue || null,
        distance_km: form.distance_km ? parseFloat(form.distance_km) : null,
        cout_estime: form.cout_estime ? parseFloat(form.cout_estime) : null,
        numero_bl: form.numero_bl || null,
        camion_id: form.camion_id ? parseInt(form.camion_id) : null,
        conducteur_id: form.conducteur_id ? parseInt(form.conducteur_id) : null,
        client_id: form.client_id ? parseInt(form.client_id) : null,
        notes: form.notes || null,
      };
      await apiClient.post('/api/v1/transport/missions', payload);
      setIsCreateOpen(false);
      setForm({ reference: '', type_mission: '', point_depart: '', point_arrivee: '', date_debut_prevue: '', date_fin_prevue: '', distance_km: '', cout_estime: '', numero_bl: '', camion_id: '', conducteur_id: '', client_id: '', notes: '' });
      await loadMissions();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "La mission n'a pas pu être créée.");
    } finally {
      setIsSubmitting(false);
    }
  };

  const loadMissions = async () => {
    try {
      const response = await transportAPI.getMissions();
      const d = response.data;
      const list = Array.isArray(d) ? d : (d?.items || (Array.isArray(response) ? response : []));
      setMissions(list);
    } catch (error) {
      console.error('Error loading missions:', error);
      setMissions([]);
    } finally {
      setLoading(false);
    }
  };

  const getStatutColor = (statut: string) => {
 // Valeurs reelles de MissionStatus (minuscules) - l'ancien switch testait
 // BROUILLON/EN_ROUTE/FACTUREE qui n'existent pas : chaque ligne tombait
 // dans le fallback gris.
    switch ((statut || '').toLowerCase()) {
      case 'planifiee': return 'bg-blue-500/20 text-blue-300';
      case 'en_cours': return 'bg-amber-500/20 text-amber-300';
      case 'terminee': return 'bg-emerald-500/20 text-emerald-300';
      case 'annulee': return 'bg-rose-500/20 text-rose-300';
      case 'en_retard': return 'bg-red-500/20 text-red-300';
      default: return 'bg-slate-700 text-slate-300';
    }
  };

 // Advanced Filtering Logic safely
  const filteredMissions = useMemo(() => {
    const safeList = Array.isArray(missions) ? missions : [];
    return safeList.filter(m => {
 // Search
      const searchStr = `${m.reference} ${m.origine} ${m.destination} ${m.nature_fret}`.toLowerCase();
      if (searchTerm && !searchStr.includes(searchTerm.toLowerCase())) return false;
      
 // Status
      if (statusFilter && m.statut !== statusFilter) return false;

 // Date
      if (dateFilter) {
        const mDate = new Date(m.date_creation || Date.now()).toISOString().split('T')[0];
        if (mDate !== dateFilter) return false;
      }

      return true;
    }).sort((a, b) => b.id - a.id);
  }, [missions, searchTerm, statusFilter, dateFilter]);

  const clearFilters = () => {
    setSearchTerm('');
    setStatusFilter('');
    setDateFilter('');
  };

  const activeFiltersCount = (searchTerm ? 1 : 0) + (statusFilter ? 1 : 0) + (dateFilter ? 1 : 0);

  return (
    <ModuleLayout module="transport">
      <div className="max-w-7xl mx-auto py-8 px-4 sm:px-6 lg:px-8 animate-in fade-in duration-500">
        
        {/* Header */}
        <div className="flex justify-between items-end mb-8">
          <div>
            <h1 className="text-3xl font-bold tracking-tight text-white flex items-center gap-3">
              <Package className="w-8 h-8 text-blue-400" />
              Missions de Transport
            </h1>
            <p className="text-sm text-slate-400 mt-2">Suivi global, historique et recherche avancée des ordres de transport.</p>
          </div>
          <button onClick={() => setIsCreateOpen(true)} className="bg-blue-600 hover:bg-blue-700 text-white px-5 py-2.5 rounded-xl text-sm font-semibold flex items-center gap-2 shadow-sm transition-all">
            <span className="material-symbols-outlined text-[20px]">add</span>
            Nouvel Ordre
          </button>
        </div>

        {/* Filters Bar */}
        <div className="bg-slate-900 p-4 rounded-2xl shadow-sm border border-slate-700 mb-6 flex flex-col sm:flex-row gap-4 items-center">
          <div className="flex-1 w-full relative">
            <Search className="w-5 h-5 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input 
              type="text" 
              placeholder="Rechercher (Référence, Origine, Destination, Fret...)" 
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-700 bg-slate-800 text-white focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 text-sm outline-none"
            />
          </div>
          <div className="flex gap-4 w-full sm:w-auto">
            <select 
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-4 py-2.5 rounded-xl border border-slate-700 bg-slate-800 text-white focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 text-sm outline-none"
            >
              <option value="">Tous les statuts</option>
              <option value="planifiee">Planifiée</option>
              <option value="en_cours">En cours</option>
              <option value="en_retard">En retard</option>
              <option value="terminee">Terminée</option>
              <option value="annulee">Annulée</option>
            </select>
            <input 
              type="date"
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="px-4 py-2.5 rounded-xl border border-slate-700 bg-slate-800 text-white focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 text-sm outline-none"
            />
            {activeFiltersCount > 0 && (
              <button 
                onClick={clearFilters}
                className="px-4 py-2.5 rounded-xl bg-slate-700 text-slate-300 hover:bg-slate-600 text-sm font-bold flex items-center gap-2"
                title="Effacer les filtres"
              >
                <FilterX className="w-4 h-4" />
                <span className="hidden sm:inline">Effacer</span>
              </button>
            )}
          </div>
        </div>

        {/* Missions List */}
        <div className="bg-slate-900 rounded-2xl shadow-sm border border-slate-700 overflow-x-auto">
          <div className="p-4 bg-slate-800 border-b border-slate-700 flex justify-between items-center">
            <h3 className="font-bold text-slate-200 flex items-center gap-2">
              <Filter className="w-4 h-4 text-slate-400" />
              Résultats de recherche
            </h3>
            <span className="text-xs font-bold text-blue-400 bg-blue-500/20 px-2 py-1 rounded-full">{filteredMissions.length} Missions</span>
          </div>

          <table className="w-full text-left border-collapse">
            <thead className="bg-slate-900 border-b border-slate-700 text-xs uppercase font-bold text-slate-400">
              <tr>
                <th className="px-6 py-4">Référence</th>
                <th className="px-6 py-4">Trajet</th>
                <th className="px-6 py-4">Ressources</th>
                <th className="px-6 py-4">Fret</th>
                <th className="px-6 py-4">Statut</th>
                <th className="px-6 py-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {loading ? (
                <tr><td colSpan={5} className="px-6 py-12"><CardSkeletonLoader /></td></tr>
              ) : filteredMissions.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-6 py-16 text-center">
                    <Package className="w-12 h-12 text-slate-400 mx-auto mb-4" />
                    <p className="text-slate-400 font-medium text-lg">Aucune mission ne correspond à vos filtres.</p>
                  </td>
                </tr>
              ) : filteredMissions.map((mission) => (
                <tr key={mission.id} className="hover:bg-slate-800/50 transition-colors">
                  <td className="px-6 py-4">
                    <div className="font-black text-white">{mission.reference}</div>
                    <div className="text-xs font-bold text-slate-400 flex items-center gap-1 mt-1">
                      <Calendar className="w-3.5 h-3.5" />
                      {new Date(mission.date_creation || Date.now()).toLocaleDateString()}
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex flex-col gap-1.5 text-sm font-bold">
                      <div className="flex items-center gap-2 text-slate-300">
                        <MapPin className="w-4 h-4 text-emerald-400" /> {mission.origine}
                      </div>
                      <div className="flex items-center gap-2 text-slate-300">
                        <MapPin className="w-4 h-4 text-red-400" /> {mission.destination}
                      </div>
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex flex-col gap-1 text-sm font-bold">
                      <div className="flex items-center gap-1.5 text-slate-300">
                        <Truck className="w-4 h-4 text-slate-400" /> 
                        {mission.camion?.immatriculation || `Camion ID ${mission.camion_id}`}
                      </div>
                      <div className="text-xs text-slate-500 ml-5.5">
                        {mission.chauffeur?.nom ? `${mission.chauffeur.nom} ${mission.chauffeur.prenom}` : `Chauffeur ID ${mission.chauffeur_id}`}
                      </div>
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <div className="text-sm font-bold text-slate-200">{mission.type_mission || 'N/A'}</div>
                    <div className="text-xs font-medium text-slate-500 mt-1">
                      {mission.montant_fret != null ? `${Number(mission.montant_fret).toLocaleString('fr-FR')} XAF` : ''}
                      {mission.distance_km != null ? ` · ${mission.distance_km} km` : ''}
                      {!mission.montant_fret && !mission.distance_km ? 'N/A' : ''}
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <span className={`inline-flex items-center px-2.5 py-1 rounded-full text-xs font-bold ${getStatutColor(mission.statut)}`}>
                      {mission.statut.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-right">
                    <button 
                      onClick={() => window.open(`/transport/documents/bl/${mission.id}`, '_blank')}
                      className="px-3 py-1.5 bg-slate-700 hover:bg-slate-600 text-slate-300 text-xs font-bold rounded-lg transition-colors flex items-center gap-1.5 ml-auto"
                      title="Imprimer le Bon de Livraison"
                    >
                      <span className="material-symbols-outlined text-[16px]">print</span>
                      BL
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Modal création mission */}
        {isCreateOpen && (
          <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
            <form onSubmit={submitMission} className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-2xl max-h-[90vh] overflow-y-auto shadow-2xl space-y-4">
              <h3 className="text-lg font-bold text-white">Nouvel ordre de transport</h3>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <label className="text-xs text-slate-400">Référence *
                  <input required value={form.reference} onChange={e => setF('reference', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" placeholder="MSN-2026-001" />
                </label>
                <label className="text-xs text-slate-400">Type de mission
                  <input value={form.type_mission} onChange={e => setF('type_mission', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" placeholder="livraison, enlèvement…" />
                </label>
                <label className="text-xs text-slate-400">Point de départ
                  <input value={form.point_depart} onChange={e => setF('point_depart', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">Point d'arrivée
                  <input value={form.point_arrivee} onChange={e => setF('point_arrivee', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">Début prévu
                  <input type="datetime-local" value={form.date_debut_prevue} onChange={e => setF('date_debut_prevue', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">Fin prévue
                  <input type="datetime-local" value={form.date_fin_prevue} onChange={e => setF('date_fin_prevue', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">Distance (km)
                  <input type="number" step="0.1" value={form.distance_km} onChange={e => setF('distance_km', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">Coût estimé (XAF)
                  <input type="number" step="0.01" value={form.cout_estime} onChange={e => setF('cout_estime', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">N° BL
                  <input value={form.numero_bl} onChange={e => setF('numero_bl', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
                </label>
                <label className="text-xs text-slate-400">Camion
                  <select value={form.camion_id} onChange={e => setF('camion_id', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm">
                    <option value="">-</option>
                    {camions.map(c => <option key={c.id} value={c.id}>{c.immatriculation || `Camion #${c.id}`}</option>)}
                  </select>
                </label>
                <label className="text-xs text-slate-400">Chauffeur
                  <select value={form.conducteur_id} onChange={e => setF('conducteur_id', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm">
                    <option value="">-</option>
                    {chauffeurs.map(c => <option key={c.id} value={c.id}>{`${c.nom || ''} ${c.prenom || ''}`.trim() || `Chauffeur #${c.id}`}</option>)}
                  </select>
                </label>
                <label className="text-xs text-slate-400">Client
                  <select value={form.client_id} onChange={e => setF('client_id', e.target.value)} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm">
                    <option value="">-</option>
                    {clients.map(c => <option key={c.id} value={c.id}>{c.name || c.raison_sociale || `Client #${c.id}`}</option>)}
                  </select>
                </label>
              </div>
              <label className="text-xs text-slate-400 block">Notes
                <textarea value={form.notes} onChange={e => setF('notes', e.target.value)} rows={2} className="mt-1 w-full px-3 py-2 rounded-xl bg-slate-800 border border-slate-700 text-white text-sm" />
              </label>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setIsCreateOpen(false)} className="px-4 py-2 rounded-xl bg-slate-800 border border-slate-700 text-slate-300 text-sm font-bold">Annuler</button>
                <button type="submit" disabled={isSubmitting} className="px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-sm font-bold disabled:opacity-50">
                  {isSubmitting ? 'Création…' : 'Créer la mission'}
                </button>
              </div>
            </form>
          </div>
        )}
      </div>
    </ModuleLayout>
  );
}
