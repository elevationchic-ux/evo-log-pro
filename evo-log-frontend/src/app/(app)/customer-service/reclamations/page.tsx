'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { useCan } from '@/hooks/useCan';
import { reclamationAPI, tiersAPI } from '@/lib/api-client';
import { HistoriqueDossier, AssignControl } from '@/components/customer-service/HistoriqueDossier';

interface Reclamation {
  id: number; reference: string;
  client_id: number; client_nom?: string;
  type_reclamation: string; gravite: string;
  description: string;
  montant_reclame?: number; montant_indemnite?: number;
  demande_retrait_id?: number; demande_transport_id?: number;
  canal: string; statut: string;
  date_declaration?: string;
  assigne_nom?: string; assigne_a?: number;
  resolution?: string; motif_refus?: string;
  instruisible: boolean; resolvable: boolean; cloturable: boolean;
}

const STATUTS: Record<string, { label: string; cls: string }> = {
  declaree: { label: 'Déclarée', cls: 'bg-blue-100 text-blue-700' },
  en_instruction: { label: 'En instruction', cls: 'bg-amber-100 text-amber-700' },
  resolue: { label: 'Résolue', cls: 'bg-emerald-100 text-emerald-700' },
  cloturee: { label: 'Clôturée', cls: 'bg-slate-200 text-slate-600' },
  refusee: { label: 'Refusée', cls: 'bg-red-100 text-red-700' },
};

const TYPES: Record<string, string> = {
  avarie: 'Avarie', manquant: 'Manquant', retard: 'Retard',
  perte: 'Perte', dommage: 'Dommage', autre: 'Autre',
};

const GRAVITES: Record<string, { label: string; cls: string }> = {
  basse: { label: 'Basse', cls: 'bg-slate-100 text-slate-600' },
  normale: { label: 'Normale', cls: 'bg-blue-100 text-blue-700' },
  haute: { label: 'Haute', cls: 'bg-amber-100 text-amber-700' },
  critique: { label: 'Critique', cls: 'bg-red-100 text-red-700' },
};

const fmt = (v?: number | null) => v != null ? `${Number(v).toLocaleString('fr-FR')} FCFA` : '-';

