'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { useCan } from '@/hooks/useCan';
import { apiClient, nantissementAPI, tiersAPI, masterDataAPI } from '@/lib/api-client';
import { HistoriqueDossier } from '@/components/customer-service/HistoriqueDossier';

interface Nantissement {
  id: number; reference: string;
  client_id: number; client_nom?: string;
  code_article: string; designation?: string;
  entrepot_id?: number; quantite_nantie: number; unite: string;
  financier?: string; reference_financement?: string;
  montant_financement?: number; motif?: string;
  statut: string; levant: boolean;
  motif_levee?: string;
}

export default function NantissementsPage() {
  const can = useCan();
  const canRead = can('magasin.nantissement.read');
  const canCreate = can('magasin.nantissement.create');
  const canApprove = can('magasin.nantissement.approve');
  const [rows, setRows] = useState<Nantissement[]>([]);
  const [loading, setLoading] = useState(false);
  const [statut, setStatut] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [lever, setLever] = useState<Nantissement | null>(null);
  const [motifLever, setMotifLever] = useState('');
  const [detail, setDetail] = useState<Nantissement | null>(null);

  const [clients, setClients] = useState<any[]>([]);
  const [articles, setArticles] = useState<any[]>([]);
  const [entrepots, setEntrepots] = useState<any[]>([]);

  const charger = useCallback(async () => {
    if (!canRead) {
      setRows([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await nantissementAPI.lister(statut ? { statut } : {});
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
      const results = await Promise.allSettled([
        tiersAPI.getClients({ limit: 500 }),
        masterDataAPI.getArticles({ limit: 500 }),
        apiClient.get('/api/magasin/entrepots', { params: { limit: 500 } }),
      ]);
      const pick = (r: any) => r.status === 'fulfilled' ? (r.value.data?.items ?? r.value.data ?? []) : [];
      setClients(pick(results[0]));
      setArticles(pick(results[1]));
      setEntrepots(pick(results[2]));
      if (results.some(result => result.status === 'rejected')) {
        toast.error('Chargement des clients, articles ou entrepôts impossible');
      }
    })();
  }, [canCreate]);

  const faireLever = async () => {
    if (!lever) return;
    try {
      await nantissementAPI.lever(lever.id, motifLever || undefined);
      toast.success(`Nantissement ${lever.reference} levé`);
      setLever(null); setMotifLever('');
      await charger();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Levée impossible');
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">Nantissements (tierce détention)</h1>
          <p className="text-sm text-slate-500 mt-1">
            Marchandises financées par un tiers (ex. BGF) : la quantité portée est
            gelée dans le silo  elle ne peut pas être retirée par le client
            tant que le nantissement n'est pas levé.
          </p>
        </div>
        {canCreate && <button onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
          + Nouveau nantissement
        </button>}
      </div>

      {!canRead && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Vous n’avez pas la permission de consulter les nantissements.
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 p-4 flex gap-3 items-center">
        <label className="text-sm text-slate-600">Statut</label>
        <select value={statut} onChange={e => setStatut(e.target.value)}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous</option>
          <option value="actif">Actif (gelé)</option>
          <option value="leve">Levés</option>
        </select>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-3">Référence</th>
              <th className="px-4 py-3">Client</th>
              <th className="px-4 py-3">Code article</th>
              <th className="px-4 py-3">Désignation</th>
              <th className="px-4 py-3">Entrepôt</th>
              <th className="px-4 py-3 text-right">Quantité gelée</th>
              <th className="px-4 py-3">Financier</th>
              <th className="px-4 py-3 text-right">Montant</th>
              <th className="px-4 py-3">Statut</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Chargement...</td></tr>}
            {!loading && rows.length === 0 && (
              <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Aucun nantissement.</td></tr>
            )}
            {rows.map(n => (
              <tr key={n.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                <td className="px-4 py-3 font-mono font-medium">{n.reference}</td>
                <td className="px-4 py-3">{n.client_nom ?? `#${n.client_id}`}</td>
                <td className="px-4 py-3 font-mono">{n.code_article}</td>
                <td className="px-4 py-3">{n.designation ?? '-'}</td>
                <td className="px-4 py-3">{n.entrepot_id ? `#${n.entrepot_id}` : 'Tous'}</td>
                <td className="px-4 py-3 text-right font-mono">
                  {n.quantite_nantie.toLocaleString('fr-FR')} {n.unite}
                </td>
                <td className="px-4 py-3">
                  {n.financier ?? '-'}
                  {n.reference_financement && <div className="text-xs text-slate-400 font-mono">{n.reference_financement}</div>}
                </td>
                <td className="px-4 py-3 text-right font-mono">
                  {n.montant_financement != null
                    ? `${n.montant_financement.toLocaleString('fr-FR')} FCFA`
                    : '-'}
                </td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-2 py-1 rounded-full ${n.statut === 'actif' ? 'bg-red-100 text-red-700' : 'bg-emerald-100 text-emerald-700'}`}>
                    {n.statut === 'actif' ? 'Actif (gelé)' : 'Levé'}
                  </span>
                  {n.motif_levee && <div className="text-xs text-slate-400 mt-1">{n.motif_levee}</div>}
                </td>
                <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                  <button onClick={() => setDetail(n)}
                    className="text-xs px-2 py-1 rounded border border-slate-300 text-slate-600 hover:bg-slate-50">
                    Détail
                  </button>
                  {canApprove && n.levant && (
                    <button onClick={() => { setLever(n); setMotifLever(''); }}
                      className="text-xs px-2 py-1 rounded bg-emerald-600 text-white hover:bg-emerald-700">
                      Lever
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {detail && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 space-y-4">
            <div className="flex items-start justify-between">
              <h3 className="text-lg font-semibold font-mono">{detail.reference}</h3>
              <button onClick={() => setDetail(null)} className="text-slate-400 hover:text-slate-600 text-xl">×</button>
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div><span className="text-slate-500">Client :</span> {detail.client_nom ?? detail.client_id}</div>
              <div><span className="text-slate-500">Article :</span> <span className="font-mono">{detail.code_article}</span></div>
              <div><span className="text-slate-500">Quantité gelée :</span> {detail.quantite_nantie.toLocaleString('fr-FR')} {detail.unite}</div>
              <div><span className="text-slate-500">Financier :</span> {detail.financier ?? '-'}</div>
              <div><span className="text-slate-500">Réf. financement :</span> {detail.reference_financement ?? '-'}</div>
              <div><span className="text-slate-500">Montant :</span> {detail.montant_financement != null ? `${detail.montant_financement.toLocaleString('fr-FR')} FCFA` : '-'}</div>
            </div>
            {detail.motif && <div className="text-sm"><span className="text-slate-500">Motif :</span> <p className="mt-1 bg-slate-50 rounded-lg p-3">{detail.motif}</p></div>}
            <HistoriqueDossier entiteType="nantissement" entiteId={detail.id} />
          </div>
        </div>
      )}

      {showCreate && canCreate && (
        <CreateModal clients={clients} articles={articles} entrepots={entrepots}
          onClose={() => setShowCreate(false)} onCreated={async () => { setShowCreate(false); await charger(); }} />
      )}

      {lever && canApprove && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-6 space-y-4">
            <h3 className="text-lg font-semibold text-slate-800">Lever {lever.reference}</h3>
            <p className="text-sm text-slate-500">
              {lever.quantite_nantie.toLocaleString('fr-FR')} {lever.unite} de {lever.code_article}{' '}
              redeviendront retirables par le client.
            </p>
            <label className="block text-sm">Motif de levée
              <textarea value={motifLever} onChange={e => setMotifLever(e.target.value)} rows={2}
                placeholder="ex : crédit BGF remboursé"
                className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
            </label>
            <div className="flex justify-end gap-3">
              <button onClick={() => setLever(null)} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Retour</button>
              <button onClick={faireLever}
                className="px-4 py-2 bg-emerald-600 text-white rounded-lg text-sm hover:bg-emerald-700">
                Lever le nantissement
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function CreateModal({ clients, articles, entrepots, onClose, onCreated }: any) {
  const [form, setForm] = useState({
    client_id: '', article_id: '', entrepot_id: '',
    quantite_nantie: '', unite: 'sacs',
    financier: 'BGF', reference_financement: '',
    montant_financement: '', motif: '', notes: '',
  });
  const [saving, setSaving] = useState(false);
  const f = (k: string) => (e: any) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.client_id || !form.article_id || !form.quantite_nantie) {
      toast.error('Client, article et quantité sont requis'); return;
    }
    const art = articles.find((a: any) => a.id === Number(form.article_id));
    setSaving(true);
    try {
      await nantissementAPI.creer({
        client_id: Number(form.client_id),
        article_id: Number(form.article_id),
        code_article: art?.code,
        designation: art?.designation,
        quantite_nantie: Number(form.quantite_nantie),
        unite: form.unite,
        entrepot_id: form.entrepot_id ? Number(form.entrepot_id) : undefined,
        financier: form.financier || undefined,
        reference_financement: form.reference_financement || undefined,
        montant_financement: form.montant_financement ? Number(form.montant_financement) : undefined,
        motif: form.motif || undefined,
        notes: form.notes || undefined,
      });
      toast.success('Nantissement créé  stock gelé');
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
        <h3 className="text-lg font-semibold text-slate-800">Nouveau nantissement</h3>
        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm col-span-2">Client (propriétaire de la marchandise) *
            <select required value={form.client_id} onChange={f('client_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Choisir --</option>
              {clients.map((c: any) => <option key={c.id} value={c.id}>{c.name ?? c.nom}</option>)}
            </select>
          </label>
          <label className="text-sm col-span-2">Code article *
            <select required value={form.article_id} onChange={f('article_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Choisir --</option>
              {articles.map((a: any) => <option key={a.id} value={a.id}>{a.code} - {a.designation}</option>)}
            </select>
          </label>
          <label className="text-sm">Entrepôt / silo
            <select value={form.entrepot_id} onChange={f('entrepot_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Tous --</option>
              {entrepots.map((e: any) => <option key={e.id} value={e.id}>{e.nom ?? e.code}</option>)}
            </select>
          </label>
          <label className="text-sm">Quantité gelée *
            <input type="number" step="0.001" min="0.001" required value={form.quantite_nantie} onChange={f('quantite_nantie')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Unité
            <select value={form.unite} onChange={f('unite')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="sacs">Sacs</option><option value="kg">Kg</option><option value="tonnes">Tonnes</option>
            </select>
          </label>
          <label className="text-sm">Financier
            <input value={form.financier} onChange={f('financier')} placeholder="BGF"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Référence financement
            <input value={form.reference_financement} onChange={f('reference_financement')}
              placeholder="n° crédit / convention"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1 font-mono" />
          </label>
          <label className="text-sm">Montant financé (FCFA)
            <input type="number" step="0.01" min="0" value={form.montant_financement} onChange={f('montant_financement')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1 font-mono" />
          </label>
        </div>
        <label className="block text-sm">Motif
          <input value={form.motif} onChange={f('motif')} placeholder="ex : financement matières premières"
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
        </label>
        <label className="block text-sm">Notes
          <textarea value={form.notes} onChange={f('notes')} rows={2}
            className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
        </label>
        <div className="flex justify-end gap-3 pt-2">
          <button type="button" onClick={onClose} className="px-4 py-2 border border-slate-300 rounded-lg text-sm">Annuler</button>
          <button type="submit" disabled={saving}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
            {saving ? '...' : 'Geler le stock'}
          </button>
        </div>
      </form>
    </div>
  );
}
