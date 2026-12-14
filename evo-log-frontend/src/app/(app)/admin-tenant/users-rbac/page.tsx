'use client';

import React, { useState, useEffect, useCallback } from 'react';
import {
  Users, Plus, Search, Edit, CheckCircle2, XCircle, Key, RefreshCw, X
} from 'lucide-react';
import { toast } from 'sonner';
import { adminAPI } from '@/lib/api-client';

type UserRole =
  | 'SUPER_ADMIN' | 'ADMIN' | 'EXPERT_COMPTABLE' | 'COMPTABLE'
  | 'DISPATCHER' | 'MAGASINIER' | 'DOUANE' | 'RH'
  | 'MAINTENANCE' | 'CHAUFFEUR' | 'CLIENT_B2B' | 'OPERATEUR' | 'DAF';

interface SystemUser {
  id: string;
  fullName: string;
  email: string;
  username: string;
  role: UserRole;
  roles: string[];
  tenant: string;
  phone: string;
  jobTitle: string;
  matricule: string;
  lastLogin: string;
  isActive: boolean;
  isSuperuser: boolean;
}

const ROLE_COLORS: Record<string, string> = {
  SUPER_ADMIN: 'bg-red-500/10 text-red-300 border border-red-500/20',
  ADMIN: 'bg-rose-500/10 text-rose-300 border border-rose-500/20',
  DAF: 'bg-amber-500/10 text-amber-300 border border-amber-500/20',
  EXPERT_COMPTABLE: 'bg-violet-500/10 text-violet-300 border border-violet-500/20',
  COMPTABLE: 'bg-purple-500/10 text-purple-300 border border-purple-500/20',
  DISPATCHER: 'bg-blue-500/10 text-blue-300 border border-blue-500/20',
  MAGASINIER: 'bg-amber-500/10 text-amber-300 border border-amber-500/20',
  DOUANE: 'bg-cyan-500/10 text-cyan-300 border border-cyan-500/20',
  RH: 'bg-pink-500/10 text-pink-300 border border-pink-500/20',
  MAINTENANCE: 'bg-orange-500/10 text-orange-300 border border-orange-500/20',
  OPERATEUR: 'bg-emerald-500/10 text-emerald-300 border border-emerald-500/20',
  CHAUFFEUR: 'bg-indigo-500/10 text-indigo-300 border border-indigo-500/20',
  CLIENT_B2B: 'bg-teal-500/10 text-teal-300 border border-teal-500/20',
};

const ROLE_OPTIONS = Object.keys(ROLE_COLORS) as UserRole[];

const EMPTY_CREATE = { email: '', password: '', full_name: '', phone: '', role: 'OPERATEUR' as UserRole };
const EMPTY_EDIT = { full_name: '', email: '', phone: '', job_title: '', matricule: '', is_active: true };

