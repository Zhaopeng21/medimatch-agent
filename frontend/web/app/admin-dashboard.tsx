'use client';

import { useEffect, useState, type SyntheticEvent } from 'react';
import { Activity, ArrowLeft, HeartPulse, LockKeyhole, LogOut, RefreshCw, Search, ShieldCheck, UsersRound } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { AdminFeedbackManagement } from '@/app/admin-feedback-management';
import {
  ApiError,
  getAdminAuditLogs,
  getAdminDashboard,
  getAdminUsers,
  updateAdminUserStatus,
  type AdminAuditLog,
  type AdminDashboardSummary,
  type User,
} from '@/lib/api';

export function AdminDashboard({ token, currentUser, onBack, onLogout, onSessionExpired }: {
  token: string;
  currentUser: User;
  onBack: () => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}) {
  const [summary, setSummary] = useState<AdminDashboardSummary | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [logs, setLogs] = useState<AdminAuditLog[]>([]);
  const [query, setQuery] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [updatingUserId, setUpdatingUserId] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      getAdminDashboard(token, controller.signal),
      getAdminUsers(token, submittedQuery, controller.signal),
      getAdminAuditLogs(token, controller.signal),
    ])
      .then(([nextSummary, nextUsers, nextLogs]) => {
        setSummary(nextSummary);
        setUsers(nextUsers.items);
        setLogs(nextLogs);
      })
      .catch((requestError) => {
        if (controller.signal.aborted) return;
        if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
          onSessionExpired();
          return;
        }
        setError(requestError instanceof Error ? requestError.message : 'The admin dashboard could not be loaded.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [onSessionExpired, reloadKey, submittedQuery, token]);

  function search(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextQuery = query.trim();
    if (nextQuery === submittedQuery) return;
    setError('');
    setIsLoading(true);
    setSubmittedQuery(nextQuery);
  }

  function reload() {
    setError('');
    setIsLoading(true);
    setReloadKey((value) => value + 1);
  }

  async function changeUserStatus(user: User) {
    if (user.id === currentUser.id || updatingUserId) return;
    setUpdatingUserId(user.id);
    setError('');
    try {
      await updateAdminUserStatus(token, user.id, !user.is_active);
      reload();
    } catch (requestError) {
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        onSessionExpired();
        return;
      }
      setError(requestError instanceof Error ? requestError.message : 'The account status could not be changed.');
    } finally {
      setUpdatingUserId(null);
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><HeartPulse className="size-5" /></span>
            <div><h1 className="font-semibold">MediMatch administration</h1><p className="text-xs text-muted-foreground">Ordinary account operations only</p></div>
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onBack}><ArrowLeft /> Account</Button>
            <Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-7xl px-5 py-8 sm:px-8 sm:py-10">
        <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
          <div>
            <Badge className="mb-4 bg-primary/10 text-primary"><ShieldCheck /> Administrator</Badge>
            <h2 className="text-3xl font-semibold tracking-[-0.03em]">Back-office overview</h2>
            <p className="mt-3 text-muted-foreground">Manage accounts and review privileged actions. Medical chats remain outside the database.</p>
          </div>
          <Button variant="outline" onClick={reload} disabled={isLoading}><RefreshCw /> Refresh</Button>
        </div>

        <Alert className="mb-6 border-primary/15 bg-primary/5">
          <LockKeyhole />
          <AlertTitle>AI knowledge management is frozen</AlertTitle>
          <AlertDescription>The NZ catalogue and FAISS index are read-only in this admin version. Administrators cannot add, edit, import, or delete RAG medicines.</AlertDescription>
        </Alert>
        {error && <Alert variant="destructive" className="mb-6"><AlertTitle>Admin action failed</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}

        {isLoading && !summary ? <div className="flex items-center gap-2 py-12 text-sm text-muted-foreground"><Spinner /> Loading admin data…</div> : summary && (
          <div className="mb-8 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Metric label="Total users" value={summary.total_users} icon={<UsersRound />} />
            <Metric label="Active users" value={summary.active_users} icon={<Activity />} />
            <Metric label="Inactive users" value={summary.inactive_users} icon={<Activity />} />
            <Metric label="Administrators" value={summary.admin_users} icon={<ShieldCheck />} />
            <Metric label="Read-only medicines" value={summary.published_medicine_records} icon={<LockKeyhole />} />
            <Metric label="Pending feedback" value={summary.pending_feedback} icon={<Activity />} />
            <Metric label="Feedback in progress" value={summary.in_progress_feedback} icon={<Activity />} />
            <Metric label="Resolved feedback" value={summary.resolved_feedback} icon={<ShieldCheck />} />
          </div>
        )}

        <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <Card>
            <CardHeader className="gap-4">
              <CardTitle className="text-lg">User accounts</CardTitle>
              <form onSubmit={search} className="flex gap-3">
                <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search email or display name" maxLength={100} />
                <Button type="submit" disabled={isLoading}><Search /> Search</Button>
                {submittedQuery && <Button type="button" variant="outline" onClick={() => { setQuery(''); setError(''); setIsLoading(true); setSubmittedQuery(''); }}>Clear</Button>}
              </form>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[680px] text-left text-sm">
                  <thead className="border-b text-xs uppercase tracking-[0.06em] text-muted-foreground"><tr><th className="py-3 pr-4">Account</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Joined</th><th className="py-3 pl-4 text-right">Action</th></tr></thead>
                  <tbody>
                    {users.map((user) => (
                      <tr key={user.id} className="border-b last:border-0">
                        <td className="py-4 pr-4"><p className="font-medium">{user.display_name || 'No display name'}</p><p className="mt-1 text-xs text-muted-foreground">{user.email}</p></td>
                        <td className="px-4 py-4"><Badge variant="outline">{user.role}</Badge></td>
                        <td className="px-4 py-4"><Badge className={user.is_active ? 'bg-primary/10 text-primary' : 'bg-muted text-muted-foreground'}>{user.is_active ? 'Active' : 'Inactive'}</Badge></td>
                        <td className="px-4 py-4 text-muted-foreground">{new Intl.DateTimeFormat('en-NZ', { dateStyle: 'medium' }).format(new Date(user.created_at))}</td>
                        <td className="py-4 pl-4 text-right"><Button variant="outline" size="sm" disabled={user.id === currentUser.id || Boolean(updatingUserId)} onClick={() => changeUserStatus(user)}>{updatingUserId === user.id ? <Spinner /> : null}{user.id === currentUser.id ? 'Current admin' : user.is_active ? 'Deactivate' : 'Reactivate'}</Button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {!users.length && !isLoading && <p className="py-10 text-center text-sm text-muted-foreground">No accounts matched this search.</p>}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="text-lg">Recent admin actions</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              {logs.map((log) => (
                <div key={log.id} className="border-b pb-4 last:border-0 last:pb-0">
                  <p className="font-medium">{auditLabel(log.action)}</p>
                  <p className="mt-1 break-all text-xs text-muted-foreground">{typeof log.details.target_email === 'string' ? log.details.target_email : typeof log.details.feedback_id === 'string' ? `Feedback ${log.details.feedback_id}` : log.target_user_id}</p>
                  <p className="mt-2 text-xs text-muted-foreground">{new Intl.DateTimeFormat('en-NZ', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(log.created_at))}</p>
                </div>
              ))}
              {!logs.length && <p className="text-sm text-muted-foreground">No privileged account changes have been made.</p>}
            </CardContent>
          </Card>
        </div>

        <AdminFeedbackManagement token={token} onSessionExpired={onSessionExpired} onChanged={reload} />
      </div>
    </main>
  );
}

function auditLabel(action: string): string {
  if (action === 'user.deactivated') return 'User deactivated';
  if (action === 'user.activated') return 'User reactivated';
  if (action === 'feedback.status_changed') return 'Feedback status changed';
  if (action === 'feedback.response_updated') return 'Feedback response updated';
  return action;
}

function Metric({ label, value, icon }: { label: string; value: number; icon: React.ReactNode }) {
  return <Card><CardContent className="flex items-center justify-between gap-4 py-5"><div><p className="text-xs text-muted-foreground">{label}</p><p className="mt-2 text-2xl font-semibold">{value}</p></div><span className="text-primary [&_svg]:size-5">{icon}</span></CardContent></Card>;
}
