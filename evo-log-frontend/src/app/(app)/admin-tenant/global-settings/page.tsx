'use client';

import React, { useEffect, useState } from 'react';
import {
  Building2,
  Save,
  FileText,
  ShieldCheck
} from 'lucide-react';
import { toast } from 'sonner';
import { apiClient } from '@/lib/api-client';

interface CompanyProfile {
  raison_sociale?: string;
  sigle?: string;
  forme_juridique?: string;
  capital_social?: string;
  nif?: string;
  rccm?: string;
  agrement_douane?: string;
  agrement_pad?: string;
  agrement_pak?: string;
  adresse?: string;
  ville?: string;
  pays?: string;
  telephone?: string;
  email?: string;
  site_web?: string;
  rib?: string;
}

export default function AdminTenantGlobalSettingsPage() {
  const [settings, setSettings] = useState<CompanyProfile>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiClient.get('/api/v1/tenant/company-profile')
      .then(res => setSettings(res.data || {}))
      .catch(() => toast.error('Impossible de charger la fiche entreprise.'))
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await apiClient.put('/api/v1/tenant/company-profile', settings);
      toast.success(res.data?.message || 'Fiche d\'entreprise mise à jour.');
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || 'Erreur lors de l\'enregistrement.');
    } finally {
      setSaving(false);
    }
  };

  const field = (key: keyof CompanyProfile, label: string, opts?: { mono?: boolean; type?: string; placeholder?: string }) => (
    <div>
      <label className="block text-on-surface-variant font-medium mb-1">{label} :</label>
      <input
        type={opts?.type || 'text'}
        value={settings[key] || ''}
        placeholder={opts?.placeholder}
        onChange={(e) => setSettings({ ...settings, [key]: e.target.value })}
        className={`w-full p-2.5 bg-surface-container-low border border-outline rounded-xl text-on-surface ${opts?.mono ? 'font-mono' : 'font-semibold'}`}
      />
    </div>
  );

  return (
    <div className="p-4 sm:p-6 lg:p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-outline pb-5">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-primary/10 rounded-xl text-primary">
            <Building2 className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-2xl font-bold text-on-surface">Configuration Générale de l'Entreprise</h1>
            <p className="text-sm text-on-surface-variant">
              Raison sociale, identifiants légaux CEMAC et coordonnées officielles
            </p>
          </div>
        </div>

        <button
          type="submit"
          form="company-profile-form"
          disabled={saving || loading}
          className="flex items-center gap-2 px-5 py-2 text-xs font-bold rounded-xl bg-primary text-on-primary hover:opacity-95 transition-opacity shadow-sm disabled:opacity-50"
        >
          <Save className="w-4 h-4" />
          {saving ? 'Enregistrement...' : 'Enregistrer les Modifications'}
        </button>
      </div>

      {loading ? (
        <div className="bg-surface border border-outline rounded-2xl p-10 text-center text-sm text-on-surface-variant">
          Chargement de la fiche entreprise...
        </div>
      ) : (
        <form id="company-profile-form" onSubmit={handleSave} className="space-y-6">
          {/* Identité Légale */}
          <div className="bg-surface border border-outline rounded-2xl p-6 space-y-4">
            <div className="flex items-center gap-2 border-b border-outline pb-3">
              <FileText className="w-5 h-5 text-primary" />
              <h2 className="font-bold text-base text-on-surface">1. Identification Fiscale & Juridique</h2>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
              {field('raison_sociale', 'Raison Sociale Officielle')}
              {field('sigle', 'Sigle / Nom Commercial')}
              {field('forme_juridique', 'Forme Juridique', { placeholder: 'SA, SARL, SAS...' })}
              {field('nif', 'Numéro d\'Identifiant Fiscal (NIF)', { mono: true })}
              {field('rccm', 'Registre du Commerce (RCCM)', { mono: true })}
              {field('capital_social', 'Capital Social', { placeholder: 'Ex: 150 000 000 FCFA', mono: true })}
            </div>
          </div>

          {/* Agréments & coordination */}
          <div className="bg-surface border border-outline rounded-2xl p-6 space-y-4">
            <div className="flex items-center gap-2 border-b border-outline pb-3">
              <ShieldCheck className="w-5 h-5 text-primary" />
              <h2 className="font-bold text-base text-on-surface">2. Agréments Officiels</h2>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
              {field('agrement_douane', 'Agrément Douane', { mono: true })}
              {field('agrement_pad', 'Agrément Port Autonome de Douala (PAD)', { mono: true })}
              {field('agrement_pak', 'Agrément Port Autonome de Kribi (PAK)', { mono: true })}
            </div>
          </div>

          {/* Coordonnées */}
          <div className="bg-surface border border-outline rounded-2xl p-6 space-y-4">
            <div className="flex items-center gap-2 border-b border-outline pb-3">
              <Building2 className="w-5 h-5 text-primary" />
              <h2 className="font-bold text-base text-on-surface">3. Coordonnées Officielles</h2>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
              {field('adresse', 'Adresse du Siège')}
              {field('ville', 'Ville')}
              {field('pays', 'Pays', { placeholder: 'Cameroun' })}
              {field('telephone', 'Téléphone', { mono: true })}
              {field('email', 'Email de Contact', { type: 'email' })}
              {field('site_web', 'Site Web', { placeholder: 'https://...' })}
              {field('rib', 'RIB / Coordonnées Bancaires', { mono: true })}
            </div>
          </div>

          <p className="text-[11px] text-on-surface-variant text-center">
            Seules les informations déclarées sur la fiche entreprise sont enregistrées. Les paramètres SMTP, les taux de TVA et les intégrations BAE ne sont pas encore configurables ici.
          </p>
        </form>
      )}
    </div>
  );
}
