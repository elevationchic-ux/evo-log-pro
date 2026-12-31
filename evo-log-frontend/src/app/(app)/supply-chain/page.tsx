'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import Link from 'next/link';
import { useCan } from '@/hooks/useCan';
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
  perimetre?: string;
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

interface Reception {
  id: number;
  numero_bon: string;
  fournisseur_id: number;
  entrepot_id: number;
  commande_fournisseur_id?: number | null;
  date_reception?: string;
  statut: string;
  notes?: string;
  lignes?: any[];
}

const STATUT_CLS: Record<string, string> = {
  en_cours: 'bg-blue-100 text-blue-700',
  en_attente_approbation: 'bg-amber-100 text-amber-700',
  livree: 'bg-emerald-100 text-emerald-700',
  partielle: 'bg-amber-100 text-amber-700',
  annule: 'bg-slate-200 text-slate-500',
  annulee: 'bg-slate-200 text-slate-500',
  refuse: 'bg-red-100 text-red-700',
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
  nantissement: 'Nantissement / stock nanti',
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
  const can = useCan();
  const canReadSuppliers = can('fournisseurs.referentiel.read');
  const canReadStocks = can('magasin.stock.read');
  const canReadNantissements = can('magasin.nantissement.read');
  const canReadCommandes = can('supply_chain.commandes.read');
  const canApproveCommandes = can('achats.commande.approve');
  const canCreateCommandes = can('supply_chain.commandes.create')
    && canReadSuppliers
    && canReadStocks;
  const canModifyCommandes = can('supply_chain.commandes.modify');
  const canReadReceptions = can('achats.reception.read');
  const canCreateReceptions = can('achats.reception.create')
    && canReadSuppliers
    && canReadStocks;
  const canModifyReceptions = can('achats.reception.modify')
    && canReadStocks;
  const canApproveReceptions = can('achats.reception.approve');

  const [kpis, setKpis] = useState<Kpis | null>(null);
  const [pipeline, setPipeline] = useState<any>(null);
  const [flux, setFlux] = useState<FluxItem[]>([]);
  const [commandes, setCommandes] = useState<Commande[]>([]);
  const [loading, setLoading] = useState(true);

  const [fournisseurs, setFournisseurs] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [stocks, setStocks] = useState<any[]>([]);
  const [detailCommande, setDetailCommande] = useState<Commande | null>(null);
  const [receptions, setReceptions] = useState<Reception[]>([]);
  const [entrepots, setEntrepots] = useState<any[]>([]);
  const [detailReception, setDetailReception] = useState<Reception | null>(null);
  const [showCreateReception, setShowCreateReception] = useState(false);
  const [receptionForm, setReceptionForm] = useState({
    fournisseur_id: '',
    entrepot_id: '',
    commande_fournisseur_id: '',
    date_reception: '',
    notes: '',
  });
  const [receptionLine, setReceptionLine] = useState({
    stock_id: '',
    quantite_recue: '',
    quantite_commandee: '',
    prix_unitaire: '',
    emplacement: '',
    numero_lot: '',
    date_peremption: '',
  });
  const [receptionSaving, setReceptionSaving] = useState(false);
  const [fluxJours, setFluxJours] = useState('90');
  const [fluxClientId, setFluxClientId] = useState('');
  const [fluxFournisseurId, setFluxFournisseurId] = useState('');
  const [commandeStatut, setCommandeStatut] = useState('');
  const [commandeFournisseurId, setCommandeFournisseurId] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [f, setF] = useState({
    fournisseur_id: '', lignes: [{ stock_id: '', quantite_commandee: '', prix_unitaire: '' }],
    date_livraison_prevue: '', devise: 'XAF', mode_paiement: '',
    conditions_paiement: '', notes: '',
  });
  const [saving, setSaving] = useState(false);

  const charger = useCallback(async () => {
    setLoading(true);
    try {
      const [k, p, fl, cmd, receptionsRes] = await Promise.allSettled([
        supplyChainAPI.kpis(), supplyChainAPI.pipeline(),
        supplyChainAPI.flux({
          jours: Number(fluxJours) || 90, limite: 100,
          client_id: fluxClientId ? Number(fluxClientId) : undefined,
          fournisseur_id: fluxFournisseurId ? Number(fluxFournisseurId) : undefined,
        }),
        canReadCommandes ? supplyChainAPI.listerCommandes({
          statut: commandeStatut || undefined,
          fournisseur_id: commandeFournisseurId ? Number(commandeFournisseurId) : undefined,
        }) : Promise.resolve(null),
        canReadReceptions ? magasinAPI.getReceptions({ limit: 200 }) : Promise.resolve(null),
      ]);
      if (k.status === 'fulfilled') setKpis(k.value.data?.data ?? null);
      if (p.status === 'fulfilled') setPipeline(p.value.data?.data ?? null);
      if (fl.status === 'fulfilled') setFlux(fl.value.data?.data ?? []);
      if (cmd.status === 'fulfilled') setCommandes(cmd.value?.data?.data ?? []);
      if (receptionsRes.status === 'fulfilled') {
        const body = receptionsRes.value?.data;
        setReceptions(Array.isArray(body) ? body : (body?.items ?? []));
      }
      if ([k, p, fl, cmd, receptionsRes].some(result => result.status === 'rejected')) {
        toast.error('Certaines données supply chain n’ont pas pu être chargées.');
      }
    } finally {
      setLoading(false);
    }
  }, [
    canReadCommandes, canReadReceptions, fluxJours, fluxClientId,
    fluxFournisseurId, commandeStatut, commandeFournisseurId,
  ]);

  useEffect(() => { charger(); }, [charger]);

  useEffect(() => {
    (async () => {
      const [fr, cl, st, ent] = await Promise.allSettled([
        canReadSuppliers
          ? tiersAPI.getTiers({ type_tiers: 'fournisseur', limit: 500 })
          : Promise.resolve(null),
        tiersAPI.getClients({ limit: 500 }),
        canReadStocks
          && (canCreateCommandes || canModifyReceptions)
          ? magasinAPI.getStocks({ limit: 500 })
          : Promise.resolve(null),
        canCreateReceptions ? magasinAPI.getEntrepots({ limit: 500 }) : Promise.resolve(null),
      ]);
      const pick = (r: any) => {
        if (r.status !== 'fulfilled' || r.value === null) return [];
        const d = r.value.data?.data ?? r.value.data;
        return Array.isArray(d) ? d : (d?.items ?? d?.stocks ?? []);
      };
      setFournisseurs(pick(fr));
      setClients(pick(cl));
      setStocks(pick(st).filter((s: any) => s.is_active !== false));
      setEntrepots(pick(ent));
      if ([fr, cl, st, ent].some(result => result.status === 'rejected')) {
        toast.error('Les listes de clients, fournisseurs ou stocks sont partiellement indisponibles.');
      }
    })();
  }, [
    canReadSuppliers, canReadStocks, canCreateCommandes,
    canCreateReceptions, canModifyReceptions,
  ]);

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
        devise: f.devise || 'XAF',
        mode_paiement: f.mode_paiement || undefined,
        conditions_paiement: f.conditions_paiement || undefined,
        notes: f.notes || undefined,
      });
      toast.success('Commande soumise à approbation.');
      setShowCreate(false);
      setF({
        fournisseur_id: '',
        lignes: [{ stock_id: '', quantite_commandee: '', prix_unitaire: '' }],
        date_livraison_prevue: '', devise: 'XAF', mode_paiement: '',
        conditions_paiement: '', notes: '',
      });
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

  const approuver = async (c: Commande) => {
    if (!window.confirm(`Approuver la commande ${c.numero_commande} ?`)) return;
    try {
      await supplyChainAPI.approuverCommande(c.id);
      toast.success('Commande approuvée ; elle peut être réceptionnée.');
      await charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Approbation impossible');
    }
  };

  const refuser = async (c: Commande) => {
    const motif = window.prompt(`Motif obligatoire du refus de ${c.numero_commande}`);
    if (motif === null) return;
    if (!motif.trim()) {
      toast.error('Le motif de refus est obligatoire.');
      return;
    }
    try {
      await supplyChainAPI.refuserCommande(c.id, motif.trim());
      toast.success('Commande refusée ; le motif est tracé.');
      await charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Refus impossible');
    }
  };

  const ouvrirDetailCommande = async (commande: Commande) => {
    try {
      const res = await supplyChainAPI.detailCommande(commande.id);
      setDetailCommande(res.data?.data ?? commande);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Détail de commande indisponible');
    }
  };

  const creerReception = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!receptionForm.fournisseur_id || !receptionForm.entrepot_id) {
      toast.error('Sélectionnez le fournisseur et l’entrepôt.');
      return;
    }
    setReceptionSaving(true);
    try {
      await magasinAPI.createReception({
        fournisseur_id: Number(receptionForm.fournisseur_id),
        entrepot_id: Number(receptionForm.entrepot_id),
        commande_fournisseur_id: receptionForm.commande_fournisseur_id
          ? Number(receptionForm.commande_fournisseur_id) : undefined,
        date_reception: receptionForm.date_reception || undefined,
        notes: receptionForm.notes || undefined,
      });
      toast.success('Bon de réception créé.');
      setShowCreateReception(false);
      setReceptionForm({
        fournisseur_id: '', entrepot_id: '', commande_fournisseur_id: '',
        date_reception: '', notes: '',
      });
      charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Création du bon impossible');
    } finally {
      setReceptionSaving(false);
    }
  };

  const ouvrirReception = async (id: number) => {
    try {
      const res = await magasinAPI.getReception(id);
      setDetailReception(res.data?.data ?? null);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Détail de réception indisponible');
    }
  };

  const ajouterLigneReception = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detailReception || !receptionLine.stock_id || !receptionLine.quantite_recue) return;
    if (Boolean(receptionLine.numero_lot.trim()) !== Boolean(receptionLine.date_peremption)) {
      toast.error('Saisissez ensemble le numéro de lot et sa date de péremption.');
      return;
    }
    setReceptionSaving(true);
    try {
      await magasinAPI.addReceptionLine(detailReception.id, {
        stock_id: Number(receptionLine.stock_id),
        quantite_recue: Number(receptionLine.quantite_recue),
        quantite_commandee: receptionLine.quantite_commandee
          ? Number(receptionLine.quantite_commandee) : undefined,
        prix_unitaire: receptionLine.prix_unitaire
          ? Number(receptionLine.prix_unitaire) : undefined,
        emplacement: receptionLine.emplacement || undefined,
        numero_lot: receptionLine.numero_lot || undefined,
        date_peremption: receptionLine.date_peremption || undefined,
      });
      toast.success('Ligne ajoutée au bon.');
      setReceptionLine({
        stock_id: '', quantite_recue: '', quantite_commandee: '',
        prix_unitaire: '', emplacement: '', numero_lot: '', date_peremption: '',
      });
      await ouvrirReception(detailReception.id);
      charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Ajout de ligne impossible');
    } finally {
      setReceptionSaving(false);
    }
  };

  const validerReception = async (reception: Reception) => {
    if (!window.confirm(`Valider ${reception.numero_bon} et augmenter les stocks ?`)) return;
    try {
      await magasinAPI.validateReception(reception.id);
      toast.success('Réception validée ; stocks augmentés.');
      setDetailReception(null);
      charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Validation impossible');
    }
  };

  const refuserReception = async (reception: Reception) => {
    const motif = window.prompt(`Motif obligatoire du refus de ${reception.numero_bon}`);
    if (motif === null) return;
    if (!motif.trim()) {
      toast.error('Le motif de refus est obligatoire.');
      return;
    }
    try {
      await magasinAPI.refuseReception(reception.id, motif.trim());
      toast.success('Réception refusée.');
      setDetailReception(null);
      charger();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Refus impossible');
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
        {canCreateCommandes && (
          <button onClick={() => setShowCreate(true)}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
            + Commande fournisseur
          </button>
        )}
      </div>

      <nav aria-label="Opérations de la chaîne logistique" className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-2">
        {[
          ['/procurement/orders', 'Achats & approbations'],
          ['/procurement/chaine', 'Cycle complet des achats'],
          ['/reception-mag3', 'Réceptions magasin'],
          ['/magasin/inventory', 'Stocks & inventaires'],
          ...(canReadNantissements
            ? [['/customer-service/nantissements', 'Financements BGF / silos gelés']]
            : []),
          ['/customer-service/retraits', 'Retraits clients'],
          ['/customer-service/transport', 'Demandes transport'],
          ['/transport-flotte/missions-dispatch', 'Planification transport'],
        ].map(([href, label]) => (
          <Link key={href} href={href}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-indigo-700 hover:bg-indigo-50">
            {label} →
          </Link>
        ))}
      </nav>

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {kpiCard(        'Valeur du stock', kpis?.valeur_stock_xaf != null
        ? `${Number(kpis.valeur_stock_xaf).toLocaleString('fr-FR')} XAF` : 'Non calculable',
        `${kpis?.articles_avec_prix ?? 0} articles valorisés`)}
        {kpiCard('Articles sans prix', String(kpis?.articles_sans_prix ?? '—'),
          'exclus de la valorisation')}
        {kpiCard('Commandes en retard', String(kpis?.commandes_fournisseur_en_retard ?? '—'),
          'livraison prévue dépassée')}
        {kpiCard('Délai moyen réception', kpis?.delai_moyen_reception_jours != null
        ? `${kpis.delai_moyen_reception_jours} j` : 'Non calculable',
          'commandes → réceptions réelles')}
        {kpiCard('Taux service retraits', kpis?.taux_service_retraits_pct != null
        ? `${kpis.taux_service_retraits_pct} %` : 'Non calculable')}
        {kpiCard('Transports qualifiés', kpis?.taux_qualification_transports_pct != null
        ? `${kpis.taux_qualification_transports_pct} %` : 'Non calculable')}
        {kpiCard('Missions terminées', kpis?.taux_missions_terminees_pct != null
        ? `${kpis.taux_missions_terminees_pct} %` : 'Non calculable')}
        {kpiCard('Péremptions actives', String(pipeline?.stock?.peremptions_actives ?? '—'))}
        {canReadNantissements && kpiCard('Nantissements actifs',
          String(pipeline?.stock?.nantissements_actifs ?? '—'),
          'quantités gelées jusqu’à levée')}
        {kpiCard('Articles sous seuil', String(pipeline?.stock?.articles_sous_seuil ?? '—'))}
        {kpiCard('Achats en cours', pipeline?.achats?.montant_commandes_en_cours_xaf != null
        ? `${Number(pipeline.achats.montant_commandes_en_cours_xaf).toLocaleString('fr-FR')} XAF` : '—')}
      </div>

      {/* Pipeline */}
      {pipeline && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {stageCard('Bons de commande', pipeline.achats?.bons_commande)}
        {stageCard('Commandes fournisseur', pipeline.achats?.commandes_fournisseur)}
        {stageCard('Réceptions magasin', pipeline.receptions?.bons_reception_magasin)}
        {stageCard('Réceptions acquisition', pipeline.receptions?.receptions_acquisition)}
          {stageCard('Demandes clients  retraits', pipeline.demandes_clients?.retraits)}
          {stageCard('Demandes clients  transport', pipeline.demandes_clients?.transports)}
          {stageCard('Missions transport', pipeline.transport?.missions)}
        {stageCard('Retours clients', pipeline.apres_vente?.retours_clients)}
        {stageCard('Litiges transporteur', pipeline.apres_vente?.litiges_transporteur)}
        </div>
      )}

      {/* Flux */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-bold text-slate-700">
          Flux documentaire (90 derniers jours)
        </div>
        <div className="px-4 py-3 flex flex-wrap gap-3 items-end border-b border-slate-100">
        <label className="text-xs text-slate-500">Période (jours)
          <input type="number" min="1" max="365" value={fluxJours}
            onChange={e => setFluxJours(e.target.value)}
            className="block mt-1 border border-slate-300 rounded-lg px-2 py-1.5 w-28" />
        </label>
        <label className="text-xs text-slate-500">Client
          <select value={fluxClientId} onChange={e => setFluxClientId(e.target.value)}
            className="block mt-1 border border-slate-300 rounded-lg px-2 py-1.5 min-w-48">
            <option value="">Tous les clients</option>
            {clients.map((client: any) => <option key={client.id} value={client.id}>{client.name ?? client.raison_sociale ?? `#${client.id}`}</option>)}
          </select>
        </label>
        <label className="text-xs text-slate-500">Fournisseur
          <select value={fluxFournisseurId} onChange={e => setFluxFournisseurId(e.target.value)}
            className="block mt-1 border border-slate-300 rounded-lg px-2 py-1.5 min-w-48">
            <option value="">Tous les fournisseurs</option>
            {fournisseurs.map((supplier: any) => <option key={supplier.id} value={supplier.id}>{supplier.name ?? supplier.raison_sociale ?? `#${supplier.id}`}</option>)}
          </select>
        </label>
        <span className="text-[11px] text-slate-400">Le filtre client/fournisseur ne s’applique qu’aux documents portant cette référence.</span>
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
                  {it.date ? new Date(it.date).toLocaleDateString('fr-FR') : ''}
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
      {canReadCommandes && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex flex-wrap gap-3 items-center justify-between">
          <div className="text-sm font-bold text-slate-700">Commandes fournisseurs</div>
          <div className="flex gap-2">
            <select value={commandeStatut} onChange={e => setCommandeStatut(e.target.value)}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-xs">
              <option value="">Tous les statuts</option>
              <option value="en_attente_approbation">En attente d’approbation</option>
              <option value="en_cours">En cours</option>
              <option value="partielle">Partielle</option>
              <option value="livree">Livrée</option>
              <option value="refuse">Refusée</option>
              <option value="annule">Annulée</option>
            </select>
            <select value={commandeFournisseurId} onChange={e => setCommandeFournisseurId(e.target.value)}
              className="border border-slate-300 rounded-lg px-2 py-1.5 text-xs">
              <option value="">Tous les fournisseurs</option>
              {fournisseurs.map((supplier: any) => <option key={supplier.id} value={supplier.id}>{supplier.name ?? supplier.raison_sociale ?? `#${supplier.id}`}</option>)}
            </select>
          </div>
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
                <td className="px-4 py-2 text-xs">{c.date_commande ?? ''}</td>
                <td className="px-4 py-2 text-xs">{c.date_livraison_prevue ?? ''}</td>
                <td className="px-4 py-2 text-right font-mono text-xs">
                  {c.montant_total != null ? `${Number(c.montant_total).toLocaleString('fr-FR')} ${c.devise ?? 'XAF'}` : ''}
                </td>
                <td className="px-4 py-2"><Badge statut={c.statut} /></td>
                <td className="px-4 py-2 text-right">
                  <button onClick={() => ouvrirDetailCommande(c)}
                    className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50 mr-1">
                    Détail
                  </button>
                  {canModifyCommandes && ['en_attente_approbation', 'en_cours'].includes(c.statut) && (
                    <button onClick={() => annuler(c)}
                      className="text-xs px-2 py-1 rounded border border-red-300 text-red-600 hover:bg-red-50">
                      Annuler
                    </button>
                  )}
                  {canApproveCommandes && c.statut === 'en_attente_approbation' && (
                    <>
                      <button onClick={() => approuver(c)}
                        className="text-xs px-2 py-1 rounded border border-emerald-300 text-emerald-700 hover:bg-emerald-50 mr-1">
                        Approuver
                      </button>
                      <button onClick={() => refuser(c)}
                        className="text-xs px-2 py-1 rounded border border-red-300 text-red-600 hover:bg-red-50">
                        Refuser
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}

      {/* Réceptions fournisseur */}
      {canReadReceptions && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
          <div>
            <div className="text-sm font-bold text-slate-700">Réceptions fournisseurs</div>
            <p className="text-[11px] text-slate-400">Contrôle des marchandises avant entrée réelle en stock.</p>
          </div>
          {canCreateReceptions && (
            <button type="button" onClick={() => setShowCreateReception(true)}
              className="px-3 py-1.5 rounded-lg border border-indigo-300 text-indigo-700 text-xs font-medium hover:bg-indigo-50">
              + Nouveau bon
            </button>
          )}
        </div>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-2">N° réception</th>
              <th className="px-4 py-2">Date</th>
              <th className="px-4 py-2">Commande</th>
              <th className="px-4 py-2">Statut</th>
              <th className="px-4 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {receptions.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-6 text-center text-slate-400">Aucun bon de réception.</td></tr>
            )}
            {receptions.map(r => (
              <tr key={r.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                <td className="px-4 py-2 font-mono text-xs font-medium">{r.numero_bon}</td>
                <td className="px-4 py-2 text-xs">{r.date_reception ?? '—'}</td>
                <td className="px-4 py-2 text-xs">
                  {r.commande_fournisseur_id ? `#${r.commande_fournisseur_id}` : 'Sans commande'}
                </td>
                <td className="px-4 py-2"><Badge statut={r.statut} /></td>
                <td className="px-4 py-2 text-right">
                  <button type="button" onClick={() => ouvrirReception(r.id)}
                    className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50 mr-1">
                    Contrôle
                  </button>
                  {canApproveReceptions && r.statut === 'en_attente' && (
                    <>
                      <button type="button" onClick={() => validerReception(r)}
                        className="text-xs px-2 py-1 rounded border border-emerald-300 text-emerald-700 hover:bg-emerald-50 mr-1">
                        Valider
                      </button>
                      <button type="button" onClick={() => refuserReception(r)}
                        className="text-xs px-2 py-1 rounded border border-red-300 text-red-600 hover:bg-red-50">
                        Refuser
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}

      {/* Modal création commande */}
      {showCreate && canCreateCommandes && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <form onSubmit={submit} className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <h3 className="text-lg font-semibold text-slate-800">Nouvelle commande fournisseur</h3>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Fournisseur *</label>
              <select required value={f.fournisseur_id} onChange={e => setF({ ...f, fournisseur_id: e.target.value })}
                className={inputCls}>
                <option value=""> Sélectionner </option>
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
                      <option value=""> Article (stock) </option>
                      {stocks.map((s: any) => (
                        <option key={s.id} value={s.id}>
                          {s.code_article}  {s.designation}
                        </option>
                      ))}
                    </select>
                    <input type="number" step="0.01" min="0.01" placeholder="Qté"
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
                <label className="block text-sm font-medium text-slate-700 mb-1">Devise</label>
                <input value={f.devise} onChange={e => setF({ ...f, devise: e.target.value.toUpperCase() })}
                  maxLength={10} required className={inputCls} />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Mode de paiement</label>
                <input value={f.mode_paiement} onChange={e => setF({ ...f, mode_paiement: e.target.value })}
                  className={inputCls} />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Conditions de paiement</label>
                <input value={f.conditions_paiement} onChange={e => setF({ ...f, conditions_paiement: e.target.value })}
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
      {showCreateReception && canCreateReceptions && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <form onSubmit={creerReception} className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 space-y-4">
            <h3 className="text-lg font-semibold text-slate-800">Nouveau bon de réception fournisseur</h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Fournisseur *</label>
                <select required value={receptionForm.fournisseur_id}
                  onChange={e => setReceptionForm({ ...receptionForm, fournisseur_id: e.target.value })}
                  className={inputCls}>
                  <option value="">Sélectionner</option>
                  {fournisseurs.map((fr: any) => (
                    <option key={fr.id} value={fr.id}>{fr.name ?? fr.raison_sociale ?? `#${fr.id}`}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Entrepôt *</label>
                <select required value={receptionForm.entrepot_id}
                  onChange={e => setReceptionForm({ ...receptionForm, entrepot_id: e.target.value })}
                  className={inputCls}>
                  <option value="">Sélectionner</option>
                  {entrepots.map((ent: any) => (
                    <option key={ent.id} value={ent.id}>{ent.nom ?? ent.name ?? ent.code ?? `#${ent.id}`}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Commande fournisseur</label>
                <select value={receptionForm.commande_fournisseur_id}
                  onChange={e => setReceptionForm({ ...receptionForm, commande_fournisseur_id: e.target.value })}
                  className={inputCls}>
                  <option value="">Sans liaison</option>
                  {commandes.filter(c => ['en_cours', 'partielle'].includes(c.statut)).map(c => (
                    <option key={c.id} value={c.id}>{c.numero_commande}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">Date réception</label>
                <input type="date" value={receptionForm.date_reception}
                  onChange={e => setReceptionForm({ ...receptionForm, date_reception: e.target.value })}
                  className={inputCls} />
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Notes</label>
              <textarea value={receptionForm.notes}
                onChange={e => setReceptionForm({ ...receptionForm, notes: e.target.value })}
                className={`${inputCls} min-h-20`} />
            </div>
            <div className="flex justify-end gap-3">
              <button type="button" onClick={() => setShowCreateReception(false)}
                className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Annuler</button>
              <button type="submit" disabled={receptionSaving}
                className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm disabled:opacity-50">
                {receptionSaving ? 'Création…' : 'Créer le bon'}
              </button>
            </div>
          </form>
        </div>
      )}
      {detailReception && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-4xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-start">
              <div>
                <h3 className="text-lg font-semibold">{detailReception.numero_bon}</h3>
                <p className="text-sm text-slate-500">
                  {detailReception.commande_fournisseur_id
                    ? `Commande #${detailReception.commande_fournisseur_id}`
                    : 'Réception sans commande'}
                </p>
              </div>
              <button type="button" onClick={() => setDetailReception(null)}
                className="text-slate-400 hover:text-slate-700 text-xl">×</button>
            </div>
            <div className="overflow-x-auto border rounded-lg">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="p-2 text-left">Article</th>
                    <th className="p-2 text-right">Reçu</th>
                    <th className="p-2 text-right">Commandé</th>
                    <th className="p-2 text-left">Lot / emplacement</th>
                    <th className="p-2">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  {(detailReception.lignes ?? []).map((line: any) => (
                    <tr key={line.id} className="border-t">
                      <td className="p-2">{line.designation ?? line.code_article ?? `Stock #${line.stock_id}`}</td>
                      <td className="p-2 text-right">{line.quantite_recue ?? '—'}</td>
                      <td className="p-2 text-right">{line.quantite_commandee ?? '—'}</td>
                      <td className="p-2 text-xs">{line.numero_lot || '—'} / {line.emplacement || '—'}</td>
                      <td className="p-2"><Badge statut={line.statut} /></td>
                    </tr>
                  ))}
                  {!detailReception.lignes?.length && (
                    <tr><td colSpan={5} className="p-4 text-center text-slate-400">Aucune ligne reçue.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
            {canModifyReceptions && detailReception.statut === 'en_attente' && (
              <form onSubmit={ajouterLigneReception} className="border-t pt-4 space-y-3">
                <div className="text-sm font-bold text-slate-700">Ajouter une ligne</div>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                  <select value={receptionLine.stock_id}
                    onChange={e => setReceptionLine({ ...receptionLine, stock_id: e.target.value })}
                    required className={inputCls}>
                    <option value="">Article / stock</option>
                    {stocks.filter((s: any) => s.entrepot_id === detailReception.entrepot_id).map((s: any) => (
                      <option key={s.id} value={s.id}>{s.code_article} - {s.designation}</option>
                    ))}
                  </select>
                  <input type="number" min="0.01" step="0.01" required placeholder="Quantité reçue"
                    value={receptionLine.quantite_recue}
                    onChange={e => setReceptionLine({ ...receptionLine, quantite_recue: e.target.value })}
                    className={inputCls} />
                  <input type="number" min="0" step="0.01" placeholder="Quantité commandée"
                    value={receptionLine.quantite_commandee}
                    onChange={e => setReceptionLine({ ...receptionLine, quantite_commandee: e.target.value })}
                    className={inputCls} />
                  <input type="number" min="0" step="0.01" placeholder="Prix unitaire"
                    value={receptionLine.prix_unitaire}
                    onChange={e => setReceptionLine({ ...receptionLine, prix_unitaire: e.target.value })}
                    className={inputCls} />
                  <input placeholder="Emplacement" value={receptionLine.emplacement}
                    onChange={e => setReceptionLine({ ...receptionLine, emplacement: e.target.value })}
                    className={inputCls} />
                  <input placeholder="N° lot" value={receptionLine.numero_lot}
                    onChange={e => setReceptionLine({ ...receptionLine, numero_lot: e.target.value })}
                    className={inputCls} />
                  <input type="date" value={receptionLine.date_peremption}
                    onChange={e => setReceptionLine({ ...receptionLine, date_peremption: e.target.value })}
                    className={inputCls} />
                  <button type="submit" disabled={receptionSaving}
                    className="px-3 py-2 bg-indigo-600 text-white rounded-lg text-sm disabled:opacity-50">
                    {receptionSaving ? 'Ajout…' : 'Ajouter'}
                  </button>
                </div>
              </form>
            )}
            {canApproveReceptions && detailReception.statut === 'en_attente' && (
              <div className="flex justify-end gap-2 border-t pt-4">
                <button type="button" onClick={() => validerReception(detailReception)}
                  className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm">
                  Valider en stock
                </button>
                <button type="button" onClick={() => refuserReception(detailReception)}
                  className="px-4 py-2 rounded-lg border border-red-300 text-red-600 text-sm">
                  Refuser
                </button>
              </div>
            )}
          </div>
        </div>
      )}
      {detailCommande && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex justify-between items-start">
              <div>
                <h3 className="text-lg font-semibold">{detailCommande.numero_commande}</h3>
                <p className="text-sm text-slate-500">{detailCommande.fournisseur_nom ?? `Fournisseur #${detailCommande.fournisseur_id}`}</p>
              </div>
              <button onClick={() => setDetailCommande(null)} className="text-slate-400 hover:text-slate-700 text-xl">×</button>
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div>Statut : <Badge statut={detailCommande.statut} /></div>
              <div>Montant : {detailCommande.montant_total != null ? `${Number(detailCommande.montant_total).toLocaleString('fr-FR')} ${detailCommande.devise ?? 'XAF'}` : 'Non calculable'}</div>
              <div>Date commande : {detailCommande.date_commande ?? '—'}</div>
              <div>Livraison prévue : {detailCommande.date_livraison_prevue ?? '—'}</div>
            </div>
            {detailCommande.notes && <p className="text-sm text-slate-600">{detailCommande.notes}</p>}
            <div className="overflow-x-auto border rounded-lg">
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs text-slate-500">
                  <tr><th className="p-2 text-left">Article</th><th className="p-2 text-right">Commandé</th><th className="p-2 text-right">Reçu</th><th className="p-2 text-right">Prix unitaire</th><th className="p-2">Statut</th></tr>
                </thead>
                <tbody>
                  {(detailCommande.lignes ?? []).map((line: any) => (
                    <tr key={line.id} className="border-t">
                      <td className="p-2">{line.designation ?? line.code_article ?? `Stock #${line.stock_id}`}</td>
                      <td className="p-2 text-right">{line.quantite_commandee ?? '—'}</td>
                      <td className="p-2 text-right">{line.quantite_recue ?? '—'}</td>
                      <td className="p-2 text-right">{line.prix_unitaire != null ? `${Number(line.prix_unitaire).toLocaleString('fr-FR')} ${detailCommande.devise ?? 'XAF'}` : '—'}</td>
                      <td className="p-2"><Badge statut={line.statut} /></td>
                    </tr>
                  ))}
                  {!detailCommande.lignes?.length && <tr><td colSpan={5} className="p-4 text-center text-slate-400">Aucune ligne détaillée.</td></tr>}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
