"use client";

import React, { useState } from "react";
import { UserCog, Plus, Loader2, X, Ban } from "lucide-react";
import { toast } from "sonner";
import { delegationsAPI } from "@/lib/api-client";
import { useApi, classifyApiError } from "@/hooks/useApi";
import { DataStateGate, DataEmptyState } from "@/components/shared/StatePanels";
import { ModuleLayout } from "@/components/layout/ModuleLayout";

interface Delegation {
  id: number;
  titulaire_id: number;
  titulaire_nom: string | null;
  suppleant_id: number;
  suppleant_nom: string | null;
  date_debut: string;
  date_fin: string;
  motif: string | null;
  actif: boolean;
  created_at: string | null;
}

export default function DelegationsPage() {
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [form, setForm] = useState({
    titulaire_id: "", suppleant_id: "", date_debut: "", date_fin: "", motif: "",
  });

  const { data, loading, error, refetch } = useApi<Delegation[]>(
    async () => (await delegationsAPI.list()).data
  );
  const rows = Array.isArray(data) ? data : [];

  const today = new Date().toISOString().slice(0, 10);
  const isActive = (d: Delegation) =>
    d.actif && d.date_debut <= today && d.date_fin >= today;

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError("");
    if (!form.titulaire_id || !form.suppleant_id || !form.date_debut || !form.date_fin) {
      setFormError("Titulaire, suppléant et dates de début/fin sont obligatoires.");
      return;
    }
    if (Number(form.titulaire_id) === Number(form.suppleant_id)) {
      setFormError("Le titulaire et le suppléant doivent être deux personnes distinctes.");
      return;
    }
    setSaving(true);
    try {
      await delegationsAPI.create({
        titulaire_id: Number(form.titulaire_id),
        suppleant_id: Number(form.suppleant_id),
        date_debut: form.date_debut,
        date_fin: form.date_fin,
        motif: form.motif.trim() || undefined,
      });
      toast.success("Délégation créée : le suppléant hérite des droits du titulaire jusqu'à la date de fin.");
      setShowForm(false);
      setForm({ titulaire_id: "", suppleant_id: "", date_debut: "", date_fin: "", motif: "" });
      refetch();
    } catch (err) {
      const info = classifyApiError(err);
      setFormError(info.message);
      toast.error(info.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDisable = async (d: Delegation) => {
    try {
      await delegationsAPI.remove(d.id);
      toast.success("Délégation désactivée (conservée pour l'audit).");
      refetch();
    } catch (err) {
      toast.error(classifyApiError(err).message);
    }
  };

  return (
    <ModuleLayout
      title="Délégations & Suppléances"
      description="Autorisez un collaborateur à exercer temporairement les droits d'un autre pendant une période datée (ex. secrétaire remplaçant un congé maternité). L'héritage s'arrête automatiquement à la date de fin ; les droits du titulaire ne sont jamais réduits."
      help="Le suppléant agit avec les permissions granulaires du titulaire, pas avec son propre rang. La délégation est strictement intra-entreprise, refuse les chevauchements sur un même titulaire, et n'est jamais détruite : elle est désactivée pour préserver la traçabilité."
      actions={
        <button
          onClick={() => setShowForm(true)}
          className="flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-on-primary text-sm font-medium transition-colors hover:opacity-90"
        >
          <Plus size={16} /> Nouvelle délégation
        </button>
      }
    >
      <DataStateGate
        loading={loading}
        error={error}
        isEmpty={!loading && !error && rows.length === 0}
        onRetry={refetch}
        skeletonRows={5}
        empty={<DataEmptyState title="Aucune délégation" description="Créez une suppléance temporaire entre deux collaborateurs." />}
      >
        <div className="space-y-3">
          {rows.map((d) => {
            const active = isActive(d);
            return (
              <div key={d.id} className="rounded-2xl border border-border bg-card p-4 flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2 mb-1">
                    <UserCog size={15} className="text-primary" />
                    <span className="font-semibold text-foreground text-sm">
                      {d.titulaire_nom || `#${d.titulaire_id}`}
                    </span>
                    <span className="text-muted-foreground text-xs">→</span>
                    <span className="font-semibold text-foreground text-sm">
                      {d.suppleant_nom || `#${d.suppleant_id}`}
                    </span>
                    <span className={`text-[11px] px-2 py-0.5 rounded-full border font-semibold ${
                      active
                        ? "bg-emerald-500/15 text-emerald-400 border-emerald-500/30"
                        : d.actif
                          ? "bg-amber-500/15 text-amber-400 border-amber-500/30"
                          : "bg-rose-500/15 text-rose-400 border-rose-500/30"
                    }`}>
                      {active ? "en cours" : d.actif ? "planifiée / terminée" : "désactivée"}
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Du {d.date_debut} au {d.date_fin}
                    {d.motif ? ` · ${d.motif}` : ""}
                  </p>
                </div>
                {d.actif && (
                  <button onClick={() => handleDisable(d)} aria-label="Désactiver" className="p-2 rounded-lg text-muted-foreground hover:text-rose-400 hover:bg-rose-500/10 shrink-0">
                    <Ban size={15} />
                  </button>
                )}
              </div>
            );
          })}
        </div>
      </DataStateGate>

      {showForm && (
        <div className="fixed inset-0 z-[100] bg-black/70 backdrop-blur-sm flex items-center justify-center p-4" role="dialog" aria-modal="true">
          <div className="bg-card border border-border rounded-2xl p-6 w-full max-w-lg shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-foreground flex items-center gap-2">
                <UserCog size={18} className="text-primary" /> Nouvelle délégation
              </h3>
              <button onClick={() => setShowForm(false)} aria-label="Fermer" className="p-2 rounded-lg text-muted-foreground hover:bg-muted"><X size={16} /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <label className="text-xs text-muted-foreground space-y-1">
                  <span>ID titulaire (absent) *</span>
                  <input className="w-full bg-background border border-border rounded-xl px-3 py-2 text-sm text-foreground" value={form.titulaire_id} onChange={e => setForm(p => ({ ...p, titulaire_id: e.target.value }))} placeholder="12" />
                </label>
                <label className="text-xs text-muted-foreground space-y-1">
                  <span>ID suppléant *</span>
                  <input className="w-full bg-background border border-border rounded-xl px-3 py-2 text-sm text-foreground" value={form.suppleant_id} onChange={e => setForm(p => ({ ...p, suppleant_id: e.target.value }))} placeholder="34" />
                </label>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <label className="text-xs text-muted-foreground space-y-1">
                  <span>Date de début *</span>
                  <input type="date" className="w-full bg-background border border-border rounded-xl px-3 py-2 text-sm text-foreground" value={form.date_debut} onChange={e => setForm(p => ({ ...p, date_debut: e.target.value }))} />
                </label>
                <label className="text-xs text-muted-foreground space-y-1">
                  <span>Date de fin *</span>
                  <input type="date" className="w-full bg-background border border-border rounded-xl px-3 py-2 text-sm text-foreground" value={form.date_fin} onChange={e => setForm(p => ({ ...p, date_fin: e.target.value }))} />
                </label>
              </div>
              <label className="text-xs text-muted-foreground block space-y-1">
                <span>Motif</span>
                <textarea rows={2} className="w-full bg-background border border-border rounded-xl px-3 py-2 text-sm text-foreground" value={form.motif} onChange={e => setForm(p => ({ ...p, motif: e.target.value }))} placeholder="Congé maternité, mission, absence…" />
              </label>
              {formError && <p className="text-xs text-error" role="alert">{formError}</p>}
              <div className="flex gap-3 justify-end pt-1">
                <button type="button" onClick={() => setShowForm(false)} className="px-4 py-2 rounded-xl border border-border text-sm text-foreground hover:bg-muted">Annuler</button>
                <button type="submit" disabled={saving} className="px-4 py-2 rounded-xl bg-primary text-on-primary text-sm font-semibold hover:opacity-90 transition disabled:opacity-50 flex items-center gap-2">
                  {saving && <Loader2 size={14} className="animate-spin" />} Créer la délégation
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </ModuleLayout>
  );
}
