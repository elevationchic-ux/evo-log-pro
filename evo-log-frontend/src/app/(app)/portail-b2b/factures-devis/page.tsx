'use client';

import React, { useEffect, useState } from 'react';
import { FileText, Download, CheckCircle2, Clock, CreditCard, Smartphone, ShieldCheck, X, ArrowRight } from 'lucide-react';
import { b2bPortalAPI } from '@/lib/api-client';
import { useB2bClient } from '@/hooks/useB2bClient';
import { toast } from 'sonner';

const MODES_PAIEMENT = [
  { id: 'MTN_MOMO', label: 'MTN Mobile Money', icon: Smartphone },
  { id: 'ORANGE_MONEY', label: 'Orange Money', icon: Smartphone },
  { id: 'VIREMENT', label: 'Virement bancaire', icon: CreditCard },
  { id: 'CHEQUE', label: 'Chèque', icon: CreditCard },
  { id: 'ESPECE', label: 'Espèces', icon: CreditCard },
];

export default function PortailB2BFacturesPage() {
  const { clients, clientId, setClientId, clientLabel } = useB2bClient();
  const [loading, setLoading] = useState(true);
  const [factures, setFactures] = useState<any[]>([]);
  const [selectedFacture, setSelectedFacture] = useState<any | null>(null);
  const [paymentModalOpen, setPaymentModalOpen] = useState(false);
  const [paymentMode, setPaymentMode] = useState<string>('MTN_MOMO');
  const [telephone, setTelephone] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);

  useEffect(() => {
    if (clientId) loadFactures(clientId);
    else setLoading(false);
  }, [clientId]);

  const loadFactures = async (cid: number) => {
    setLoading(true);
    try {
      const res = await b2bPortalAPI.getFactures(cid);
      const d = res.data;
      setFactures(Array.isArray(d) ? d : (d?.factures || []));
    } catch (err) {
      console.error('Erreur chargement factures', err);
      toast.error('Erreur de chargement des factures');
    } finally {
      setLoading(false);
    }
  };

  const totalTTC = factures.reduce((s, f) => s + (f.montant_ttc || 0), 0);
  const enAttente = factures.reduce((s, f) => s + (f.solde_du_xaf || 0), 0);
  const totalTVA = factures.reduce((s, f) => s + (f.montant_tva || 0), 0);

  const handleOpenPayment = (facture: any) => {
    setSelectedFacture(facture);
    setPaymentMode('MTN_MOMO');
    setTelephone('');
    setPaymentModalOpen(true);
  };

  const isPayee = (f: any) => (f.solde_du_xaf ?? f.montant_ttc ?? 0) <= 0;

  const downloadPdf = async (f: any) => {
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

  const handlePayCheckout = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFacture) return;
    setIsProcessing(true);
    try {
      const solde = selectedFacture.solde_du_xaf ?? selectedFacture.montant_ttc;
      const res = await b2bPortalAPI.processPayment({
        facture_id: selectedFacture.id,
        mode_paiement: paymentMode,
        montant_xaf: solde,
        phone: telephone
      });
      const data = res.data || res;
      toast.success(data.message || 'Paiement enregistré. Il sera confirmé après validation.');
      setPaymentModalOpen(false);
      if (clientId) loadFactures(clientId);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur lors du traitement du paiement.');
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div className="bg-slate-900/90 border border-violet-500/30 p-6 rounded-3xl shadow-xl backdrop-blur-xl">
        <div className="flex items-center gap-2 mb-2 flex-wrap">
          <span className="px-2.5 py-0.5 rounded-full text-[11px] font-black tracking-wider uppercase bg-violet-500/20 text-violet-300 border border-violet-500/30">
            Portail Client · Facturation & Règlements
          </span>
          {clients.length > 0 && (
            <select
              value={clientId ?? ''}
              onChange={e => setClientId(e.target.value ? Number(e.target.value) : null)}
              className="px-3 py-1.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-slate-200 focus:outline-none focus:border-violet-500"
            >
              <option value="">-- Choisir un compte --</option>
              {clients.map(c => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
            </select>
          )}
          <span className="font-mono text-xs text-amber-400 font-bold bg-slate-950 px-2 py-0.5 rounded border border-slate-800">
            T-Code : KB2B_FCT
          </span>
        </div>
        <h1 className="text-2xl font-black text-slate-100 flex items-center gap-3">
          <FileText className="w-7 h-7 text-violet-400" /> Factures & Règlements en Ligne
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Réglez vos factures de transit via Mobile Money, virement ou espèces. Le paiement est enregistré puis confirmé par le service financier.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: 'Total Facturé TTC', value: `${(totalTTC / 1000000).toFixed(2)} M XAF`, color: 'text-violet-400' },
          { label: 'Reste à payer', value: `${(enAttente / 1000000).toFixed(2)} M XAF`, color: 'text-amber-400' },
          { label: 'TVA totale', value: `${(totalTVA / 1000000).toFixed(2)} M XAF`, color: 'text-blue-400' },
        ].map((k, i) => (
          <div key={i} className="bg-slate-900/80 border border-slate-800 p-4 rounded-2xl">
            <div className="text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1">{k.label}</div>
            <div className={`text-xl font-black font-mono ${k.color}`}>{k.value}</div>
          </div>
        ))}
      </div>

      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-sans uppercase text-[11px] tracking-wider bg-slate-950">
                <th className="py-3.5 px-4">N° Facture</th>
                <th className="py-3.5 px-4">Prestation</th>
                <th className="py-3.5 px-4 text-right">HT (XAF)</th>
                <th className="py-3.5 px-4 text-right">TVA 19.25%</th>
                <th className="py-3.5 px-4 text-right">TTC (XAF)</th>
                <th className="py-3.5 px-4">Échéance</th>
                <th className="py-3.5 px-4 text-center">Statut</th>
                <th className="py-3.5 px-4 text-center">Paiement / PDF</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {loading ? (
                <tr>
                  <td colSpan={8} className="p-8 text-center text-slate-500 font-sans">
                    Chargement des factures en direct...
                  </td>
                </tr>
              ) : factures.length === 0 ? (
                <tr>
                  <td colSpan={8} className="p-8 text-center text-slate-500 font-sans">
                    Aucune facture pour ce compte.
                  </td>
                </tr>
              ) : factures.map((f) => (
                <tr key={f.id} className="hover:bg-slate-800/40 transition-colors">
                  <td className="py-3.5 px-4">
                    <div className="font-bold text-violet-400">{f.numero_facture || f.id}</div>
                    <div className="text-[11px] text-slate-500">{f.date_facture ? new Date(f.date_facture).toLocaleDateString('fr-FR') : ''}</div>
                  </td>
                  <td className="py-3.5 px-4 font-sans text-slate-300 max-w-[200px]">{f.notes || f.reference || '-'}</td>
                  <td className="py-3.5 px-4 text-right">{(f.montant_ht ?? 0).toLocaleString()}</td>
                  <td className="py-3.5 px-4 text-right text-blue-400">{(f.montant_tva ?? 0).toLocaleString()}</td>
                  <td className="py-3.5 px-4 text-right font-bold text-slate-100">{(f.montant_ttc ?? 0).toLocaleString()}</td>
                  <td className="py-3.5 px-4 text-slate-400">{f.date_echeance ? new Date(f.date_echeance).toLocaleDateString('fr-FR') : 'N/A'}</td>
                  <td className="py-3.5 px-4 text-center">
                    {isPayee(f) ? (
                      <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center gap-1 w-fit mx-auto">
                        <CheckCircle2 className="w-3 h-3" /> PAYÉE
                      </span>
                    ) : (
                      <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-amber-500/10 text-amber-400 border border-amber-500/20 flex items-center gap-1 w-fit mx-auto animate-pulse">
                        <Clock className="w-3 h-3" /> {(f.solde_du_xaf ?? 0).toLocaleString()} dû
                      </span>
                    )}
                  </td>
                  <td className="py-3.5 px-4 text-center">
                    <div className="flex items-center justify-center gap-2">
                      {!isPayee(f) ? (
                        <button
                          onClick={() => handleOpenPayment(f)}
                          className="px-2.5 py-1 bg-violet-600 hover:bg-violet-500 text-white rounded-lg text-[11px] font-sans font-bold flex items-center gap-1.5 shadow-md shadow-violet-600/20 transition-all cursor-pointer"
                        >
                          <CreditCard className="w-3.5 h-3.5" /> Payer
                        </button>
                      ) : null}
                      <button
                        onClick={() => downloadPdf(f)}
                        className="p-1.5 hover:bg-slate-800 rounded-lg transition-colors cursor-pointer"
                        title="Télécharger la facture PDF"
                      >
                        <Download className="w-4 h-4 text-slate-400 hover:text-violet-400" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Modal Paiement Sécurisé */}
      {paymentModalOpen && selectedFacture && (
        <div className="fixed inset-0 z-[100] bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-violet-500/40 rounded-3xl w-full max-w-md p-6 text-white shadow-2xl animate-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-emerald-400" />
                <h3 className="text-base font-bold">Paiement Sécurisé en Ligne</h3>
              </div>
              <button onClick={() => setPaymentModalOpen(false)} className="text-slate-400 hover:text-slate-200">
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="py-4 space-y-3">
              <div className="bg-slate-950 p-4 rounded-2xl border border-slate-800">
                <div className="text-xs text-slate-400">Facture à régler :</div>
                <div className="font-mono text-sm font-bold text-violet-400">{selectedFacture.numero_facture || selectedFacture.id} ({selectedFacture.notes || '-'})</div>
                <div className="text-2xl font-black font-mono text-emerald-400 mt-1">
                  {(selectedFacture.solde_du_xaf ?? selectedFacture.montant_ttc ?? 0).toLocaleString()} XAF
                </div>
                {(selectedFacture.montant_ttc ?? 0) !== (selectedFacture.solde_du_xaf ?? 0) && (
                  <div className="text-[11px] text-slate-500 mt-1">
                    TTC {(selectedFacture.montant_ttc ?? 0).toLocaleString()} - déjà payé {((selectedFacture.montant_ttc ?? 0) - (selectedFacture.solde_du_xaf ?? 0)).toLocaleString()}
                  </div>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase mb-2">Choisir le mode de paiement :</label>
                <div className="grid grid-cols-2 gap-2">
                  {MODES_PAIEMENT.map((mode) => (
                    <button
                      key={mode.id}
                      type="button"
                      onClick={() => setPaymentMode(mode.id)}
                      className={`p-3 rounded-xl border text-left flex items-center gap-2.5 text-xs font-bold transition-all ${
                        paymentMode === mode.id
                          ? 'border-violet-500 bg-violet-500/20 text-white'
                          : 'border-slate-800 bg-slate-950/60 text-slate-400 hover:border-slate-700'
                      }`}
                    >
                      <mode.icon className="w-4 h-4 text-violet-400" />
                      <span>{mode.label}</span>
                    </button>
                  ))}
                </div>
              </div>

              {(paymentMode === 'MTN_MOMO' || paymentMode === 'ORANGE_MONEY') && (
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Numéro Téléphone :</label>
                  <input
                    type="tel"
                    value={telephone}
                    onChange={(e) => setTelephone(e.target.value)}
                    placeholder="+237 6 XX XX XX XX"
                    required
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm font-mono text-slate-100 focus:outline-none focus:border-violet-500"
                  />
                  <p className="text-[11px] text-slate-500 mt-1">Un prompt USSD de confirmation sera envoyé sur ce numéro.</p>
                </div>
              )}

              {(paymentMode === 'VIREMENT' || paymentMode === 'CHEQUE') && (
                <p className="text-[11px] text-slate-500">
                  {paymentMode === 'VIREMENT'
                    ? 'Le virement sera confirmé par le service financier après réception.'
                    : 'Le paiement par chèque sera enregistré et confirmé à l’encaissement.'}
                </p>
              )}

              {paymentMode === 'ESPECE' && (
                <p className="text-[11px] text-slate-500">Le paiement en espèces sera enregistré et confirmé à la réception.</p>
              )}
            </div>

            <div className="flex justify-end gap-3 pt-4 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setPaymentModalOpen(false)}
                className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                Annuler
              </button>
              <button
                type="button"
                onClick={handlePayCheckout}
                disabled={isProcessing}
                className="px-5 py-2.5 rounded-xl text-xs font-bold bg-violet-600 hover:bg-violet-500 text-white shadow-lg shadow-violet-600/30 flex items-center gap-2 cursor-pointer disabled:opacity-50"
              >
                {isProcessing ? 'Validation...' : 'Valider & Débloquer Bon de Sortie'}
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
