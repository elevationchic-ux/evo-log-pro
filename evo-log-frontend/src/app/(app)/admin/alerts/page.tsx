"use client";

import React, { useState, useEffect, useCallback } from "react";
import {
  ShieldAlert, AlertTriangle, CheckCircle, XCircle,
  Clock, Search, Bell, Eye, CheckCheck,
  Truck, Package, DollarSign, Wrench, Globe, Users,
  Filter, RefreshCw, Zap
} from "lucide-react";
import { apiClient } from "@/lib/api-client";

interface Alert {
  id: number;
  titre: string;
  description: string;
  niveau: "CRITIQUE" | "HAUTE" | "MOYENNE" | "BASSE";
  module: string;
  statut: "ACTIVE" | "ACQUITTEE" | "RESOLUE";
  created_at: string;
  actions_requises?: string[];
}

const niveauConfig = {
  CRITIQUE: { color: "text-red-400 bg-red-400/10 border-red-400/30", dot: "bg-red-500 animate-pulse", badge: "bg-red-500" },
  HAUTE: { color: "text-orange-400 bg-orange-400/10 border-orange-400/30", dot: "bg-orange-500", badge: "bg-orange-500" },
  MOYENNE: { color: "text-amber-400 bg-amber-400/10 border-amber-400/30", dot: "bg-amber-500", badge: "bg-amber-500" },
  BASSE: { color: "text-blue-400 bg-blue-400/10 border-blue-400/30", dot: "bg-blue-500", badge: "bg-blue-500" },
};

const NIVEAU_MAP: Record<string, Alert["niveau"]> = {
  critique: "CRITIQUE", haute: "HAUTE", moyenne: "MOYENNE", faible: "BASSE",
};
const STATUT_MAP: Record<string, Alert["statut"]> = {
  active: "ACTIVE", resolue: "RESOLUE", ignoree: "ACQUITTEE",
};

function mapAlerte(a: any): Alert {
  return {
    id: a.id,
    titre: (a.type_alerte || "alerte").replace(/_/g, " ").toUpperCase(),
    description: a.description || "",
    niveau: NIVEAU_MAP[(a.gravite || "").toLowerCase()] || "MOYENNE",
    module: (a.concerne_type || "systeme").toUpperCase(),
    statut: STATUT_MAP[(a.statut || "active").toLowerCase()] || "ACTIVE",
    created_at: a.date_alerte || "",
    actions_requises: a.valeur_seuil != null
      ? [`Valeur actuelle : ${a.valeur_actuelle ?? "-"} (seuil : ${a.valeur_seuil})`]
      : undefined,
  };
}

