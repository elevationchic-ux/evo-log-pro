'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { useCan } from '@/hooks/useCan';
import { apiClient, customerServiceAPI, tiersAPI, masterDataAPI, acconageAPI } from '@/lib/api-client';
import { HistoriqueDossier, AssignControl } from '@/components/customer-service/HistoriqueDossier';

interface Vehicule { matricule: string; type?: string; quantite?: number }
interface Demande {
  id: number; reference: string;
  client_id: number; client_nom?: string;
  article_id: number; code_article?: string; produit?: string;
  quantite: number; unite: string; conditionnement?: string;
  poids_unitaire_kg?: number;
  entrepot_id?: number; entrepot_nom?: string;
  navire_id?: number; navire_nom?: string;
  use_camions_societe: boolean; vehicules: Vehicule[]; matricules: string[];
  canal: string; statut: string; date_demande?: string;
  motif_rejet?: string; motif_validation?: string; reference_bon?: string;
  assigne_a?: number | null; assigne_nom?: string;
  bon_livraison?: any; signatures?: Record<string, { nom?: string; date?: string }>;
  executable: boolean;
}

const STATUTS: Record<string, { label: string; cls: string }> = {
  bloquee: { label: 'Bloquée (proforma)', cls: 'bg-amber-100 text-amber-700' },
  validee: { label: 'Validée - exécutable', cls: 'bg-emerald-100 text-emerald-700' },
  en_execution: { label: 'En exécution', cls: 'bg-blue-100 text-blue-700' },
  executee: { label: 'Exécutée', cls: 'bg-slate-200 text-slate-600' },
  rejetee: { label: 'Rejetée', cls: 'bg-red-100 text-red-700' },
  annulee: { label: 'Annulée', cls: 'bg-slate-100 text-slate-500' },
};

const ROLES_SIGNATURE = [
  'representant_client', 'assureur_client', 'representant_fournisseur',
  'representant_societe', 'inspecteur_sgs', 'assureur_marchandise',
];

