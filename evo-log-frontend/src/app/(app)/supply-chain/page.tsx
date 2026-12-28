'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import {
  supplyChainAPI, tiersAPI, magasinAPI,
} from '@/lib/api-client';

interface Kpis {
  valeur_stock_xaf?: number;
  articles_avec_prix?: number;
  articles_sans_prix?: number;
  commandes_fournisseur_en_retard?: number;
  delai_moyen_reception_jours?: number | null;
  taux_service_retraits_pct?: number | null;
  taux_qualification_transports_pct?: number | null;
  taux_missions_terminees_pct?: number | null;
}

interface FluxItem {
  type: string; reference?: string; date?: string; statut?: string;
  libelle?: string; lien_id?: number;
}

interface Commande {
  id: number; numero_commande: string; fournisseur_id: number;
  fournisseur_nom?: string; date_commande?: string;
  date_livraison_prevue?: string; statut: string;
  montant_total?: number; devise?: string; notes?: string;
  lignes?: any[];
}

const STATUT_CLS: Record<string, string> = {
  en_cours: 'bg-blue-100 text-blue-700',
  livree: 'bg-emerald-100 text-emerald-700',
  partielle: 'bg-amber-100 text-amber-700',
  annule: 'bg-slate-200 text-slate-500',
  annulee: 'bg-slate-200 text-slate-500',
  valide: 'bg-emerald-100 text-emerald-700',
  brouillon: 'bg-slate-100 text-slate-600',
  livre: 'bg-emerald-100 text-emerald-700',
  executee: 'bg-emerald-100 text-emerald-700',
  bloquee: 'bg-amber-100 text-amber-700',
  soumise: 'bg-blue-100 text-blue-700',
  tarifee: 'bg-amber-100 text-amber-700',
  confirmee: 'bg-emerald-100 text-emerald-700',
  terminee: 'bg-emerald-100 text-emerald-700',
  planifiee: 'bg-blue-100 text-blue-700',
  en_execution: 'bg-blue-100 text-blue-700',
};

const TYPE_LABEL: Record<string, string> = {
  commande_fournisseur: 'Commande fournisseur',
  bon_commande: 'Bon de commande',
  reception: 'Réception',
  demande_retrait: 'Retrait client',
  demande_transport: 'Transport client',
  mission: 'Mission',
};

