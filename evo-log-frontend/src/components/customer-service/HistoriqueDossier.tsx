"use client";

import React, { useEffect, useState } from "react";
import { History, UserPlus } from "lucide-react";
import { csJournalAPI } from "@/lib/api-client";
import { useApi } from "@/hooks/useApi";

export interface CSAction {
  id: number;
  action: string;
  reference: string | null;
  details: Record<string, unknown> | null;
  user_id: number | null;
  user_nom: string | null;
  created_at: string | null;
}

const ACTION_LABELS: Record<string, string> = {
  cree: "Créée",
  assignee: "Assignée",
  validee: "Validée (CS)",
  rejetee: "Rejetée",
  annulee: "Annulée",
  executee: "Exécutée (BL généré)",
  signee: "Signée",
  tarifee: "Tarifée",
  confirmee: "Confirmée",
  refusee: "Refusée",
  mission_liee: "Mission liée",
  leve: "Nantissement levé",
  declaree: "Déclarée",
  en_instruction: "Mise en instruction",
  resolue: "Résolue",
  cloturee: "Clôturée",
};

/** Timeline immuable du dossier CS : qui a fait quoi et quand. */
export function HistoriqueDossier({ entiteType, entiteId }: { entiteType: string; entiteId: number }) {
  const { data, loading, error } = useApi<CSAction[]>(
    async () => (await csJournalAPI.historique(entiteType, entiteId)).data?.data ?? []
  );
  const rows = Array.isArray(data) ? data : [];

  return (
    <div className="border rounded-lg p-3 text-sm">
      <div className="font-medium mb-2 flex items-center gap-1.5">
        <History size={14} className="text-slate-500" /> Historique du dossier
      </div>
      {loading && <div className="text-slate-400 text-xs">Chargement…</div>}
      {error && <div className="text-red-600 text-xs">{error.message}</div>}
      {!loading && !error && rows.length === 0 && (
        <div className="text-slate-400 text-xs">Aucun événement journalisé.</div>
      )}
      <ol className="space-y-1.5">
        {rows.map((h) => (
          <li key={h.id} className="flex items-start gap-2 text-xs border-l-2 border-slate-200 pl-2">
            <div className="min-w-0">
              <span className="font-medium text-slate-700">
                {ACTION_LABELS[h.action] ?? h.action}
              </span>
              {h.user_nom && <span className="text-slate-500"> par {h.user_nom}</span>}
              <span className="text-slate-400"> · {(h.created_at ?? "").replace("T", " ").slice(0, 16)}</span>
              {h.details?.motif != null && (
                <div className="text-slate-500">motif : {String(h.details.motif)}</div>
              )}
              {h.details?.resolution != null && (
                <div className="text-slate-500">résolution : {String(h.details.resolution)}</div>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

/** Champ d'assignation d'un dossier a un agent (ID utilisateur). */
export function AssignControl({
  current, onAssign,
}: { current: number | null; onAssign: (userId: number | null) => void }) {
  const [val, setVal] = useState("");
  return (
    <span className="inline-flex items-center gap-1.5">
      <UserPlus size={14} className="text-slate-400" />
      <input
        type="number" min={1} placeholder="ID agent"
        value={val}
        onChange={(e) => setVal(e.target.value)}
        className="w-24 border border-slate-300 rounded-lg px-2 py-1.5 text-xs"
      />
      <button
        type="button"
        onClick={() => {
          const uid = val.trim() ? Number(val) : null;
          onAssign(uid);
          setVal("");
        }}
        className="px-2.5 py-1.5 bg-slate-700 text-white rounded-lg text-xs hover:bg-slate-800"
      >
        Assigner
      </button>
      {current != null && (
        <button
          type="button"
          onClick={() => onAssign(null)}
          className="px-2 py-1.5 text-xs text-slate-500 hover:text-red-600"
        >
          Désassigner
        </button>
      )}
    </span>
  );
}
