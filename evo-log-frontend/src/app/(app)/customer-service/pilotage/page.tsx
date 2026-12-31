'use client';

import { useCallback, useEffect, useState } from 'react';
import { toast } from 'sonner';
import { useCan } from '@/hooks/useCan';
import { csPilotageAPI, tiersAPI } from '@/lib/api-client';

interface Tdb {
  demandes_retrait: Record<string, number>;
  demandes_transport: Record<string, number>;
  nantissements: Record<string, number>;
  reclamations: Record<string, number>;
  evenements_journal: number;
  dossier_le_plus_ancien_jours: { retrait_bloque_ou_valide: number | null; transport_soumis_ou_tarife: number | null };
}

interface Rapport {
  periode: { date_debut: string | null; date_fin: string | null };
  nb_agents: number;
  total_actions: number;
  agents: {
    user_id: number | null; user_nom: string;
    total: number; par_action: Record<string, number>; par_domaine: Record<string, number>;
  }[];
}

interface Dossier {
  client_id: number; client_nom: string;
  solvabilite: { en_regle?: boolean; [k: string]: unknown };
  compteurs: { retraits: number; transports: number; reclamations: number; reclamations_ouvertes: number; nantissements_actifs: number };
  demandes_retrait: { reference: string; statut: string }[];
  demandes_transport: { reference: string; statut: string }[];
  reclamations: { reference: string; statut: string; type_reclamation: string }[];
  nantissements: { reference: string; statut: string }[];
}

const ACTION_LABELS: Record<string, string> = {
  cree: 'Créations', assignee: 'Assignations', validee: 'Validations',
  rejetee: 'Rejets', annulee: 'Annulations', executee: 'Exécutions',
  signee: 'Signatures', tarifee: 'Tarifications', confirmee: 'Confirmations',
  refusee: 'Refus', mission_liee: 'Missions liées', leve: 'Levées',
  declaree: 'Déclarations', en_instruction: 'Instructions',
  resolue: 'Résolutions', cloturee: 'Clôtures',
};

function Kpi({ label, value }: { label: string; value: number | string }) {
  return (
    <div className="bg-white rounded-xl border border-slate-200 p-4">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="text-2xl font-bold text-slate-800 mt-1">{value}</div>
    </div>
  );
}

function Statuts({ data }: { data?: Record<string, number> }) {
  if (!data) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {Object.entries(data).map(([k, v]) => (
        <span key={k} className="text-xs px-2 py-1 rounded-full bg-slate-100 text-slate-700">
          {k.replace(/_/g, ' ')} : <b>{v}</b>
        </span>
      ))}
    </div>
  );
}

