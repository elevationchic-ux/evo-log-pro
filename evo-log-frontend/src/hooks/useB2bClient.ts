'use client';

import { useEffect, useState } from 'react';
import { tiersAPI } from '@/lib/api-client';

export interface B2BClient {
  id: number;
  name?: string;
  raison_sociale?: string;
}

/**
 * Sélection du compte client pour le portail B2B.
 * Le backend exige un `client_id` réel (aucun n'est déduit de l'utilisateur) :
 * sans sélection, les appels /b2b-portal/* renvoient 404 avec la liste des
 * clients accessibles. Ce hook charge ce référentiel et mémorise le choix.
 */
export function useB2bClient() {
  const [clients, setClients] = useState<B2BClient[]>([]);
  const [clientId, setClientId] = useState<number | null>(null);
  const [loadingClients, setLoadingClients] = useState(true);

  useEffect(() => {
    let cancelled = false;
    tiersAPI.getClients({ limit: 200 })
      .then(r => {
        if (cancelled) return;
        const d = r.data;
        const list: B2BClient[] = (Array.isArray(d) ? d : (d?.items || d?.clients || []))
          .map((c: any) => ({ id: c.id, name: c.name || c.raison_sociale, raison_sociale: c.raison_sociale }));
        setClients(list);
        if (list.length === 1) setClientId(list[0].id);
      })
      .catch(() => { if (!cancelled) setClients([]); })
      .finally(() => { if (!cancelled) setLoadingClients(false); });
    return () => { cancelled = true; };
  }, []);

  const clientLabel = (c: B2BClient) => c.name || c.raison_sociale || `Client #${c.id}`;

  return { clients, clientId, setClientId, loadingClients, clientLabel };
}
