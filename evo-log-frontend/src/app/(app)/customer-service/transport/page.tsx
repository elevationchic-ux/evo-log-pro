'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { useCan } from '@/hooks/useCan';
import { demandeTransportAPI, tiersAPI, masterDataAPI } from '@/lib/api-client';
import { HistoriqueDossier, AssignControl } from '@/components/customer-service/HistoriqueDossier';

interface Demande {
  id: number; reference: string;
  client_id: number; client_nom?: string;
  nb_camions?: number; type_camion?: string;
  origine?: string; destination?: string; point_dechargement?: string;
  date_debut?: string; date_fin?: string;
  quantite?: number; unite: string; tonnage?: number;
  code_article?: string; designation_article?: string;
  mode_tarif: string; prix_forfait?: number; tarif_motif?: string;
  canal: string; statut: string;
  tarifable: boolean; confirmable: boolean;
  planifiable?: boolean; mission_id?: number; mission_reference?: string;
  motif_refus?: string; motif_annulation?: string;
}

const STATUTS: Record<string, { label: string; cls: string }> = {
  soumise: { label: 'Soumise', cls: 'bg-blue-100 text-blue-700' },
  tarifee: { label: 'Tarifée', cls: 'bg-amber-100 text-amber-700' },
  confirmee: { label: 'Confirmée', cls: 'bg-emerald-100 text-emerald-700' },
  annulee: { label: 'Annulée', cls: 'bg-slate-200 text-slate-600' },
  refusee: { label: 'Refusée', cls: 'bg-red-100 text-red-700' },
};

