'use client';

import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import {
  Package,
  Search,
  Calendar,
  Plus,
  MapPin,
  X
} from 'lucide-react';
import { b2bPortalAPI } from '@/lib/api-client';
import { useB2bClient } from '@/hooks/useB2bClient';
import { toast } from 'sonner';

export default function SuiviDossiersPortailB2B() {
  const searchParams = useSearchParams();
  const { clients, clientId, setClientId, clientLabel } = useB2bClient();
  const initialQuery = searchParams.get('q') || '';

  const [searchQuery, setSearchQuery] = useState(initialQuery);
  const [loading, setLoading] = useState(false);
  const [trackingResult, setTrackingResult] = useState<any | null>(null);
  const [dossiersList, setDossiersList] = useState<any[]>([]);
  const [selectedDossier, setSelectedDossier] = useState<any | null>(null);

 // E-Booking Modal
  const [isBookingModalOpen, setIsBookingModalOpen] = useState(false);
  const [bookingTerminal, setBookingTerminal] = useState('');
  const [bookingDate, setBookingDate] = useState(new Date().toISOString().slice(0, 10));
  const [bookingSlot, setBookingSlot] = useState('');
  const [bookingContainer, setBookingContainer] = useState('');
  const [bookingDest, setBookingDest] = useState('');
  const [isSubmittingBooking, setIsSubmittingBooking] = useState(false);

 // Quote Modal
  const [isQuoteModalOpen, setIsQuoteModalOpen] = useState(false);
  const [quoteService, setQuoteService] = useState('');
  const [quoteCount, setQuoteCount] = useState('1');
  const [quoteTcType, setQuoteTcType] = useState('40FT');
  const [quoteDest, setQuoteDest] = useState('');
  const [quoteUrgence, setQuoteUrgence] = useState(false);
  const [calculatedQuote, setCalculatedQuote] = useState<any | null>(null);

  useEffect(() => {
    if (!clientId) return;
    loadDossiers(clientId);
    if (initialQuery) {
      handleSearch(initialQuery);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clientId]);

  const loadDossiers = async (cid: number) => {
    try {
      const res = await b2bPortalAPI.getDossiers(cid);
      const d = res.data;
      const data = Array.isArray(d) ? d : (d?.dossiers || []);
      setDossiersList(data);
      setSelectedDossier(data[0] || null);
    } catch (err) {
      console.error('Erreur chargement dossiers B2B', err);
      toast.error('Erreur de chargement des dossiers');
    }
  };

  const handleSearch = async (queryToSearch?: string) => {
    const q = queryToSearch || searchQuery;
    if (!q) return;
    setLoading(true);
    try {
      const res = await b2bPortalAPI.trackCargo(q);
      setTrackingResult(res.data || res);
      toast.success(`Suivi actualisé pour ${q}`);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Aucune marchandise trouvée pour cette référence.');
    } finally {
      setLoading(false);
    }
  };

  const handleBookingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!clientId) { toast.error('Sélectionnez d\'abord un compte client.'); return; }
    if (!bookingTerminal || !bookingDate || !bookingSlot) {
      toast.error('Terminal, date et créneau sont requis.');
      return;
    }
    setIsSubmittingBooking(true);
    try {
      const creneau = bookingSlot.replace(' - ', '-').replace(/\s/g, '');
      const res = await b2bPortalAPI.createBooking({
        client_id: clientId,
        terminal: bookingTerminal,
        date_enlevement: bookingDate,
        creneau_horaire: creneau,
        numero_conteneur: bookingContainer || undefined,
        destination: bookingDest || undefined
      });
      const data = res.data || res;
      toast.success(data.message || 'Réservation e-Booking enregistrée.');
      setIsBookingModalOpen(false);
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur lors de la réservation e-Booking.');
    } finally {
      setIsSubmittingBooking(false);
    }
  };

  const handleCalculateQuote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!quoteService.trim()) { toast.error('Le service demandé est requis.'); return; }
    try {
      const res = await b2bPortalAPI.createQuote({
        client_id: clientId ?? undefined,
        service_type: quoteService.trim().toUpperCase(),
        container_count: parseInt(quoteCount, 10) || 1,
        container_type: quoteTcType,
        destination: quoteDest || undefined,
        urgence: quoteUrgence
      });
      const data = res.data || res;
      setCalculatedQuote(data);
      toast.success('Devis calculé depuis la grille tarifaire.');
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur lors du calcul du devis.');
    }
  };

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* Header */}
      <div className="bg-gradient-to-r from-slate-900 to-violet-950 border border-violet-500/30 p-6 rounded-3xl shadow-xl backdrop-blur-xl">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-2">
              <span className="px-2.5 py-0.5 rounded-full text-[11px] font-black tracking-wider uppercase bg-violet-500/20 text-violet-300 border border-violet-500/30">
                Portail Client · Suivi & E-Booking
              </span>
              <span className="font-mono text-xs text-amber-400 font-bold bg-slate-950 px-2 py-0.5 rounded border border-slate-800">
                T-Code : KB2B_TRK
              </span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-black text-slate-100 flex items-center gap-3">
              <Package className="w-8 h-8 text-violet-400" />
              Suivi Dossiers, Tracking Conteneur & e-POD
            </h1>
            <p className="text-xs sm:text-sm text-slate-400 mt-1">
              Visibilité temps réel sur vos conteneurs ISO 6346, état des franchises surestaries, documents GED et bons d'enlèvement.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => setIsBookingModalOpen(true)}
              className="px-4 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-violet-600/30 transition-all cursor-pointer"
            >
              <Calendar className="w-4 h-4" /> e-Booking Enlèvement
            </button>
            <button
              onClick={() => setIsQuoteModalOpen(true)}
              className="px-4 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 text-xs font-bold flex items-center gap-2 transition-all cursor-pointer"
            >
              <Plus className="w-4 h-4 text-violet-400" /> Simuler un Devis
            </button>
          </div>
        </div>

        {/* Search Bar */}
        <div className="mt-6 flex flex-col sm:flex-row gap-3">
          {clients.length > 0 && (
            <select
              value={clientId ?? ''}
              onChange={(e) => {
                setClientId(e.target.value ? Number(e.target.value) : null);
                setDossiersList([]);
                setSelectedDossier(null);
                setTrackingResult(null);
              }}
              className="px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-xs text-slate-200 focus:outline-none focus:border-violet-500"
            >
              <option value="">-- Compte client --</option>
              {clients.map(c => <option key={c.id} value={c.id}>{clientLabel(c)}</option>)}
            </select>
          )}
          <div className="relative flex-1">
            <Search className="w-4 h-4 absolute left-3.5 top-3.5 text-violet-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Rechercher par N° Conteneur (ex: MSKU9823412, CMAU7461920) ou N° BL..."
              className="w-full pl-10 pr-4 py-2.5 bg-slate-950 border border-violet-500/40 rounded-xl text-sm font-mono text-slate-100 placeholder-slate-500 focus:outline-none focus:border-violet-400"
            />
          </div>
          <button
            onClick={() => handleSearch()}
            disabled={loading}
            className="px-6 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-bold flex items-center justify-center gap-2 shadow-lg shadow-violet-600/30 transition-all cursor-pointer disabled:opacity-50"
          >
            {loading ? 'Recherche...' : 'Rechercher'}
          </button>
        </div>
      </div>

      {/* Tracking Result View */}
      {trackingResult && (
        <div className="bg-slate-900/90 border border-violet-500/30 rounded-3xl p-6 shadow-xl space-y-6">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-slate-800 pb-5">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-mono text-lg font-black text-violet-400">
                  {trackingResult.ancre?.numero_conteneur || trackingResult.ancre?.numero_bl || searchQuery}
                </span>
                {trackingResult.ancre?.numero_bl && trackingResult.ancre?.numero_conteneur && (
                  <span className="px-2 py-0.5 rounded text-[11px] font-bold bg-slate-800 text-slate-300 border border-slate-700">
                    BL : {trackingResult.ancre.numero_bl}
                  </span>
                )}
                <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border flex items-center gap-1.5 ${
                  trackingResult.ancre?.conteneur_resolu
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                }`}>
                  <span className={`w-2 h-2 rounded-full ${trackingResult.ancre?.conteneur_resolu ? 'bg-emerald-400' : 'bg-amber-400'} animate-pulse`} />
                  {trackingResult.ancre?.conteneur_resolu ? 'Conteneur identifié' : 'Référence BL seule'}
                </span>
              </div>
              {trackingResult.conteneur && (
                <div className="text-xs text-slate-400 flex items-center gap-2 mt-1.5">
                  <MapPin className="w-3.5 h-3.5 text-violet-400" />
                  Type : <span className="text-slate-200 font-semibold">{trackingResult.conteneur.type} {trackingResult.conteneur.taille_pieds} pieds</span>
                  · Compagnie : <span className="text-slate-200 font-semibold">{trackingResult.conteneur.compagnie || 'N/A'}</span>
                  · État : <span className="text-slate-200 font-semibold">{trackingResult.conteneur.etat}</span>
                </div>
              )}
            </div>
          </div>

          {/* Étapes réelles issues de la base */}
          <div>
            <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-4">Jalons & Chaîne Logistique</h3>
            <div className="space-y-3">
              {(trackingResult.etapes || []).map((step: any, index: number) => (
                <div
                  key={step.cle || index}
                  className={`flex items-start gap-4 p-3 rounded-2xl border transition-all ${
                    step.etat === 'reel'
                      ? 'bg-slate-950/40 border-emerald-500/20 text-slate-300'
                      : 'bg-slate-950/20 border-slate-800/60 text-slate-400'
                  }`}
                >
                  <div
                    className={`w-7 h-7 rounded-xl flex items-center justify-center shrink-0 text-xs font-black mt-0.5 ${
                      step.etat === 'reel' ? 'bg-emerald-500 text-white' : 'bg-slate-800 text-slate-400'
                    }`}
                  >
                    {step.etat === 'reel' ? '✓' : index + 1}
                  </div>
                  <div className="flex-1">
                    <div className="text-xs font-bold font-sans">{step.libelle}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">
                      {step.etat === 'reel'
                        ? `${step.enregistrements?.length || 0} enregistrement(s) réel(s)`
                        : step.etat === 'absent'
                        ? 'Aucune donnée enregistrée'
                        : 'Étape non corrélable en base'}
                      {step.note ? ` · ${step.note}` : ''}
                    </div>
                    {(step.enregistrements || []).slice(0, 3).map((r: any, i: number) => (
                      <div key={i} className="text-[11px] font-mono text-slate-400 mt-1 truncate">
                        {Object.entries(r).filter(([k]) => !['id'].includes(k)).slice(0, 4).map(([k, v]) => `${k}: ${v}`).join(' · ')}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {(trackingResult.avertissements || []).length > 0 && (
            <div className="bg-amber-500/5 border border-amber-500/20 rounded-2xl p-4">
              <div className="text-[11px] font-bold text-amber-400 uppercase mb-2">Avertissements</div>
              <ul className="text-xs text-slate-400 space-y-1 list-disc list-inside">
                {trackingResult.avertissements.map((a: string, i: number) => <li key={i}>{a}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Dossiers Actifs & Documents Téléchargeables */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-1 space-y-4">
          <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider">Mes Dossiers</h3>
          <div className="space-y-3">
            {dossiersList.length === 0 && (
              <div className="p-4 rounded-2xl bg-slate-900/80 border border-slate-800 text-xs text-slate-500">
                {clientId ? 'Aucun dossier pour ce compte.' : 'Sélectionnez un compte client.'}
              </div>
            )}
            {dossiersList.map((d) => (
              <div
                key={d.id}
                onClick={() => setSelectedDossier(d)}
                className={`p-4 rounded-2xl border cursor-pointer transition-all ${
                  selectedDossier?.id === d.id
                    ? 'bg-violet-950/30 border-violet-500 text-white shadow-lg'
                    : 'bg-slate-900/80 border-slate-800 text-slate-300 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-mono text-xs font-bold text-violet-400">{d.reference || d.id}</span>
                  <span className="text-[11px] font-bold px-2 py-0.5 rounded bg-slate-950 text-slate-300">
                    {d.statut}
                  </span>
                </div>
                <div className="text-xs font-semibold line-clamp-2">{d.description || d.type || d.reference}</div>
                <div className="text-[11px] text-slate-400 mt-2 flex items-center justify-between">
                  <span>{d.origine === 'TRANSPORT' ? 'Mission' : 'Transit'}{d.conteneur ? ` · ${d.conteneur}` : (d.numero_connaisse ? ` · BL ${d.numero_connaisse}` : '')}</span>
                  {d.montant_total_xaf != null && (
                    <span className="font-mono text-emerald-400">{Number(d.montant_total_xaf).toLocaleString('fr-FR')} XAF</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Détail Dossier Sélectionné */}
        {selectedDossier && (
          <div className="lg:col-span-2 bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-6">
            <div className="flex items-center justify-between border-b border-slate-800 pb-4">
              <div>
                <h3 className="text-base font-black text-slate-100">{selectedDossier.description || selectedDossier.type || selectedDossier.reference}</h3>
                <div className="text-xs text-slate-400 mt-0.5 font-mono">
                  {selectedDossier.reference} · {selectedDossier.origine === 'TRANSPORT' ? 'Mission de transport' : 'Dossier transit'}
                  {selectedDossier.type ? ` · ${selectedDossier.type}` : ''}
                </div>
              </div>
              <span className="px-3 py-1 bg-violet-500/10 text-violet-300 border border-violet-500/20 rounded-xl text-xs font-bold font-mono">
                {selectedDossier.statut}
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {selectedDossier.numero_connaisse && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Connaissement</div>
                  <div className="text-xs font-mono text-slate-200">{selectedDossier.numero_connaisse}</div>
                </div>
              )}
              {(selectedDossier.conteneur || selectedDossier.numero_bl) && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Conteneur / BL</div>
                  <div className="text-xs font-mono text-slate-200">{selectedDossier.conteneur || selectedDossier.numero_bl}</div>
                </div>
              )}
              {selectedDossier.regime_douanier && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Régime douanier</div>
                  <div className="text-xs text-slate-200">{selectedDossier.regime_douanier}</div>
                </div>
              )}
              {selectedDossier.poids_brut_kg != null && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Poids brut</div>
                  <div className="text-xs font-mono text-slate-200">{Number(selectedDossier.poids_brut_kg).toLocaleString('fr-FR')} kg</div>
                </div>
              )}
              {selectedDossier.distance_km != null && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Distance</div>
                  <div className="text-xs font-mono text-slate-200">{Number(selectedDossier.distance_km).toLocaleString('fr-FR')} km</div>
                </div>
              )}
              {selectedDossier.montant_total_xaf != null && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Montant</div>
                  <div className="text-xs font-mono text-emerald-400">{Number(selectedDossier.montant_total_xaf).toLocaleString('fr-FR')} XAF</div>
                </div>
              )}
              {(selectedDossier.date_ouverture || selectedDossier.date_debut_prevue) && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Ouverture / Début</div>
                  <div className="text-xs font-mono text-slate-200">
                    {new Date(selectedDossier.date_ouverture || selectedDossier.date_debut_prevue).toLocaleDateString('fr-FR')}
                  </div>
                </div>
              )}
              {(selectedDossier.date_cloture || selectedDossier.date_fin_reelle) && (
                <div className="p-3 rounded-xl bg-slate-950 border border-slate-800">
                  <div className="text-[10px] text-slate-500 uppercase">Clôture / Fin</div>
                  <div className="text-xs font-mono text-slate-200">
                    {new Date(selectedDossier.date_cloture || selectedDossier.date_fin_reelle).toLocaleDateString('fr-FR')}
                  </div>
                </div>
              )}
            </div>

            <p className="text-[11px] text-slate-500">
              Documents et preuve de livraison : non exposés par ce portail pour le moment. Utilisez la recherche par référence ci-dessus pour suivre les jalons réels.
            </p>
          </div>
        )}
      </div>

      {/* Modal e-Booking */}
      {isBookingModalOpen && (
        <div className="fixed inset-0 z-[100] bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-violet-500/40 rounded-3xl w-full max-w-lg p-6 text-white shadow-2xl animate-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <h3 className="text-base font-bold flex items-center gap-2">
                <Calendar className="w-5 h-5 text-violet-400" /> Réservation e-Booking d'Enlèvement
              </h3>
              <button onClick={() => setIsBookingModalOpen(false)} className="text-slate-400 hover:text-slate-200">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleBookingSubmit} className="py-4 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Terminal Portuaire / Magasin</label>
                <select
                  value={bookingTerminal}
                  onChange={(e) => setBookingTerminal(e.target.value)}
                  required
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm text-slate-100 focus:outline-none focus:border-violet-500"
                >
                  <option value="">-- Sélectionner --</option>
                  <option value="DIT Terminal Port Douala">DIT Terminal Port Autonome de Douala</option>
                  <option value="KMT Terminal Port de Kribi">Kribi Multipurpose Terminal (KMT)</option>
                  <option value="MAD EVO-LOG Bassa">Magasin MAD Sous Douane EVO-LOG Bassa</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Date d'Enlèvement</label>
                  <input
                    type="date"
                    value={bookingDate}
                    onChange={(e) => setBookingDate(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm text-slate-100 focus:outline-none focus:border-violet-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Créneau Horaire</label>
                  <select
                    value={bookingSlot}
                    onChange={(e) => setBookingSlot(e.target.value)}
                    required
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm text-slate-100 focus:outline-none focus:border-violet-500"
                  >
                    <option value="">-- Sélectionner --</option>
                    <option value="08:00 - 12:00">Matin (08:00 - 12:00)</option>
                    <option value="12:00 - 16:00">Après-midi (12:00 - 16:00)</option>
                    <option value="16:00 - 20:00">Soir (16:00 - 20:00)</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">N° Conteneur ISO 6346</label>
                <input
                  type="text"
                  value={bookingContainer}
                  onChange={(e) => setBookingContainer(e.target.value)}
                  placeholder="ex: MSKU1234567"
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm font-mono text-slate-100 focus:outline-none focus:border-violet-500"
                />
                <p className="text-[11px] text-slate-500 mt-1">Optionnel. Permet de vérifier que le conteneur existe.</p>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Destination (optionnel)</label>
                <input
                  type="text"
                  value={bookingDest}
                  onChange={(e) => setBookingDest(e.target.value)}
                  placeholder="ex: Yaoundé"
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-4 py-2 text-sm text-slate-100 focus:outline-none focus:border-violet-500"
                />
              </div>

              <div className="flex justify-end gap-3 pt-4 border-t border-slate-800">
                <button
                  type="button"
                  onClick={() => setIsBookingModalOpen(false)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold text-slate-400 hover:text-slate-200 cursor-pointer"
                >
                  Annuler
                </button>
                <button
                  type="submit"
                  disabled={isSubmittingBooking}
                  className="px-5 py-2.5 rounded-xl text-xs font-bold bg-violet-600 hover:bg-violet-500 text-white shadow-lg shadow-violet-600/30 cursor-pointer disabled:opacity-50"
                >
                  {isSubmittingBooking ? 'Validation...' : 'Confirmer le Créneau'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Devis Instantané */}
      {isQuoteModalOpen && (
        <div className="fixed inset-0 z-[100] bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-violet-500/40 rounded-3xl w-full max-w-lg p-6 text-white shadow-2xl animate-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <h3 className="text-base font-bold flex items-center gap-2">
                <Plus className="w-5 h-5 text-violet-400" /> Simulateur de Devis Instantané B2B
              </h3>
              <button onClick={() => setIsQuoteModalOpen(false)} className="text-slate-400 hover:text-slate-200">
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCalculateQuote} className="py-4 space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Service demandé *</label>
                <input
                  type="text"
                  value={quoteService}
                  onChange={(e) => setQuoteService(e.target.value)}
                  placeholder="ex: TRANSIT, MANUTENTION, ACHEMINEMENT..."
                  required
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-violet-500"
                />
                <p className="text-[11px] text-slate-500 mt-1">Le prix vient de la grille tarifaire du compte - un service non tarifé sera refusé.</p>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Nb conteneurs</label>
                  <input
                    type="number"
                    min="1"
                    value={quoteCount}
                    onChange={(e) => setQuoteCount(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs font-mono text-slate-100 focus:outline-none focus:border-violet-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Type Conteneur</label>
                  <select
                    value={quoteTcType}
                    onChange={(e) => setQuoteTcType(e.target.value)}
                    className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-violet-500"
                  >
                    <option value="20FT">20 Pieds (EVP)</option>
                    <option value="40FT">40 Pieds (HC/Dry)</option>
                    <option value="CONVENTIONNEL">Marchandises diverses</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-400 uppercase mb-1">Destination Livraison</label>
                <input
                  type="text"
                  value={quoteDest}
                  onChange={(e) => setQuoteDest(e.target.value)}
                  placeholder="ex: Yaoundé"
                  className="w-full bg-slate-950 border border-slate-800 rounded-xl px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-violet-500"
                />
              </div>

              <label className="flex items-center gap-2 text-xs text-slate-400 cursor-pointer">
                <input
                  type="checkbox"
                  checked={quoteUrgence}
                  onChange={(e) => setQuoteUrgence(e.target.checked)}
                  className="accent-violet-500"
                />
                Traitement urgent
              </label>

              <button
                type="submit"
                className="w-full py-2.5 rounded-xl text-xs font-bold bg-violet-600 hover:bg-violet-500 text-white shadow-lg shadow-violet-600/30 transition-all cursor-pointer"
              >
                Calculer la Cotation
              </button>

              {calculatedQuote && (
                <div className="mt-4 p-4 rounded-2xl bg-slate-950 border border-slate-800 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-slate-400">Devis N° :</span>
                    <span className="font-mono text-xs font-bold text-violet-400">{calculatedQuote.reference || calculatedQuote.id}</span>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">Total Hors Taxes :</span>
                    <span className="font-mono font-bold">{(calculatedQuote.total_ht ?? 0).toLocaleString('fr-FR')} XAF</span>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-slate-400">TVA :</span>
                    <span className="font-mono text-blue-400">{(calculatedQuote.total_tva ?? 0).toLocaleString('fr-FR')} XAF</span>
                  </div>
                  <div className="flex items-center justify-between text-sm pt-2 border-t border-slate-800">
                    <span className="font-bold text-slate-200">Total TTC :</span>
                    <span className="font-mono font-black text-emerald-400">{(calculatedQuote.total_ttc ?? 0).toLocaleString('fr-FR')} XAF</span>
                  </div>
                  <div className="text-[10px] text-slate-500">{calculatedQuote.valabilite || 'Devis soumis, non contractuel.'}</div>
                </div>
              )}
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