export default function DemandesRetraitPage() {
  const can = useCan();
  const canRead = can('service_client.commandes.read');
  const canCreate = can('service_client.commandes.create');
  const canApprove = can('service_client.commandes.approve');
  const canModify = can('service_client.commandes.modify');
  const [filtres, setFiltres] = useState({ code_article: '', date_debut: '', date_fin: '', navire_id: '', statut: '' });
  const [demandes, setDemandes] = useState<Demande[]>([]);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<Demande | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showSign, setShowSign] = useState<Demande | null>(null);

  // Referentiels pour les selects
  const [clients, setClients] = useState<any[]>([]);
  const [articles, setArticles] = useState<any[]>([]);
  const [entrepots, setEntrepots] = useState<any[]>([]);
  const [navires, setNavires] = useState<any[]>([]);

  const charger = useCallback(async () => {
    if (!canRead) {
      setDemandes([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (filtres.code_article) params.code_article = filtres.code_article;
      if (filtres.date_debut) params.date_debut = filtres.date_debut;
      if (filtres.date_fin) params.date_fin = filtres.date_fin;
      if (filtres.navire_id) params.navire_id = filtres.navire_id;
      if (filtres.statut) params.statut = filtres.statut;
      const res = await customerServiceAPI.listerDemandes(params);
      setDemandes(res.data?.data ?? []);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Chargement impossible');
    } finally {
      setLoading(false);
    }
  }, [canRead, filtres]);

  useEffect(() => { if (canRead) charger(); }, [canRead]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!canCreate) return;
    (async () => {
      const results = await Promise.allSettled([
        tiersAPI.getClients({ limit: 500 }),
        masterDataAPI.getArticles({ limit: 500 }),
        apiClient.get('/api/magasin/entrepots'),
        acconageAPI.getNavires({ limit: 500 }),
      ]);
      const pick = (r: any) => r.status === 'fulfilled' ? (r.value.data?.items ?? r.value.data ?? []) : [];
      setClients(pick(results[0]));
      setArticles(pick(results[1]));
      setEntrepots(pick(results[2]));
      setNavires(pick(results[3]));
      if (results.some(result => result.status === 'rejected')) {
        toast.error('Chargement des référentiels clients, articles, entrepôts ou navires impossible');
      }
    })();
  }, [canCreate]);

  const ouvrirDetail = async (d: Demande) => {
    try {
      const res = await customerServiceAPI.detailDemande(d.id);
      setDetail(res.data?.data ?? d);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Détail de la demande indisponible');
    }
  };

  const action = async (
    fn: () => Promise<any>,
    okMsg: string,
    garderDetail = false,
  ): Promise<boolean> => {
    try {
      await fn();
      toast.success(okMsg);
      if (!garderDetail) setDetail(null);
      await charger();
      return true;
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Action impossible');
      return false;
    }
  };

  const tonnage = (d: Demande) =>
    d.poids_unitaire_kg && d.unite === 'sacs' ? (d.quantite * d.poids_unitaire_kg) : null;

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Demandes de retrait - Customer Service</h1>
          <p className="text-sm text-slate-500 mt-1">
            Les demandes client (portail B2B ou saisie CS) restent <b>bloquées</b> tant que le
            customer service n'a pas vérifié la solvabilité. Une fois validées, le magasin peut les exécuter.
          </p>
        </div>
        {canCreate && <button onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
          + Nouvelle demande
        </button>}
      </div>

      {!canRead && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Vous n’avez pas la permission de consulter les demandes de retrait.
        </div>
      )}

      {/* Filtres : code article, plage de dates, navire, statut */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-2 md:grid-cols-5 gap-3">
        <input placeholder="Code article" value={filtres.code_article}
          onChange={e => setFiltres({ ...filtres, code_article: e.target.value })}
          onKeyDown={e => e.key === 'Enter' && charger()}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm" />
        <input type="date" value={filtres.date_debut}
          onChange={e => setFiltres({ ...filtres, date_debut: e.target.value })}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm" title="Date début" />
        <input type="date" value={filtres.date_fin}
          onChange={e => setFiltres({ ...filtres, date_fin: e.target.value })}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm" title="Date fin" />
        <select value={filtres.navire_id}
          onChange={e => setFiltres({ ...filtres, navire_id: e.target.value })}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous les navires</option>
          {navires.map((n: any) => <option key={n.id} value={n.id}>{n.nom}</option>)}
        </select>
        <select value={filtres.statut}
          onChange={e => setFiltres({ ...filtres, statut: e.target.value })}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous statuts</option>
          {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        <button onClick={charger} className="col-span-2 md:col-span-5 justify-self-end px-4 py-2 bg-slate-800 text-white rounded-lg text-sm hover:bg-slate-900">
          Rechercher
        </button>
      </div>

      {/* Tableau */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-3">Référence</th>
              <th className="px-4 py-3">Code article</th>
              <th className="px-4 py-3">Produit</th>
              <th className="px-4 py-3">Client</th>
              <th className="px-4 py-3">Matricules véhicules</th>
              <th className="px-4 py-3 text-right">Quantité</th>
              <th className="px-4 py-3 text-right">Tonnage</th>
              <th className="px-4 py-3">Navire</th>
              <th className="px-4 py-3">Statut</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Chargement...</td></tr>}
            {!loading && demandes.length === 0 && (
              <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">
                Aucune demande - saisissez un code article puis Rechercher (dates et navire optionnels).
              </td></tr>
            )}
            {demandes.map(d => {
              const st = STATUTS[d.statut] ?? { label: d.statut, cls: 'bg-slate-100 text-slate-600' };
              const t = tonnage(d);
              return (
                <tr key={d.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-mono text-xs">{d.reference}</td>
                  <td className="px-4 py-3 font-mono">{d.code_article ?? '-'}</td>
                  <td className="px-4 py-3">{d.produit ?? '-'}</td>
                  <td className="px-4 py-3">{d.client_nom ?? `#${d.client_id}`}</td>
                  <td className="px-4 py-3">
                    {d.matricules?.length
                      ? <span className="font-mono text-xs">{d.matricules.join(', ')}</span>
                      : <span className="text-slate-400 text-xs">{d.use_camions_societe ? 'Camions société' : '-'}</span>}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    {d.quantite.toLocaleString('fr-FR')} {d.unite}
                    {d.conditionnement && <div className="text-xs text-slate-400">{d.conditionnement}</div>}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    {t != null ? `${(t / 1000).toLocaleString('fr-FR')} t` : '-'}
                  </td>
                  <td className="px-4 py-3 text-xs">{d.navire_nom ?? '-'}</td>
                  <td className="px-4 py-3">
                    <span className={`text-xs px-2 py-1 rounded-full whitespace-nowrap ${st.cls}`}>{st.label}</span>
                  </td>
                  <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                    {canRead && <button onClick={() => ouvrirDetail(d)} className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50">Détail</button>}
                    {canApprove && d.statut === 'bloquee' && (
                      <button onClick={() => action(() => customerServiceAPI.validerDemande(d.id), 'Demande validée - débloquée pour le magasin')}
                        className="text-xs px-2 py-1 rounded bg-emerald-600 text-white hover:bg-emerald-700">Valider</button>
                    )}
                    {canModify && d.statut === 'validee' && (
                      <button onClick={() => action(() => customerServiceAPI.executerDemande(d.id), 'Commande exécutée - bon de livraison généré')}
                        className="text-xs px-2 py-1 rounded bg-indigo-600 text-white hover:bg-indigo-700">Exécuter</button>
                    )}
                    {canModify && d.statut === 'executee' && (
                      <button onClick={() => setShowSign(d)} className="text-xs px-2 py-1 rounded border border-indigo-300 text-indigo-700 hover:bg-indigo-50">Signer</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showCreate && canCreate && (
        <CreateModal clients={clients} articles={articles} entrepots={entrepots} navires={navires}
          onClose={() => setShowCreate(false)} onCreated={async () => { setShowCreate(false); await charger(); }} />
      )}

      {detail && <DetailModal d={detail} canApprove={canApprove} canModify={canModify}
        onClose={() => setDetail(null)}
        onAction={async (fn, msg) => {
          if (!await action(fn, msg, true)) return;
          try {
            const r = await customerServiceAPI.detailDemande(detail.id);
            setDetail(r.data?.data ?? null);
          } catch (e: any) {
            setDetail(null);
            toast.error(e?.response?.data?.detail || 'Action enregistrée, mais actualisation du dossier impossible');
          }
        }} />}

      {showSign && canModify && <SignModal d={showSign} onClose={() => setShowSign(null)}
        onSigned={async () => { setShowSign(null); await charger(); }} />}
    </div>
  );
}

// ─── Modal création ──────────────────────────────────────────────
function CreateModal({ clients, articles, entrepots, navires, onClose, onCreated }: any) {
  const [form, setForm] = useState({
    client_id: '', article_id: '', quantite: '', unite: 'sacs',
    conditionnement: '', entrepot_id: '', navire_id: '',
    use_camions_societe: false, notes: '',
  });
  const [vehicules, setVehicules] = useState<Vehicule[]>([]);
  const [saving, setSaving] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.client_id || !form.article_id || !form.quantite) {
      toast.error('Client, code article et quantité sont requis');
      return;
    }
    setSaving(true);
    try {
      await customerServiceAPI.creerDemande({
        client_id: Number(form.client_id),
        article_id: Number(form.article_id),
        quantite: Number(form.quantite),
        unite: form.unite,
        conditionnement: form.conditionnement || undefined,
        entrepot_id: form.entrepot_id ? Number(form.entrepot_id) : undefined,
        navire_id: form.navire_id ? Number(form.navire_id) : undefined,
        use_camions_societe: form.use_camions_societe,
        vehicules: vehicules.filter(v => v.matricule.trim()),
        notes: form.notes || undefined,
      });
      toast.success('Demande créée - bloquée en attente de validation CS');
      onCreated();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Création impossible');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <form onSubmit={submit} className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
        <h3 className="text-lg font-semibold text-slate-800">Nouvelle demande de retrait</h3>
        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm">Client *
            <select required value={form.client_id} onChange={e => setForm({ ...form, client_id: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Choisir --</option>
              {clients.map((c: any) => <option key={c.id} value={c.id}>{c.name ?? c.nom}</option>)}
            </select>
          </label>
          <label className="text-sm">Code article *
            <select required value={form.article_id} onChange={e => setForm({ ...form, article_id: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Choisir --</option>
              {articles.map((a: any) => <option key={a.id} value={a.id}>{a.code} - {a.designation}</option>)}
            </select>
          </label>
          <label className="text-sm">Quantité *
            <input required type="number" step="0.001" min="0.001" value={form.quantite}
              onChange={e => setForm({ ...form, quantite: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Unité
            <select value={form.unite} onChange={e => setForm({ ...form, unite: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="sacs">Sacs</option><option value="kg">Kg</option><option value="tonnes">Tonnes</option>
            </select>
          </label>
          <label className="text-sm">Conditionnement (ex : sac 25 kg)
            <input value={form.conditionnement} onChange={e => setForm({ ...form, conditionnement: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Entrepôt / magasin
            <select value={form.entrepot_id} onChange={e => setForm({ ...form, entrepot_id: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Tous / non précisé --</option>
              {entrepots.map((e: any) => <option key={e.id} value={e.id}>{e.nom ?? e.code}</option>)}
            </select>
          </label>
          <label className="text-sm col-span-2">Navire (optionnel - vide = tous)
            <select value={form.navire_id} onChange={e => setForm({ ...form, navire_id: e.target.value })}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Non précisé --</option>
              {navires.map((n: any) => <option key={n.id} value={n.id}>{n.nom}</option>)}
            </select>
          </label>
        </div>

        <div className="border-t border-slate-100 pt-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.use_camions_societe}
              onChange={e => setForm({ ...form, use_camions_societe: e.target.checked })} />
            Utiliser les camions de la société (transport inclus)
          </label>
          {!form.use_camions_societe && (
            <div className="mt-3 space-y-2">
              <div className="text-sm font-medium text-slate-700">Véhicules du client (matricules)</div>
              {vehicules.map((v, i) => (
                <div key={i} className="flex gap-2">
                  <input placeholder="Matricule" value={v.matricule}
                    onChange={e => setVehicules(vehicules.map((x, j) => j === i ? { ...x, matricule: e.target.value } : x))}
                    className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-sm" />
                  <input placeholder="Qté" type="number" value={v.quantite ?? ''}
                    onChange={e => setVehicules(vehicules.map((x, j) => j === i ? { ...x, quantite: e.target.value ? Number(e.target.value) : undefined } : x))}
                    className="w-24 border border-slate-300 rounded-lg px-3 py-2 text-sm" />
                  <button type="button" onClick={() => setVehicules(vehicules.filter((_, j) => j !== i))}
                    className="text-red-500 text-sm px-2">✕</button>
                </div>
              ))}
              <button type="button" onClick={() => setVehicules([...vehicules, { matricule: '', type: 'camion' }])}
                className="text-sm text-indigo-600 hover:underline">+ Ajouter un véhicule</button>
            </div>
          )}
        </div>

        <label className="block text-sm">Notes
          <textarea value={form.notes} onChange={e => setForm({ ...form, notes: e.target.value })}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" rows={2} />
        </label>

        <div className="flex justify-end gap-3 pt-2">
          <button type="button" onClick={onClose} className="px-4 py-2 text-sm rounded-lg border border-slate-300 text-slate-600">Annuler</button>
          <button type="submit" disabled={saving}
            className="px-4 py-2 text-sm rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50">
            {saving ? 'Création...' : 'Créer (bloquée)'}
          </button>
        </div>
      </form>
    </div>
  );
}

// ─── Modal détail / actions CS ──────────────────────────────────
function DetailModal({ d, canApprove, canModify, onClose, onAction }: {
  d: Demande;
  canApprove: boolean;
  canModify: boolean;
  onClose: () => void;
  onAction: (fn: () => Promise<any>, msg: string) => Promise<void>;
}) {
  const [solvabilite, setSolvabilite] = useState<any>(null);
  const [solvabiliteErreur, setSolvabiliteErreur] = useState(false);
  const [motif, setMotif] = useState('');

  useEffect(() => {
    if (d?.client_id) {
      setSolvabilite(null);
      setSolvabiliteErreur(false);
      customerServiceAPI.solvabiliteClient(d.client_id)
        .then(r => setSolvabilite(r.data?.data ?? null))
        .catch((e: any) => {
          setSolvabiliteErreur(true);
          toast.error(e?.response?.data?.detail || 'Vérification de solvabilité impossible');
        });
    }
  }, [d?.client_id]);

  const st = STATUTS[d.statut] ?? { label: d.statut, cls: '' };
  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-3xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between">
          <div>
            <h3 className="text-lg font-semibold font-mono">{d.reference}</h3>
            <span className={`text-xs px-2 py-1 rounded-full ${st.cls}`}>{st.label}</span>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-slate-600 text-xl">×</button>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-3 gap-3 text-sm">
          <div><span className="text-slate-500">Client :</span> {d.client_nom ?? d.client_id}</div>
          <div><span className="text-slate-500">Article :</span> <span className="font-mono">{d.code_article}</span> - {d.produit}</div>
          <div><span className="text-slate-500">Quantité :</span> {d.quantite} {d.unite} {d.conditionnement ? `(${d.conditionnement})` : ''}</div>
          <div><span className="text-slate-500">Entrepôt :</span> {d.entrepot_nom ?? '-'}</div>
          <div><span className="text-slate-500">Navire :</span> {d.navire_nom ?? 'Non précisé'}</div>
          <div><span className="text-slate-500">Canal :</span> {d.canal}</div>
          <div className="col-span-2"><span className="text-slate-500">Véhicules :</span>
            {d.use_camions_societe ? 'Camions de la société' : (d.matricules?.length ? d.matricules.join(', ') : '-')}
          </div>
          <div><span className="text-slate-500">Assigné à :</span> {(d as any).assigne_nom ?? 'Non assigné'}</div>
        </div>

        <HistoriqueDossier entiteType="demande_retrait" entiteId={d.id} />

        {/* Solvabilité */}
        <div className="border rounded-lg p-3 text-sm">
          <div className="font-medium mb-1">Solvabilité client (factures impayées)</div>
          {solvabilite == null && !solvabiliteErreur && <div className="text-slate-400">Vérification...</div>}
          {solvabiliteErreur && <div className="text-red-600">Vérification indisponible ; ne validez pas sans confirmation.</div>}
          {solvabilite && (
            solvabilite.en_regle
              ? <div className="text-emerald-700">En règle - aucune facture impayée.</div>
              : <div className="text-red-600">
                  {solvabilite.nb_factures_impayees} facture(s) impayée(s) - {solvabilite.montant_du.toLocaleString('fr-FR')} XAF dû.
                  <ul className="mt-1 text-xs text-slate-500 list-disc list-inside">
                    {solvabilite.factures_impayees.slice(0, 5).map((f: any, i: number) =>
                      <li key={i}>{f.numero} ({f.statut}) - {f.montant_ttc?.toLocaleString('fr-FR')} XAF</li>)}
                  </ul>
                </div>
          )}
        </div>

        {d.motif_rejet && <div className="text-sm text-red-600 bg-red-50 rounded-lg p-3">Motif de rejet : {d.motif_rejet}</div>}
        {d.motif_validation && <div className="text-sm text-emerald-700 bg-emerald-50 rounded-lg p-3">Validation : {d.motif_validation}</div>}

        {/* Bon de livraison */}
        {d.bon_livraison && (
          <div className="border rounded-lg p-3 text-sm space-y-2">
            <div className="font-medium">Bon de livraison {d.reference_bon}</div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <div>Client : {d.bon_livraison.client}</div>
              <div>Quantité : {d.bon_livraison.quantite} {d.bon_livraison.unite}</div>
              <div>Entrepôt : {d.bon_livraison.entrepot}</div>
              <div>Navire : {d.bon_livraison.navire ?? '-'}</div>
            </div>
            <div>
              <div className="text-xs font-medium text-slate-500 mb-1">Signatures :</div>
              {ROLES_SIGNATURE.map(r => {
                const s = d.signatures?.[r];
                return (
                  <div key={r} className="flex justify-between text-xs border-b border-slate-50 py-1">
                    <span className="text-slate-600 capitalize">{r.replace(/_/g, ' ')}</span>
                    <span className={s?.nom ? 'text-emerald-700' : 'text-slate-400'}>
                      {s?.nom ? `${s.nom} (${(s.date ?? '').slice(0, 10)})` : 'À signer'}
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
          {canModify && <AssignControl
            current={d.assigne_a ?? null}
            onAssign={(uid) => onAction(() => customerServiceAPI.assignerDemande(d.id, uid), uid ? 'Dossier assigné' : 'Dossier désassigné')}
          />}
          {canApprove && d.statut === 'bloquee' && (
            <>
              <input placeholder="Motif validation (optionnel)" value={motif}
                onChange={e => setMotif(e.target.value)}
                className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-sm" />
              <button onClick={() => onAction(() => customerServiceAPI.validerDemande(d.id, motif || undefined), 'Demande validée')}
                className="px-4 py-2 bg-emerald-600 text-white rounded-lg text-sm hover:bg-emerald-700">Valider (CS)</button>
              <button onClick={() => {
                const m = prompt('Motif du rejet (obligatoire)');
                if (m === null) return;
                if (!m.trim()) { toast.error('Le motif du rejet est obligatoire'); return; }
                onAction(() => customerServiceAPI.rejeterDemande(d.id, m.trim()), 'Demande rejetée');
              }}
                className="px-4 py-2 bg-red-600 text-white rounded-lg text-sm hover:bg-red-700">Rejeter</button>
            </>
          )}
          {canModify && d.statut === 'validee' && (
            <button onClick={() => onAction(() => customerServiceAPI.executerDemande(d.id), 'Commande exécutée')}
              className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">Exécuter la commande</button>
          )}
          {canModify && (d.statut === 'bloquee' || d.statut === 'validee') && (
            <button onClick={() => onAction(() => customerServiceAPI.annulerDemande(d.id), 'Demande annulée')}
              className="px-4 py-2 border border-slate-300 text-slate-600 rounded-lg text-sm hover:bg-slate-50">Annuler</button>
          )}
          <button onClick={onClose} className="ml-auto px-4 py-2 border border-slate-300 text-slate-600 rounded-lg text-sm">Fermer</button>
        </div>
      </div>
    </div>
  );
}

// ─── Modal signatures BL ────────────────────────────────────────
function SignModal({ d, onClose, onSigned }: any) {
  const [role, setRole] = useState('representant_client');
  const [nom, setNom] = useState('');
  const [saving, setSaving] = useState(false);

  const signer = async () => {
    if (!nom.trim()) { toast.error('Nom du signataire requis'); return; }
    setSaving(true);
    try {
      await customerServiceAPI.signerBon(d.id, role, nom.trim());
      toast.success('Signature enregistrée');
      onSigned();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Signature impossible');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 space-y-4">
        <h3 className="text-lg font-semibold">Signer le bon {d.reference_bon}</h3>
        <label className="block text-sm">Rôle signataire
          <select value={role} onChange={e => setRole(e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
            {ROLES_SIGNATURE.map(r => <option key={r} value={r}>{r.replace(/_/g, ' ')}</option>)}
          </select>
        </label>
        <label className="block text-sm">Nom du signataire
          <input value={nom} onChange={e => setNom(e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
        </label>
        <div className="flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Annuler</button>
          <button onClick={signer} disabled={saving}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
            {saving ? '...' : 'Signer'}
          </button>
        </div>
      </div>
    </div>
  );
}