export default function PilotageCSPage() {
  const can = useCan();
  const canReadPilotage = can('service_client.pilotage.read');
  const canReadDossier = can('service_client.commandes.read');
  const [onglet, setOnglet] = useState<'tdb' | 'rapport' | 'dossier'>('tdb');
  const [tdb, setTdb] = useState<Tdb | null>(null);
  const [rapport, setRapport] = useState<Rapport | null>(null);
  const [loading, setLoading] = useState(false);
  const [dDebut, setDDebut] = useState('');
  const [dFin, setDFin] = useState('');
  const [clients, setClients] = useState<any[]>([]);
  const [clientSel, setClientSel] = useState('');
  const [dossier, setDossier] = useState<Dossier | null>(null);

  const charger = useCallback(async () => {
    if (!canReadPilotage || onglet === 'dossier') {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      if (onglet === 'tdb') {
        const r = await csPilotageAPI.tableauDeBord();
        setTdb(r.data?.data ?? null);
      } else if (onglet === 'rapport') {
        const params: Record<string, string> = {};
        if (dDebut) params.date_debut = dDebut;
        if (dFin) params.date_fin = dFin;
        const r = await csPilotageAPI.rapportActivite(params);
        setRapport(r.data?.data ?? null);
      }
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Chargement impossible');
    } finally {
      setLoading(false);
    }
  }, [canReadPilotage, onglet, dDebut, dFin]);

  useEffect(() => { charger(); }, [charger]);

  useEffect(() => {
    if ((onglet === 'tdb' || onglet === 'rapport') && !canReadPilotage && canReadDossier) {
      setOnglet('dossier');
    } else if (onglet === 'dossier' && !canReadDossier && canReadPilotage) {
      setOnglet('tdb');
    }
  }, [onglet, canReadPilotage, canReadDossier]);

  useEffect(() => {
    if (!canReadDossier) return;
    (async () => {
      try {
        const c = await tiersAPI.getClients({ limit: 500 });
        setClients(c.data?.data ?? c.data?.items ?? c.data ?? []);
      } catch (e: any) {
        toast.error(e?.response?.data?.detail || 'Chargement des clients impossible');
      }
    })();
  }, [canReadDossier]);

  const voirDossier = async () => {
    if (!canReadDossier || !clientSel) return;
    try {
      const r = await csPilotageAPI.dossierClient(Number(clientSel));
      setDossier(r.data?.data ?? null);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || 'Dossier introuvable');
      setDossier(null);
    }
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-5">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">Pilotage customer service</h1>
        <p className="text-sm text-slate-500 mt-1">
          Tableau de bord, production par agent (périmètre hiérarchique) et
          vue 360° client  données réelles uniquement.
        </p>
      </div>

      <div className="flex gap-2 border-b border-slate-200">
        {([
          ['tdb', 'Tableau de bord'],
          ['rapport', "Rapport d'activité"],
          ['dossier', 'Dossier client'],
        ] as const).filter(([k]) => k === 'dossier' ? canReadDossier : canReadPilotage).map(([k, label]) => (
          <button key={k} onClick={() => setOnglet(k)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${onglet === k ? 'border-indigo-600 text-indigo-700' : 'border-transparent text-slate-500 hover:text-slate-700'}`}>
            {label}
          </button>
        ))}
      </div>

      {!canReadPilotage && !canReadDossier && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
          Vous n’avez pas la permission de consulter le pilotage customer service.
        </div>
      )}

      {loading && <div className="text-slate-400 text-sm py-8 text-center">Chargement…</div>}

      {onglet === 'tdb' && !loading && tdb && (
        <div className="space-y-5">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <Kpi label="Demandes de retrait" value={Object.values(tdb.demandes_retrait).reduce((a, b) => a + b, 0)} />
            <Kpi label="Demandes de transport" value={Object.values(tdb.demandes_transport).reduce((a, b) => a + b, 0)} />
            <Kpi label="Réclamations" value={Object.values(tdb.reclamations).reduce((a, b) => a + b, 0)} />
            <Kpi label="Événements journalisés" value={tdb.evenements_journal} />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
              <div className="font-medium text-sm">Demandes de retrait</div>
              <Statuts data={tdb.demandes_retrait} />
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
              <div className="font-medium text-sm">Demandes de transport</div>
              <Statuts data={tdb.demandes_transport} />
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
              <div className="font-medium text-sm">Réclamations</div>
              <Statuts data={tdb.reclamations} />
            </div>
            <div className="bg-white rounded-xl border border-slate-200 p-4 space-y-2">
              <div className="font-medium text-sm">Nantissements</div>
              <Statuts data={tdb.nantissements} />
            </div>
          </div>
          <div className="bg-white rounded-xl border border-slate-200 p-4 text-sm space-y-1">
            <div className="font-medium">Dossiers les plus anciens (jours)</div>
            <div className="text-slate-600">
              Retrait bloquée/validée : {tdb.dossier_le_plus_ancien_jours.retrait_bloque_ou_valide ?? ''} j
              {' · '}Transport soumis/tarifé : {tdb.dossier_le_plus_ancien_jours.transport_soumis_ou_tarife ?? ''} j
            </div>
          </div>
        </div>
      )}

      {onglet === 'rapport' && !loading && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 flex gap-3 items-end flex-wrap">
            <label className="text-sm text-slate-600">Du
              <input type="date" value={dDebut} onChange={e => setDDebut(e.target.value)}
                className="block border border-slate-300 rounded-lg px-3 py-2 mt-1" />
            </label>
            <label className="text-sm text-slate-600">Au
              <input type="date" value={dFin} onChange={e => setDFin(e.target.value)}
                className="block border border-slate-300 rounded-lg px-3 py-2 mt-1" />
            </label>
            <button onClick={charger}
              className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700">
              Actualiser
            </button>
            {rapport && (
              <span className="text-sm text-slate-500 ml-auto">
                {rapport.nb_agents} agent(s) · {rapport.total_actions} actions
              </span>
            )}
          </div>
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500 bg-slate-50 border-b border-slate-200">
                  <th className="px-4 py-3">Agent</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                  <th className="px-4 py-3">Répartition par type</th>
                  <th className="px-4 py-3">Dossiers traités</th>
                </tr>
              </thead>
              <tbody>
                {rapport?.agents.length === 0 && (
                  <tr><td colSpan={4} className="px-4 py-8 text-center text-slate-400">Aucune action sur la période.</td></tr>
                )}
                {rapport?.agents.map((a, i) => (
                  <tr key={a.user_id ?? i} className="border-b border-slate-50 last:border-0">
                    <td className="px-4 py-3 font-medium">{a.user_nom}</td>
                    <td className="px-4 py-3 text-right font-mono font-semibold">{a.total}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        {Object.entries(a.par_action).map(([k, v]) => (
                          <span key={k} className="text-xs px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                            {ACTION_LABELS[k] ?? k} : {v}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {Object.entries(a.par_domaine).map(([k, v]) => `${k} (${v})`).join(' · ')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {onglet === 'dossier' && (
        <div className="space-y-4">
          <div className="bg-white rounded-xl border border-slate-200 p-4 flex gap-3 items-end">
            <label className="text-sm text-slate-600 flex-1">Client
              <select value={clientSel} onChange={e => { setClientSel(e.target.value); setDossier(null); }}
                className="block w-full border border-slate-300 rounded-lg px-3 py-2 mt-1">
                <option value=""> Sélectionner </option>
                {clients.map((c: any) => (
                  <option key={c.id} value={c.id}>{c.nom ?? c.name ?? c.raison_sociale ?? `#${c.id}`}</option>
                ))}
              </select>
            </label>
            <button onClick={voirDossier} disabled={!clientSel || !canReadDossier}
              className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm hover:bg-indigo-700 disabled:opacity-50">
              Ouvrir le dossier
            </button>
          </div>
          {dossier && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                <Kpi label="Retraits" value={dossier.compteurs.retraits} />
                <Kpi label="Transports" value={dossier.compteurs.transports} />
                <Kpi label="Réclamations" value={dossier.compteurs.reclamations} />
                <Kpi label="Réclam. ouvertes" value={dossier.compteurs.reclamations_ouvertes} />
                <Kpi label="Nantissements actifs" value={dossier.compteurs.nantissements_actifs} />
              </div>
              <div className="bg-white rounded-xl border border-slate-200 p-4 text-sm">
                <span className="text-slate-500">Solvabilité : </span>
                <span className={`font-medium ${dossier.solvabilite?.en_regle ? 'text-emerald-700' : 'text-red-700'}`}>
                  {dossier.solvabilite?.en_regle ? 'Client en règle' : 'Client non en règle'}
                </span>
                {dossier.solvabilite && (
                  <pre className="mt-2 text-xs text-slate-500 bg-slate-50 rounded-lg p-3 overflow-x-auto">
                    {JSON.stringify(dossier.solvabilite, null, 2)}
                  </pre>
                )}
              </div>
              {([
                ['Demandes de retrait', dossier.demandes_retrait],
                ['Demandes de transport', dossier.demandes_transport],
                ['Réclamations', dossier.reclamations],
                ['Nantissements', dossier.nantissements],
              ] as const).map(([titre, rows]) => (
                <div key={titre} className="bg-white rounded-xl border border-slate-200 p-4">
                  <div className="font-medium text-sm mb-2">{titre} ({rows.length})</div>
                  {rows.length === 0 && <div className="text-xs text-slate-400">Aucun élément.</div>}
                  <div className="flex flex-wrap gap-1.5">
                    {rows.map((r, i) => (
                      <span key={i} className="text-xs px-2 py-1 rounded-full bg-slate-100 text-slate-700 font-mono">
                        {r.reference} · {r.statut}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
