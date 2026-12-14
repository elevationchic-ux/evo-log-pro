'use client';

import React, { useState } from 'react';
import {
  FileText,
  Sparkles,
  Play,
  Download,
  Database,
  CheckCircle2,
  Table,
  Layers
} from 'lucide-react';
import { toast } from 'sonner';
import { metierAPI } from '@/lib/api-client';

interface WidgetResult {
  titre: string;
  data: any;
  erreur?: string;
}

// Chaque domaine est adossé à des indicateurs analytiques réels
// (/api/v1/metier) calculés depuis les données persistées.
const DOMAINES: Record<string, { label: string; desc: string; widgets: { titre: string; fetcher: () => Promise<any> }[] }> = {
  transit: {
    label: 'Transit & Déclarations Douanières',
    desc: 'DUM, déclarations en attente, conformité des inspections',
    widgets: [
      { titre: 'Déclarations douanières en attente', fetcher: () => metierAPI.getDouaneAttente() },
      { titre: 'Conformité des inspections transit', fetcher: () => metierAPI.getTransitConformite() },
    ],
  },
  acconage: {
    label: 'Opérations Portuaires & Manutention',
    desc: 'Tickets de maintenance, parc engins, santé des modules',
    widgets: [
      { titre: 'Tickets de maintenance par sévérité', fetcher: () => metierAPI.getMaintenanceTickets() },
      { titre: 'Pneus sous le seuil légal', fetcher: () => metierAPI.getParcPneus() },
      { titre: 'Santé des modules', fetcher: () => metierAPI.getDashboardSante() },
    ],
  },
  transport: {
    label: 'Transport Flotte & Gestion Carburant',
    desc: 'Tournées, conformité marchandises dangereuses, repos, carburant',
    widgets: [
      { titre: 'Tournées par chauffeur', fetcher: () => metierAPI.getTransportTournees() },
      { titre: 'Conformité marchandises dangereuses', fetcher: () => metierAPI.getTransportDg() },
      { titre: 'Chauffeurs à repos insuffisant', fetcher: () => metierAPI.getTransportRepos() },
      { titre: 'Cuves carburant sous seuil', fetcher: () => metierAPI.getCuvesEnAlerte(20) },
    ],
  },
  magasin: {
    label: 'Entrepôts Logistiques & Stocks',
    desc: 'Écarts d\'inventaire et alertes stock',
    widgets: [
      { titre: 'Écarts d\'inventaire', fetcher: () => metierAPI.getMagasinEcarts() },
    ],
  },
  finance: {
    label: 'Facturation & Recouvrement OHADA',
    desc: 'Rentabilité, trésorerie prévisionnelle, budget, indicateurs',
    widgets: [
      { titre: 'Chiffre d\'affaires par client', fetcher: () => metierAPI.getRentabilite() },
      { titre: 'Rentabilité par mission', fetcher: () => metierAPI.getRentabiliteMissions() },
      { titre: 'Trésorerie prévisionnelle', fetcher: () => metierAPI.getFinancePrevisions() },
      { titre: 'Avances d\'affacturage', fetcher: () => metierAPI.getFinanceAffacturage() },
      { titre: 'Contrôle budgétaire', fetcher: () => metierAPI.getControleBudgetaire() },
      { titre: 'Indicateurs financiers', fetcher: () => metierAPI.getIndicateursFinanciers() },
    ],
  },
  qhse: {
    label: 'Sécurité QHSE & Conformité',
    desc: 'Dépassements normes, permis, formations, quasi-accidents',
    widgets: [
      { titre: 'Dépassements de normes environnementales', fetcher: () => metierAPI.getQhseDepassements() },
      { titre: 'Permis de travail et conformité', fetcher: () => metierAPI.getQhsePermis() },
      { titre: 'Formations QHSE expirées', fetcher: () => metierAPI.getQhseFormations() },
      { titre: 'Quasi-accidents', fetcher: () => metierAPI.getQhseQuasiAccidents() },
    ],
  },
};

// ─── Rendu générique de données réelles ──────────────────
const isScalar = (v: any) => v === null || ['string', 'number', 'boolean'].includes(typeof v);

