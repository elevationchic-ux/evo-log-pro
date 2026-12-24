'use client';

import React, { useEffect, useState } from 'react';
import {
  Package,
  Truck,
  Plus,
  X,
  Lock,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import { b2bPortalAPI, magasinAPI } from '@/lib/api-client';
import { useB2bClient } from '@/hooks/useB2bClient';
import { toast } from 'sonner';

type Tab = 'retraits' | 'transport';

const STATUT_STYLE: Record<string, string> = {
  bloquee: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
  validee: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  en_execution: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
  executee: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  rejetee: 'bg-red-500/10 text-red-400 border-red-500/20',
  annulee: 'bg-slate-500/10 text-slate-400 border-slate-500/20',
  soumise: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
  tarifee: 'bg-blue-500/10 text-blue-400 border-blue-500/20',
  confirmee: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  refusee: 'bg-red-500/10 text-red-400 border-red-500/20',
};

const UNITES = ['sacs', 'kg', 'tonnes', 'palettes', 'colis'];

function StatutBadge({ statut }: { statut?: string }) {
  const s = statut || 'inconnu';
  return (
    <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${STATUT_STYLE[s] || 'bg-slate-500/10 text-slate-400 border-slate-500/20'}`}>
      {s.replace('_', ' ')}
    </span>
  );
}

export default function DemandesPortailB2B() {
  const { clients, clientId, setClientId, clientLabel } = useB2bClient();
  const [tab, setTab] = useState<Tab>('retraits');

  const [retraits, setRetraits] = useState<any[]>([]);
  const [transports, setTransports] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const [entrepots, setEntrepots] = useState<any[]>([]);
  const [modalRetrait, setModalRetrait] = useState(false);
  const [modalTransport, setModalTransport] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [fRetrait, setFRetrait] = useState({
    code_article: '', quantite: '', unite: 'sacs', conditionnement: '',
    entrepot_id: '', use_camions_societe: false, matricules: '', notes: '',
  });
  const [fTransport, setFTransport] = useState({
    code_article: '', nb_camions: '', type_camion: '', origine: '',
    destination: '', point_dechargement: '', date_debut: '', date_fin: '',
    quantite: '', unite: 'sacs', tonnage: '', notes: '',
  });

  useEffect(() => {
    if (!clientId) return;
    loadAll(clientId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clientId, tab]);

  // Referentiel entrepots : charge si le compte a le droit de lecture,
  // sinon le select est masque (le backend accepte entrepot_id absent).
  useEffect(() => {
    magasinAPI.getEntrepots({ limit: 100 })
      .then(r => {
        const d = r.data;
        setEntrepots(Array.isArray(d) ? d : (d?.items || d?.entrepots || []));
      })
      .catch(() => setEntrepots([]));
  }, []);

  const loadAll = async (cid: number) => {
    setLoading(true);
    try {
      if (tab === 'retraits') {
        const res = await b2bPortalAPI.getDemandesRetrait(cid);
        const d = res.data;
        setRetraits(Array.isArray(d) ? d : (d?.data || []));
      } else {
        const res = await b2bPortalAPI.getDemandesTransport(cid);
        const d = res.data;
        setTransports(Array.isArray(d) ? d : (d?.data || []));
      }
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur de chargement des demandes');
    } finally {
      setLoading(false);
    }
  };

  const submitRetrait = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!clientId) { toast.error('Sélectionnez d\'abord un compte client.'); return; }
    if (!fRetrait.code_article.trim() || !fRetrait.quantite) {
      toast.error('Code article et quantité sont requis.'); return;
    }
    setSubmitting(true);
    try {
      const matricules = fRetrait.use_camions_societe
        ? []
        : fRetrait.matricules.split('\n').map(m => m.trim()).filter(Boolean).map(matricule => ({ matricule }));
      await b2bPortalAPI.createDemandeRetrait({
        client_id: clientId,
        code_article: fRetrait.code_article.trim(),
        quantite: parseFloat(fRetrait.quantite),
        unite: fRetrait.unite,
        conditionnement: fRetrait.conditionnement || undefined,
        entrepot_id: fRetrait.entrepot_id ? parseInt(fRetrait.entrepot_id, 10) : undefined,
        use_camions_societe: fRetrait.use_camions_societe,
        vehicules: matricules,
        notes: fRetrait.notes || undefined,
      });
      toast.success('Demande de retrait enregistrée — en attente de validation du service client.');
      setModalRetrait(false);
      setFRetrait({ code_article: '', quantite: '', unite: 'sacs', conditionnement: '', entrepot_id: '', use_camions_societe: false, matricules: '', notes: '' });
      loadAll(clientId);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur lors de la création de la demande.');
    } finally {
      setSubmitting(false);
    }
  };

  const submitTransport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!clientId) { toast.error('Sélectionnez d\'abord un compte client.'); return; }
    const hasBesoin = fTransport.nb_camions || fTransport.origine || fTransport.destination || fTransport.code_article || fTransport.tonnage;
    if (!hasBesoin) {
      toast.error('Décrivez le besoin : camions, trajet, marchandise ou tonnage.'); return;
    }
    setSubmitting(true);
    try {
      await b2bPortalAPI.createDemandeTransport({
        client_id: clientId,
        code_article: fTransport.code_article || undefined,
        nb_camions: fTransport.nb_camions ? parseInt(fTransport.nb_camions, 10) : undefined,
        type_camion: fTransport.type_camion || undefined,
        origine: fTransport.origine || undefined,
        destination: fTransport.destination || undefined,
        point_dechargement: fTransport.point_dechargement || undefined,
        date_debut: fTransport.date_debut || undefined,
        date_fin: fTransport.date_fin || undefined,
        quantite: fTransport.quantite ? parseFloat(fTransport.quantite) : undefined,
        unite: fTransport.unite,
        tonnage: fTransport.tonnage ? parseFloat(fTransport.tonnage) : undefined,
        notes: fTransport.notes || undefined,
      });
      toast.success('Besoin de transport déclaré — le service client vous recontacte pour la tarification.');
      setModalTransport(false);
      setFTransport({ code_article: '', nb_camions: '', type_camion: '', origine: '', destination: '', point_dechargement: '', date_debut: '', date_fin: '', quantite: '', unite: 'sacs', tonnage: '', notes: '' });
      loadAll(clientId);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur lors de la création de la demande.');
    } finally {
      setSubmitting(false);
    }
  };

  const inputCls = 'w-full px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-violet-500';
  const labelCls = 'block text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1';

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* Header */}
      <div className="bg-gradient-to-r from-slate-900 to-violet-950 border border-violet-500/30 p-6 rounded-3xl shadow-xl backdrop-blur-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-black tracking-wider uppercase bg-violet-500/20 text-violet-300 border border-violet-500/30">
                Portail Client · Service Client
              </span>
              <span className="font-mono text-xs text-amber-400 font-bold bg-slate-950 px-2 py-0.5 rounded border border-slate-800">
                T-Code : KB2B_CS
              </span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-black text-slate-100 flex items-center gap-3">
              <Package className="w-8 h-8 text-violet-400" />
              Demandes de Retrait & Transport
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Déclarez vos retraits de marchandise et vos besoins de transport. Toute demande arrive
              « en attente » : le service client vérifie votre situation avant de débloquer l'exécution.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {clients.length > 0 && (
              <select
                value={clientId ?? ''}
                onChange={(e) => setClientId(e.target.value ? Number(e.target.value) : null)}
                className="px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-slate-200 focus:outline-none focus:border-violet-500"
              >
                <option value="">-- Compte client --</option>
                {clients.map(c => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
              </select>
            )}
            {tab === 'retraits' ? (
              <button
                onClick={() => setModalRetrait(true)}
                disabled={!clientId}
                className="px-4 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-violet-600/30 transition-all cursor-pointer disabled:opacity-50"
              >
                <Plus className="w-4 h-4" /> Nouvelle demande de retrait
              </button>
            ) : (
              <button
                onClick={() => setModalTransport(true)}
                disabled={!clientId}
                className="px-4 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-violet-600/30 transition-all cursor-pointer disabled:opacity-50"
              >
                <Plus className="w-4 h-4" /> Nouveau besoin transport
              </button>
            )}
          </div>
        </div>

        {/* Tabs */}
        <div className="mt-6 flex gap-2">
          {([['retraits', 'Retraits de marchandise', Package], ['transport', 'Besoins de transport', Truck]] as const).map(([k, label, Icon]) => (
            <button
              key={k}
              onClick={() => setTab(k)}
              className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-2 transition-all cursor-pointer ${
                tab === k
                  ? 'bg-violet-600 text-white shadow-lg shadow-violet-600/30'
                  : 'bg-slate-950 text-slate-400 border border-slate-800 hover:border-slate-700'
              }`}
            >
              <Icon className="w-4 h-4" /> {label}
            </button>
          ))}
        </div>
      </div>

      {/* Liste */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl overflow-hidden">
        {loading ? (
          <div className="p-10 text-center text-xs text-slate-500">Chargement…</div>
        ) : tab === 'retraits' ? (
          retraits.length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">
              {clientId ? 'Aucune demande de retrait pour ce compte.' : 'Sélectionnez un compte client.'}
            </div>
          ) : (
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-left text-slate-500 uppercase tracking-wider">
                  <th className="px-4 py-3">Référence</th>
                  <th className="px-4 py-3">Article</th>
                  <th className="px-4 py-3">Quantité</th>
                  <th className="px-4 py-3">Magasin / Navire</th>
                  <th className="px-4 py-3">Véhicules</th>
                  <th className="px-4 py-3">Statut</th>
                  <th className="px-4 py-3">Date</th>
                </tr>
              </thead>
              <tbody>
                {retraits.map(r => (
                  <tr key={r.id} className="border-b border-slate-800/60 hover:bg-slate-800/30">
                    <td className="px-4 py-3 font-mono font-bold text-violet-400">{r.reference || `#${r.id}`}</td>
                    <td className="px-4 py-3 text-slate-200">{r.code_article || '—'} <span className="text-slate-500">{r.produit || ''}</span></td>
                    <td className="px-4 py-3 font-mono text-slate-200">{Number(r.quantite).toLocaleString('fr-FR')} {r.unite}</td>
                    <td className="px-4 py-3 text-slate-400">{r.entrepot_nom || '—'}{r.navire_nom ? ` · ${r.navire_nom}` : ''}</td>
                    <td className="px-4 py-3 text-slate-400">{r.use_camions_societe ? 'Camions société' : (r.matricules || []).join(', ') || '—'}</td>
                    <td className="px-4 py-3"><StatutBadge statut={r.statut} /></td>
                    <td className="px-4 py-3 text-slate-500">{r.date_demande ? new Date(r.date_demande).toLocaleDateString('fr-FR') : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        ) : transports.length === 0 ? (
          <div className="p-10 text-center text-xs text-slate-500">
            {clientId ? 'Aucune demande de transport pour ce compte.' : 'Sélectionnez un compte client.'}
          </div>
        ) : (
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-left text-slate-500 uppercase tracking-wider">
                <th className="px-4 py-3">Référence</th>
                <th className="px-4 py-3">Besoin</th>
                <th className="px-4 py-3">Trajet</th>
                <th className="px-4 py-3">Tarif</th>
                <th className="px-4 py-3">Statut</th>
                <th className="px-4 py-3">Date</th>
              </tr>
            </thead>
            <tbody>
              {transports.map(t => (
                <tr key={t.id} className="border-b border-slate-800/60 hover:bg-slate-800/30">
                  <td className="px-4 py-3 font-mono font-bold text-violet-400">{t.reference || `#${t.id}`}</td>
                  <td className="px-4 py-3 text-slate-200">
                    {t.nb_camions ? `${t.nb_camions} camion(s)` : '—'}
                    {t.code_article ? ` · ${t.code_article}` : ''}
                    {t.quantite ? ` · ${Number(t.quantite).toLocaleString('fr-FR')} ${t.unite}` : ''}
                    {t.tonnage ? ` · ${t.tonnage} t` : ''}
                  </td>
                  <td className="px-4 py-3 text-slate-400">{t.origine || '—'} → {t.destination || '—'}</td>
                  <td className="px-4 py-3 font-mono text-emerald-400">
                    {t.prix_forfait != null ? `${Number(t.prix_forfait).toLocaleString('fr-FR')} XAF` : 'À tarifer'}
                  </td>
                  <td className="px-4 py-3"><StatutBadge statut={t.statut} /></td>
                  <td className="px-4 py-3 text-slate-500">{t.date_demande ? new Date(t.date_demande).toLocaleDateString('fr-FR') : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Modal retrait */}
      {modalRetrait && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4">
          <form onSubmit={submitRetrait} className="bg-slate-900 border border-slate-700 rounded-3xl p-6 w-full max-w-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-black text-slate-100 flex items-center gap-2">
                <Package className="w-5 h-5 text-violet-400" /> Demande de retrait
              </h3>
              <button type="button" onClick={() => setModalRetrait(false)} className="text-slate-500 hover:text-slate-300 cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Code article *</label>
                <input className={`${inputCls} font-mono`} value={fRetrait.code_article}
                  onChange={e => setFRetrait({ ...fRetrait, code_article: e.target.value })}
                  placeholder="Ex : RIZ-25KG" required />
              </div>
              <div>
                <label className={labelCls}>Quantité *</label>
                <input className={inputCls} type="number" step="0.01" min="0.01" value={fRetrait.quantite}
                  onChange={e => setFRetrait({ ...fRetrait, quantite: e.target.value })} required />
              </div>
              <div>
                <label className={labelCls}>Unité</label>
                <select className={inputCls} value={fRetrait.unite}
                  onChange={e => setFRetrait({ ...fRetrait, unite: e.target.value })}>
                  {UNITES.map(u => <option key={u} value={u}>{u}</option>)}
                </select>
              </div>
              <div>
                <label className={labelCls}>Conditionnement</label>
                <input className={inputCls} value={fRetrait.conditionnement}
                  onChange={e => setFRetrait({ ...fRetrait, conditionnement: e.target.value })}
                  placeholder="Ex : sac 50 kg" />
              </div>
              {entrepots.length > 0 && (
                <div className="sm:col-span-2">
                  <label className={labelCls}>Magasin / Entrepôt</label>
                  <select className={inputCls} value={fRetrait.entrepot_id}
                    onChange={e => setFRetrait({ ...fRetrait, entrepot_id: e.target.value })}>
                    <option value="">— Tous / à préciser par le CS —</option>
                    {entrepots.map((en: any) => (
                      <option key={en.id} value={en.id}>{en.nom || en.code || `Entrepôt #${en.id}`}</option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
              <input type="checkbox" checked={fRetrait.use_camions_societe}
                onChange={e => setFRetrait({ ...fRetrait, use_camions_societe: e.target.checked })}
                className="accent-violet-500" />
              Utiliser les camions de la société
            </label>

            {!fRetrait.use_camions_societe && (
              <div>
                <label className={labelCls}>Matricules des véhicules qui viendront charger (un par ligne)</label>
                <textarea className={`${inputCls} font-mono`} rows={3} value={fRetrait.matricules}
                  onChange={e => setFRetrait({ ...fRetrait, matricules: e.target.value })}
                  placeholder={'CM-1234-AB\nLT-5678-CD'} />
              </div>
            )}

            <div>
              <label className={labelCls}>Notes</label>
              <textarea className={inputCls} rows={2} value={fRetrait.notes}
                onChange={e => setFRetrait({ ...fRetrait, notes: e.target.value })} />
            </div>

            <div className="flex items-center gap-2 text-[11px] text-slate-500 bg-slate-950/60 border border-slate-800 rounded-xl p-3">
              <Lock className="w-4 h-4 text-amber-400 shrink-0" />
              La demande reste <strong>bloquée</strong> tant que le service client n'a pas vérifié votre situation (factures, magasinage). Vous serez notifié à chaque étape.
            </div>

            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setModalRetrait(false)}
                className="px-4 py-2.5 rounded-xl bg-slate-800 text-slate-300 text-xs font-bold hover:bg-slate-700 cursor-pointer">
                Annuler
              </button>
              <button type="submit" disabled={submitting}
                className="px-5 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold disabled:opacity-50 cursor-pointer">
                {submitting ? 'Envoi…' : 'Soumettre la demande'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal transport */}
      {modalTransport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 backdrop-blur-sm p-4">
          <form onSubmit={submitTransport} className="bg-slate-900 border border-slate-700 rounded-3xl p-6 w-full max-w-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-black text-slate-100 flex items-center gap-2">
                <Truck className="w-5 h-5 text-violet-400" /> Besoin de transport
              </h3>
              <button type="button" onClick={() => setModalTransport(false)} className="text-slate-500 hover:text-slate-300 cursor-pointer">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className={labelCls}>Nombre de camions</label>
                <input className={inputCls} type="number" min="1" value={fTransport.nb_camions}
                  onChange={e => setFTransport({ ...fTransport, nb_camions: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Type de camion</label>
                <input className={inputCls} value={fTransport.type_camion}
                  onChange={e => setFTransport({ ...fTransport, type_camion: e.target.value })}
                  placeholder="Ex : 26T, 40T, plateau" />
              </div>
              <div>
                <label className={labelCls}>Origine</label>
                <input className={inputCls} value={fTransport.origine}
                  onChange={e => setFTransport({ ...fTransport, origine: e.target.value })}
                  placeholder="Ex : Port de Douala" />
              </div>
              <div>
                <label className={labelCls}>Destination</label>
                <input className={inputCls} value={fTransport.destination}
                  onChange={e => setFTransport({ ...fTransport, destination: e.target.value })}
                  placeholder="Ex : Yaoundé" />
              </div>
              <div>
                <label className={labelCls}>Point de déchargement</label>
                <input className={inputCls} value={fTransport.point_dechargement}
                  onChange={e => setFTransport({ ...fTransport, point_dechargement: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Code article (optionnel)</label>
                <input className={`${inputCls} font-mono`} value={fTransport.code_article}
                  onChange={e => setFTransport({ ...fTransport, code_article: e.target.value })}
                  placeholder="Ex : RIZ-25KG" />
              </div>
              <div>
                <label className={labelCls}>Quantité</label>
                <input className={inputCls} type="number" step="0.01" min="0" value={fTransport.quantite}
                  onChange={e => setFTransport({ ...fTransport, quantite: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Unité</label>
                <select className={inputCls} value={fTransport.unite}
                  onChange={e => setFTransport({ ...fTransport, unite: e.target.value })}>
                  {UNITES.map(u => <option key={u} value={u}>{u}</option>)}
                </select>
              </div>
              <div>
                <label className={labelCls}>Tonnage</label>
                <input className={inputCls} type="number" step="0.01" min="0" value={fTransport.tonnage}
                  onChange={e => setFTransport({ ...fTransport, tonnage: e.target.value })}
                  placeholder="Tonnage total" />
              </div>
              <div>
                <label className={labelCls}>Date début souhaitée</label>
                <input className={inputCls} type="date" value={fTransport.date_debut}
                  onChange={e => setFTransport({ ...fTransport, date_debut: e.target.value })} />
              </div>
              <div>
                <label className={labelCls}>Date fin souhaitée</label>
                <input className={inputCls} type="date" value={fTransport.date_fin}
                  onChange={e => setFTransport({ ...fTransport, date_fin: e.target.value })} />
              </div>
            </div>

            <div>
              <label className={labelCls}>Notes</label>
              <textarea className={inputCls} rows={2} value={fTransport.notes}
                onChange={e => setFTransport({ ...fTransport, notes: e.target.value })} />
            </div>

            <div className="flex items-center gap-2 text-[11px] text-slate-500 bg-slate-950/60 border border-slate-800 rounded-xl p-3">
              <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              Aucun tarif n'est affiché ici : le service client vous recontacte pour convenir du prix (forfait) avant confirmation.
            </div>

            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setModalTransport(false)}
                className="px-4 py-2.5 rounded-xl bg-slate-800 text-slate-300 text-xs font-bold hover:bg-slate-700 cursor-pointer">
                <XCircle className="w-4 h-4 inline mr-1" /> Annuler
              </button>
              <button type="submit" disabled={submitting}
                className="px-5 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold disabled:opacity-50 cursor-pointer">
                {submitting ? 'Envoi…' : 'Déclarer le besoin'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
