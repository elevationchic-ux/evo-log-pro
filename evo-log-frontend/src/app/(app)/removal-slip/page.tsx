'use client';

import React, { useState, useEffect, useCallback } from 'react';
import {
  FileCheck, Search, Plus, CheckCircle2, Clock, AlertTriangle,
  Truck, ArrowUpRight, RefreshCw, X, Warehouse, ShieldAlert
} from 'lucide-react';
import { apiClient, removalSlipAPI } from '@/lib/api-client';

interface ClientOption {
  id: number;
  name: string;
  code?: string;
}

interface WarehouseOption {
  id: number;
  nom: string;
  code: string;
}

interface StockOption {
  id: number;
  code_article: string;
  designation: string;
  entrepot_id?: number;
  unite_mesure?: string;
}

interface RemovalItem {
  id: number;
  numero_bon: string;
  client_id: number;
  entrepot_id: number;
  entrepot_nom?: string;
  date_sortie: string;
  statut: string;
  type_sortie: string;
  commande_reference?: string;
  nombre_lignes: number;
}

export default function RemovalSlipPage() {
  const [items, setItems] = useState<RemovalItem[]>([]);
  const [stats, setStats] = useState({
    total_bons_enlevement: 0,
    en_attente: 0,
    valides: 0,
    refuses: 0,
    quantite_totale_enlevee: 0,
  });
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statutFilter, setStatutFilter] = useState('');
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [validatingId, setValidatingId] = useState<number | null>(null);
  const [formError, setFormError] = useState('');
  const [clients, setClients] = useState<ClientOption[]>([]);
  const [warehouses, setWarehouses] = useState<WarehouseOption[]>([]);
  const [stocks, setStocks] = useState<StockOption[]>([]);
  const [referencesLoading, setReferencesLoading] = useState(false);

 // Formulaire de saisie
  const [formData, setFormData] = useState({
    client_id: '',
    entrepot_id: '',
    type_sortie: 'enlevement',
    commande_reference: '',
    notes: '',
    lignes: [
      {
        stock_id: '',
        quantite_sortie: '',
        numero_lot: '',
        date_peremption: '',
        commentaires: '',
      }
    ]
  });

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [resList, resStats] = await Promise.allSettled([
        removalSlipAPI.getAll({
          search: search || undefined,
          statut: statutFilter || undefined
        }),
        removalSlipAPI.getStats()
      ]);

      if (resList.status === 'fulfilled' && resList.value.data) {
        setItems(resList.value.data.items || []);
      }
      if (resStats.status === 'fulfilled' && resStats.value.data) {
        setStats(resStats.value.data);
      }
    } catch (err) {
      console.error('Erreur chargement bons d\'enlèvement:', err);
    } finally {
      setLoading(false);
    }
  }, [search, statutFilter]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  useEffect(() => {
    if (!isModalOpen) return;
    let active = true;
    setReferencesLoading(true);
    setFormError('');
    Promise.all([
      apiClient.get('/api/v1/magasin/clients', { params: { limit: 500 } }),
      apiClient.get('/api/v1/magasin/entrepots', { params: { limit: 500 } }),
      apiClient.get('/api/v1/magasin/stocks', { params: { limit: 500 } }),
    ]).then(([clientResponse, warehouseResponse, stockResponse]) => {
      if (!active) return;
      const clientsBody = clientResponse.data;
      setClients(clientsBody.items || []);
      setWarehouses(warehouseResponse.data || []);
      setStocks(stockResponse.data || []);
    }).catch((err) => {
      console.error('Erreur chargement des références du bon:', err);
      if (active) setFormError('Impossible de charger les clients, entrepôts ou stocks accessibles.');
    }).finally(() => {
      if (active) setReferencesLoading(false);
    });
    return () => { active = false; };
  }, [isModalOpen]);

  const handleValidate = async (id: number) => {
    try {
      setValidatingId(id);
      await removalSlipAPI.validate(id);
      await fetchData();
    } catch (err) {
      console.error('Erreur validation enlèvement:', err);
    } finally {
      setValidatingId(null);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError('');
    const clientId = Number(formData.client_id);
    const entrepotId = Number(formData.entrepot_id);
    if (![clientId, entrepotId].every((id) => Number.isInteger(id) && id > 0)) {
      setFormError('Sélectionnez un client et un entrepôt valides.');
      return;
    }
    if (!formData.lignes.length) {
      setFormError('Ajoutez au moins une ligne de stock au bon.');
      return;
    }
    for (const [index, ligne] of formData.lignes.entries()) {
      const stockId = Number(ligne.stock_id);
      const quantiteSortie = Number(ligne.quantite_sortie);
      if (!Number.isInteger(stockId) || stockId <= 0) {
        setFormError(`Sélectionnez un article pour la ligne ${index + 1}.`);
        return;
      }
      if (!Number.isFinite(quantiteSortie) || quantiteSortie <= 0) {
        setFormError(`La quantité de la ligne ${index + 1} doit être positive.`);
        return;
      }
      if (Boolean(ligne.numero_lot) !== Boolean(ligne.date_peremption)) {
        setFormError(`La ligne ${index + 1} exige le numéro de lot et sa date de péremption ensemble.`);
        return;
      }
    }
    try {
      await removalSlipAPI.create({
        client_id: clientId,
        entrepot_id: entrepotId,
        type_sortie: formData.type_sortie,
        commande_reference: formData.commande_reference || undefined,
        notes: formData.notes || undefined,
        lignes: formData.lignes.map((ligne) => ({
          stock_id: Number(ligne.stock_id),
          quantite_sortie: Number(ligne.quantite_sortie),
          numero_lot: ligne.numero_lot || undefined,
          date_peremption: ligne.date_peremption || undefined,
          commentaires: ligne.commentaires || undefined,
        })),
      });
      setIsModalOpen(false);
      await fetchData();
    } catch (err) {
      console.error('Erreur création bon d\'enlèvement:', err);
      setFormError('Impossible de créer le bon. Vérifiez les références et les droits magasin.');
    }
  };

  return (
    <div className="space-y-6 text-slate-100 font-sans pb-12 animate-in fade-in duration-300">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-slate-900/90 border border-slate-800 p-6 rounded-3xl shadow-xl backdrop-blur-xl">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-400 text-xs font-bold uppercase tracking-wider mb-2">
            <FileCheck className="w-3.5 h-3.5" /> Bon à Enlever (BAE) & Déstockage
          </div>
          <h1 className="text-3xl font-black text-white tracking-tight flex items-center gap-3">
            Bons d'Enlèvement Magasin (Removal Slips)
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Délivrance des bons de sortie magasin, contrôle des quittances douanières et décrémentation des stocks.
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
          <button
            onClick={() => setIsModalOpen(true)}
            className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-sm shadow-lg shadow-amber-600/20 transition-all"
          >
            <Plus className="w-4 h-4" /> Créer un Bon d'Enlèvement
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Bons d'Enlèvement Émis</span>
            <FileCheck className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-black text-white mt-2">
            {stats.total_bons_enlevement}
          </div>
          <div className="text-xs text-slate-500 mt-1">Autorisations de sortie</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>En Attente de Chargement</span>
            <Clock className="w-4 h-4 text-amber-400" />
          </div>
          <div className="text-2xl font-black text-amber-400 mt-2">
            {stats.en_attente}
          </div>
          <div className="text-xs text-slate-500 mt-1">Camions en cours de positionnement</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Enlèvements Validés</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-black text-emerald-400 mt-2">
            {stats.valides}
          </div>
          <div className="text-xs text-slate-500 mt-1">Sorties effectives de l'enceinte</div>
        </div>

        <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl shadow-lg">
          <div className="flex items-center justify-between text-slate-400 text-xs font-medium">
            <span>Volume Total Enlevé</span>
            <Truck className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="text-2xl font-black text-white mt-2">
            {Number(stats.quantite_totale_enlevee).toLocaleString('fr-FR')} Colis
          </div>
          <div className="text-xs text-slate-500 mt-1">Déstockage certifié</div>
        </div>
      </div>

      {/* Filters & Search */}
      <div className="flex flex-col sm:flex-row gap-4 justify-between bg-slate-900/60 p-4 rounded-2xl border border-slate-800">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            placeholder="Rechercher par N° bon, commande client..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-9 pr-4 py-2 bg-slate-800/80 border border-slate-700 rounded-xl text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-amber-500"
          />
        </div>

        <div className="flex items-center gap-3">
          <select
            value={statutFilter}
            onChange={(e) => setStatutFilter(e.target.value)}
            className="px-3 py-2 bg-slate-800/80 border border-slate-700 rounded-xl text-sm text-slate-300 focus:outline-none focus:ring-2 focus:ring-amber-500"
          >
            <option value="">Tous les statuts</option>
            <option value="valide">Enlevé & Validé</option>
            <option value="en_attente">En attente d'enlèvement</option>
            <option value="refuse">Refusé</option>
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-3xl overflow-hidden shadow-2xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-800 bg-slate-950/60 text-slate-400 font-semibold text-xs uppercase tracking-wider">
                <th className="py-4 px-5">N° Bon Enlèvement</th>
                <th className="py-4 px-5">Entrepôt Source</th>
                <th className="py-4 px-5">Date d'Enlèvement</th>
                <th className="py-4 px-5">Réf. Commande</th>
                <th className="py-4 px-5">Lignes</th>
                <th className="py-4 px-5">Statut</th>
                <th className="py-4 px-5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-200">
              {loading ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-400">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-amber-500" />
                    Chargement des bons d'enlèvement...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-slate-500">
                    Aucun bon d'enlèvement enregistré.
                  </td>
                </tr>
              ) : (
                items.map((b) => (
                  <tr key={b.id} className="hover:bg-slate-800/40 transition-colors">
                    <td className="py-4 px-5 font-mono">
                      <div className="font-bold text-amber-400">{b.numero_bon}</div>
                    </td>
                    <td className="py-4 px-5">
                      <div className="font-semibold text-white flex items-center gap-1.5">
                        <Warehouse className="w-3.5 h-3.5 text-amber-400" /> {b.entrepot_nom || 'MAGASIN 3 SOUS DOUANE'}
                      </div>
                    </td>
                    <td className="py-4 px-5 text-xs text-slate-300">
                      {b.date_sortie || 'Aujourd\'hui'}
                    </td>
                    <td className="py-4 px-5 font-mono text-xs text-cyan-400">
                      {b.commande_reference || 'CMD-DIRECTE'}
                    </td>
                    <td className="py-4 px-5 text-xs">
                      {b.nombre_lignes} article(s)
                    </td>
                    <td className="py-4 px-5">
                      <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold ${
                        b.statut === 'valide'
                          ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30'
                          : 'bg-amber-500/10 text-amber-400 border border-amber-500/30'
                      }`}>
                        {b.statut === 'valide' ? (
                          <>
                            <CheckCircle2 className="w-3 h-3" /> Enlevé
                          </>
                        ) : (
                          <>
                            <Clock className="w-3 h-3" /> En attente
                          </>
                        )}
                      </span>
                    </td>
                    <td className="py-4 px-5 text-right">
                      {b.statut !== 'valide' && (
                        <button
                          onClick={() => handleValidate(b.id)}
                          disabled={validatingId === b.id}
                          className="px-3 py-1.5 bg-amber-600 hover:bg-amber-500 text-white rounded-lg text-xs font-semibold shadow transition-all disabled:opacity-50"
                        >
                          {validatingId === b.id ? 'Déstockage...' : 'Valider & Déstocker'}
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

      {/* Modal Création Bon d'Enlèvement */}
      {isModalOpen && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-in fade-in">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl max-w-lg w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h2 className="text-xl font-bold text-white flex items-center gap-2">
                <FileCheck className="w-5 h-5 text-amber-400" /> Émettre un Bon d'Enlèvement
              </h2>
              <button
                onClick={() => setIsModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreate} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">Client destinataire</label>
                <select
                  required
                  value={formData.client_id}
                  disabled={referencesLoading}
                  onChange={(e) => setFormData({ ...formData, client_id: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                >
                  <option value="">Sélectionner un client</option>
                  {clients.map((client) => (
                    <option key={client.id} value={client.id}>
                      {client.name}{client.code ? ` (${client.code})` : ''}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">Entrepôt source</label>
                <select
                  required
                  value={formData.entrepot_id}
                  disabled={referencesLoading}
                  onChange={(e) => setFormData({
                    ...formData,
                    entrepot_id: e.target.value,
                    lignes: formData.lignes.map((ligne) => ({ ...ligne, stock_id: '' })),
                  })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                >
                  <option value="">Sélectionner un entrepôt</option>
                  {warehouses.map((warehouse) => (
                    <option key={warehouse.id} value={warehouse.id}>
                      {warehouse.code} — {warehouse.nom}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-4">
                {formData.lignes.map((ligne, index) => (
                  <div key={index} className="rounded-xl border border-slate-700 p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <h3 className="text-sm font-semibold text-slate-200">Article {index + 1}</h3>
                      {formData.lignes.length > 1 && (
                        <button
                          type="button"
                          aria-label={`Supprimer la ligne ${index + 1}`}
                          onClick={() => setFormData({
                            ...formData,
                            lignes: formData.lignes.filter((_, lineIndex) => lineIndex !== index),
                          })}
                          className="p-1 text-slate-400 hover:text-red-400"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-xs font-semibold text-slate-400 mb-1">Article / stock</label>
                        <select
                          required
                          value={ligne.stock_id}
                          disabled={referencesLoading || !formData.entrepot_id}
                          onChange={(e) => {
                            const lignes = [...formData.lignes];
                            lignes[index] = { ...ligne, stock_id: e.target.value };
                            setFormData({ ...formData, lignes });
                          }}
                          className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                        >
                          <option value="">Sélectionner un article</option>
                          {stocks.filter((stock) => stock.entrepot_id === Number(formData.entrepot_id))
                            .map((stock) => (
                              <option key={stock.id} value={stock.id}>
                                {stock.code_article} — {stock.designation}
                              </option>
                            ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-400 mb-1">Quantité à enlever</label>
                        <input
                          type="number"
                          required
                          min="0"
                          step="any"
                          value={ligne.quantite_sortie}
                          onChange={(e) => {
                            const lignes = [...formData.lignes];
                            lignes[index] = { ...ligne, quantite_sortie: e.target.value };
                            setFormData({ ...formData, lignes });
                          }}
                          className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                        />
                      </div>
                    </div>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-xs font-semibold text-slate-400 mb-1">Numéro de lot (si suivi FEFO)</label>
                        <input
                          value={ligne.numero_lot}
                          onChange={(e) => {
                            const lignes = [...formData.lignes];
                            lignes[index] = { ...ligne, numero_lot: e.target.value };
                            setFormData({ ...formData, lignes });
                          }}
                          className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-400 mb-1">Péremption du lot</label>
                        <input
                          type="date"
                          value={ligne.date_peremption}
                          onChange={(e) => {
                            const lignes = [...formData.lignes];
                            lignes[index] = { ...ligne, date_peremption: e.target.value };
                            setFormData({ ...formData, lignes });
                          }}
                          className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                        />
                      </div>
                    </div>
                  </div>
                ))}
                <button
                  type="button"
                  onClick={() => setFormData({
                    ...formData,
                    lignes: [...formData.lignes, {
                      stock_id: '',
                      quantite_sortie: '',
                      numero_lot: '',
                      date_peremption: '',
                      commentaires: '',
                    }],
                  })}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-300 hover:bg-slate-800"
                >
                  <Plus className="w-4 h-4" /> Ajouter un article
                </button>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">Réf. Commande / Dossier</label>
                <input
                  type="text"
                  value={formData.commande_reference}
                  onChange={(e) => setFormData({ ...formData, commande_reference: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">Notes / Réf. Quittance Douane (BAE)</label>
                <textarea
                  rows={2}
                  value={formData.notes}
                  onChange={(e) => setFormData({ ...formData, notes: e.target.value })}
                  className="w-full px-3 py-2 bg-slate-800 border border-slate-700 rounded-xl text-sm text-white focus:outline-none focus:ring-2 focus:ring-amber-500"
                />
              </div>

              {formError && (
                <p role="alert" className="text-sm text-red-400">{formError}</p>
              )}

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
                  className="px-5 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-sm font-bold shadow-lg shadow-amber-600/20 transition-all"
                >
                  Émettre le Bon d'Enlèvement
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
