'use client';

import { useCallback, useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useQuery } from '@tanstack/react-query';
import apiClient from '@/lib/api-client';

const STATUT_LABELS: Record<string, string> = {
  programmee: 'Programmée',
  arrivee: 'Arrivée',
  a_quai: 'À quai',
  en_operation: 'En opération',
  depart: 'Départ',
  annulee: 'Annulée',
};

export default function PortOperationsDashboardPage() {
  const router = useRouter();
  const [navires, setNavires] = useState<Record<number, string>>({});

  const { data: escales = [], isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['port-escales'],
    queryFn: async () => {
      const res = await apiClient.get('/api/v1/acconage/escales');
      return res.data || [];
    },
  });

  const { data: manifestes = [] } = useQuery({
    queryKey: ['port-manifestes'],
    queryFn: async () => {
      try {
        const res = await apiClient.get('/api/v1/acconage-avance/manifestes?limit=10');
        return res.data || [];
      } catch {
        return [];
      }
    },
  });

  const { data: alertesCritiques } = useQuery({
    queryKey: ['port-alertes-crit'],
    queryFn: async () => {
      try {
        const res = await apiClient.get('/api/v1/alerts/?gravite=critique&statut=active&limit=1');
        return res.data?.total ?? 0;
      } catch {
        return null;
      }
    },
  });

  useEffect(() => {
    apiClient.get('/api/v1/acconage/navires')
      .then((res) => {
        const map: Record<number, string> = {};
        (res.data || []).forEach((n: any) => { map[n.id] = n.nom; });
        setNavires(map);
      })
      .catch(() => {});
  }, []);

  const actives = escales.filter((e: any) => ['a_quai', 'en_operation'].includes(e.statut));
  const enAttente = escales.filter((e: any) => ['programmee', 'arrivee'].includes(e.statut));
  const conteneurs = escales
    .filter((e: any) => e.statut !== 'depart' && e.statut !== 'annulee')
    .reduce((sum: number, e: any) => sum + (e.nombre_conteneurs || 0), 0);

  const navireNom = (id?: number | null) => (id && navires[id]) || 'Navire inconnu';

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-on-surface">Control Tower Maritime</h1>
          <p className="text-on-surface-variant">Centre de contrôle des opérations portuaires</p>
        </div>
        <div className="flex gap-3">
          <button
            onClick={() => refetch()}
            disabled={isRefetching}
            className="rounded-lg border border-outline bg-surface px-4 py-2 text-sm font-medium text-on-surface hover:bg-surface-container disabled:opacity-50"
          >
            {isRefetching ? 'Actualisation…' : 'Actualiser'}
          </button>
          <button
            onClick={() => router.push('/port-operations/manifests')}
            className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-on-primary hover:opacity-90"
          >
            Nouveau Manifeste
          </button>
        </div>
      </div>

      {/* KPIs Cards */}
      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        <div className="erp-card p-6">
          <div className="flex items-center gap-4">
            <div className="rounded-lg bg-blue-500/10 p-3">
              <span className="material-symbols-outlined text-blue-600">anchor</span>
            </div>
            <div>
              <p className="text-2xl font-bold text-on-surface">{isLoading ? '-' : actives.length}</p>
              <p className="text-sm text-on-surface-variant">Navires à Quai</p>
            </div>
          </div>
        </div>

        <div className="erp-card p-6">
          <div className="flex items-center gap-4">
            <div className="rounded-lg bg-amber-500/10 p-3">
              <span className="material-symbols-outlined text-amber-600">schedule</span>
            </div>
            <div>
              <p className="text-2xl font-bold text-on-surface">{isLoading ? '-' : enAttente.length}</p>
              <p className="text-sm text-on-surface-variant">Escales en Attente</p>
            </div>
          </div>
        </div>

        <div className="erp-card p-6">
          <div className="flex items-center gap-4">
            <div className="rounded-lg bg-emerald-500/10 p-3">
              <span className="material-symbols-outlined text-emerald-600">local_shipping</span>
            </div>
            <div>
              <p className="text-2xl font-bold text-on-surface">{isLoading ? '-' : conteneurs.toLocaleString('fr-FR')}</p>
              <p className="text-sm text-on-surface-variant">Conteneurs sur escales actives</p>
            </div>
          </div>
        </div>

        <div className="erp-card p-6">
          <div className="flex items-center gap-4">
            <div className="rounded-lg bg-red-500/10 p-3">
              <span className="material-symbols-outlined text-red-600">warning</span>
            </div>
            <div>
              <p className="text-2xl font-bold text-on-surface">{alertesCritiques ?? '-'}</p>
              <p className="text-sm text-on-surface-variant">Alertes Critiques</p>
            </div>
          </div>
        </div>
      </div>

      {/* Live Operations */}
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="erp-card">
          <div className="erp-card-header">
            <h3 className="font-semibold text-on-surface">Escales en Cours</h3>
          </div>
          <div className="erp-card-body">
            <div className="space-y-4">
              {isLoading ? (
                <p className="text-sm text-on-surface-variant">Chargement…</p>
              ) : actives.length === 0 ? (
                <p className="text-sm text-on-surface-variant">Aucune escale en cours.</p>
              ) : (
                actives.map((e: any) => (
                  <div key={e.id} className="flex items-center justify-between rounded-lg border border-outline p-4">
                    <div>
                      <p className="font-medium text-on-surface">{navireNom(e.navire_id)}</p>
                      <p className="text-sm text-on-surface-variant">
                        {e.numero_escale}{e.poste_quai ? ` • Poste ${e.poste_quai}` : ''}
                        {e.nombre_conteneurs ? ` • ${e.nombre_conteneurs} EVP` : ''}
                      </p>
                    </div>
                    <span className="status-badge status-loading">
                      {(STATUT_LABELS[e.statut] || e.statut).toUpperCase()}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        <div className="erp-card">
          <div className="erp-card-header">
            <h3 className="font-semibold text-on-surface">Manifestes récents</h3>
          </div>
          <div className="erp-card-body">
            <div className="space-y-4">
              {manifestes.length === 0 ? (
                <p className="text-sm text-on-surface-variant">Aucun manifeste enregistré.</p>
              ) : (
                manifestes.slice(0, 5).map((m: any) => (
                  <div key={m.id} className="flex items-center justify-between rounded-lg border border-outline p-4">
                    <div>
                      <p className="font-medium text-on-surface">{m.numero_manifeste}</p>
                      <p className="text-sm text-on-surface-variant">
                        {m.navire || 'Navire non renseigné'}
                        {m.nombre_conteneurs ? ` • ${m.nombre_conteneurs} conteneurs` : ''}
                      </p>
                    </div>
                    <span className={`status-badge ${m.conforme ? 'status-delivered' : 'status-planified'}`}>
                      {m.conforme ? 'CONFORME' : 'À VÉRIFIER'}
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