export default function AdminTenantUsersRbac() {
  const [users, setUsers] = useState<SystemUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [editUser, setEditUser] = useState<SystemUser | null>(null);
  const [rolesUser, setRolesUser] = useState<SystemUser | null>(null);
  const [createForm, setCreateForm] = useState(EMPTY_CREATE);
  const [editForm, setEditForm] = useState(EMPTY_EDIT);
  const [selectedRoles, setSelectedRoles] = useState<string[]>([]);
  const [allRoles, setAllRoles] = useState<string[]>([]);
  const [saving, setSaving] = useState(false);

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminAPI.getUsers({ limit: 200 });
      const raw = res.data?.items || res.data || [];
      if (Array.isArray(raw) && raw.length > 0) {
        setUsers(raw.map((u: any) => {
          const roles: string[] = Array.isArray(u.roles) && u.roles.length ? u.roles : [u.role || 'OPERATEUR'];
          return {
            id: String(u.id),
            fullName: u.full_name || u.username || 'Collaborateur',
            email: u.email,
            username: u.username || '',
            role: (u.role || 'OPERATEUR') as UserRole,
            roles,
            tenant: u.tenant || 'CADC Global',
            phone: u.phone || '',
            jobTitle: u.job_title || '',
            matricule: u.matricule || '',
            lastLogin: u.last_login ? new Date(u.last_login).toLocaleString('fr-FR').slice(0, 16) : 'Jamais',
            isActive: u.is_active !== false,
            isSuperuser: !!u.is_superuser,
          };
        }));
      } else {
        setUsers([]);
      }
    } catch (err) {
      console.error('Failed to load users for RBAC', err);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  const openRolesModal = async (u: SystemUser) => {
    setRolesUser(u);
    setSelectedRoles([...u.roles]);
    try {
      const res = await adminAPI.getRoles();
      const d = res.data;
      const names = (Array.isArray(d) ? d : (d?.items || d?.roles || []))
        .map((r: any) => r.name || r.code).filter(Boolean) as string[];
      setAllRoles([...new Set([...names, ...ROLE_OPTIONS])]);
    } catch {
      setAllRoles(ROLE_OPTIONS as unknown as string[]);
    }
  };

  const filtered = users.filter(u =>
    u.fullName.toLowerCase().includes(searchQuery.toLowerCase()) ||
    u.email.toLowerCase().includes(searchQuery.toLowerCase()) ||
    u.tenant.toLowerCase().includes(searchQuery.toLowerCase()) ||
    u.role.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const handleToggleActive = async (id: string) => {
    const target = users.find(u => u.id === id);
    try {
      await adminAPI.toggleUserStatus(Number(id));
      setUsers(prev => prev.map(u => u.id === id ? { ...u, isActive: !u.isActive } : u));
      toast.success('Statut utilisateur mis à jour');
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "Le statut n'a pas pu être modifié.");
      void target;
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await adminAPI.createUser({
        email: createForm.email,
        password: createForm.password,
        full_name: createForm.full_name || undefined,
        phone: createForm.phone || undefined,
        role: createForm.role,
      });
      toast.success('Utilisateur créé');
      setCreateOpen(false);
      setCreateForm(EMPTY_CREATE);
      await fetchUsers();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "La création a échoué.");
    } finally {
      setSaving(false);
    }
  };

  const openEdit = (u: SystemUser) => {
    setEditUser(u);
    setEditForm({
      full_name: u.fullName === 'Collaborateur' ? '' : u.fullName,
      email: u.email,
      phone: u.phone,
      job_title: u.jobTitle,
      matricule: u.matricule,
      is_active: u.isActive,
    });
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editUser) return;
    setSaving(true);
    try {
      await adminAPI.updateUser(Number(editUser.id), {
        full_name: editForm.full_name || undefined,
        email: editForm.email || undefined,
        phone: editForm.phone || undefined,
        job_title: editForm.job_title || undefined,
        matricule: editForm.matricule || undefined,
        is_active: editForm.is_active,
      });
      toast.success('Utilisateur mis à jour');
      setEditUser(null);
      await fetchUsers();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "La mise à jour a échoué.");
    } finally {
      setSaving(false);
    }
  };

  const handleSaveRoles = async () => {
    if (!rolesUser) return;
    setSaving(true);
    try {
      await adminAPI.assignUserRoles(Number(rolesUser.id), selectedRoles);
      toast.success('Casquettes mises à jour');
      setRolesUser(null);
      await fetchUsers();
    } catch (err: any) {
      toast.error(err?.response?.data?.detail || "L'affectation des rôles a échoué.");
    } finally {
      setSaving(false);
    }
  };

  const inputCls = "w-full px-3 py-2 bg-slate-950 border border-slate-800 rounded-xl text-xs text-slate-200 focus:outline-none focus:border-rose-500 font-mono";
  const labelCls = "block text-[11px] font-bold text-slate-400 uppercase tracking-wider mb-1";

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 bg-slate-900/90 border border-rose-500/30 p-6 rounded-3xl shadow-xl backdrop-blur-xl">
        <div>
          <div className="flex items-center gap-2 mb-2">
            <span className="px-2.5 py-0.5 rounded-full text-[11px] font-black tracking-wider uppercase bg-rose-500/20 text-rose-300 border border-rose-500/30">
              Contrôle d Accès Basé sur les Rôles
            </span>
            <span className="font-mono text-xs text-amber-400 font-bold bg-slate-950 px-2 py-0.5 rounded border border-slate-800">
              RBAC
            </span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-black text-slate-100 flex items-center gap-3">
            <Users className="w-8 h-8 text-rose-400" />
            Gestion des Utilisateurs & RBAC
          </h1>
          <p className="text-xs sm:text-sm text-slate-400 mt-1">
            Création et administration des comptes utilisateurs, casquettes (rôles) multiples et isolation par tenant.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={fetchUsers}
            className="p-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-xl cursor-pointer"
            title="Actualiser"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={() => setCreateOpen(true)}
            className="px-4 py-2.5 bg-gradient-to-r from-rose-600 to-pink-500 text-white font-black text-xs rounded-xl flex items-center gap-2 shadow-lg shadow-rose-500/25 transition-all cursor-pointer"
          >
            <Plus className="w-4 h-4" /> Créer Utilisateur
          </button>
        </div>
      </div>

      {/* Table Utilisateurs */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl overflow-hidden shadow-xl">
        <div className="p-4 border-b border-slate-800">
          <div className="relative max-w-md">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Rechercher par nom, email, rôle ou tenant..."
              className="w-full pl-9 pr-4 py-2 bg-slate-950 border border-slate-800 rounded-xl text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-rose-500 font-mono"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs font-mono">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 font-sans uppercase text-[11px] tracking-wider bg-slate-950">
                <th className="py-3.5 px-4">Utilisateur</th>
                <th className="py-3.5 px-4">Rôle RBAC</th>
                <th className="py-3.5 px-4">Tenant / Société</th>
                <th className="py-3.5 px-4 text-center">Casquettes</th>
                <th className="py-3.5 px-4">Dernière Connexion</th>
                <th className="py-3.5 px-4 text-center">Actif</th>
                <th className="py-3.5 px-4 text-center">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {loading && (
                <tr><td colSpan={7} className="py-8 text-center text-slate-500">Chargement…</td></tr>
              )}
              {!loading && filtered.length === 0 && (
                <tr><td colSpan={7} className="py-8 text-center text-slate-500">Aucun utilisateur</td></tr>
              )}
              {filtered.map(u => (
                <tr key={u.id} className="hover:bg-slate-800/40 transition-colors">
                  <td className="py-3.5 px-4">
                    <div className="font-sans font-bold text-slate-100 text-sm">{u.fullName}</div>
                    <div className="text-[11px] text-slate-400">{u.email}</div>
                  </td>
                  <td className="py-3.5 px-4">
                    <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${ROLE_COLORS[u.role] || 'bg-slate-800 text-slate-300 border border-slate-700'}`}>
                      {u.role}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 font-sans text-slate-300">{u.tenant}</td>
                  <td className="py-3.5 px-4 text-center">
                    <span className="font-bold text-slate-200">{u.roles.length}</span>
                    <span className="text-[10px] text-slate-500 ml-1">({u.roles.slice(0, 2).join(', ')}{u.roles.length > 2 ? '…' : ''})</span>
                  </td>
                  <td className="py-3.5 px-4 text-slate-400">{u.lastLogin}</td>
                  <td className="py-3.5 px-4 text-center">
                    <button
                      onClick={() => handleToggleActive(u.id)}
                      className="cursor-pointer"
                      title={u.isActive ? 'Désactiver' : 'Activer'}
                    >
                      {u.isActive
                        ? <CheckCircle2 className="w-5 h-5 text-emerald-400 mx-auto" />
                        : <XCircle className="w-5 h-5 text-slate-400 mx-auto" />
                      }
                    </button>
                  </td>
                  <td className="py-3.5 px-4 text-center">
                    <div className="flex items-center justify-center gap-1.5">
                      <button
                        onClick={() => openEdit(u)}
                        className="p-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg cursor-pointer"
                        title="Modifier"
                      >
                        <Edit className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => openRolesModal(u)}
                        className="p-1.5 bg-slate-800 hover:bg-slate-700 text-amber-400 rounded-lg cursor-pointer"
                        title="Casquettes / rôles"
                      >
                        <Key className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Légende des Rôles */}
      <div className="bg-slate-900/80 border border-slate-800 p-5 rounded-2xl">
        <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider mb-3">
          Rôles disponibles
        </h3>
        <div className="flex flex-wrap gap-2">
          {ROLE_OPTIONS.map(role => (
            <span key={role} className={`px-2.5 py-1 rounded-lg text-[11px] font-bold ${ROLE_COLORS[role]}`}>
              {role}
            </span>
          ))}
        </div>
      </div>

      {/* Modal création */}
      {createOpen && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleCreate} className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-lg shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">Créer un utilisateur</h3>
              <button type="button" onClick={() => setCreateOpen(false)} className="text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={labelCls}>Email *
                <input required type="email" value={createForm.email} onChange={e => setCreateForm(f => ({ ...f, email: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={labelCls}>Mot de passe *
                <input required type="password" minLength={8} value={createForm.password} onChange={e => setCreateForm(f => ({ ...f, password: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={labelCls}>Nom complet
                <input value={createForm.full_name} onChange={e => setCreateForm(f => ({ ...f, full_name: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={labelCls}>Téléphone
                <input value={createForm.phone} onChange={e => setCreateForm(f => ({ ...f, phone: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={`${labelCls} sm:col-span-2`}>Rôle initial
                <select value={createForm.role} onChange={e => setCreateForm(f => ({ ...f, role: e.target.value as UserRole }))} className={`${inputCls} mt-1`}>
                  {ROLE_OPTIONS.map(r => <option key={r} value={r}>{r}</option>)}
                </select>
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setCreateOpen(false)} className="px-4 py-2 rounded-xl bg-slate-800 border border-slate-700 text-slate-300 text-sm font-bold">Annuler</button>
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-sm font-bold disabled:opacity-50">
                {saving ? 'Création…' : 'Créer'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal édition */}
      {editUser && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <form onSubmit={handleEdit} className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-lg shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">Modifier {editUser.fullName}</h3>
              <button type="button" onClick={() => setEditUser(null)} className="text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <label className={labelCls}>Nom complet
                <input value={editForm.full_name} onChange={e => setEditForm(f => ({ ...f, full_name: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={labelCls}>Email
                <input type="email" value={editForm.email} onChange={e => setEditForm(f => ({ ...f, email: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={labelCls}>Téléphone
                <input value={editForm.phone} onChange={e => setEditForm(f => ({ ...f, phone: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={labelCls}>Matricule
                <input value={editForm.matricule} onChange={e => setEditForm(f => ({ ...f, matricule: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className={`${labelCls} sm:col-span-2`}>Poste
                <input value={editForm.job_title} onChange={e => setEditForm(f => ({ ...f, job_title: e.target.value }))} className={`${inputCls} mt-1`} />
              </label>
              <label className="flex items-center gap-2 text-xs text-slate-300 sm:col-span-2">
                <input type="checkbox" checked={editForm.is_active} onChange={e => setEditForm(f => ({ ...f, is_active: e.target.checked }))} className="rounded" />
                Compte actif
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditUser(null)} className="px-4 py-2 rounded-xl bg-slate-800 border border-slate-700 text-slate-300 text-sm font-bold">Annuler</button>
              <button type="submit" disabled={saving} className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-sm font-bold disabled:opacity-50">
                {saving ? 'Enregistrement…' : 'Enregistrer'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Modal casquettes / rôles */}
      {rolesUser && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-6 w-full max-w-lg shadow-2xl space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-bold text-white">Casquettes de {rolesUser.fullName}</h3>
              <button type="button" onClick={() => setRolesUser(null)} className="text-slate-400 hover:text-white"><X className="w-5 h-5" /></button>
            </div>
            <p className="text-xs text-slate-400">L'accès effectif résulte du rôle le plus privilégié. Cochez les casquettes à attribuer.</p>
            <div className="max-h-72 overflow-y-auto space-y-1.5 pr-1">
              {allRoles.map(r => (
                <label key={r} className="flex items-center gap-2.5 px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 hover:border-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={selectedRoles.includes(r)}
                    onChange={e => setSelectedRoles(prev => e.target.checked ? [...prev, r] : prev.filter(x => x !== r))}
                    className="rounded"
                  />
                  <span className={`px-2 py-0.5 rounded text-[11px] font-bold ${ROLE_COLORS[r] || 'bg-slate-800 text-slate-300 border border-slate-700'}`}>{r}</span>
                </label>
              ))}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setRolesUser(null)} className="px-4 py-2 rounded-xl bg-slate-800 border border-slate-700 text-slate-300 text-sm font-bold">Annuler</button>
              <button onClick={handleSaveRoles} disabled={saving || selectedRoles.length === 0} className="px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-white text-sm font-bold disabled:opacity-50">
                {saving ? 'Enregistrement…' : 'Enregistrer les casquettes'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