function Badge({ statut }: { statut?: string }) {
  const s = statut || 'inconnu';
  return (
    <span className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${STATUT_CLS[s] ?? 'bg-slate-100 text-slate-600'}`}>
      {s.replace('_', ' ')}
    </span>
  );
}

export default function SupplyChainPage() {
  const [kpis, setKpis] = useState<Kpis | null>(null);
  const [pipeline, setPipeline] = useState<any>(null);
  const [flux, setFlux] = useState<FluxItem[]>([]);
  const [commandes, setCommandes] = useState<Commande[]>([]);
  const [loading, setLoading] = useState(true);

  const [fournisseurs, setFournisseurs] = useState<any[]>([]);
  const [stocks, setStocks] = useState<any[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [f, setF] = useState({
    fournisseur_id: '', lignes: [{ stock_id: '', quantite_commandee: '', prix_unitaire: '' }],
    date_livraison_prevue: '', notes: '',
  });
  const [saving, setSaving] = useState(false);

  const charger = useCallback(async () => {
    setLoading(true);
    try {
      const [k, p, fl, cmd] = await Promise.allSettled([
        supplyChainAPI.kpis(), supplyChainAPI.pipeline(),
        supplyChainAPI.flux({ jours: 90, limite: 100 }),
        supplyChainAPI.listerCommandes({}),
      ]);
      if (k.status === 'fulfilled') setKpis(k.value.data?.data ?? null);
      if (p.status === 'fulfilled') setPipeline(p.value.data?.data ?? null);
      if (fl.status === 'fulfilled') setFlux(fl.value.data?.data ?? []);
      if (cmd.status === 'fulfilled') setCommandes(cmd.value.data?.data ?? []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { charger(); }, [charger]);

  useEffect(() => {
    (async () => {
      const [fr, st] = await Promise.allSettled([
        tiersAPI.getTiers({ type_tiers: 'fournisseur', limit: 500 }),
        magasinAPI.getStocks({ limit: 500 }),
      ]);
      const pick = (r: any) => {
        if (r.status !== 'fulfilled') return [];
        const d = r.value.data;
        return Array.isArray(d) ? d : (d?.items ?? d?.stocks ?? []);
      };
      setFournisseurs(pick(fr));
      setStocks(pick(st).filter((s: any) => s.is_active !== false));
    })();
  }, []);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!f.fournisseur_id) { toast.error('Sélectionnez un fournisseur.'); return; }
    const lignes = f.lignes
      .filter(l => l.stock_id && l.quantite_commandee)
      .map(l => ({
        stock_id: Number(l.stock_id),
        quantite_commandee: Number(l.quantite_commandee),
        prix_unitaire: l.prix_unitaire ? Number(l.prix_unitaire) : undefined,
      }));
    if (!lignes.length) { toast.error('Ajoutez au moins une ligne.'); return; }
    setSaving(true);
    try {
      await supplyChainAPI.creerCommande({
        fournisseur_id: Number(f.fournisseur_id),
        lignes,
        date_livraison_prevue: f.date_livraison_prevue || undefined,
        notes: f.notes || undefined,
      });
      toast.success('Commande fournisseur créée.');
      setShowCreate(false);
      setF({ fournisseur_id: '', lignes: [{ stock_id: '', quantite_commandee: '', prix_unitaire: '' }], date_livraison_prevue: '', notes: '' });
      charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Création impossible');
    } finally {
      setSaving(false);
    }
  };

  const annuler = async (c: Commande) => {
    const motif = window.prompt(`Motif d'annulation de ${c.numero_commande} (optionnel)`);
    if (motif === null) return;
    try {
      await supplyChainAPI.annulerCommande(c.id, motif);
      toast.success('Commande annulée.');
      charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Annulation impossible');
    }
  };

  const kpiCard = (label: string, value: string, hint?: string) => (
    <div key={label} className="bg-white rounded-xl border border-slate-200 p-4">
      <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">{label}</div>
      <div className="text-xl font-black text-slate-800 mt-1">{value}</div>
      {hint && <div className="text-[11px] text-slate-400 mt-1">{hint}</div>}
    </div>
  );

  const stageCard = (title: string, data: Record<string, number> | undefined) => (
    <div className="bg-white rounded-xl border border-slate-200 p-4">
      <div className="text-xs font-bold text-slate-600 mb-2">{title}</div>
      {data && Object.keys(data).length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(data).map(([s, n]) => (
            <span key={s} className="text-[11px] px-2 py-1 rounded-lg bg-slate-100 text-slate-700">
              {s.replace(/_/g, ' ')} : <strong>{n}</strong>
            </span>
          ))}
        </div>
      ) : <div className="text-[11px] text-slate-400">Aucune donnée</div>}
    </div>
  );

  const inputCls = 'w-full border border-slate-300 rounded-lg px-3 py-2 text-sm';

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Supply Chain</h1>
          <p className="text-sm text-slate-500 mt-1">
            Vue consolidée de la chaîne : fournisseur → réception → stock →
            demande client → transport. Données réelles uniquement.
          </p>
        </div>
        <button onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
          + Commande fournisseur
        </button>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {kpiCard('Valeur du stock', kpis?.valeur_stock_xaf != null
          ? `${Number(kpis.valeur_stock_xaf).toLocaleString('fr-FR')} XAF` : '—',
          `${kpis?.articles_avec_prix ?? '—'} articles valorisés`)}
        {kpiCard('Articles sans prix', String(kpis?.articles_sans_prix ?? '—'),
          'exclus de la valorisation')}
        {kpiCard('Commandes en retard', String(kpis?.commandes_fournisseur_en_retard ?? '—'),
          'livraison prévue dépassée')}
        {kpiCard('Délai moyen réception', kpis?.delai_moyen_reception_jours != null
          ? `${kpis.delai_moyen_reception_jours} j` : '—',
          'commandes → réceptions réelles')}
        {kpiCard('Taux service retraits', kpis?.taux_service_retraits_pct != null
          ? `${kpis.taux_service_retraits_pct} %` : '—')}
        {kpiCard('Transports qualifiés', kpis?.taux_qualification_transports_pct != null
          ? `${kpis.taux_qualification_transports_pct} %` : '—')}
        {kpiCard('Missions terminées', kpis?.taux_missions_terminees_pct != null
          ? `${kpis.taux_missions_terminees_pct} %` : '—')}
        {kpiCard('Péremptions actives', String(pipeline?.stock?.peremptions_actives ?? '—'))}
      </div>

      {/* Pipeline */}
      {pipeline && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {stageCard('Achats (BC + commandes fournisseur)', {
            ...pipeline.achats?.bons_commande, ...pipeline.achats?.commandes_fournisseur })}
          {stageCard('Réceptions', {
            ...pipeline.receptions?.bons_reception_magasin,
            ...pipeline.receptions?.receptions_acquisition })}
          {stageCard('Demandes clients — retraits', pipeline.demandes_clients?.retraits)}
          {stageCard('Demandes clients — transport', pipeline.demandes_clients?.transports)}
          {stageCard('Missions transport', pipeline.transport?.missions)}
          {stageCard('Après-vente (retours + litiges)', {
            ...pipeline.apres_vente?.retours_clients,
            ...pipeline.apres_vente?.litiges_transporteur })}
        </div>
      )}

      {/* Flux */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-bold text-slate-700">
          Flux documentaire (90 derniers jours)
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-2">Date</th>
              <th className="px-4 py-2">Type</th>
              <th className="px-4 py-2">Référence</th>
              <th className="px-4 py-2">Libellé</th>
              <th className="px-4 py-2">Statut</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={5} className="px-4 py-6 text-center text-slate-400">Chargement...</td></tr>}
            {!loading && flux.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-slate-400">Aucun document sur la période.</td></tr>
            )}
            {flux.map((it, i) => (
              <tr key={i} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                <td className="px-4 py-2 text-xs text-slate-500 whitespace-nowrap">
                  {it.date ? new Date(it.date).toLocaleDateString('fr-FR') : '—'}
                </td>
                <td className="px-4 py-2 text-xs">{TYPE_LABEL[it.type] ?? it.type}</td>
                <td className="px-4 py-2 font-mono text-xs">{it.reference ?? `#${it.lien_id}`}</td>
                <td className="px-4 py-2 text-xs text-slate-600">{it.libelle}</td>
                <td className="px-4 py-2"><Badge statut={it.statut} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Commandes fournisseur */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-bold text-slate-700">
          Commandes fournisseurs
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-2">N° commande</th>
              <th className="px-4 py-2">Fournisseur</th>
              <th className="px-4 py-2">Date</th>
              <th className="px-4 py-2">Livraison prévue</th>
              <th className="px-4 py-2 text-right">Montant</th>
              <th className="px-4 py-2">Statut</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {commandes.length === 0 && (
              <tr><td colSpan={7} className="px-4 py-6 text-center text-slate-400">Aucune commande.</td></tr>
            )}
            {commandes.map(c => (
              <tr key={c.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                <td className="px-4 py-2 font-mono text-xs font-medium">{c.numero_commande}</td>
                <td className="px-4 py-2">{c.fournisseur_nom ?? `#${c.fournisseur_id}`}</td>
                <td className="px-4 py-2 text-xs">{c.date_commande ?? '—'}</td>
                <td className="px-4 py-2 text-xs">{c.date_livraison_prevue ?? '—'}</td>
                <td className="px-4 py-2 text-right font-mono text-xs">
                  {c.montant_total != null ? `${Number(c.montant_total).toLocaleString('fr-FR')} ${c.devise ?? 'XAF'}` : '—'}
                </td>
                <td className="px-4 py-2"><Badge statut={c.statut} /></td>
                <td className="px-4 py-2 text-right">
                  {c.statut === 'en_cours' && (
                    <button onClick={() => annuler(c)}
                      className="text-xs px-2 py-1 rounded border border-red-300 text-red-600 hover:bg-red-50">
                      Annuler
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Modal création commande */}
      {showCreate && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <form onSubmit={submit} className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold text-slate-800">Nouvelle commande fournisseur</h3>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Fournisseur *</label>
              <select required value={f.fournisseur_id} onChange={e => setF({ ...f, fournisseur_id: e.target.value })}
                className={inputCls}>
                <option value="">— Sélectionner —</option>
                {fournisseurs.map((fr: any) => (
                  <option key={fr.id} value={fr.id}>{fr.name ?? fr.raison_sociale ?? `#${fr.id}`}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Lignes *</label>
              <div className="space-y-2">
                {f.lignes.map((l, i) => (
                  <div key={i} className="grid grid-cols-12 gap-2 items-center">
                    <select value={l.stock_id}
                      onChange={e => {
                        const lignes = [...f.lignes];
                        lignes[i] = { ...l, stock_id: e.target.value };
                        setF({ ...f, lignes });
                      }}
                      className={`col-span-5 ${inputCls}`}>
                      <option value="">— Article (stock) —</option>
                      {stocks.map((s: any) => (
                        <option key={s.id} value={s.id}>
                          {s.code_article} — {s.designation}
                        </option>
                      ))}
                    </select>
                    <input type="number" step="0.01" min="0" placeholder="Qté"
                      value={l.quantite_commandee}
                      onChange={e => {
                        const lignes = [...f.lignes];
                        lignes[i] = { ...l, quantite_commandee: e.target.value };
                        setF({ ...f, lignes });
                      }}
                      className={`col-span-3 ${inputCls}`} />
                    <input type="number" step="0.01" min="0" placeholder="Prix unit. (sinon fiche)"
                      value={l.prix_unitaire}
                      onChange={e => {
                        const lignes = [...f.lignes];
                        lignes[i] = { ...l, prix_unitaire: e.target.value };
                        setF({ ...f, lignes });
                      }}
                      className={`col-span-3 ${inputCls}`} />
                    <button type="button"
                      onClick={() => setF({ ...f, lignes: f.lignes.filter((_, j) => j !== i) })}
                      className="col-span-1 text-red-500 hover:text-red-700 text-lg">×</button>
                  </div>
                ))}
              </div>
              <button type="button"
                onClick={() => setF({ ...f, lignes: [...f.lignes, { stock_id: '', quantite_commandee: '', prix_unitaire: '' }] })}
                className="mt-2 text-xs text-indigo-600 hover:underline">
                + Ajouter une ligne
              </button>
              <p className="text-[11px] text-slate-400 mt-2">
                Le prix unitaire est repris de la fiche stock si non renseigné ;
                une ligne sans aucun prix fait refuser la commande (jamais de prix inventé).
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Livraison prévue</label>
                <input type="date" value={f.date_livraison_prevue}
                  onChange={e => setF({ ...f, date_livraison_prevue: e.target.value })}
                  className={inputCls} />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Notes</label>
                <input value={f.notes} onChange={e => setF({ ...f, notes: e.target.value })}
                  className={inputCls} />
              </div>
            </div>

            <div className="flex justify-end gap-3">
              <button type="button" onClick={() => setShowCreate(false)}
                className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Annuler</button>
              <button type="submit" disabled={saving}
                className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
                {saving ? 'Création…' : 'Créer la commande'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