export default function ReclamationsPage() {
  const can = useCan();
  const canRead = can('service_client.reclamations.read');
  const canCreate = can('service_client.reclamations.create');
  const canModify = can('service_client.reclamations.modify');
  const canApprove = can('service_client.reclamations.approve');
  const [rows, setRows] = useState<Reclamation[]>([]);
  const [loading, setLoading] = useState(false);
  const [statut, setStatut] = useState('');
  const [gravite, setGravite] = useState('');
  const [typeReclamation, setTypeReclamation] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [detail, setDetail] = useState<Reclamation | null>(null);
  const [resoudre, setResoudre] = useState<Reclamation | null>(null);
  const [resolution, setResolution] = useState('');
  const [indemnite, setIndemnite] = useState('');
  const [refus, setRefus] = useState<Reclamation | null>(null);
  const [motifRefus, setMotifRefus] = useState('');
  const [clients, setClients] = useState<any[]>([]);

  const charger = useCallback(async () => {
    if (!canRead) {
      setRows([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (statut) params.statut = statut;
      if (gravite) params.gravite = gravite;
      if (typeReclamation) params.type_reclamation = typeReclamation;
      const res = await reclamationAPI.lister(params);
      setRows(res.data?.data ?? []);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Chargement impossible');
    } finally {
      setLoading(false);
    }
  }, [canRead, statut, gravite, typeReclamation]);

  useEffect(() => { charger(); }, [charger]);

  useEffect(() => {
    if (!canCreate) return;
    (async () => {
      try {
        const c = await tiersAPI.getClients({ limit: 500 });
        setClients(c.data?.items ?? c.data ?? []);
      } catch (e: any) {
        toast.error(e?.response?.data?.detail || 'Chargement des clients impossible');
      }
    })();
  }, [canCreate]);

  const agir = async (
    fn: () => Promise<any>,
    msg: string,
    fermer: () => void,
    actualiserDetail = true,
  ) => {
    try {
      await fn();
      toast.success(msg);
      fermer();
      if (actualiserDetail && detail) {
        try {
          const r = await reclamationAPI.detail(detail.id);
          setDetail(r.data?.data ?? detail);
        } catch (e: any) {
          setDetail(null);
          toast.error(e?.response?.data?.detail || 'Action enregistrée, mais actualisation du dossier impossible');
        }
      }
      await charger();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Action impossible');
    }
  };

  const ouvrirDetail = async (r: Reclamation) => {
    try {
      const res = await reclamationAPI.detail(r.id);
      setDetail(res.data?.data ?? r);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Détail de la réclamation indisponible');
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Réclamations clients</h1>
          <p className="text-sm text-slate-500 mt-1">
            Avaries, manquants, retards, pertes et dommages  instruction, résolution
            motivée et indemnité uniquement sur décision explicite.
          </p>
        </div>
        {canCreate && <button onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
          + Nouvelle réclamation
        </button>}
      </div>

      {!canRead && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Vous n’avez pas la permission de consulter les réclamations.
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-4 flex gap-3 items-center flex-wrap">
        <label className="text-sm text-slate-600">Statut</label>
        <select value={statut} onChange={e => setStatut(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous</option>
          {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        <label className="text-sm text-slate-600">Gravité</label>
        <select value={gravite} onChange={e => setGravite(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Toutes</option>
          {Object.entries(GRAVITES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        <label className="text-sm text-slate-600">Type</label>
        <select value={typeReclamation} onChange={e => setTypeReclamation(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous</option>
          {Object.entries(TYPES).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
        </select>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-3">Référence</th>
              <th className="px-4 py-3">Client</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Gravité</th>
              <th className="px-4 py-3 text-right">Montant réclamé</th>
              <th className="px-4 py-3 text-right">Indemnité</th>
              <th className="px-4 py-3">Assigné à</th>
              <th className="px-4 py-3">Statut</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-400">Chargement...</td></tr>}
            {!loading && rows.length === 0 && (
              <tr><td colSpan={9} className="px-4 py-8 text-center text-slate-400">Aucune réclamation.</td></tr>
            )}
            {rows.map(r => {
              const st = STATUTS[r.statut] ?? { label: r.statut, cls: 'bg-slate-100 text-slate-600' };
              const gv = GRAVITES[r.gravite] ?? GRAVITES.normale;
              return (
                <tr key={r.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-mono font-medium">{r.reference}</td>
                  <td className="px-4 py-3">{r.client_nom ?? `#${r.client_id}`}</td>
                  <td className="px-4 py-3">{TYPES[r.type_reclamation] ?? r.type_reclamation}</td>
                  <td className="px-4 py-3"><span className={`text-xs px-2 py-1 rounded-full ${gv.cls}`}>{gv.label}</span></td>
                  <td className="px-4 py-3 text-right font-mono">{fmt(r.montant_reclame)}</td>
                  <td className="px-4 py-3 text-right font-mono">{fmt(r.montant_indemnite)}</td>
                  <td className="px-4 py-3 text-xs">{r.assigne_nom ?? '-'}</td>
                  <td className="px-4 py-3"><span className={`text-xs px-2 py-1 rounded-full ${st.cls}`}>{st.label}</span></td>
                  <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                    <button onClick={() => ouvrirDetail(r)}
                      className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50">Détail</button>
                    {canModify && r.instruisible && (
                      <button onClick={() => agir(() => reclamationAPI.instruire(r.id), 'Dossier pris en instruction', () => {})}
                        className="text-xs px-2 py-1 rounded bg-amber-600 text-white hover:bg-amber-700">Instruire</button>
                    )}
                    {canApprove && r.resolvable && (
                      <button onClick={() => { setResoudre(r); setResolution(''); setIndemnite(''); }}
                        className="text-xs px-2 py-1 rounded bg-emerald-600 text-white hover:bg-emerald-700">Résoudre</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showCreate && canCreate && (
        <CreateModal clients={clients} onClose={() => setShowCreate(false)}
          onCreated={async () => { setShowCreate(false); await charger(); }} />
      )}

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
              <div><span className="text-slate-500">Type :</span> {TYPES[detail.type_reclamation] ?? detail.type_reclamation}</div>
              <div><span className="text-slate-500">Gravité :</span> {GRAVITES[detail.gravite]?.label ?? detail.gravite}</div>
              <div><span className="text-slate-500">Montant réclamé :</span> {fmt(detail.montant_reclame)}</div>
              <div><span className="text-slate-500">Indemnité :</span> {fmt(detail.montant_indemnite)}</div>
              <div><span className="text-slate-500">Canal :</span> {detail.canal}</div>
              {detail.demande_retrait_id && <div><span className="text-slate-500">Retrait lié :</span> #{detail.demande_retrait_id}</div>}
              {detail.demande_transport_id && <div><span className="text-slate-500">Transport lié :</span> #{detail.demande_transport_id}</div>}
            </div>
            <div className="text-sm">
              <span className="text-slate-500">Description :</span>
              <p className="mt-1 bg-slate-50 rounded-lg p-3 whitespace-pre-wrap">{detail.description}</p>
            </div>
            {detail.resolution && (
              <div className="text-sm">
                <span className="text-slate-500">Résolution :</span>
                <p className="mt-1 bg-emerald-50 rounded-lg p-3 whitespace-pre-wrap">{detail.resolution}</p>
              </div>
            )}
            {detail.motif_refus && (
              <div className="text-sm">
                <span className="text-slate-500">Motif de refus :</span>
                <p className="mt-1 bg-red-50 rounded-lg p-3 whitespace-pre-wrap">{detail.motif_refus}</p>
              </div>
            )}
            <div className="flex items-center gap-2 flex-wrap">
              {canModify && <AssignControl
                current={detail.assigne_a ?? null}
                onAssign={(uid) => agir(async () => {
                  await reclamationAPI.assigner(detail.id, uid);
                  const r = await reclamationAPI.detail(detail.id);
                  setDetail(r.data?.data ?? detail);
                }, uid ? 'Dossier assigné' : 'Dossier désassigné', () => {})}
              />}
              {canModify && detail.instruisible && (
                <button onClick={() => agir(() => reclamationAPI.instruire(detail.id), 'Dossier pris en instruction', () => {})}
                  className="text-xs px-3 py-2 rounded bg-amber-600 text-white hover:bg-amber-700">Instruire</button>
              )}
              {canApprove && detail.resolvable && (
                <button onClick={() => { setResoudre(detail); setResolution(''); setIndemnite(''); setDetail(null); }}
                  className="text-xs px-3 py-2 rounded bg-emerald-600 text-white hover:bg-emerald-700">Résoudre</button>
              )}
              {canApprove && (detail.statut === 'declaree' || detail.statut === 'en_instruction') && (
                <button onClick={() => { setRefus(detail); setMotifRefus(''); setDetail(null); }}
                  className="text-xs px-3 py-2 rounded border border-red-300 text-red-600 hover:bg-red-50">Refuser</button>
              )}
              {canModify && detail.cloturable && (
                <button onClick={() => agir(
                  () => reclamationAPI.cloturer(detail.id),
                  'Réclamation clôturée',
                  () => setDetail(null),
                  false,
                )}
                  className="text-xs px-3 py-2 rounded border border-slate-300 text-slate-600 hover:bg-slate-50">Clôturer</button>
              )}
            </div>
            <HistoriqueDossier entiteType="reclamation" entiteId={detail.id} />
          </div>
        </div>
      )}

      {resoudre && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 space-y-4">
            <h3 className="text-lg font-semibold text-slate-800">Résoudre {resoudre.reference}</h3>
            <label className="block text-sm">Résolution *
              <textarea value={resolution} onChange={e => setResolution(e.target.value)} rows={4}
                placeholder="Décision motivée (constat, cause, suite donnée)..."
                className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
            </label>
            <label className="block text-sm">Indemnité (FCFA)  vide si aucune indemnité
              <input type="number" min="0" step="0.01" value={indemnite}
                onChange={e => setIndemnite(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
            </label>
            <p className="text-xs text-slate-500">
              L'indemnité n'est arrêtée que par votre saisie explicite  jamais calculée automatiquement.
            </p>
            <div className="flex justify-end gap-3">
              <button onClick={() => setResoudre(null)} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Retour</button>
              <button disabled={!resolution.trim()}
                onClick={() => agir(() => reclamationAPI.resoudre(resoudre.id, {
                  resolution: resolution.trim(),
                  montant_indemnite: indemnite ? Number(indemnite) : undefined,
                }), 'Réclamation résolue', () => { setResoudre(null); setResolution(''); setIndemnite(''); })}
                className="px-4 py-2 bg-emerald-600 text-white rounded-lg text-sm hover:bg-emerald-700 disabled:opacity-50">
                Résoudre
              </button>
            </div>
          </div>
        </div>
      )}

      {refus && (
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
                onClick={() => agir(() => reclamationAPI.refuser(refus.id, motifRefus.trim()), 'Réclamation refusée', () => { setRefus(null); setMotifRefus(''); })}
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

function CreateModal({ clients, onClose, onCreated }: any) {
  const [form, setForm] = useState({
    client_id: '', type_reclamation: 'avarie', gravite: 'normale',
    description: '', montant_reclame: '', demande_retrait_id: '', demande_transport_id: '',
  });
  const [saving, setSaving] = useState(false);

  const submit = async () => {
    if (!form.client_id || !form.description.trim()) {
      toast.error('Client et description sont requis');
      return;
    }
    setSaving(true);
    try {
      await reclamationAPI.creer({
        client_id: Number(form.client_id),
        type_reclamation: form.type_reclamation,
        gravite: form.gravite,
        description: form.description.trim(),
        montant_reclame: form.montant_reclame ? Number(form.montant_reclame) : undefined,
        demande_retrait_id: form.demande_retrait_id ? Number(form.demande_retrait_id) : undefined,
        demande_transport_id: form.demande_transport_id ? Number(form.demande_transport_id) : undefined,
      });
      toast.success('Réclamation déclarée');
      onCreated();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Création impossible');
    } finally {
      setSaving(false);
    }
  };

  const set = (k: string, v: string) => setForm(f => ({ ...f, [k]: v }));

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 space-y-4 max-h-[90vh] overflow-y-auto">
        <h3 className="text-lg font-semibold text-slate-800">Nouvelle réclamation</h3>
        <label className="block text-sm">Client *
          <select value={form.client_id} onChange={e => set('client_id', e.target.value)}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
            <option value=""> Sélectionner </option>
            {clients.map((c: any) => (
              <option key={c.id} value={c.id}>{c.nom ?? c.name ?? c.raison_sociale ?? `#${c.id}`}</option>
            ))}
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm">Type
            <select value={form.type_reclamation} onChange={e => set('type_reclamation', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              {Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="block text-sm">Gravité
            <select value={form.gravite} onChange={e => set('gravite', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              {Object.entries(GRAVITES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
            </select>
          </label>
        </div>
        <label className="block text-sm">Description *
          <textarea value={form.description} onChange={e => set('description', e.target.value)} rows={4}
            placeholder="Constat détaillé du litige..."
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-sm">Montant réclamé (FCFA)
            <input type="number" min="0" step="0.01" value={form.montant_reclame}
              onChange={e => set('montant_reclame', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="block text-sm">N° demande retrait (optionnel)
            <input type="number" min="1" value={form.demande_retrait_id}
              onChange={e => set('demande_retrait_id', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="block text-sm col-span-2">N° demande transport (optionnel)
            <input type="number" min="1" value={form.demande_transport_id}
              onChange={e => set('demande_transport_id', e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
        </div>
        <div className="flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Annuler</button>
          <button onClick={submit} disabled={saving}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
            {saving ? 'Enregistrement…' : 'Déclarer'}
          </button>
        </div>
      </div>
    </div>
  );
}
