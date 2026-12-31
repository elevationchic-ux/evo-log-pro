'use client';

import { useEffect, useState } from 'react';
import { toast } from 'sonner';
import { paiementLocalApi } from '@/lib/api-cameroun';

type PaymentMethod = 'orange' | 'mtn' | 'virement';

type PaymentResult = {
  id?: number;
  provider: string;
  reference: string;
  montant_xaf?: number;
  statut: string;
  provider_contacte: boolean;
  provider_ref?: string | null;
  date_creation?: string | null;
  avertissement?: string;
};

type PaymentMethodStatus = {
  code: string;
  gateway_configuree: boolean | null;
};

export default function PaiementLocalPage() {
  const [selectedMethod, setSelectedMethod] = useState<PaymentMethod>('orange');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [paiementHistory, setPaiementHistory] = useState<PaymentResult[]>([]);
  const [formData, setFormData] = useState<Record<string, string | number>>({});
  const [historyLoading, setHistoryLoading] = useState(true);
  const [actionReference, setActionReference] = useState<string | null>(null);
  const [methodStatus, setMethodStatus] = useState<PaymentMethodStatus[] | null>(null);

  useEffect(() => {
    let active = true;
    paiementLocalApi.getHistorique({ limit: 50 })
      .then((response) => {
        if (!Array.isArray(response.data)) {
          throw new Error('Réponse invalide lors du chargement des paiements.');
        }
        if (active) setPaiementHistory(response.data);
      })
      .catch((loadError: any) => {
        if (active) {
          setError(loadError.response?.data?.detail || loadError.message || 'Impossible de charger l’historique.');
        }
      })
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    paiementLocalApi.getMethodesDisponibles()
      .then((response) => {
        if (!Array.isArray(response.data)) {
          throw new Error('Réponse invalide lors du chargement des méthodes de paiement.');
        }
        if (active) setMethodStatus(response.data);
      })
      .catch((loadError: any) => {
        if (active) {
          setError(loadError.response?.data?.detail || loadError.message || 'Impossible de vérifier les connecteurs.');
        }
      });
    return () => {
      active = false;
    };
  }, []);

  const gatewayStatus = (code: string) => {
    const configured = methodStatus?.find((method) => method.code === code)?.gateway_configuree;
    if (configured === true) return 'Connecteur configuré';
    if (configured === false) return 'Brouillon local uniquement';
    return 'État du connecteur inconnu';
  };

  const refreshPayment = async (payment: PaymentResult) => {
    const key = `${payment.provider}:${payment.reference}`;
    setActionReference(key);
    setError(null);
    try {
      let response;
      if (payment.provider === 'ORANGE_MONEY') {
        response = await paiementLocalApi.verifierOrangeMoney(payment.reference);
      } else if (payment.provider === 'MTN_MOBILE_MONEY') {
        response = await paiementLocalApi.verifierMTN(payment.reference);
      } else if (payment.provider.startsWith('VIREMENT_')) {
        response = await paiementLocalApi.verifierVirement(payment.reference);
      } else {
        throw new Error('Méthode de paiement inconnue.');
      }
      setPaiementHistory((history) => history.map((row) =>
        row.provider === payment.provider && row.reference === payment.reference
          ? response.data as PaymentResult
          : row
      ));
      toast.info('Statut actualisé depuis le fournisseur ou le registre local.');
    } catch (actionError: any) {
      setError(actionError.response?.data?.detail || 'Impossible de vérifier ce paiement.');
    } finally {
      setActionReference(null);
    }
  };

  const cancelPayment = async (payment: PaymentResult) => {
    if (!window.confirm(`Confirmer l’annulation de la demande ${payment.reference} ?`)) return;
    const key = `${payment.provider}:${payment.reference}`;
    setActionReference(key);
    setError(null);
    try {
      const response = payment.provider === 'ORANGE_MONEY'
        ? await paiementLocalApi.annulerOrangeMoney(payment.reference)
        : await paiementLocalApi.annulerMTN(payment.reference);
      setPaiementHistory((history) => history.map((row) =>
        row.provider === payment.provider && row.reference === payment.reference
          ? response.data as PaymentResult
          : row
      ));
      if (response.data.statut === 'ANNULE_FOURNISSEUR' || response.data.statut === 'ANNULE_LOCAL') {
        toast.success('Annulation confirmée.');
      } else {
        toast.warning(response.data.avertissement || 'Demande d’annulation envoyée, confirmation fournisseur en attente.');
      }
    } catch (actionError: any) {
      setError(actionError.response?.data?.detail || 'Impossible d’annuler ce paiement.');
    } finally {
      setActionReference(null);
    }
  };

  const handlePaiement = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      let result;
      if (selectedMethod === 'orange') {
        result = await paiementLocalApi.initierPaiement('ORANGE_MONEY', formData);
      } else if (selectedMethod === 'mtn') {
        result = await paiementLocalApi.initierPaiement('MTN_MOBILE_MONEY', formData);
      } else {
        result = await paiementLocalApi.initierPaiement('VIREMENT', formData);
      }
      const payment = result.data as PaymentResult;
      setPaiementHistory((history) => [{ ...payment }, ...history]);
      setFormData({});
      if (payment.provider_contacte) {
        toast.success('Demande transmise au fournisseur. Le paiement reste à confirmer.');
      } else {
        toast.warning(payment.avertissement || 'Brouillon enregistré ; aucun paiement transmis.');
      }
    } catch (error: any) {
      setError(error.response?.data?.detail || 'Erreur lors de l\'initiation du paiement');
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6">
      <div className="mb-6">
        <h1 className="text-3xl font-bold text-white">Paiements Locaux</h1>
        <p className="text-slate-400 mt-2">Gestion des paiements locaux Cameroun (Mobile Money, Banques)</p>
      </div>

      {error && (
        <div className="mb-4 bg-red-500/10 border border-red-700 text-red-300 px-4 py-3 rounded">
          {error}
        </div>
      )}

      <div className="bg-slate-900 rounded-lg border border-slate-700 p-6 mb-6">
        <h2 className="text-xl font-semibold mb-4 text-white">Méthodes de Paiement Disponibles</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <button
            onClick={() => setSelectedMethod('orange')}
            className={`p-4 rounded-lg border-2 ${selectedMethod === 'orange'
                ? 'border-orange-500 bg-orange-500/10'
                : 'border-slate-700 hover:border-orange-500/60'
              }`}
          >
            <div className="text-3xl mb-2">🍊</div>
            <div className="font-semibold">Orange Money</div>
            <div className="text-sm text-slate-400">Paiement mobile Orange</div>
            <div className="mt-2 text-xs text-slate-400">{gatewayStatus('ORANGE_MONEY')}</div>
          </button>
          <button
            onClick={() => setSelectedMethod('mtn')}
            className={`p-4 rounded-lg border-2 ${selectedMethod === 'mtn'
                ? 'border-yellow-500 bg-yellow-500/10'
                : 'border-slate-700 hover:border-yellow-500/60'
              }`}
          >
            <div className="text-3xl mb-2">📱</div>
            <div className="font-semibold">MTN Mobile Money</div>
            <div className="text-sm text-slate-400">Paiement mobile MTN</div>
            <div className="mt-2 text-xs text-slate-400">{gatewayStatus('MTN_MOBILE_MONEY')}</div>
          </button>
          <button
            onClick={() => setSelectedMethod('virement')}
            className={`p-4 rounded-lg border-2 ${selectedMethod === 'virement'
                ? 'border-blue-500 bg-blue-500/10'
                : 'border-slate-700 hover:border-blue-500/60'
              }`}
          >
            <div className="text-3xl mb-2">🏦</div>
            <div className="font-semibold">Virement Bancaire</div>
            <div className="text-sm text-slate-400">Banques locales</div>
            <div className="mt-2 text-xs text-slate-400">{gatewayStatus('VIREMENT')}</div>
          </button>
        </div>
      </div>

      {selectedMethod === 'orange' && (
        <div className="bg-slate-900 rounded-lg border border-slate-700 p-6">
          <h2 className="text-xl font-semibold mb-4 text-white">Paiement Orange Money</h2>

          <form onSubmit={handlePaiement}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Numéro Orange</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: 699123456"
                  value={formData.numero || ''}
                  onChange={(e) => setFormData({ ...formData, numero: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Montant (FCFA)</label>
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: 50000"
                  value={formData.montant || ''}
                  onChange={(e) => setFormData({ ...formData, montant: parseFloat(e.target.value) })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Référence</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: PAY-2026-001"
                  value={formData.reference || ''}
                  onChange={(e) => setFormData({ ...formData, reference: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Description</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: Paiement facture"
                  value={formData.description || ''}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                />
              </div>
            </div>

            <button
              type="submit"
              className="bg-orange-600 text-white px-4 py-2 rounded-md hover:bg-orange-700 disabled:opacity-50"
              disabled={loading}
            >
              {loading ? 'Initiation en cours...' : 'Initier Paiement Orange Money'}
            </button>
          </form>
        </div>
      )}

      {selectedMethod === 'mtn' && (
        <div className="bg-slate-900 rounded-lg border border-slate-700 p-6">
          <h2 className="text-xl font-semibold mb-4 text-white">Paiement MTN Mobile Money</h2>

          <form onSubmit={handlePaiement}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Numéro MTN</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: 677987654"
                  value={formData.numero || ''}
                  onChange={(e) => setFormData({ ...formData, numero: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Montant (FCFA)</label>
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: 75000"
                  value={formData.montant || ''}
                  onChange={(e) => setFormData({ ...formData, montant: parseFloat(e.target.value) })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Référence</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: PAY-2026-002"
                  value={formData.reference || ''}
                  onChange={(e) => setFormData({ ...formData, reference: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Description</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: Paiement services"
                  value={formData.description || ''}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                />
              </div>
            </div>

            <button
              type="submit"
              className="bg-yellow-600 text-white px-4 py-2 rounded-md hover:bg-yellow-700 disabled:opacity-50"
              disabled={loading}
            >
              {loading ? 'Initiation en cours...' : 'Initier Paiement MTN Mobile Money'}
            </button>
          </form>
        </div>
      )}

      {selectedMethod === 'virement' && (
        <div className="bg-slate-900 rounded-lg border border-slate-700 p-6">
          <h2 className="text-xl font-semibold mb-4 text-white">Virement Bancaire</h2>

          <form onSubmit={handlePaiement}>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Banque</label>
                <select
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  value={formData.banque || ''}
                  onChange={(e) => setFormData({ ...formData, banque: e.target.value })}
                >
                  <option value="">Sélectionner...</option>
                  <option value="SG">Société Générale Cameroun</option>
                  <option value="BICEC">BICEC</option>
                  <option value="AFRILAND">Afriland First Bank</option>
                  <option value="SCB">SCB Cameroun</option>
                  <option value="ECOBANK">Ecobank Cameroun</option>
                  <option value="BGFI">BGFI Bank</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Compte Bancaire</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: CM0012345678901234567890123"
                  value={formData.compte || ''}
                  onChange={(e) => setFormData({ ...formData, compte: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Montant (FCFA)</label>
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: 100000"
                  value={formData.montant || ''}
                  onChange={(e) => setFormData({ ...formData, montant: parseFloat(e.target.value) })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Bénéficiaire</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: Entreprise ABC"
                  value={formData.beneficiaire || ''}
                  onChange={(e) => setFormData({ ...formData, beneficiaire: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Référence</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: VIR-2026-001"
                  value={formData.reference || ''}
                  onChange={(e) => setFormData({ ...formData, reference: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-slate-300 mb-2">Motif</label>
                <input
                  type="text"
                  required
                  className="w-full bg-slate-800 border border-slate-600 text-slate-100 placeholder:text-slate-500 rounded-md px-3 py-2"
                  placeholder="Ex: Paiement facture"
                  value={formData.motif || ''}
                  onChange={(e) => setFormData({ ...formData, motif: e.target.value })}
                />
              </div>
            </div>

            <button
              type="submit"
              className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700 disabled:opacity-50"
              disabled={loading}
            >
              {loading ? 'Initiation en cours...' : 'Initier Virement'}
            </button>
          </form>
        </div>
      )}

      <div className="bg-slate-900 rounded-lg border border-slate-700 p-6 mt-6 overflow-x-auto">
        <h2 className="text-xl font-semibold mb-4 text-white">Historique des Paiements</h2>
        {historyLoading ? (
          <p className="text-slate-400 text-sm text-center py-8">Chargement de l’historique…</p>
        ) : paiementHistory.length === 0 ? (
          <p className="text-slate-500 text-sm text-center py-8">Aucun paiement enregistré pour le moment.</p>
        ) : (
          <table className="min-w-full divide-y divide-slate-700">
            <thead className="bg-slate-800">
              <tr>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Référence</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Méthode</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Montant</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Référence fournisseur</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Statut</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Date</th>
                <th className="px-6 py-3 text-left text-xs font-medium text-slate-400 uppercase">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-700">
              {paiementHistory.map((p) => {
                const key = `${p.provider}:${p.reference}`;
                const cancellableProvider = p.provider === 'ORANGE_MONEY' || p.provider === 'MTN_MOBILE_MONEY';
                const cancelled = p.statut === 'ANNULE_LOCAL' || p.statut === 'ANNULE_FOURNISSEUR';
                return (
                <tr key={key}>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-200">{p.reference}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-200">{p.provider}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-200">{p.montant_xaf?.toLocaleString('fr-FR') ?? '—'} FCFA</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-200">{p.provider_ref || '—'}</td>
                  <td className={`px-6 py-4 whitespace-nowrap text-sm ${p.provider_contacte ? 'text-amber-300' : 'text-slate-400'}`}>{p.statut}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-slate-200">{p.date_creation ? new Date(p.date_creation).toLocaleDateString('fr-FR') : '—'}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm">
                    <button
                      type="button"
                      onClick={() => refreshPayment(p)}
                      disabled={actionReference === key}
                      className="text-cyan-300 hover:text-cyan-200 disabled:opacity-50"
                    >
                      Vérifier
                    </button>
                    {cancellableProvider && !cancelled && !p.statut.startsWith('ANNULATION_') && (
                      <button
                        type="button"
                        onClick={() => cancelPayment(p)}
                        disabled={actionReference === key}
                        className="ml-3 text-rose-300 hover:text-rose-200 disabled:opacity-50"
                      >
                        Annuler
                      </button>
                    )}
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
