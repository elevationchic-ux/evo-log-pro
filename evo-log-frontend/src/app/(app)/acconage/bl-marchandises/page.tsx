'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { blMarchandiseAPI, acconageAPI, tiersAPI, masterDataAPI } from '@/lib/api-client';

interface BL {
  id: number; numero_bl: string;
  navire_id: number; navire_nom?: string;
  escale_id?: number; client_id?: number; client_nom?: string;
  article_id?: number; code_article?: string; designation_marchandise?: string;
  quantite?: number; unite: string; conditionnement?: string;
  poids_total_kg?: number; volume_m3?: number; nombre_colis?: number;
  statut: string; date_emission?: string; notes?: string;
}

const STATUTS: Record<string, { label: string; cls: string }> = {
  declare: { label: 'Déclaré', cls: 'bg-blue-100 text-blue-700' },
  arrive: { label: 'Arrivé', cls: 'bg-amber-100 text-amber-700' },
  livre: { label: 'Livré', cls: 'bg-emerald-100 text-emerald-700' },
  annule: { label: 'Annulé', cls: 'bg-red-100 text-red-700' },
};

export default function BLMarchandisesPage() {
  const [bls, setBls] = useState<BL[]>([]);
  const [loading, setLoading] = useState(false);
  const [filtres, setFiltres] = useState({ navire_id: '', code_article: '', statut: '' });
  const [showCreate, setShowCreate] = useState(false);

  const [navires, setNavires] = useState<any[]>([]);
  const [clients, setClients] = useState<any[]>([]);
  const [articles, setArticles] = useState<any[]>([]);

  const charger = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (filtres.navire_id) params.navire_id = filtres.navire_id;
      if (filtres.code_article) params.code_article = filtres.code_article;
      if (filtres.statut) params.statut = filtres.statut;
      const res = await blMarchandiseAPI.lister(params);
      setBls(res.data?.data ?? []);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Chargement impossible');
    } finally {
      setLoading(false);
    }
  }, [filtres]);

  useEffect(() => { charger(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    (async () => {
      const [n, c, a] = await Promise.allSettled([
        acconageAPI.getNavires({ limit: 500 }),
        tiersAPI.getClients({ limit: 500 }),
        masterDataAPI.getArticles({ limit: 500 }),
      ]);
      const pick = (r: any) => r.status === 'fulfilled' ? (r.value.data?.items ?? r.value.data ?? []) : [];
      setNavires(pick(n)); setClients(pick(c)); setArticles(pick(a));
    })();
  }, []);

  const changerStatut = async (bl: BL, statut: string) => {
    try {
      await blMarchandiseAPI.modifier(bl.id, { statut });
      toast.success(`B/L ${bl.numero_bl} → ${STATUTS[statut].label}`);
      await charger();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Mise à jour impossible');
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-800">B/L par marchandise</h1>
          <p className="text-sm text-slate-500 mt-1">
            Plusieurs connaissements par navire, chacun avec son numéro et sa marchandise
            (code article). Déclarés par le customer service, consommés par l'acconage.
          </p>
        </div>
        <button onClick={() => setShowCreate(true)}
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
          + Déclarer un B/L
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-4 grid grid-cols-2 md:grid-cols-4 gap-3">
        <select value={filtres.navire_id} onChange={e => setFiltres({ ...filtres, navire_id: e.target.value })}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous les navires</option>
          {navires.map((n: any) => <option key={n.id} value={n.id}>{n.nom}</option>)}
        </select>
        <input placeholder="Code article" value={filtres.code_article}
          onChange={e => setFiltres({ ...filtres, code_article: e.target.value })}
          onKeyDown={e => e.key === 'Enter' && charger()}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm" />
        <select value={filtres.statut} onChange={e => setFiltres({ ...filtres, statut: e.target.value })}
          className="border border-slate-300 rounded-lg px-3 py-2 text-sm">
          <option value="">Tous statuts</option>
          {Object.entries(STATUTS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </select>
        <button onClick={charger} className="px-4 py-2 bg-slate-800 text-white rounded-lg text-sm hover:bg-slate-900">
          Rechercher
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
              <th className="px-4 py-3">N° B/L</th>
              <th className="px-4 py-3">Navire</th>
              <th className="px-4 py-3">Client</th>
              <th className="px-4 py-3">Code article</th>
              <th className="px-4 py-3">Marchandise</th>
              <th className="px-4 py-3 text-right">Quantité</th>
              <th className="px-4 py-3 text-right">Poids total</th>
              <th className="px-4 py-3 text-right">Colis</th>
              <th className="px-4 py-3">Statut</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Chargement...</td></tr>}
            {!loading && bls.length === 0 && (
              <tr><td colSpan={10} className="px-4 py-8 text-center text-slate-400">Aucun B/L déclaré.</td></tr>
            )}
            {bls.map(b => {
              const st = STATUTS[b.statut] ?? { label: b.statut, cls: 'bg-slate-100 text-slate-600' };
              return (
                <tr key={b.id} className="border-b border-slate-50 last:border-0 hover:bg-slate-50/60">
                  <td className="px-4 py-3 font-mono font-medium">{b.numero_bl}</td>
                  <td className="px-4 py-3">{b.navire_nom ?? `#${b.navire_id}`}</td>
                  <td className="px-4 py-3">{b.client_nom ?? '-'}</td>
                  <td className="px-4 py-3 font-mono">{b.code_article ?? '-'}</td>
                  <td className="px-4 py-3">
                    {b.designation_marchandise ?? '-'}
                    {b.conditionnement && <div className="text-xs text-slate-400">{b.conditionnement}</div>}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    {b.quantite != null ? `${b.quantite.toLocaleString('fr-FR')} ${b.unite}` : '-'}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">
                    {b.poids_total_kg != null ? `${b.poids_total_kg.toLocaleString('fr-FR')} kg` : '-'}
                  </td>
                  <td className="px-4 py-3 text-right font-mono">{b.nombre_colis ?? '-'}</td>
                  <td className="px-4 py-3"><span className={`text-xs px-2 py-1 rounded-full ${st.cls}`}>{st.label}</span></td>
                  <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                    {b.statut === 'declare' && (
                      <button onClick={() => changerStatut(b, 'arrive')}
                        className="text-xs px-2 py-1 rounded bg-amber-600 text-white hover:bg-amber-700">Marquer arrivé</button>
                    )}
                    {b.statut === 'arrive' && (
                      <button onClick={() => changerStatut(b, 'livre')}
                        className="text-xs px-2 py-1 rounded bg-emerald-600 text-white hover:bg-emerald-700">Marquer livré</button>
                    )}
                    {(b.statut === 'declare' || b.statut === 'arrive') && (
                      <button onClick={() => changerStatut(b, 'annule')}
                        className="text-xs px-2 py-1 rounded border border-red-300 text-red-600 hover:bg-red-50">Annuler</button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showCreate && (
        <CreateBLModal navires={navires} clients={clients} articles={articles}
          onClose={() => setShowCreate(false)} onCreated={async () => { setShowCreate(false); await charger(); }} />
      )}
    </div>
  );
}

function CreateBLModal({ navires, clients, articles, onClose, onCreated }: any) {
  const [form, setForm] = useState({
    numero_bl: '', navire_id: '', client_id: '', article_id: '',
    designation_marchandise: '', quantite: '', unite: 'sacs',
    conditionnement: '', poids_total_kg: '', volume_m3: '',
    nombre_colis: '', notes: '',
  });
  const [saving, setSaving] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.navire_id) { toast.error('Le navire est requis'); return; }
    setSaving(true);
    try {
      await blMarchandiseAPI.creer({
        numero_bl: form.numero_bl || undefined,
        navire_id: Number(form.navire_id),
        client_id: form.client_id ? Number(form.client_id) : undefined,
        article_id: form.article_id ? Number(form.article_id) : undefined,
        designation_marchandise: form.designation_marchandise || undefined,
        quantite: form.quantite ? Number(form.quantite) : undefined,
        unite: form.unite,
        conditionnement: form.conditionnement || undefined,
        poids_total_kg: form.poids_total_kg ? Number(form.poids_total_kg) : undefined,
        volume_m3: form.volume_m3 ? Number(form.volume_m3) : undefined,
        nombre_colis: form.nombre_colis ? Number(form.nombre_colis) : undefined,
        notes: form.notes || undefined,
      });
      toast.success('B/L déclaré');
      onCreated();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Création impossible');
    } finally {
      setSaving(false);
    }
  };

  const f = (k: string) => (e: any) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
      <form onSubmit={submit} className="bg-white rounded-xl shadow-xl w-full max-w-2xl p-6 space-y-4 max-h-[90vh] overflow-y-auto">
        <h3 className="text-lg font-semibold text-slate-800">Déclarer un B/L de marchandise</h3>
        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm">N° B/L (vide = généré)
            <input value={form.numero_bl} onChange={f('numero_bl')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1 font-mono" />
          </label>
          <label className="text-sm">Navire *
            <select required value={form.navire_id} onChange={f('navire_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Choisir --</option>
              {navires.map((n: any) => <option key={n.id} value={n.id}>{n.nom}</option>)}
            </select>
          </label>
          <label className="text-sm">Client (donneur d'ordre)
            <select value={form.client_id} onChange={f('client_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Non précisé --</option>
              {clients.map((c: any) => <option key={c.id} value={c.id}>{c.name ?? c.nom}</option>)}
            </select>
          </label>
          <label className="text-sm">Code article
            <select value={form.article_id} onChange={f('article_id')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
              <option value="">-- Non précisé --</option>
              {articles.map((a: any) => <option key={a.id} value={a.id}>{a.code} - {a.designation}</option>)}
            </select>
          </label>
          <label className="text-sm col-span-2">Désignation marchandise
            <input value={form.designation_marchandise} onChange={f('designation_marchandise')}
              placeholder="ex : Riz parfumé 25 kg"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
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
          <label className="text-sm">Conditionnement
            <input value={form.conditionnement} onChange={f('conditionnement')} placeholder="sac 25 kg"
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Poids total (kg)
            <input type="number" step="0.001" value={form.poids_total_kg} onChange={f('poids_total_kg')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Volume (m³)
            <input type="number" step="0.001" value={form.volume_m3} onChange={f('volume_m3')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
          </label>
          <label className="text-sm">Nombre de colis
            <input type="number" value={form.nombre_colis} onChange={f('nombre_colis')}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 mt-1" />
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
            {saving ? '...' : 'Déclarer'}
          </button>
        </div>
      </form>
    </div>
  );
}
