'use client';

import React, { useEffect, useState } from 'react';
import {
  CreditCard, Download, CheckCircle2,
  Smartphone
} from 'lucide-react';
import { toast } from 'sonner';
import { b2bPortalAPI } from '@/lib/api-client';
import { useB2bClient } from '@/hooks/useB2bClient';

interface RawFacture {
  id: number;
  numero_facture?: string;
  date_facture?: string;
  date_echeance?: string;
  montant_ht?: number;
  montant_tva?: number;
  montant_ttc?: number;
  solde_du_xaf?: number;
  notes?: string;
}

export default function B2BFacturesPage() {
  const { clients, clientId, setClientId, clientLabel } = useB2bClient();
  const [loading, setLoading] = useState(true);
  const [invoices, setInvoices] = useState<RawFacture[]>([]);
  const [paymentModal, setPaymentModal] = useState<RawFacture | null>(null);
  const [paymentMethod, setPaymentMethod] = useState('MTN_MOMO');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [isPaying, setIsPaying] = useState(false);

  useEffect(() => {
    if (clientId) loadFactures(clientId);
    else { setInvoices([]); setLoading(false); }
  }, [clientId]);

  const loadFactures = async (cid: number) => {
    setLoading(true);
    try {
      const res = await b2bPortalAPI.getFactures(cid);
      const d = res.data;
      setInvoices(Array.isArray(d) ? d : (d?.factures || []));
    } catch (err) {
      console.error('Erreur chargement factures B2B', err);
      toast.error('Erreur de chargement des factures');
    } finally {
      setLoading(false);
    }
  };

  const isPayee = (f: RawFacture) => (f.solde_du_xaf ?? f.montant_ttc ?? 0) <= 0;
  const solde = (f: RawFacture) => f.solde_du_xaf ?? f.montant_ttc ?? 0;

  const paymentMethods = [
    { id: 'MTN_MOMO', label: 'MTN Mobile Money', icon: '📱', color: 'text-yellow-400', desc: 'Paiement via votre compte MTN MOMO' },
    { id: 'ORANGE_MONEY', label: 'Orange Money', icon: '🟠', color: 'text-orange-400', desc: 'Paiement sécurisé via votre compte Orange Money' },
    { id: 'VIREMENT_SGBC', label: 'Virement Bancaire (SGBC / SCB / BICEC)', icon: '🏦', color: 'text-blue-400', desc: 'Virement local vers notre compte domicilié' },
  ];

  const totalDue = invoices.filter(f => !isPayee(f)).reduce((s, f) => s + solde(f), 0);
  const pendingCount = invoices.filter(f => !isPayee(f)).length;

  const downloadPdf = async (f: RawFacture) => {
    try {
      const token = typeof window !== 'undefined' ? localStorage.getItem('token') : null;
      const res = await fetch(`/api/v1/finance/factures/${f.id}/pdf`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error('PDF indisponible');
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `facture-${f.numero_facture || f.id}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('Impossible de télécharger la facture PDF');
    }
  };

  const handlePay = async () => {
    if (!paymentModal) return;
    if ((paymentMethod === 'MTN_MOMO' || paymentMethod === 'ORANGE_MONEY') && !phoneNumber.trim()) {
      toast.error('Numéro Mobile Money requis.');
      return;
    }
    setIsPaying(true);
    try {
      const res = await b2bPortalAPI.processPayment({
        facture_id: paymentModal.id,
        mode_paiement: paymentMethod,
        montant_xaf: solde(paymentModal),
        phone: phoneNumber || undefined,
      });
      const data = res.data || res;
      toast.success(data.message || 'Demande de paiement enregistrée.');
      setPaymentModal(null);
      if (clientId) loadFactures(clientId);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Paiement indisponible.');
    } finally {
      setIsPaying(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-3xl p-6 shadow-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1 flex-wrap">
              <h1 className="text-2xl font-black text-white flex items-center gap-2">
                <CreditCard className="w-6 h-6 text-amber-400" /> Factures & Paiements
              </h1>
              {clients.length > 0 && (
                <select
                  value={clientId ?? ''}
                  onChange={e => setClientId(e.target.value ? Number(e.target.value) : null)}
                  className="px-3 py-1.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-slate-200 focus:outline-none focus:border-amber-500"
                >
                  <option value="">-- Compte client --</option>
                  {clients.map(c => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
                </select>
              )}
            </div>
            <p className="text-xs text-slate-400">Règlement via Mobile Money ou virement. Le paiement est enregistré puis confirmé par le service financier.</p>
          </div>
          <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-4 text-right">
            <div className="text-xs font-mono text-slate-400">Total restant à payer</div>
            <div className="text-2xl font-black text-amber-300 font-mono">{totalDue.toLocaleString('fr-FR')} XAF</div>
            <div className="text-[11px] text-slate-500">{pendingCount} facture(s) à régler</div>
          </div>
        </div>
      </div>

      {/* Invoice List */}
      <div className="space-y-4">
        {loading && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-sm text-slate-400">Chargement des factures...</div>
        )}
        {!loading && invoices.length === 0 && (
          <div className="rounded-2xl border border-slate-800 bg-slate-900 p-5 text-sm text-slate-400">
            {clientId ? 'Aucune facture pour ce compte.' : 'Sélectionnez un compte client pour afficher ses factures.'}
          </div>
        )}
        {invoices.map(inv => (
          <div key={inv.id} className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 shadow-lg">
            <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-4">
              <div className="space-y-2 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-black text-amber-300">{inv.numero_facture || `FAC-${inv.id}`}</span>
                  <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${
                    isPayee(inv)
                      ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30'
                      : 'bg-amber-500/10 text-amber-400 border-amber-500/30'
                  }`}>
                    {isPayee(inv) ? '✓ Payée' : `Reste ${(inv.solde_du_xaf ?? inv.montant_ttc ?? 0).toLocaleString('fr-FR')} XAF`}
                  </span>
                </div>
                <div className="text-sm font-bold text-white">{inv.notes || 'Facture de prestation logistique'}</div>
                <div className="text-xs text-slate-400 font-mono">
                  Émise le {inv.date_facture ? new Date(inv.date_facture).toLocaleDateString('fr-FR') : 'N/A'}
                  {inv.date_echeance ? ` · Échéance ${new Date(inv.date_echeance).toLocaleDateString('fr-FR')}` : ''}
                </div>

                {/* Line items */}
                <div className="mt-3 space-y-1 pt-3 border-t border-slate-800/80">
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>Total HT</span>
                    <span className="font-mono text-slate-300">{(inv.montant_ht ?? 0).toLocaleString('fr-FR')} XAF</span>
                  </div>
                  <div className="flex justify-between text-xs text-slate-400">
                    <span>TVA</span>
                    <span className="font-mono text-slate-300">{(inv.montant_tva ?? 0).toLocaleString('fr-FR')} XAF</span>
                  </div>
                  <div className="flex justify-between text-sm font-black text-white pt-2 border-t border-slate-800 mt-2">
                    <span>Total TTC</span>
                    <span className="font-mono text-amber-300">{(inv.montant_ttc ?? 0).toLocaleString('fr-FR')} XAF</span>
                  </div>
                </div>
              </div>

              {/* Action buttons */}
              <div className="flex flex-col gap-2 shrink-0 min-w-[160px]">
                <button
                  onClick={() => downloadPdf(inv)}
                  className="px-4 py-2 bg-slate-800 border border-slate-700 text-slate-200 text-xs font-bold rounded-xl flex items-center justify-center gap-2 hover:bg-slate-700 transition-colors"
                >
                  <Download className="w-3.5 h-3.5" /> Télécharger PDF
                </button>
                {!isPayee(inv) && (
                  <button
                    onClick={() => { setPaymentModal(inv); setPhoneNumber(''); }}
                    className="px-4 py-2 bg-gradient-to-r from-amber-500 to-yellow-400 text-slate-950 font-black text-xs rounded-xl flex items-center justify-center gap-2 shadow-lg shadow-amber-500/20 transition-all hover:from-amber-400 hover:to-yellow-300"
                  >
                    <CreditCard className="w-3.5 h-3.5" /> Payer le solde
                  </button>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* Payment Modal */}
      {paymentModal && (
        <div className="fixed inset-0 z-[100] bg-black/80 backdrop-blur-md flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 sm:p-8 max-w-lg w-full shadow-2xl space-y-5 animate-in zoom-in-95 duration-200">
            <div>
              <h2 className="text-xl font-black text-white">Paiement Sécurisé</h2>
              <p className="text-xs text-slate-400 mt-0.5">Facture {paymentModal.numero_facture || paymentModal.id} · Solde : <strong className="text-amber-300 font-mono">{solde(paymentModal).toLocaleString('fr-FR')} XAF</strong></p>
            </div>

            {/* Payment Method Selector */}
            <div className="space-y-2">
              {paymentMethods.map(pm => (
                <label key={pm.id} className={`flex items-center gap-3 p-4 rounded-2xl border cursor-pointer transition-all ${paymentMethod === pm.id ? 'bg-amber-500/10 border-amber-500/30' : 'bg-slate-950 border-slate-800 hover:border-slate-700'}`}>
                  <input type="radio" name="paymethod" value={pm.id} checked={paymentMethod === pm.id} onChange={() => setPaymentMethod(pm.id)} className="text-amber-500" />
                  <span className="text-xl">{pm.icon}</span>
                  <div>
                    <div className={`text-xs font-bold ${pm.color}`}>{pm.label}</div>
                    <div className="text-[11px] text-slate-400">{pm.desc}</div>
                  </div>
                </label>
              ))}
            </div>

            {(paymentMethod === 'MTN_MOMO' || paymentMethod === 'ORANGE_MONEY') && (
              <div>
                <label className="block text-xs font-bold text-slate-300 uppercase mb-1.5">Numéro Mobile Money (Cameroun +237)</label>
                <div className="relative">
                  <Smartphone className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                  <input
                    type="tel"
                    value={phoneNumber}
                    onChange={e => setPhoneNumber(e.target.value)}
                    placeholder="Ex: 677 123 456"
                    className="w-full h-11 pl-10 pr-4 bg-slate-950 border border-slate-800 rounded-xl text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-amber-500 font-mono"
                  />
                </div>
              </div>
            )}

            <div className="flex gap-3">
              <button onClick={() => setPaymentModal(null)} className="flex-1 py-3 bg-slate-800 text-slate-300 font-bold text-sm rounded-xl border border-slate-700">
                Annuler
              </button>
              <button
                onClick={handlePay}
                disabled={isPaying || ((paymentMethod === 'MTN_MOMO' || paymentMethod === 'ORANGE_MONEY') && !phoneNumber)}
                className="flex-1 py-3 bg-gradient-to-r from-amber-500 to-yellow-400 text-slate-950 font-black text-sm rounded-xl flex items-center justify-center gap-2 shadow-lg disabled:opacity-60"
              >
                {isPaying ? 'Traitement...' : `Confirmer ${solde(paymentModal).toLocaleString('fr-FR')} XAF`}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