export default function AdminAlertsPage() {
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filterNiveau, setFilterNiveau] = useState("TOUS");
  const [filterStatut, setFilterStatut] = useState("TOUS");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<number | null>(null);

  const loadAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.get("/api/v1/alerts/?limit=200");
      const rows = res.data?.data || res.data || [];
      setAlerts((Array.isArray(rows) ? rows : []).map(mapAlerte));
    } catch {
      setError("Impossible de charger les alertes.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadAlerts(); }, [loadAlerts]);

  const filtered = alerts.filter(a => {
    const matchSearch = search === "" || a.titre.toLowerCase().includes(search.toLowerCase()) || a.module.toLowerCase().includes(search.toLowerCase());
    const matchNiveau = filterNiveau === "TOUS" || a.niveau === filterNiveau;
    const matchStatut = filterStatut === "TOUS" || a.statut === filterStatut;
    return matchSearch && matchNiveau && matchStatut;
  });

  const acquitter = async (id: number) => {
    try {
      await apiClient.post(`/api/v1/alerts/${id}/ignorer`);
      await loadAlerts();
    } catch { setError("Action impossible sur cette alerte."); }
  };
  const resoudre = async (id: number) => {
    try {
      await apiClient.post(`/api/v1/alerts/${id}/resoudre`, { resolution: "Résolue via le centre d'alertes" });
      await loadAlerts();
    } catch { setError("Action impossible sur cette alerte."); }
  };

  const critiques = alerts.filter(a => a.niveau === "CRITIQUE" && a.statut === "ACTIVE").length;

  return (
    <div className="min-h-screen p-6 space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground flex items-center gap-2">
            <Zap className="text-red-400" size={28} />
            Centre Alertes & Sécurité
          </h1>
          <p className="text-muted-foreground mt-1 text-sm">
            {critiques > 0 && <span className="text-red-400 font-semibold">{critiques} alerte{critiques > 1 ? "s" : ""} critique{critiques > 1 ? "s" : ""} active{critiques > 1 ? "s" : ""}  </span>}
            Supervision globale de toutes les alertes système EVO-LOG
          </p>
        </div>
        <button
          onClick={loadAlerts}
          disabled={loading}
          className="flex items-center gap-2 px-4 py-2 rounded-xl border border-border text-sm hover:bg-accent transition-colors disabled:opacity-50"
        >
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
          Actualiser
        </button>
      </div>

      {/* KPI par niveau */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {(["CRITIQUE", "HAUTE", "MOYENNE", "BASSE"] as const).map(niveau => {
          const cfg = niveauConfig[niveau];
          const count = alerts.filter(a => a.niveau === niveau && a.statut === "ACTIVE").length;
          const labels = { CRITIQUE: "Critiques", HAUTE: "Hautes", MOYENNE: "Moyennes", BASSE: "Basses" };
          return (
            <button
              key={niveau}
              onClick={() => setFilterNiveau(filterNiveau === niveau ? "TOUS" : niveau)}
              className={`rounded-2xl border p-4 text-left transition-all hover:scale-[1.02] ${cfg.color} ${filterNiveau === niveau ? "ring-2 ring-current" : ""}`}
            >
              <div className="flex items-center gap-2 mb-2">
                <div className={`w-2.5 h-2.5 rounded-full ${cfg.dot}`} />
                <span className="text-xs font-medium">{labels[niveau]}</span>
              </div>
              <p className="text-2xl font-bold">{count}</p>
              <p className="text-xs opacity-70 mt-0.5">actives</p>
            </button>
          );
        })}
      </div>

      {/* Filtres */}
      <div className="flex flex-col sm:flex-row gap-3">
        <div className="relative flex-1">
          <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <input className="w-full bg-card border border-border rounded-xl pl-9 pr-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-red-500/30 placeholder:text-muted-foreground" placeholder="Rechercher une alerte..." value={search} onChange={e => setSearch(e.target.value)} />
        </div>
        <select className="bg-card border border-border rounded-xl px-4 py-2.5 text-sm" value={filterStatut} onChange={e => setFilterStatut(e.target.value)}>
          <option value="TOUS">Tous les statuts</option>
          <option value="ACTIVE">Actives</option>
          <option value="ACQUITTEE">Acquittées</option>
          <option value="RESOLUE">Résolues</option>
        </select>
      </div>

      {error && <p className="text-sm text-red-500">{error}</p>}

      {/* Liste Alertes */}
      <div className="space-y-3">
        {!loading && filtered.length === 0 && (
          <p className="text-sm text-muted-foreground text-center py-8">Aucune alerte pour ces filtres.</p>
        )}
        {filtered.map(alert => {
          const cfg = niveauConfig[alert.niveau];
          const isExpanded = expanded === alert.id;
          return (
            <div key={alert.id} className={`rounded-2xl border bg-card overflow-hidden transition-all ${alert.niveau === "CRITIQUE" && alert.statut === "ACTIVE" ? "ring-1 ring-red-500/40" : ""}`}>
              <div
                className="flex items-start gap-4 p-4 cursor-pointer hover:bg-muted/20 transition-colors"
                onClick={() => setExpanded(isExpanded ? null : alert.id)}
              >
                <div className={`w-2.5 h-2.5 rounded-full mt-1.5 flex-shrink-0 ${cfg.dot}`} />
                <div className="flex-1 min-w-0">
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-bold border ${cfg.color}`}>{alert.niveau}</span>
                        <span className="text-xs text-muted-foreground bg-muted px-2 py-0.5 rounded-full">{alert.module}</span>
                        {alert.statut === "RESOLUE" && <span className="text-xs text-emerald-400">✓ Résolue</span>}
                        {alert.statut === "ACQUITTEE" && <span className="text-xs text-amber-400">⏳ Acquittée</span>}
                      </div>
                      <p className={`font-semibold mt-1.5 ${alert.statut === "RESOLUE" ? "text-muted-foreground line-through" : "text-foreground"}`}>{alert.titre}</p>
                      <p className="text-xs text-muted-foreground mt-0.5">{alert.description}</p>
                    </div>
                    <div className="flex gap-1 flex-shrink-0">
                      {alert.statut === "ACTIVE" && (
                        <>
                          <button onClick={e => { e.stopPropagation(); acquitter(alert.id); }} className="px-2 py-1 rounded-lg text-xs bg-amber-500/10 text-amber-400 border border-amber-500/20 hover:bg-amber-500/20 transition-colors whitespace-nowrap">Acquitter</button>
                          <button onClick={e => { e.stopPropagation(); resoudre(alert.id); }} className="px-2 py-1 rounded-lg text-xs bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 transition-colors whitespace-nowrap">Résoudre</button>
                        </>
                      )}
                      {alert.statut === "ACQUITTEE" && (
                        <button onClick={e => { e.stopPropagation(); resoudre(alert.id); }} className="px-2 py-1 rounded-lg text-xs bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 hover:bg-emerald-500/20 transition-colors">Résoudre</button>
                      )}
                    </div>
                  </div>
                </div>
              </div>
              {isExpanded && alert.actions_requises && alert.actions_requises.length > 0 && (
                <div className="px-4 pb-4 pt-2 border-t border-border bg-muted/20">
                  <p className="text-xs font-semibold text-muted-foreground mb-2">ACTIONS REQUISES :</p>
                  <ul className="space-y-1">
                    {alert.actions_requises.map((action, i) => (
                      <li key={i} className="flex items-center gap-2 text-xs text-foreground">
                        <div className="w-1.5 h-1.5 rounded-full bg-current opacity-60" />
                        {action}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
