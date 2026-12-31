'use client';

import React, { useState, useEffect, useCallback } from 'react';
import {
  FileText, Search, Plus, CheckCircle2, Clock, AlertTriangle,
  Ship, Anchor, Download, RefreshCw, Filter, Eye, ShieldCheck, X
} from 'lucide-react';
import { billOfLoadingAPI } from '@/lib/api-client';
import { apiClient } from '@/lib/api-client';
import { toast } from 'sonner';
import { useCan } from '@/hooks/useCan';

interface BLItem {
  id: number;
  numero_bsc: string;
  numero_connaisse: string;
  navire: string;
  voyage?: string;
  port_chargement: string;
  port_dechargement: string;
  date_emission?: string;
  agent: string;
  importateur: string;
  poids_brut_tonnes?: number | null;
  valeur_caf?: number | null;
  devise: string;
  statut: string;
  reference_cncc?: string;
  marchandises?: Array<{
    code?: string;
    designation?: string;
    hs_code?: string;
    nombre_colis?: number | null;
    valeur_caf?: number | null;
  }>;
}

interface BLFormCommodity {
  article_id: string;
  nombre_colis: string;
  poids_brut_tonnes: string;
  poids_net_tonnes: string;
  valeur_fob: string;
  valeur_caf: string;
}

const emptyCommodity = (): BLFormCommodity => ({
  article_id: '',
  nombre_colis: '',
  poids_brut_tonnes: '',
  poids_net_tonnes: '',
  valeur_fob: '',
  valeur_caf: '',
});