export default function DemandesTransportPage() {
  const can = useCan();
  const canRead = can('service_client.transport.read');
  const canCreate = can('service_client.transport.create');
  const canApprove = can('service_client.transport.approve');
  const canModify = can('service_client.transport.modify');
  const [rows, setRows] = useState<Demande[]>([]);
  const [loading, setLoading] = useState(false);
  const [statut, setStatut] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [tarif, setTarif] = useState<Demande | null>(null);
  const [refus, setRefus] = useState<Demande | null>(null);
  const [detail, setDetail] = useState<Demande | null>(null);
  const [motifRefus, setMotifRefus] = useState('');

  const [clients, setClients] = useState<any[]>([]);
  const [articles, setArticles] = useState<any[]>([]);

  const charger = useCallback(async () => {
    if (!canRead) {
      setRows([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await demandeTransportAPI.lister(statut ? { statut } : {});
      setRows(res.data?.data ?? []);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Chargement impossible');
    } finally {
      setLoading(false);
    }
  }, [canRead, statut]);

  useEffect(() => { charger(); }, [charger]);

  useEffect(() => {
    if (!canCreate) return;
    (async () => {
      const [c, a] = await Promise.allSettled([
        tiersAPI.getClients({ limit: 500 }),
        masterDataAPI.getArticles({ limit: 500 }),
      ]);
      const pick = (r: any) => r.status === 'fulfilled' ? (r.value.data?.items ?? r.value.data ?? []) : [];
      setClients(pick(c)); setArticles(pick(a));
      if (c.status === 'rejected' || a.status === 'rejected') {
        toast.error('Chargement des clients ou articles impossible');
      }
    })();
  }, [canCreate]);

  const agir = async (fn: () => Promise<any>, msg: string) => {
    try {
      await fn();
      toast.success(msg);
      setTarif(null); setRefus(null); setMotifRefus('');
      await charger();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Action impossible');
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Demandes de transport</h1>
          <p className="text-sm text-slate-500 mt-1">
            Besoins clients (camions, destination, période) : le customer service cause
            puis tarife  aucun prix n'est produit automatiquement.
          </p>
        </div>
        {canCreate && <button onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
          + Nouvelle demande
        </button>}
      </div>

      {!canRead && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Vous n’avez pas la permission de consulter les demandes de transport.
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-4 flex gap-3 items-center">
        <label className="text-sm text-slate-600">Statut</label>
        <select value={statut} onChange={e => setStatut(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous</option>
          {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-3">Référence</th>
              <th className="px-4 py-3">Client</th>
              <th className="px-4 py-3">Camions</th>
              <th className="px-4 py-3">Trajet</th>
              <th className="px-4 py-3">Période</th>
              <th className="px-4 py-3">Marchandise</th>
              <th className="px-4 py-3 text-right">Prix forfait</th>
              <th className="px-4 py-3">Canal</th>
              <th className="px-4 py-3">Statut</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Chargement...</td></tr>}
            {!loading && rows.length === 0 && (
              <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Aucune demande.</td></tr>
            )}
            {rows.map(d => {
              const st = STATUTS[d.statut] ?? { label: d.statut, cls: 'bg-slate-100 text-slate-600' };
              return (
                <tr key={d.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-mono font-medium">{d.reference}</td>
                  <td className="px-4 py-3">{d.client_nom ?? `#${d.client_id}`}</td>
                  <td className="px-4 py-3">
                    {d.nb_camions != null ? `${d.nb_camions}×` : '-'} {d.type_camion ?? ''}
                  </td>
                  <td className="px-4 py-3">
                    {d.origine || d.destination
                      ? `${d.origine ?? '?'} → ${d.destination ?? '?'}`
                      : (d.point_dechargement ?? '-')}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {d.date_debut || d.date_fin
                      ? `${(d.date_debut ?? '').slice(0, 10)} → ${(d.date_fin ?? '').slice(0, 10)}`
                      : '-'}
                  </td>
                  <td className="px-4 py-3">
                    {d.code_article
                      ? <span className="font-mono">{d.code_article}</span>
                      : '-'}
                    {d.tonnage != null && <div className="text-xs text-slate-400">{d.tonnage} t</div>}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    {d.prix_forfait != null
                      ? `${d.prix_forfait.toLocaleString('fr-FR')} FCFA`
                      : <span className="text-slate-400">à tarifer</span>}
                  </td>
                  <td className="px-4 py-3 text-xs">{d.canal === 'customer_service' ? 'CS' : d.canal}</td>
                  <td className="px-4 py-3"><span className={`text-xs px-2 py-1 rounded-full ${st.cls}`}>{st.label}</span></td>
                  <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                    {canRead && <button onClick={async () => {
                      try {
                        const r = await demandeTransportAPI.detail(d.id);
                        setDetail(r.data?.data ?? d);
                      } catch (e: any) {
                        toast.error(e?.response?.data?.detail || 'Détail de la demande indisponible');
                      }
                    }} className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50">Détail</button>}
                    {canApprove && d.tarifable && (
                      <button onClick={() => setTarif(d)}
                        className="text-xs px-2 py-1 rounded bg-indigo-600 text-white hover:bg-indigo-700">Tarifer</button>
                    )}
                    {canApprove && d.confirmable && (
                      <button onClick={() => agir(() => demandeTransportAPI.confirmer(d.id), 'Demande confirmée')}
                        className="text-xs px-2 py-1 rounded bg-emerald-600 text-white hover:bg-emerald-700">Confirmer</button>
                    )}
                    {canModify && d.planifiable && (
                      <button onClick={() => agir(() => demandeTransportAPI.lierMission(d.id), 'Mission créée et liée')}
                        className="text-xs px-2 py-1 rounded bg-sky-600 text-white hover:bg-sky-700">Planifier</button>
                    )}
                    {d.mission_id && (
                      <span className="text-xs px-2 py-1 rounded bg-slate-100 text-slate-600 font-mono"
                        title="Mission liée">
                        {d.mission_reference ?? `#${d.mission_id}`}
                      </span>
                    )}
                    {(canApprove || canModify) && (d.statut === 'soumise' || d.statut === 'tarifee') && (
                      <>
                        {canApprove && (
                          <button onClick={() => { setRefus(d); setMotifRefus(''); }}
                            className="text-xs px-2 py-1 rounded border border-red-300 text-red-600 hover:bg-red-50">Refuser</button>
                        )}
                        {canModify && <button onClick={() => {
                          const m = window.prompt('Motif d\'annulation (optionnel)');
                          if (m !== null) agir(() => demandeTransportAPI.annuler(d.id, m.trim()), 'Demande annulée');
                        }} className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50">Annuler</button>}
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showCreate && canCreate && (
        <CreateModal clients={clients} articles={articles}
          onClose={() => setShowCreate(false)} onCreated={async () => { setShowCreate(false); await charger(); }} />
      )}

      {tarif && canApprove && <TarifModal demande={tarif} onClose={() => setTarif(null)}
        onSave={(prix: number, mode: string, motif?: string) => agir(() => demandeTransportAPI.tarifer(tarif.id, { prix_forfait: prix, mode_tarif: mode, motif }), 'Demande tarifée')} />}

      {detail && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-lg font-semibold font-mono">{detail.reference}</h3>
                <span className={`text-xs px-2 py-1 rounded-full ${STATUTS[detail.statut]?.cls ?? ''}`}>{STATUTS[detail.statut]?.label ?? detail.statut}</span>
              </div>
              <button onClick={() => setDetail(null)} className="text-slate-400 hover:text-slate-600 text-xl">×</button>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-3 gap-3 text-sm">
              <div><span className="text-slate-500">Client :</span> {detail.client_nom ?? detail.client_id}</div>
              <div><span className="text-slate-500">Camions :</span> {detail.nb_camions ?? '-'} {detail.type_camion ?? ''}</div>
              <div><span className="text-slate-500">Trajet :</span> {detail.origine ?? '?'} → {detail.destination ?? '?'}</div>
              <div><span className="text-slate-500">Déchargement :</span> {detail.point_dechargement ?? '-'}</div>
              <div><span className="text-slate-500">Période :</span> {(detail.date_debut ?? '').slice(0, 10)} → {(detail.date_fin ?? '').slice(0, 10)}</div>
              <div><span className="text-slate-500">Prix :</span> {detail.prix_forfait != null ? `${detail.prix_forfait.toLocaleString('fr-FR')} FCFA` : 'à tarifer'}</div>
              {(detail as any).assigne_nom && <div><span className="text-slate-500">Assigné à :</span> {(detail as any).assigne_nom}</div>}
            </div>
            <div className="flex items-center gap-2">
              {canModify && <AssignControl
                current={(detail as any).assigne_a ?? null}
                onAssign={(uid) => agir(async () => {
                  await demandeTransportAPI.assigner(detail.id, uid);
                  const r = await demandeTransportAPI.detail(detail.id);
                  setDetail(r.data?.data ?? detail);
                }, uid ? 'Dossier assigné' : 'Dossier désassigné')}
              />}
            </div>
            <HistoriqueDossier entiteType="demande_transport" entiteId={detail.id} />
          </div>
        </div>
      )}

      {refus && canApprove && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 space-y-4">
            <h3 className="text-lg font-semibold text-slate-800">Refuser {refus.reference}</h3>
            <label className="block text-sm">Motif du refus *
              <textarea value={motifRefus} onChange={e => setMotifRefus(e.target.value)} rows={3}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
            </label>
            <div className="flex justify-end gap-3">
              <button onClick={() => setRefus(null)} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Retour</button>
              <button disabled={!motifRefus.trim()}
                onClick={() => agir(() => demandeTransportAPI.refuser(refus.id, motifRefus), 'Demande refusée')}
                className="px-4 py-2 bg-red-600 text-white rounded-lg text-sm hover:bg-red-700 disabled:opacity-50">
                Refuser
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function CreateModal({ clients, articles, onClose, onCreated }: any) {
  const [form, setForm] = useState({
    client_id: '', nb_camions: '', type_camion: 'camion',
    origine: '', destination: '', point_dechargement: '',
    date_debut: '', date_fin: '', article_id: '', quantite: '',
    unite: 'sacs', tonnage: '', canal: 'customer_service', notes: '',
  });
  const [saving, setSaving] = useState(false);
  const f = (k: string) => (e: any) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.client_id) { toast.error('Le client est requis'); return; }
    setSaving(true);
    try {
      await demandeTransportAPI.creer({
        client_id: Number(form.client_id),
        nb_camions: form.nb_camions ? Number(form.nb_camions) : undefined,
        type_camion: form.type_camion || undefined,
        origine: form.origine || undefined,
        destination: form.destination || undefined,
        point_dechargement: form.point_dechargement || undefined,
        date_debut: form.date_debut || undefined,
        date_fin: form.date_fin || undefined,
        article_id: form.article_id ? Number(form.article_id) : undefined,
        quantite: form.quantite ? Number(form.quantite) : undefined,
        unite: form.unite,
        tonnage: form.tonnage ? Number(form.tonnage) : undefined,
        canal: form.canal,
        notes: form.notes || undefined,
      });
      toast.success('Demande de transport créée (soumise, sans prix)');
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
        <h3 className="text-lg font-semibold text-slate-800">Nouvelle demande de transport</h3>
        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm col-span-2">Client *
            <select required value={form.client_id} onChange={f('client_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Choisir --</option>
              {clients.map((c: any) => <option key={c.id} value={c.id}>{c.name ?? c.nom}</option>)}
            </select>
          </label>
          <label className="text-sm">Nb camions
            <input type="number" min="1" value={form.nb_camions} onChange={f('nb_camions')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Type de camion
            <select value={form.type_camion} onChange={f('type_camion')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="camion">Camion</option><option value="grumier">Grumier</option>
              <option value="semi">Semi-remorque</option><option value="porteur">Porteur</option>
            </select>
          </label>
          <label className="text-sm">Origine
            <input value={form.origine} onChange={f('origine')} placeholder="Port de Douala"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Destination
            <input value={form.destination} onChange={f('destination')} placeholder="Yaoundé"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Point de déchargement
            <input value={form.point_dechargement} onChange={f('point_dechargement')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Début
            <input type="date" value={form.date_debut} onChange={f('date_debut')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Fin
            <input type="date" value={form.date_fin} onChange={f('date_fin')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Code article (marchandise)
            <select value={form.article_id} onChange={f('article_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Non précisé --</option>
              {articles.map((a: any) => <option key={a.id} value={a.id}>{a.code} - {a.designation}</option>)}
            </select>
          </label>
          <label className="text-sm">Quantité
            <input type="number" step="0.001" value={form.quantite} onChange={f('quantite')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Unité
            <select value={form.unite} onChange={f('unite')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="sacs">Sacs</option><option value="kg">Kg</option><option value="tonnes">Tonnes</option>
            </select>
          </label>
          <label className="text-sm">Tonnage
            <input type="number" step="0.001" value={form.tonnage} onChange={f('tonnage')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm col-span-2">Canal
            <select value={form.canal} onChange={f('canal')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="customer_service">Customer service</option>
              <option value="portail_b2b">Portail B2B</option>
            </select>
          </label>
        </div>
        <label className="block text-sm">Notes
          <textarea value={form.notes} onChange={f('notes')} rows={2}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
        </label>
        <div className="flex justify-end gap-3 pt-2">
          <button type="button" onClick={onClose} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Annuler</button>
          <button type="submit" disabled={saving}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
            {saving ? '...' : 'Créer (soumise)'}
          </button>
        </div>
      </form>
    </div>
  );
}

function TarifModal({ demande, onClose, onSave }: any) {
  const [prix, setPrix] = useState('');
  const [mode, setMode] = useState('forfait');
  const [motif, setMotif] = useState('');
  const [saving, setSaving] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const p = Number(prix);
    if (!prix || Number.isNaN(p) || p < 0) { toast.error('Prix invalide'); return; }
    setSaving(true);
    try {
      await onSave(p, mode, motif || undefined);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <form onSubmit={submit} className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 space-y-4">
        <h3 className="text-lg font-semibold text-slate-800">Tarifer {demande.reference}</h3>
        <p className="text-sm text-slate-500">
          {demande.nb_camions ?? '?'} camion(s)  {demande.origine ?? '?'} → {demande.destination ?? '?'}
        </p>
        <label className="block text-sm">Prix forfait (FCFA) *
          <input type="number" min="0" required value={prix} onChange={e => setPrix(e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1 font-mono" />
        </label>
        <label className="block text-sm">Mode de tarif
          <select value={mode} onChange={e => setMode(e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
            <option value="forfait">Forfait</option>
            <option value="au_km">Au kilomètre</option>
            <option value="a_justifier">À justifier</option>
          </select>
        </label>
        <label className="block text-sm">Motif / justification
          <textarea value={motif} onChange={e => setMotif(e.target.value)} rows={2}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
        </label>
        <div className="flex justify-end gap-3 pt-2">
          <button type="button" onClick={onClose} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Retour</button>
          <button type="submit" disabled={saving}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
            {saving ? '...' : 'Tarifer'}
          </button>
        </div>
      </form>
    </div>
  );
}
