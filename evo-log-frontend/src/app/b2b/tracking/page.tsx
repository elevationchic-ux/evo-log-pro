'use client';

import React, { useEffect, useState } from 'react';
import { AlertTriangle, Package, Search } from 'lucide-react';
import { b2bPortalAPI } from '@/lib/api-client';

export default function B2BTrackingPage() {
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);

  useEffect(() => {
    setQuery(new URLSearchParams(window.location.search).get('query') || '');
  }, []);

  const track = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setMessage(null);
    setResult(null);
    try {
      const res = await b2bPortalAPI.trackCargo(query.trim());
      setResult(res.data);
    } catch (err: any) {
      setMessage(err?.response?.data?.detail || 'Aucun suivi trouvé pour cette référence.');
    } finally {
      setLoading(false);
    }
  };

  const etapes: any[] = result?.etapes || [];

  return (
    <div className="space-y-6">
      <div className="rounded-3xl border border-slate-800 bg-slate-900/80 p-6">
        <h1 className="flex items-center gap-2 text-2xl font-black text-white">
          <Package className="h-6 w-6 text-amber-400" /> Suivi de cargaison
        </h1>
        <p className="mt-2 text-sm text-slate-400">Saisissez une référence existante pour interroger le suivi persistant.</p>
      </div>
      <form onSubmit={track} className="flex flex-col gap-3 rounded-2xl border border-slate-800 bg-slate-900 p-5 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input value={query} onChange={(event) => setQuery(event.target.value)} className="h-11 w-full rounded-xl border border-slate-700 bg-slate-950 pl-10 pr-4 text-sm text-white" placeholder="B/L, conteneur ou booking" />
        </div>
        <button disabled={loading} className="rounded-xl bg-amber-500 px-5 py-2 text-sm font-black text-slate-950 disabled:opacity-60">
          {loading ? 'Recherche...' : 'Rechercher'}
        </button>
      </form>
      {message && (
        <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-5 text-sm text-amber-200">
          <div className="flex gap-3"><AlertTriangle className="h-5 w-5 shrink-0" /> <span>{message}</span></div>
        </div>
      )}
      {result && (
        <div className="rounded-2xl border border-slate-800 bg-slate-900/80 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <div className="font-mono text-lg font-black text-amber-300">
                {result.ancre?.numero_conteneur || result.ancre?.numero_bl || query}
              </div>
              <div className="text-xs text-slate-400">
                {result.ancre?.numero_bl ? `BL : ${result.ancre.numero_bl}` : 'Référence sans B/L'}
                {result.ancre?.conteneur_resolu ? ' · Conteneur identifié' : ' · Conteneur non résolu'}
              </div>
            </div>
          </div>
          {result.conteneur && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="bg-slate-950 rounded-xl p-3 border border-slate-800">
                <div className="text-slate-500">Type</div>
                <div className="font-bold text-slate-200">{result.conteneur.type} {result.conteneur.taille_pieds}p</div>
              </div>
              <div className="bg-slate-950 rounded-xl p-3 border border-slate-800">
                <div className="text-slate-500">Compagnie</div>
                <div className="font-bold text-slate-200">{result.conteneur.compagnie || 'N/A'}</div>
              </div>
              <div className="bg-slate-950 rounded-xl p-3 border border-slate-800">
                <div className="text-slate-500">Propriétaire</div>
                <div className="font-bold text-slate-200">{result.conteneur.proprietaire || 'N/A'}</div>
              </div>
              <div className="bg-slate-950 rounded-xl p-3 border border-slate-800">
                <div className="text-slate-500">État</div>
                <div className="font-bold text-slate-200">{result.conteneur.etat}</div>
              </div>
            </div>
          )}
          <div className="space-y-2">
            {etapes.map((step: any, i: number) => (
              <div key={step.cle || i} className={`flex items-start gap-3 p-3 rounded-xl border text-xs ${
                step.etat === 'reel' ? 'border-emerald-500/20 bg-emerald-500/5' : 'border-slate-800 bg-slate-950/50'
              }`}>
                <div className={`w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-black shrink-0 ${
                  step.etat === 'reel' ? 'bg-emerald-500 text-white' : 'bg-slate-800 text-slate-400'
                }`}>
                  {step.etat === 'reel' ? '✓' : i + 1}
                </div>
                <div className="flex-1">
                  <div className="font-bold text-slate-200">{step.libelle}</div>
                  <div className="text-slate-500">
                    {step.etat === 'reel' ? `${step.enregistrements?.length || 0} enregistrement(s) réel(s)` : step.etat === 'absent' ? 'Aucune donnée enregistrée' : 'Non corrélable en base'}
                  </div>
                </div>
              </div>
            ))}
          </div>
          {(result.avertissements || []).length > 0 && (
            <div className="bg-amber-500/5 border border-amber-500/20 rounded-xl p-3">
              <div className="text-[11px] font-bold text-amber-400 uppercase mb-1">Avertissements</div>
              <ul className="text-xs text-slate-400 space-y-1 list-disc list-inside">
                {result.avertissements.map((a: string, i: number) => <li key={i}>{a}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