function DataView({ data, depth = 0 }: { data: any; depth?: number }) {
  if (data === null || data === undefined) {
    return <p className="text-xs text-on-surface-variant italic">Aucune donnée.</p>;
  }
  if (isScalar(data)) {
    return <p className="text-sm font-mono text-on-surface">{String(data)}</p>;
  }
  if (Array.isArray(data)) {
    if (data.length === 0) {
      return <p className="text-xs text-on-surface-variant italic">Aucun enregistrement sur la période.</p>;
    }
    if (data.every(isScalar)) {
      return (
        <div className="flex flex-wrap gap-2">
          {data.slice(0, 30).map((v, i) => (
            <span key={i} className="px-2.5 py-1 bg-surface-container rounded-lg text-xs font-mono text-on-surface">{String(v)}</span>
          ))}
          {data.length > 30 && <span className="text-xs text-on-surface-variant">+{data.length - 30} autres</span>}
        </div>
      );
    }
    const items = data.slice(0, 50);
    const cols = Array.from(new Set(items.flatMap(o => (o && typeof o === 'object' ? Object.keys(o) : [])))).slice(0, 8);
    if (cols.length === 0) {
      return <pre className="text-[11px] bg-surface-container-low p-3 rounded-xl overflow-x-auto">{JSON.stringify(data, null, 2)}</pre>;
    }
    return (
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="bg-surface-container-low border-b border-outline uppercase font-semibold text-on-surface-variant">
              {cols.map(c => <th key={c} className="p-2.5">{c}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-outline/40">
            {items.map((row, i) => (
              <tr key={i} className="hover:bg-surface-container/50">
                {cols.map(c => (
                  <td key={c} className="p-2.5 font-mono text-on-surface">
                    {row && typeof row === 'object' ? (isScalar(row[c]) ? String(row[c] ?? '-') : JSON.stringify(row[c])) : '-'}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {data.length > 50 && <p className="text-[11px] text-on-surface-variant mt-2">{data.length - 50} lignes supplémentaires non affichées.</p>}
      </div>
    );
  }
  // Objet : champs scalaires en liste + sous-objets/tableaux imbriqués
  const entries = Object.entries(data).filter(([, v]) => !['string', 'number', 'boolean'].includes(typeof v) || v !== null);
  const scalars = Object.entries(data).filter(([, v]) => isScalar(v) && v !== null && v !== '');
  return (
    <div className="space-y-3">
      {scalars.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          {scalars.slice(0, 16).map(([k, v]) => (
            <div key={k} className="bg-surface-container-low rounded-xl p-2.5">
              <div className="text-[10px] uppercase font-semibold text-on-surface-variant truncate">{k}</div>
              <div className="text-sm font-mono font-bold text-on-surface truncate">{String(v)}</div>
            </div>
          ))}
        </div>
      )}
      {depth < 2 && entries.map(([k, v]) => (
        <div key={k} className="border border-outline/60 rounded-xl p-3">
          <div className="text-xs font-bold text-on-surface-variant uppercase mb-2">{k}</div>
          <DataView data={v} depth={depth + 1} />
        </div>
      ))}
    </div>
  );
}

export default function ReportsBiReportGeneratorPage() {
  const [domain, setDomain] = useState('transit');
  const [isGenerating, setIsGenerating] = useState(false);
  const [results, setResults] = useState<WidgetResult[] | null>(null);
  const [generatedAt, setGeneratedAt] = useState<string | null>(null);

  const handleGenerate = async () => {
    setIsGenerating(true);
    setResults(null);
    const widgets = DOMAINES[domain]?.widgets || [];
    const settled = await Promise.allSettled(
      widgets.map(async w => ({ titre: w.titre, data: (await w.fetcher())?.data }))
    );
    setResults(settled.map((r, i) => r.status === 'fulfilled'
      ? r.value
      : { titre: widgets[i].titre, data: null, erreur: 'Indicateur indisponible' }));
    setGeneratedAt(new Date().toLocaleString('fr-FR'));
    setIsGenerating(false);
    toast.success('Rapport analytique généré depuis les données réelles.');
  };

  const handleExportCSV = () => {
    if (!results?.length) { toast.error('Générez d\'abord un rapport.'); return; }
    const lines: string[] = [`Rapport ${DOMAINES[domain].label} - ${generatedAt}`, ''];
    for (const w of results) {
      lines.push(`# ${w.titre}`);
      const arr = Array.isArray(w.data) ? w.data : (w.data && typeof w.data === 'object' ? [w.data] : []);
      if (arr.length && typeof arr[0] === 'object') {
        const cols = Array.from(new Set(arr.flatMap(o => Object.keys(o || {})))).slice(0, 10);
        lines.push(cols.join(';'));
        for (const row of arr.slice(0, 500)) {
          lines.push(cols.map(c => String((row as any)?.[c] ?? '').replace(/[;\n]/g, ' ')).join(';'));
        }
      } else {
        lines.push(JSON.stringify(w.data));
      }
      lines.push('');
    }
    const blob = new Blob(['﻿' + lines.join('\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `rapport-${domain}-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportJSON = () => {
    if (!results?.length) { toast.error('Générez d\'abord un rapport.'); return; }
    const blob = new Blob([JSON.stringify({ domaine: domain, genere_le: generatedAt, resultats: results }, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `rapport-${domain}-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-outline pb-5">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-primary/10 rounded-xl text-primary">
            <Sparkles className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-on-surface">Générateur de Rapports Personnalisés</h1>
            <p className="text-sm text-on-surface-variant">
              Extraction croisée des indicateurs analytiques réels par domaine métier
            </p>
          </div>
        </div>

        <button
          onClick={handleGenerate}
          disabled={isGenerating}
          className="flex items-center gap-2 px-4 py-2 text-xs font-semibold rounded-xl bg-primary text-on-primary hover:opacity-95 transition-opacity disabled:opacity-50"
        >
          <Play className={`w-4 h-4 ${isGenerating ? 'animate-spin' : ''}`} />
          {isGenerating ? 'Génération en cours...' : 'Exécuter la Requête'}
        </button>
      </div>

      {/* Domain selector */}
      <div className="bg-surface border border-outline rounded-2xl p-5 space-y-4">
        <div className="flex items-center gap-2 border-b border-outline pb-3">
          <Database className="w-5 h-5 text-primary" />
          <h2 className="font-bold text-sm text-on-surface">Domaine de Données</h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {Object.entries(DOMAINES).map(([id, d]) => (
            <button
              key={id}
              onClick={() => { setDomain(id); setResults(null); }}
              className={`p-3.5 rounded-xl border text-left transition-all ${domain === id
                  ? 'border-primary bg-primary/5 shadow-sm'
                  : 'border-outline hover:bg-surface-container'
                }`}
            >
              <div className="font-bold text-xs text-on-surface">{d.label}</div>
              <div className="text-[11px] text-on-surface-variant mt-1">{d.desc}</div>
              <div className="text-[10px] text-on-surface-variant/70 mt-1.5">{d.widgets.length} indicateur{d.widgets.length > 1 ? 's' : ''}</div>
            </button>
          ))}
        </div>
      </div>

      {/* Results */}
      <div className="bg-surface border border-outline rounded-2xl overflow-hidden shadow-sm">
        <div className="px-5 py-4 border-b border-outline flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-surface-container-low">
          <div className="flex items-center gap-2">
            <Table className="w-5 h-5 text-primary" />
            <h2 className="font-bold text-sm text-on-surface">
              {results ? `Rapport - ${DOMAINES[domain].label}` : 'Aperçu du Rapport'}
            </h2>
            {generatedAt && <span className="text-[11px] text-on-surface-variant">généré le {generatedAt}</span>}
          </div>

          {results && (
            <div className="flex items-center gap-2">
              <button
                onClick={handleExportCSV}
                className="px-3 py-1.5 bg-surface border border-outline rounded-lg text-xs font-semibold text-on-surface hover:bg-surface-container flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                CSV
              </button>
              <button
                onClick={handleExportJSON}
                className="px-3 py-1.5 bg-surface border border-outline rounded-lg text-xs font-semibold text-on-surface hover:bg-surface-container flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                JSON
              </button>
            </div>
          )}
        </div>

        {!results ? (
          <div className="p-12 text-center">
            <Layers className="w-12 h-12 text-on-surface-variant/40 mx-auto mb-3" />
            <h3 className="font-semibold text-on-surface text-base">Aucun rapport n'est actuellement exécuté</h3>
            <p className="text-xs text-on-surface-variant mt-1 max-w-md mx-auto">
              Sélectionnez un domaine puis cliquez sur « Exécuter la Requête » pour interroger les indicateurs analytiques réels de ce domaine.
            </p>
          </div>
        ) : (
          <div className="p-5 space-y-5">
            {results.map((w, i) => (
              <div key={i} className="border border-outline/60 rounded-2xl p-4">
                <div className="flex items-center gap-2 mb-3">
                  <FileText className="w-4 h-4 text-primary" />
                  <h3 className="font-bold text-sm text-on-surface">{w.titre}</h3>
                  {w.erreur && <span className="text-[10px] px-2 py-0.5 bg-red-500/10 text-red-500 rounded-full font-semibold">{w.erreur}</span>}
                </div>
                {w.erreur ? (
                  <p className="text-xs text-on-surface-variant italic">Indicateur indisponible pour le moment.</p>
                ) : (
                  <DataView data={w.data} />
                )}
              </div>
            ))}
            <div className="flex items-center gap-2 text-[11px] text-on-surface-variant pt-2">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
              Données agrégées en temps réel depuis les tables métier. Les filtres par période et métriques seront disponibles lorsque les endpoints les exposeront.
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
