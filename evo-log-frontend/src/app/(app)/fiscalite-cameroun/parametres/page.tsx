'use client';

import { useEffect, useMemo, useState } from 'react';
import { toast } from 'sonner';
import { parametresFiscauxApi, type ParametreFiscal } from '@/lib/api-cameroun';

const GROUPES: Record<string, { titre: string; cles: string[] }> = {
  paie: {
    titre: 'Paie - CNPS & IRPP',
    cles: [
      'cnps_pension_taux', 'cnps_pf_taux', 'cnps_at_taux', 'plafond_cnps_mensuel',
      'taxe_apprentissage_taux', 'fonds_promotion_taux',
      'irpp_abattement_annuel', 'irpp_tranches',
    ],
  },
  fiscalite: {
    titre: 'TVA & Impôts',
    cles: ['tva_taux', 'tva_centimes_additionnels', 'is_taux'],
  },
  douane: {
    titre: 'Douane CEMAC',
    cles: [
      'redevance_informatique_taux', 'cci_taux',
      'prelevement_ohada_taux', 'precompte_is_taux',
    ],
  },
};

function formaterValeur(p: ParametreFiscal): string {
  if (Array.isArray(p.valeur)) {
    return p.valeur
      .map(t => `${(t.taux * 100).toLocaleString('fr-FR')} % jusqu'à ${t.jusqua ? t.jusqua.toLocaleString('fr-FR') + ' XAF' : 'illimité'}`)
      .join(' | ');
  }
  if (typeof p.valeur === 'number') {
    if (p.unite === 'fraction') return `${(p.valeur * 100).toLocaleString('fr-FR')} %`;
    if (p.unite === 'XAF/mois' || p.unite === 'XAF/an')
      return `${p.valeur.toLocaleString('fr-FR')} ${p.unite}`;
    return String(p.valeur);
  }
  return String(p.valeur);
}

function valeurDepuisSaisie(p: ParametreFiscal, saisie: string): any {
  if (Array.isArray(p.valeur)) {
    try {
      return JSON.parse(saisie);
    } catch {
      throw new Error('Format JSON invalide pour les tranches IRPP');
    }
  }
  if (typeof p.valeur === 'number' && p.unite === 'fraction') {
    const n = parseFloat(saisie.replace(',', '.'));
    if (Number.isNaN(n)) throw new Error('Nombre invalide');
    return n / 100;
  }
  if (typeof p.valeur === 'number') {
    const n = parseFloat(saisie.replace(/\s/g, '').replace(',', '.'));
    if (Number.isNaN(n)) throw new Error('Nombre invalide');
    return n;
  }
  return saisie;
}

