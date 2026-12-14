'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { AlertTriangle, Compass, CreditCard, FileText, Package, RefreshCw } from 'lucide-react';
import { b2bPortalAPI } from '@/lib/api-client';
import { useB2bClient } from '@/hooks/useB2bClient';
import { toast } from 'sonner';

export default function B2BClientDashboard() {
  const { clients, clientId, setClientId, clientLabel } = useB2bClient();
  const [loading, setLoading] = useState(true);
  const [dossiers, setDossiers] = useState<any[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = async (cid: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await b2bPortalAPI.getDossiers(cid);
      const d = res.data;
      setDossiers(Array.isArray(d) ? d : (d?.dossiers || []));
    } catch (err: any) {
      setDossiers([]);
      setError(err?.response?.data?.detail || 'Impossible de charger les dossiers.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (clientId) loadDashboard(clientId);
    else { setDossiers([]); setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clientId]);

  const enCours = dossiers.filter(d => /cours|ouvert|encours|en_cours/i.test(String(d.statut || '')));
  const totalMontant = dossiers.reduce((s, d) => s + (Number(d.montant_total_xaf) || 0), 0);

  return (
    <div className="space-y-6">
      <div className="rounded-3xl border border-slate-800 bg-slate-900/80 p-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-black text-white">
              <Compass className="h-6 w-6 text-amber-400" /> Tableau de bord B2B
            </h1>
            <p className="mt-2 text-sm text-slate-400">
              Les opérations affichées proviennent des dossiers persistés de votre société.
            </p>
          </div>
          {clients.length > 0 && (
            <select
              value={clientId ?? ''}
              onChange={e => setClientId(e.target.value ? Number(e.target.value) : null)}
              className="px-4 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-amber-500"
            >
              <option value="">-- Sélectionner un compte client --</option>
              {clients.map(c => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
            </select>
          )}
        </div>
      </div>

      {loading && <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-sm text-slate-400">Chargement des dossiers...</div>}

      {!loading && !clientId && clients.length > 0 && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-sm text-slate-400">
          Sélectionnez un compte client pour afficher ses dossiers.
        </div>
      )}

      {!loading && clients.length === 0 && (
        <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-5 text-sm text-amber-200">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
            <div>
              <p>Aucun compte client accessible sur ce tenant.</p>
              <p className="mt-1 text-xs text-amber-300/80">Contactez votre gestionnaire EVO-LOG pour lier votre société au portail.</p>
            </div>
          </div>
        </div>
      )}

      {!loading && error && (
        <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-5 text-sm text-red-200">
          {error}
        </div>
      )}

      {!loading && clientId && dossiers.length > 0 && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
              <div className="text-xs font-mono text-slate-500 uppercase">Dossiers au total</div>
              <div className="text-2xl font-black text-white">{dossiers.length}</div>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
              <div className="text-xs font-mono text-slate-500 uppercase">En cours</div>
              <div className="text-2xl font-black text-amber-300">{enCours.length}</div>
            </div>
            <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5">
              <div className="text-xs font-mono text-slate-500 uppercase">Montant cumulé</div>
              <div className="text-2xl font-black text-emerald-400">{totalMontant.toLocaleString('fr-FR')} XAF</div>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-800 bg-slate-900/80 divide-y divide-slate-800/60">
            {dossiers.slice(0, 10).map((d) => (
              <div key={d.id} className="p-4 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <div className="font-mono text-xs font-bold text-amber-300">{d.reference || d.id}</div>
                  <div className="text-xs text-slate-300 truncate">{d.description || d.type || '-'}</div>
                  <div className="text-[11px] text-slate-500">{d.origine === 'TRANSPORT' ? 'Mission transport' : 'Transit'}{d.conteneur ? ` · ${d.conteneur}` : ''}</div>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-[11px] font-bold px-2 py-0.5 rounded bg-slate-800 text-slate-300">{d.statut}</div>
                  {d.montant_total_xaf != null && (
                    <div className="text-[11px] font-mono text-slate-400 mt-1">{Number(d.montant_total_xaf).toLocaleString('fr-FR')} XAF</div>
                  )}
                </div>
              </div>
            ))}
            {dossiers.length > 10 && (
              <div className="p-3 text-center text-xs text-slate-500">+ {dossiers.length - 10} autre(s) dossier(s)</div>
            )}
          </div>
        </>
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <Link href="/b2b/tracking" className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-slate-200 hover:border-amber-500/50">
          <Package className="mb-3 h-5 w-5 text-amber-400" />
          <span className="font-bold">Suivi cargaison</span>
        </Link>
        <Link href="/b2b/documents" className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-slate-200 hover:border-amber-500/50">
          <FileText className="mb-3 h-5 w-5 text-amber-400" />
          <span className="font-bold">Documents</span>
        </Link>
        <Link href="/b2b/factures" className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-slate-200 hover:border-amber-500/50">
          <CreditCard className="mb-3 h-5 w-5 text-amber-400" />
          <span className="font-bold">Factures & Paiements</span>
        </Link>
      </div>

      {clientId && (
        <button onClick={() => loadDashboard(clientId)} className="rounded-2xl border border-slate-800 bg-slate-900 px-5 py-3 text-sm font-bold text-slate-200 hover:border-amber-500/50 flex items-center gap-2">
          <RefreshCw className="h-4 w-4 text-amber-400" /> Actualiser
        </button>
      )}
    </div>
  );
}
