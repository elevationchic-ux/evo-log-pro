'use client';

import React, { useState, useEffect, useCallback } from 'react';
import {
  FileSpreadsheet,
  Download,
  Calendar,
  RefreshCw,
  Layers,
  BookOpen,
  Printer
} from 'lucide-react';
import { toast } from 'sonner';
import { apiClient } from '@/lib/api-client';

const fmt = (v: unknown): string => {
  const n = Number(v ?? 0);
  return Number.isFinite(n) ? `${n.toLocaleString('fr-FR')} FCFA` : 'N/A';
};

const Row = ({ label, value, strong, negative }: { label: string; value: unknown; strong?: boolean; negative?: boolean }) => (
  <div className={`flex justify-between items-center py-2 ${strong ? 'font-bold text-base text-primary border-t-2 border-outline pt-3' : 'text-sm border-b border-outline/50'}`}>
    <span className={`font-medium ${strong ? 'text-on-surface' : negative ? 'text-red-500' : 'text-on-surface'}`}>{label}</span>
    <span className={`font-mono font-bold ${strong ? 'text-primary' : negative ? 'text-red-500' : 'text-on-surface'}`}>{fmt(value)}</span>
  </div>
);

export default function ReportsBiFinancialReportsOhadaPage() {
  const [activeTab, setActiveTab] = useState<'bilan' | 'resultat' | 'tafire' | 'sig' | 'balance'>('bilan');
  const [selectedYear, setSelectedYear] = useState(String(new Date().getFullYear()));
  const [loading, setLoading] = useState(false);
  const [etats, setEtats] = useState<any | null>(null);
  const [exerciceId, setExerciceId] = useState<number | null>(null);
  const [balance, setBalance] = useState<any | null>(null);
  const [balanceLoading, setBalanceLoading] = useState(false);

  const loadEtats = useCallback(async () => {
    setLoading(true);
    setEtats(null);
    setBalance(null);
    try {
      const res = await apiClient.get('/api/v1/comptabilite-avance/cloture/etats', { params: { annee: selectedYear } });
      const exId = res.data?.exercice_id;
      setExerciceId(exId ?? null);
      if (exId == null) {
        setEtats(null);
        return;
      }
      const det = await apiClient.get('/api/v1/comptabilite-avance/etats-financiers/dernier', { params: { exercice_id: exId } });
      setEtats(det.data || {});
    } catch (err: any) {
      if (err?.response?.status === 404) {
        setEtats(null);
      } else {
        toast.error(err?.response?.data?.detail || 'Impossible de charger les états financiers.');
      }
    } finally {
      setLoading(false);
    }
  }, [selectedYear]);

  const loadBalance = useCallback(async () => {
    if (exerciceId == null) return;
    setBalanceLoading(true);
    try {
      const list = await apiClient.get('/api/v1/comptabilite-avance/balances', { params: { exercice_id: exerciceId } });
      const items = Array.isArray(list.data) ? list.data : [];
      const latest = items[items.length - 1];
      if (!latest) { setBalance(null); return; }
      const detail = await apiClient.get(`/api/v1/comptabilite-avance/balance/${latest.id}`);
      setBalance(detail.data || null);
    } catch {
      setBalance(null);
    } finally {
      setBalanceLoading(false);
    }
  }, [exerciceId]);

  useEffect(() => { loadEtats(); }, [loadEtats]);
  useEffect(() => { if (activeTab === 'balance') loadBalance(); }, [activeTab, loadBalance]);

  const handleExportPDF = async () => {
    if (exerciceId == null) { toast.error('Aucun exercice comptable pour cette année.'); return; }
    try {
      const res = await apiClient.get('/api/v1/comptabilite-avance/etats-financiers/export/pdf', {
        params: { exercice_id: exerciceId },
        responseType: 'blob',
      });
      const contentType = String(res.headers['content-type'] || '');
      const isPdf = contentType.includes('pdf');
      const blob = new Blob([res.data], { type: contentType || 'application/octet-stream' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `etats-financiers-${selectedYear}.${isPdf ? 'pdf' : 'html'}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Export PDF indisponible pour cet exercice.');
    }
  };

  const handleExportCSV = () => {
    const lignes = balance?.lignes || [];
    if (!lignes.length) { toast.error('Aucune balance disponible pour export.'); return; }
    const header = 'Compte;Intitulé;Total Débit;Total Crédit;Solde Débit;Solde Crédit';
    const rows = lignes.map((l: any) =>
      [l.compte_numero || '', l.compte_intitule || '', l.total_debit ?? 0, l.total_credit ?? 0, l.solde_debit ?? 0, l.solde_credit ?? 0]
        .map(v => String(v).replace(';', ','))
        .join(';')
    );
    const blob = new Blob(['﻿' + [header, ...rows].join('\n')], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `balance-${selectedYear}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const bilan = etats?.bilan;
  const cr = etats?.compte_resultat;
  const tafire = etats?.tafire;
  const sig = etats?.sig;
  const anyEtat = bilan || cr || tafire || sig;

  return (
    <div className="p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-outline pb-5">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-primary/10 rounded-xl text-primary">
            <FileSpreadsheet className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-on-surface">États Financiers SYSCOHADA Révisé</h1>
            <p className="text-sm text-on-surface-variant">
              Liasse comptable officielle conforme OHADA · Bilan, Compte de Résultat & Flux de Trésorerie
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            onClick={handleExportCSV}
            className="flex items-center gap-2 px-3.5 py-2 text-xs font-semibold rounded-xl bg-surface border border-outline hover:bg-surface-container text-on-surface transition-colors"
          >
            <Download className="w-4 h-4" />
            Export CSV Balance
          </button>
          <button
            onClick={handleExportPDF}
            className="flex items-center gap-2 px-4 py-2 text-xs font-semibold rounded-xl bg-primary text-on-primary hover:opacity-95 transition-opacity"
          >
            <Printer className="w-4 h-4" />
            Export PDF / Imprimer
          </button>
        </div>
      </div>

      {/* Exercice selector */}
      <div className="bg-surface border border-outline rounded-2xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-xs font-medium text-on-surface-variant">
            <Calendar className="w-4 h-4" />
            <span>Exercice fiscal :</span>
          </div>
          <select
            value={selectedYear}
            onChange={(e) => setSelectedYear(e.target.value)}
            className="bg-surface-container-low border border-outline text-xs rounded-xl px-3 py-1.5 text-on-surface focus:outline-none focus:border-primary"
          >
            {[0, 1, 2, 3].map(i => {
              const y = new Date().getFullYear() - i;
              return <option key={y} value={String(y)}>Exercice {y}{i === 0 ? ' (En cours)' : ''}</option>;
            })}
          </select>
          {exerciceId != null && (
            <span className="text-[11px] text-on-surface-variant font-mono">
              Exercice #{exerciceId}
            </span>
          )}
        </div>

        <button
          onClick={() => { loadEtats(); if (activeTab === 'balance') loadBalance(); }}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-on-surface-variant hover:text-on-surface rounded-lg hover:bg-surface-container transition-colors"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading || balanceLoading ? 'animate-spin' : ''}`} />
          Actualiser
        </button>
      </div>

      {/* Tabs */}
      <div className="flex border-b border-outline gap-2 overflow-x-auto">
        {([
          ['bilan', '1. Bilan (Actif / Passif)'],
          ['resultat', '2. Compte de Résultat'],
          ['tafire', '3. TAFIRE (Flux de Trésorerie)'],
          ['sig', '4. Soldes Intermédiaires'],
          ['balance', '5. Grand Livre & Balance'],
        ] as const).map(([key, label]) => (
          <button
            key={key}
            onClick={() => setActiveTab(key)}
            className={`px-4 py-2.5 text-sm font-semibold border-b-2 transition-all whitespace-nowrap ${activeTab === key
                ? 'border-primary text-primary'
                : 'border-transparent text-on-surface-variant hover:text-on-surface'
              }`}
          >
            {label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="bg-surface border border-outline rounded-2xl p-12 text-center text-sm text-on-surface-variant">
          Chargement des états financiers...
        </div>
      ) : !anyEtat && activeTab !== 'balance' ? (
        <div className="bg-surface border border-outline rounded-2xl p-12 text-center">
          <Layers className="w-12 h-12 text-on-surface-variant/40 mx-auto mb-3" />
          <h3 className="font-semibold text-on-surface text-base">
            {exerciceId == null ? 'Aucun exercice comptable pour cette année' : 'Aucun état financier généré'}
          </h3>
          <p className="text-xs text-on-surface-variant mt-1 max-w-md mx-auto">
            {exerciceId == null
              ? `Aucun exercice comptable n'est enregistré pour ${selectedYear}. Créez l'exercice depuis la comptabilité avant de générer les états.`
              : `Les états de l'exercice #${exerciceId} n'ont pas encore été générés. Utilisez les actions de génération de la comptabilité (Bilan, Compte de résultat, TAFIRE, SIG) puis rechargez cette page.`}
          </p>
        </div>
      ) : (
        <>
          {/* BILAN */}
          {activeTab === 'bilan' && bilan && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-surface border border-outline rounded-2xl p-6 space-y-1">
                <h2 className="text-base font-bold text-on-surface mb-3">Actif SYSCOHADA</h2>
                <Row label="Actif immobilisé net" value={bilan.actif_immobilise_net} />
                <Row label="Stocks" value={bilan.actif_circulant_stocks} />
                <Row label="Créances" value={bilan.actif_circulant_creances} />
                <Row label="Actif circulant total" value={bilan.actif_circulant_total} />
                <Row label="Trésorerie - Actif" value={bilan.tresorerie_actif} />
                <Row label="TOTAL ACTIF" value={bilan.total_actif} strong />
              </div>
              <div className="bg-surface border border-outline rounded-2xl p-6 space-y-1">
                <h2 className="text-base font-bold text-on-surface mb-3">Passif & Capitaux Propres</h2>
                <Row label="Capital" value={bilan.capitaux_propres_capital} />
                <Row label="Réserves" value={bilan.capitaux_propres_reserves} />
                <Row label="Résultat de l'exercice" value={bilan.capitaux_propres_resultat} />
                <Row label="Capitaux propres total" value={bilan.capitaux_propres_total} />
                <Row label="Dettes long terme" value={bilan.dettes_long_terme} />
                <Row label="Dettes court terme" value={bilan.dettes_courtes} />
                <Row label="TOTAL PASSIF" value={bilan.total_passif} strong />
              </div>
            </div>
          )}

          {/* COMPTE DE RESULTAT */}
          {activeTab === 'resultat' && cr && (
            <div className="bg-surface border border-outline rounded-2xl p-6 space-y-1 max-w-3xl">
              <h2 className="text-base font-bold text-on-surface mb-3">Compte de Résultat OHADA - {cr.periode}</h2>
              <Row label="+ Ventes de marchandises" value={cr.ventes_marchandises} />
              <Row label="+ Ventes de produits fabriqués" value={cr.ventes_produits_fabriques} />
              <Row label="+ Subventions d'exploitation" value={cr.subventions_exploitation} />
              <Row label="+ Autres produits d'exploitation" value={cr.autres_produits_exploitation} />
              <Row label="= Total produits d'exploitation" value={cr.total_produits_exploitation} strong />
              <Row label="- Achats de marchandises" value={cr.achats_marchandises} negative />
              <Row label="- Achats de matières premières" value={cr.achats_matieres_premieres} negative />
              <Row label="- Services extérieurs" value={cr.services_exterieurs} negative />
              <Row label="- Charges de personnel" value={cr.charges_personnel} negative />
              <Row label="- Impôts et taxes" value={cr.impots_taxes} negative />
              <Row label="- Dotations aux amortissements" value={cr.dotations_amortissements} negative />
              <Row label="- Autres charges d'exploitation" value={cr.autres_charges_exploitation} negative />
              <Row label="= Total charges d'exploitation" value={cr.total_charges_exploitation} negative />
              <Row label="= Résultat d'exploitation" value={cr.resultat_exploitation} strong />
              <Row label="Résultat financier" value={cr.resultat_financier} />
              <Row label="Résultat exceptionnel" value={cr.resultat_exceptionnel} />
              <Row label={`= RÉSULTAT NET (${selectedYear})`} value={cr.resultat_net} strong />
            </div>
          )}

          {/* TAFIRE */}
          {activeTab === 'tafire' && tafire && (
            <div className="bg-surface border border-outline rounded-2xl p-6 space-y-1 max-w-3xl">
              <h2 className="text-base font-bold text-on-surface mb-3">Tableau Financier des Ressources et des Emplois</h2>
              <Row label="Capacité d'autofinancement" value={tafire.capacit_autofinancement} />
              <Row label="Cessions d'immobilisations" value={tafire.cession_immobilisations} />
              <Row label="Augmentation de capital" value={tafire.augmentation_capital} />
              <Row label="Nouveaux emprunts" value={tafire.nouveaux_emprunts} />
              <Row label="TOTAL RESSOURCES" value={tafire.total_ressources} strong />
              <Row label="Investissements immobilisations" value={tafire.investissements_immobilisations} negative />
              <Row label="Remboursement emprunts" value={tafire.remboursement_emprunts} negative />
              <Row label="Distribution dividendes" value={tafire.distribution_dividendes} negative />
              <Row label="Augmentation besoin FDR" value={tafire.augmentation_besoin_fdr} negative />
              <Row label="TOTAL EMPLOIS" value={tafire.total_emplois} negative />
              <Row label="Variation de trésorerie" value={tafire.variation_tresorerie} strong />
              <Row label="Trésorerie début" value={tafire.tresorerie_debut} />
              <Row label="Trésorerie fin" value={tafire.tresorerie_fin} strong />
            </div>
          )}

          {/* SIG */}
          {activeTab === 'sig' && sig && (
            <div className="bg-surface border border-outline rounded-2xl p-6 space-y-1 max-w-3xl">
              <h2 className="text-base font-bold text-on-surface mb-3">Soldes Intermédiaires de Gestion (SIG)</h2>
              <Row label="Chiffre d'affaires" value={sig.chiffre_affaires} />
              <Row label="Masse salariale" value={sig.masse_salariale} negative />
              <Row label="Excédent brut d'exploitation" value={sig.excédent_brut_exploitation ?? sig.excedent_brut_exploitation} strong />
              <Row label="Capacité d'autofinancement" value={sig.capacite_autofinancement} />
              <Row label="Investissements" value={sig.investissements} negative />
              <Row label="Besoin en fonds de roulement" value={sig.besoin_en_fonds_de_roulement} negative />
              <Row label="Trésorerie nette" value={sig.tresorerie_nette} strong />
              <Row label="Résultat net" value={sig.resultat_net} strong />
            </div>
          )}

          {/* BALANCE */}
          {activeTab === 'balance' && (
            <div className="bg-surface border border-outline rounded-2xl overflow-hidden">
              <div className="px-5 py-4 border-b border-outline flex justify-between items-center">
                <h2 className="font-bold text-sm text-on-surface">Balance Générale des Comptes</h2>
                <span className="text-xs text-on-surface-variant font-mono">
                  {balance?.lignes?.length ?? 0} comptes{balance?.periode ? ` · ${balance.periode}` : ''}
                </span>
              </div>

              {balanceLoading ? (
                <div className="p-12 text-center text-sm text-on-surface-variant">Chargement de la balance...</div>
              ) : !balance?.lignes?.length ? (
                <div className="p-12 text-center">
                  <BookOpen className="w-12 h-12 text-on-surface-variant/40 mx-auto mb-3" />
                  <h3 className="font-semibold text-on-surface text-base">Aucune balance de vérification</h3>
                  <p className="text-xs text-on-surface-variant mt-1 max-w-md mx-auto">
                    Générez une balance de vérification depuis la comptabilité (POST /balance/creer) pour alimenter cet onglet.
                  </p>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="bg-surface-container-low border-b border-outline uppercase font-semibold text-on-surface-variant">
                        <th className="p-3 pl-5">N° Compte</th>
                        <th className="p-3">Intitulé</th>
                        <th className="p-3 text-right">Débit</th>
                        <th className="p-3 text-right">Crédit</th>
                        <th className="p-3 text-right">Solde Débiteur</th>
                        <th className="p-3 text-right pr-5">Solde Créditeur</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-outline/40">
                      {balance.lignes.map((l: any, idx: number) => (
                        <tr key={idx} className="hover:bg-surface-container transition-colors">
                          <td className="p-3 pl-5 font-mono font-bold text-primary">{l.compte_numero || `#${l.compte_id}`}</td>
                          <td className="p-3 font-medium text-on-surface">{l.compte_intitule || '-'}</td>
                          <td className="p-3 text-right font-mono">{fmt(l.total_debit)}</td>
                          <td className="p-3 text-right font-mono">{fmt(l.total_credit)}</td>
                          <td className="p-3 text-right font-mono text-emerald-600 font-semibold">{fmt(l.solde_debit)}</td>
                          <td className="p-3 text-right pr-5 font-mono text-blue-600 font-semibold">{fmt(l.solde_credit)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