export default function ParametresFiscauxPage() {
  const [params, setParams] = useState<ParametreFiscal[]>([]);
  const [loading, setLoading] = useState(true);
  const [erreur, setErreur] = useState<string | null>(null);
  const [edition, setEdition] = useState<ParametreFiscal | null>(null);
  const [saisie, setSaisie] = useState('');
  const [saving, setSaving] = useState(false);

  const charger = async () => {
    setLoading(true);
    setErreur(null);
    try {
      setParams(await parametresFiscauxApi.lister());
    } catch (e: any) {
      setErreur(e?.response?.data?.detail || e?.message || 'Chargement impossible');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { charger(); }, []);

  const groupes = useMemo(() => {
    const parCle = new Map(params.map(p => [p.cle, p]));
    return Object.entries(GROUPES).map(([id, g]) => ({
      id,
      titre: g.titre,
      lignes: g.cles.map(c => parCle.get(c)).filter(Boolean) as ParametreFiscal[],
    }));
  }, [params]);

  const ouvrirEdition = (p: ParametreFiscal) => {
    setEdition(p);
    setSaisie(
      Array.isArray(p.valeur)
        ? JSON.stringify(p.valeur, null, 2)
        : p.unite === 'fraction' && typeof p.valeur === 'number'
          ? String(p.valeur * 100)
          : String(p.valeur)
    );
  };

  const enregistrer = async () => {
    if (!edition) return;
    setSaving(true);
    try {
      const valeur = valeurDepuisSaisie(edition, saisie);
      await parametresFiscauxApi.modifier(edition.cle, valeur, edition.description ?? undefined);
      toast.success(`Barème « ${edition.libelle} » enregistré`);
      setEdition(null);
      await charger();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || e?.message || 'Enregistrement impossible');
    } finally {
      setSaving(false);
    }
  };

  const reinitialiser = async (p: ParametreFiscal) => {
    try {
      await parametresFiscauxApi.reinitialiser(p.cle);
      toast.success(`« ${p.libelle} » rétabli sur la valeur officielle`);
      await charger();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || e?.message || 'Réinitialisation impossible');
    }
  };

  if (loading) return <div className="p-8 text-slate-500">Chargement des barèmes fiscaux...</div>;
  if (erreur) return <div className="p-8 text-red-600">Erreur : {erreur}</div>;

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-800">Barèmes fiscaux</h1>
        <p className="text-sm text-slate-500 mt-1">
          Taux CNPS, IRPP, TVA, douane et IS appliqués aux calculs de paie, facturation
          et liquidation. Chaque valeur personnalisée s'applique à votre société ;
          « Réinitialiser » rétablit le barème officiel par défaut.
        </p>
      </div>

      {groupes.map(g => (
        <section key={g.id} className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <h2 className="px-5 py-3 bg-slate-50 border-b border-slate-200 text-sm font-semibold text-slate-700">
            {g.titre}
          </h2>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 border-b border-slate-100">
                <th className="px-5 py-2">Paramètre</th>
                <th className="px-5 py-2">Valeur appliquée</th>
                <th className="px-5 py-2">Valeur officielle</th>
                <th className="px-5 py-2">Source</th>
                <th className="px-5 py-2 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {g.lignes.map(p => (
                <tr key={p.cle} className="border-b border-slate-50 last:border-0">
                  <td className="px-5 py-3">
                    <div className="font-medium text-slate-800">{p.libelle}</div>
                    {p.description && <div className="text-xs text-slate-400 mt-0.5">{p.description}</div>}
                  </td>
                  <td className="px-5 py-3 font-mono text-slate-700">{formaterValeur(p)}</td>
                  <td className="px-5 py-3 font-mono text-slate-400">{formaterValeur({ ...p, valeur: p.valeur_defaut })}</td>
                  <td className="px-5 py-3">
                    <span className={`text-xs px-2 py-0.5 rounded-full ${
                      p.portee === 'tenant' ? 'bg-amber-100 text-amber-700'
                        : p.portee === 'global' ? 'bg-blue-100 text-blue-700'
                        : 'bg-slate-100 text-slate-500'
                    }`}>
                      {p.portee === 'tenant' ? 'Personnalisé' : p.portee === 'global' ? 'Global' : 'Défaut officiel'}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-right space-x-2">
                    <button
                      onClick={() => ouvrirEdition(p)}
                      className="text-xs px-3 py-1.5 rounded-lg bg-indigo-600 text-white hover:bg-indigo-700"
                    >
                      Modifier
                    </button>
                    {p.portee !== 'defaut' && (
                      <button
                        onClick={() => reinitialiser(p)}
                        className="text-xs px-3 py-1.5 rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-50"
                      >
                        Réinitialiser
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}

      {edition && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-6 space-y-4">
            <h3 className="text-lg font-semibold text-slate-800">{edition.libelle}</h3>
            {Array.isArray(edition.valeur) ? (
              <>
                <p className="text-xs text-slate-500">
                  Barème IRPP en JSON : liste de tranches {'{'}&quot;jusqua&quot;: seuil XAF (null = illimité), &quot;taux&quot;: fraction{'}'}.
                </p>
                <textarea
                  value={saisie}
                  onChange={e => setSaisie(e.target.value)}
                  rows={10}
                  className="w-full font-mono text-xs border border-slate-300 rounded-lg p-3"
                />
              </>
            ) : (
              <>
                <label className="block text-sm text-slate-600">
                  {edition.unite === 'fraction' ? 'Taux en pourcentage (ex : 19,25)' : `Valeur en ${edition.unite ?? 'unité'}`}
                </label>
                <input
                  type="text"
                  value={saisie}
                  onChange={e => setSaisie(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2"
                />
                {edition.unite === 'fraction' && (
                  <p className="text-xs text-slate-400">
                    Le pourcentage saisi est converti en fraction (19,25 % → 0,1925).
                  </p>
                )}
              </>
            )}
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setEdition(null)}
                className="px-4 py-2 text-sm rounded-lg border border-slate-300 text-slate-600 hover:bg-slate-50"
              >
                Annuler
              </button>
              <button
                onClick={enregistrer}
                disabled={saving}
                className="px-4 py-2 text-sm rounded-lg bg-indigo-600 text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {saving ? 'Enregistrement...' : 'Enregistrer'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