export default function BillOfLoadingPage() {
  const can = useCan();
  const canRead = can('transit.declaration.read');
  const canCreate = can('transit.declaration.create');
  const canModify = can('transit.declaration.modify');
  const [items, setItems] = useState<BLItem[]>([]);
  const [stats, setStats] = useState({
    total_connaissements: 0,
    en_attente_validation: 0,
    valides: 0,
    tonnage_total_tonnes: 0,
    valeur_caf_totale: 0,
  });
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statutFilter, setStatutFilter] = useState('');
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [validatingId, setValidatingId] = useState<number | null>(null);
  const [validationTargetId, setValidationTargetId] = useState<number | null>(null);
  const [referenceCncc, setReferenceCncc] = useState('');
  const [commodityLines, setCommodityLines] = useState<BLFormCommodity[]>([emptyCommodity()]);
  const [clients, setClients] = useState<Array<{ id: number; name: string; code: string }>>([]);
  const [articles, setArticles] = useState<Array<{ id: number; code: string; designation: string; hs_code?: string }>>([]);

 // Formulaire de création
  const [formData, setFormData] = useState({
    numero_connaisse: '',
    navire: '',
    voyage: '',
    port_chargement: '',
    port_dechargement: '',
    agent: '',
    importateur: '',
    devise: 'USD',
    client_id: '',
  });

  useEffect(() => {
    if (!isModalOpen || !canCreate) return;
    Promise.all([
      apiClient.get('/api/v1/magasin/clients', { params: { limit: 500 } }),
      apiClient.get('/api/v1/magasin/articles', { params: { limit: 500 } }),
    ]).then(([clientsRes, articlesRes]) => {
      setClients(clientsRes.data?.items || []);
      setArticles(articlesRes.data?.items || []);
    }).catch(() => {
      setClients([]);
      setArticles([]);
      toast.error('Impossible de charger les clients et articles');
    });
  }, [isModalOpen, canCreate]);

  const fetchData = useCallback(async () => {
    if (!canRead) {
      setItems([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [resList, resStats] = await Promise.allSettled([
        billOfLoadingAPI.getAll({ search: search || undefined, statut: statutFilter || undefined }),
        billOfLoadingAPI.getStats()
      ]);

      if (resList.status === 'fulfilled' && resList.value.data) {
        setItems(resList.value.data.items || []);
      }
      if (resStats.status === 'fulfilled' && resStats.value.data) {
        setStats(resStats.value.data);
      }
      if (resList.status === 'rejected' || resStats.status === 'rejected') {
        toast.error('Impossible de charger toutes les données des connaissements');
      }
    } catch (err) {
      console.error('Erreur chargement connaissements:', err);
    } finally {
      setLoading(false);
    }
  }, [search, statutFilter, canRead]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  const handleValidate = async (id: number, reference: string) => {
    if (!reference.trim()) {
      toast.error('Saisissez la référence réelle du visa CNCC');
      return;
    }
    try {
      setValidatingId(id);
      await billOfLoadingAPI.validate(id, reference.trim());
      toast.success('Référence CNCC enregistrée');
      setValidationTargetId(null);
      setReferenceCncc('');
      await fetchData();
    } catch (err) {
      console.error('Erreur validation BSC:', err);
      toast.error('Impossible d’enregistrer la référence CNCC');
    } finally {
      setValidatingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commodityLines.length || commodityLines.some((line) => !line.article_id || !line.valeur_caf)) {
      toast.error('Sélectionnez un article et saisissez sa valeur CAF pour chaque ligne');
      return;
    }
    try {
      await billOfLoadingAPI.create({
        ...formData,
        client_id: formData.client_id ? Number(formData.client_id) : undefined,
        article_id: Number(commodityLines[0].article_id),
        marchandises: commodityLines.map((line) => ({
          article_id: Number(line.article_id),
          nombre_colis: line.nombre_colis ? Number(line.nombre_colis) : undefined,
          poids_brut_tonnes: line.poids_brut_tonnes ? Number(line.poids_brut_tonnes) : undefined,
          poids_net_tonnes: line.poids_net_tonnes ? Number(line.poids_net_tonnes) : undefined,
          valeur_fob: line.valeur_fob ? Number(line.valeur_fob) : undefined,
          valeur_caf: line.valeur_caf ? Number(line.valeur_caf) : undefined,
        })),
      });
      setIsModalOpen(false);
      toast.success('Connaissement enregistré');
      setFormData({
        numero_connaisse: '',
        navire: '',
        voyage: '',
        port_chargement: '',
        port_dechargement: '',
        agent: '',
        importateur: '',
        devise: 'USD',
        client_id: '',
      });
      setCommodityLines([emptyCommodity()]);
      await fetchData();
    } catch (err) {
      console.error('Erreur création connaissement:', err);
      toast.error('Impossible de créer le connaissement');
    }
  };

  return (
    <div className="space-y-6 text-slate-100 font-sans pb-12 animate-in fade-in duration-300">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-slate-900/90 border border-slate-800 p-6 rounded-3xl shadow-xl backdrop-blur-xl">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-cyan-500/10 border border-cyan-500/30 text-cyan-400 text-xs font-bold uppercase tracking-wider mb-2">
            <Anchor className="w-3.5 h-3.5" /> Fret Maritime & CNCC Cameroun
          </div>
          <h1 className="text-3xl font-black text-white tracking-tight flex items-center gap-3">
            Connaissements Maritimes & BSC
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Gestion électronique des connaissements (Bill of Lading) et Bulletins de Soumission Connaissement.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={() => fetchData()}
            className="p-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 transition-colors border border-slate-700"
            title="Actualiser"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
          {canCreate && <button
            onClick={() => setIsModalOpen(true)}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white font-bold text-sm shadow-lg shadow-cyan-600/20 transition-all"
          >
            <Plus className="w-4 h-4" /> Nouveau B/L & BSC
          </button>}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Total Connaissements</span>
            <FileText className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="text-2xl font-black text-white mt-2">
            {stats.total_connaissements}
          </div>
          <div className="text-xs text-slate-500 mt-1">Émis et enregistrés au port</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>En Attente Validation</span>
            <Clock className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-black text-amber-400 mt-2">
            {stats.en_attente_validation}
          </div>
          <div className="text-xs text-slate-500 mt-1">En cours d'homologation CNCC</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>BSC Validés & Conformes</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-black text-emerald-400 mt-2">
            {stats.valides}
          </div>
          <div className="text-xs text-slate-500 mt-1">Prêts pour le dédouanement</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Tonnage Brut Déclaré</span>
            <Ship className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-2xl font-black text-white mt-2">
            {Number(stats.tonnage_total_tonnes).toLocaleString('fr-FR')} T
          </div>
          <div className="text-xs text-slate-500 mt-1">Valeur CAF : ${(stats.valeur_caf_totale || 0).toLocaleString()}</div>
        </div>
      </div>

      {/* Filters & Search */}
      <div className="flex flex-col sm:flex-row gap-4 justify-between bg-slate-900/60 p-4 rounded-2xl border border-slate-800">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Rechercher par B/L, BSC, navire, importateur..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-4 py-2 bg-slate-800/80 border border-slate-700 rounded-xl text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-cyan-500"
          />
        </div>

        <div className="flex items-center gap-3">
          <select
            value={statutFilter}
            onChange={(e) => setStatutFilter(e.target.value)}
            className="px-3 py-2 bg-slate-800/80 border border-slate-700 rounded-xl text-sm text-slate-300 focus:outline-none focus:ring-2 focus:ring-cyan-500"
          >
            <option value="">Tous les statuts</option>
            <option value="en_attente">En attente</option>
            <option value="valide">Validé CNCC</option>
            <option value="expire">Expiré</option>
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-3xl overflow-hidden shadow-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400 font-semibold text-xs uppercase tracking-wider">
                <th className="py-4 px-5">N° Connaissement & BSC</th>
                <th className="py-4 px-5">Navire & Voyage</th>
                <th className="py-4 px-5">Trajet Maritime</th>
                <th className="py-4 px-5">Importateur & Agent</th>
                <th className="py-4 px-5">Poids & Valeur</th>
                <th className="py-4 px-5">Statut CNCC</th>
                <th className="py-4 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-200">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-cyan-500" />
                    Chargement des connaissements maritimes...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-500">
                    Aucun connaissement trouvé dans la base de données.
                  </td>
                </tr>
              ) : (
                items.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-800/40 transition-colors">
                    <td className="py-4 px-5 font-mono">
                      <div className="font-bold text-cyan-400">{b.numero_connaisse}</div>
                      <div className="text-xs text-slate-400">{b.numero_bsc}</div>
                    </td>
                    <td className="py-4 px-5">
                      <div className="font-semibold text-white flex items-center gap-1.5">
                        <Ship className="w-3.5 h-3.5 text-cyan-400" /> {b.navire}
                      </div>
                      <div className="text-xs text-slate-400">Voyage: {b.voyage || 'Non spécifié'}</div>
                    </td>
                    <td className="py-4 px-5 text-xs">
                      <div><span className="text-slate-500">De :</span> {b.port_chargement}</div>
                      <div><span className="text-slate-500">À :</span> {b.port_dechargement}</div>
                    </td>
                    <td className="py-4 px-5 text-xs">
                      <div className="font-semibold text-slate-200">{b.importateur}</div>
                      <div className="text-slate-400">Agent : {b.agent}</div>
                      {b.marchandises?.map((line, index) => (
                        <div key={`${line.code || line.hs_code || 'article'}-${index}`} className="mt-1 text-[11px] text-cyan-300">
                          {line.code || line.designation || 'Article'}{line.nombre_colis != null ? ` · ${line.nombre_colis} colis` : ''}
                        </div>
                      ))}
                    </td>
                    <td className="py-4 px-5 font-mono text-xs">
                      <div>{b.poids_brut_tonnes != null ? `${b.poids_brut_tonnes} Tonnes` : 'Poids non enregistré'}</div>
                      <div className="text-slate-400">{b.valeur_caf != null ? `${b.valeur_caf.toLocaleString()} ${b.devise}` : 'Valeur CAF non enregistrée'}</div>
                    </td>
                    <td className="py-4 px-5">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold ${
                        b.statut === 'valide'
                          ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                          : 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
                      }`}>
                        {b.statut === 'valide' ? (
                          <>
                            <CheckCircle2 className="w-3 h-3" /> Visa CNCC enregistré
                          </>
                        ) : (
                          <>
                            <Clock className="w-3 h-3" /> En attente
                          </>
                        )}
                      </span>
                      {b.reference_cncc && (
                        <div className="text-[11px] text-slate-500 font-mono mt-0.5">{b.reference_cncc}</div>
                      )}
                    </td>
                    <td className="py-4 px-5 text-right">
                      {canModify && b.statut !== 'valide' && (
                        <button
                          onClick={() => {
                            setValidationTargetId(b.id);
                            setReferenceCncc('');
                          }}
                          disabled={validatingId === b.id}
                          className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg text-xs font-semibold shadow transition-all disabled:opacity-50"
                        >
                          {validatingId === b.id ? 'Enregistrement...' : 'Saisir le visa CNCC'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {validationTargetId !== null && (
        <div className="fixed inset-0 z-[110] flex items-center justify-center p-4 bg-black/70">
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void handleValidate(validationTargetId, referenceCncc);
            }}
            className="w-full max-w-md space-y-4 rounded-2xl border border-slate-700 bg-slate-900 p-6"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-white">Référence du visa CNCC</h2>
              <button type="button" onClick={() => setValidationTargetId(null)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="text-sm text-slate-400">
              EVO-LOG n'interroge pas le CNCC. Saisissez uniquement la référence réellement délivrée.
            </p>
            <input
              required
              value={referenceCncc}
              onChange={(event) => setReferenceCncc(event.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white"
              aria-label="Référence réelle du visa CNCC"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setValidationTargetId(null)} className="rounded-xl bg-slate-800 px-4 py-2 text-sm text-slate-300">
                Annuler
              </button>
              <button type="submit" disabled={validatingId !== null} className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">
                {validatingId !== null ? 'Enregistrement...' : 'Enregistrer le visa'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal Création B/L & BSC */}
      {isModalOpen && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-in fade-in">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-xl w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h2 className="text-xl font-bold text-white flex items-center gap-2">
                <Anchor className="w-5 h-5 text-cyan-400" /> Nouveau Connaissement & BSC
              </h2>
              <button
                onClick={() => setIsModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreate} className="space-y-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">Client / Importateur réel</label>
                  <select
                    required
                    value={formData.client_id}
                    onChange={(e) => {
                      const clientId = e.target.value;
                      const client = clients.find((item) => String(item.id) === clientId);
                      setFormData({ ...formData, client_id: clientId, importateur: client?.name || formData.importateur });
                    }}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white"
                  >
                    <option value="">Sélectionner un client</option>
                    {clients.map((client) => (
                      <option key={client.id} value={client.id}>{client.code} — {client.name}</option>
                    ))}
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">N° Connaissement (B/L)</label>
                  <input
                    type="text"
                    required
                    value={formData.numero_connaisse}
                    onChange={(e) => setFormData({ ...formData, numero_connaisse: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">Nom du Navire</label>
                  <input
                    type="text"
                    required
                    value={formData.navire}
                    onChange={(e) => setFormData({ ...formData, navire: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">Port de Chargement</label>
                  <input
                    type="text"
                    required
                    value={formData.port_chargement}
                    onChange={(e) => setFormData({ ...formData, port_chargement: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">Port de Déchargement</label>
                  <input
                    type="text"
                    required
                    value={formData.port_dechargement}
                    onChange={(e) => setFormData({ ...formData, port_dechargement: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">Importateur / Destinataire</label>
                  <input
                    type="text"
                    required
                    value={formData.importateur}
                    onChange={(e) => setFormData({ ...formData, importateur: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 mb-1">Agent / Transitaire</label>
                  <input
                    type="text"
                    required
                    value={formData.agent}
                    onChange={(e) => setFormData({ ...formData, agent: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-cyan-500"
                  />
                </div>
              </div>

              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-white">Marchandises du B/L</h3>
                  <button type="button" onClick={() => setCommodityLines([...commodityLines, emptyCommodity()])} className="text-xs font-semibold text-cyan-400 hover:text-cyan-300">
                    Ajouter un article
                  </button>
                </div>
                {commodityLines.map((line, index) => (
                  <div key={index} className="space-y-3 rounded-xl border border-slate-700 p-3">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-semibold text-slate-400">Article {index + 1}</label>
                      {commodityLines.length > 1 && (
                        <button type="button" onClick={() => setCommodityLines(commodityLines.filter((_, row) => row !== index))} className="text-xs text-rose-400">
                          Retirer
                        </button>
                      )}
                    </div>
                    <select
                      required
                      value={line.article_id}
                      onChange={(event) => setCommodityLines(commodityLines.map((row, rowIndex) => rowIndex === index ? { ...row, article_id: event.target.value } : row))}
                      className="w-full rounded-xl border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white"
                    >
                      <option value="">Sélectionner un code article existant</option>
                      {articles.map((article) => <option key={article.id} value={article.id}>{article.code} — {article.designation}{article.hs_code ? ` · SH ${article.hs_code}` : ''}</option>)}
                    </select>
                    <div className="grid grid-cols-2 gap-3">
                      <label className="text-xs text-slate-400">Colis
                        <input type="number" min="0" value={line.nombre_colis} onChange={(event) => setCommodityLines(commodityLines.map((row, rowIndex) => rowIndex === index ? { ...row, nombre_colis: event.target.value } : row))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-sm text-white" />
                      </label>
                      <label className="text-xs text-slate-400">Poids brut (t)
                        <input type="number" min="0" step="0.001" value={line.poids_brut_tonnes} onChange={(event) => setCommodityLines(commodityLines.map((row, rowIndex) => rowIndex === index ? { ...row, poids_brut_tonnes: event.target.value } : row))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-sm text-white" />
                      </label>
                      <label className="text-xs text-slate-400">Poids net (t)
                        <input type="number" min="0" step="0.001" value={line.poids_net_tonnes} onChange={(event) => setCommodityLines(commodityLines.map((row, rowIndex) => rowIndex === index ? { ...row, poids_net_tonnes: event.target.value } : row))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-sm text-white" />
                      </label>
                      <label className="text-xs text-slate-400">Valeur FOB ({formData.devise})
                        <input type="number" min="0" step="0.01" value={line.valeur_fob} onChange={(event) => setCommodityLines(commodityLines.map((row, rowIndex) => rowIndex === index ? { ...row, valeur_fob: event.target.value } : row))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-sm text-white" />
                      </label>
                      <label className="text-xs text-slate-400">Valeur CAF ({formData.devise})
                        <input required type="number" min="0.01" step="0.01" value={line.valeur_caf} onChange={(event) => setCommodityLines(commodityLines.map((row, rowIndex) => rowIndex === index ? { ...row, valeur_caf: event.target.value } : row))} className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-800 px-2 py-2 text-sm text-white" />
                      </label>
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-sm font-semibold transition-colors"
                >
                  Annuler
                </button>
                <button
                  type="submit"
                  className="px-5 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-sm font-bold shadow-lg shadow-cyan-600/20 transition-all"
                >
                  Créer le dossier B/L et BSC
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
