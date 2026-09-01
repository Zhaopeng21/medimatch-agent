'use client';

import { useEffect, useState, type SyntheticEvent } from 'react';
import { CheckCircle2, ChevronLeft, ChevronRight, MessageSquareText, Pencil, Save, Search, Trash2, X } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { Textarea } from '@/components/ui/textarea';
import {
  ApiError,
  deleteAdminFeedback,
  getAdminFeedback,
  updateAdminFeedback,
  type AdminFeedback,
  type FeedbackCategory,
  type FeedbackStatus,
} from '@/lib/api';

const PAGE_SIZE = 10;

const categoryLabels: Record<FeedbackCategory, string> = {
  general: 'General experience',
  medicine_data: 'Medicine catalogue',
  ai_response: 'AI response',
  map_result: 'Care-location result',
  technical: 'Technical problem',
};

const statusLabels: Record<FeedbackStatus, string> = {
  pending: 'Pending',
  in_progress: 'In progress',
  resolved: 'Resolved',
};

function allowedStatuses(status: FeedbackStatus): FeedbackStatus[] {
  if (status === 'pending') return ['pending', 'in_progress'];
  if (status === 'in_progress') return ['in_progress', 'pending', 'resolved'];
  return ['resolved', 'in_progress'];
}

function suggestedStatus(status: FeedbackStatus): FeedbackStatus {
  if (status === 'pending') return 'in_progress';
  if (status === 'in_progress') return 'resolved';
  return 'in_progress';
}

export function AdminFeedbackManagement({ token, onSessionExpired, onChanged }: {
  token: string;
  onSessionExpired: () => void;
  onChanged: () => void;
}) {
  const [query, setQuery] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<FeedbackStatus | ''>('');
  const [categoryFilter, setCategoryFilter] = useState<FeedbackCategory | ''>('');
  const [offset, setOffset] = useState(0);
  const [items, setItems] = useState<AdminFeedback[]>([]);
  const [total, setTotal] = useState(0);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [nextStatus, setNextStatus] = useState<FeedbackStatus>('in_progress');
  const [response, setResponse] = useState('');
  const [removalReason, setRemovalReason] = useState('');
  const [reloadKey, setReloadKey] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    getAdminFeedback(token, {
      query: submittedQuery,
      status: statusFilter,
      category: categoryFilter,
      offset,
      limit: PAGE_SIZE,
    }, controller.signal)
      .then((result) => {
        setItems(result.items);
        setTotal(result.total);
      })
      .catch((requestError) => {
        if (controller.signal.aborted) return;
        if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
          onSessionExpired();
          return;
        }
        setError(requestError instanceof Error ? requestError.message : 'Feedback could not be loaded.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [categoryFilter, offset, onSessionExpired, reloadKey, statusFilter, submittedQuery, token]);

  function search(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setOffset(0);
    setError('');
    setIsLoading(true);
    setSubmittedQuery(query.trim());
  }

  function startHandling(item: AdminFeedback) {
    setEditingId(item.id);
    setNextStatus(suggestedStatus(item.status));
    setResponse(item.admin_response || '');
    setRemovalReason('');
    setError('');
    setNotice('');
  }

  function cancelHandling() {
    setEditingId(null);
    setResponse('');
    setRemovalReason('');
    setError('');
  }

  async function save(item: AdminFeedback) {
    const normalizedResponse = response.trim() || null;
    if (nextStatus === 'resolved' && (!normalizedResponse || normalizedResponse.length < 10)) {
      setError('Write a user-visible response of at least 10 characters before resolving feedback.');
      return;
    }
    setIsSaving(true);
    setError('');
    setNotice('');
    try {
      await updateAdminFeedback(token, item.id, nextStatus, normalizedResponse);
      setEditingId(null);
      setResponse('');
      setNotice('Feedback handling status and response were saved.');
      setIsLoading(true);
      setReloadKey((value) => value + 1);
      onChanged();
    } catch (requestError) {
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        onSessionExpired();
        return;
      }
      setError(requestError instanceof Error ? requestError.message : 'Feedback could not be updated.');
    } finally {
      setIsSaving(false);
    }
  }

  async function remove(item: AdminFeedback) {
    const reason = removalReason.trim();
    if (reason.length < 10) {
      setError('Write a moderation reason of at least 10 characters before removing feedback.');
      return;
    }
    if (!window.confirm('Remove this spam or invalid feedback? The audit reason will be retained.')) return;
    setIsSaving(true);
    setError('');
    setNotice('');
    try {
      await deleteAdminFeedback(token, item.id, reason);
      setEditingId(null);
      setResponse('');
      setRemovalReason('');
      setNotice('Invalid feedback was removed and the moderation action was audited.');
      setIsLoading(true);
      setReloadKey((value) => value + 1);
      onChanged();
    } catch (requestError) {
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        onSessionExpired();
        return;
      }
      setError(requestError instanceof Error ? requestError.message : 'Feedback could not be removed.');
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="mt-8">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div><Badge className="mb-3 bg-primary/10 text-primary"><MessageSquareText /> Feedback operations</Badge><h3 className="text-2xl font-semibold tracking-[-0.02em]">User feedback queue</h3><p className="mt-2 text-sm text-muted-foreground">Users submit product feedback; administrators triage, respond, and resolve it.</p></div>
        <p className="text-sm text-muted-foreground">{total} matching record{total === 1 ? '' : 's'}</p>
      </div>

      <Card>
        <CardHeader>
          <form onSubmit={search} className="grid gap-3 lg:grid-cols-[minmax(220px,1fr)_190px_210px_auto]">
            <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search message, email or name" maxLength={100} />
            <select aria-label="Filter feedback status" value={statusFilter} onChange={(event) => { setStatusFilter(event.target.value as FeedbackStatus | ''); setOffset(0); setIsLoading(true); }} className="h-9 rounded-md border border-input bg-background px-3 text-sm">
              <option value="">All statuses</option>
              {Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <select aria-label="Filter feedback category" value={categoryFilter} onChange={(event) => { setCategoryFilter(event.target.value as FeedbackCategory | ''); setOffset(0); setIsLoading(true); }} className="h-9 rounded-md border border-input bg-background px-3 text-sm">
              <option value="">All categories</option>
              {Object.entries(categoryLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <Button type="submit"><Search /> Search</Button>
          </form>
        </CardHeader>
        <CardContent>
          {notice && <Alert className="mb-5 border-primary/15 bg-primary/5"><CheckCircle2 /><AlertTitle>Feedback updated</AlertTitle><AlertDescription>{notice}</AlertDescription></Alert>}
          {error && <Alert variant="destructive" className="mb-5"><AlertTitle>Feedback action failed</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}
          {isLoading ? <div className="flex items-center gap-2 py-12 text-sm text-muted-foreground"><Spinner /> Loading feedback queue…</div> : items.length === 0 ? <p className="py-12 text-center text-sm text-muted-foreground">No feedback matched these filters.</p> : (
            <div className="space-y-4">{items.map((item) => <div key={item.id} className="rounded-xl border p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div><div className="flex flex-wrap items-center gap-2"><Badge variant="outline">{categoryLabels[item.category]}</Badge><Badge className={item.status === 'resolved' ? 'bg-primary/10 text-primary' : 'bg-muted text-muted-foreground'}>{statusLabels[item.status]}</Badge></div><p className="mt-3 font-medium">{item.submitter.display_name || item.submitter.email}</p><p className="mt-1 text-xs text-muted-foreground">{item.submitter.email} · {new Intl.DateTimeFormat('en-NZ', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.created_at))}</p></div>
                <Button size="sm" variant="outline" onClick={() => startHandling(item)} disabled={Boolean(editingId) && editingId !== item.id}><Pencil /> Handle</Button>
              </div>
              <p className="mt-4 whitespace-pre-wrap text-sm leading-6">{item.message}</p>
              {item.admin_response && editingId !== item.id && <div className="mt-4 rounded-lg bg-muted/60 p-4"><p className="text-xs font-medium uppercase tracking-[0.08em] text-muted-foreground">Administrator response</p><p className="mt-2 whitespace-pre-wrap text-sm leading-6">{item.admin_response}</p></div>}

              {editingId === item.id && <div className="mt-5 space-y-4 border-t pt-5">
                <div><label htmlFor={`status-${item.id}`} className="mb-2 block text-sm font-medium">Next status</label><select id={`status-${item.id}`} value={nextStatus} onChange={(event) => setNextStatus(event.target.value as FeedbackStatus)} className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm">{allowedStatuses(item.status).map((value) => <option key={value} value={value}>{statusLabels[value]}</option>)}</select></div>
                <div><label htmlFor={`response-${item.id}`} className="mb-2 block text-sm font-medium">User-visible response</label><Textarea id={`response-${item.id}`} value={response} onChange={(event) => setResponse(event.target.value)} rows={5} maxLength={2000} placeholder="Explain what was investigated or changed. Required when resolving." /><p className="mt-2 text-xs text-muted-foreground">{response.length}/2000 characters. Do not copy medical chats or symptoms into the response.</p></div>
                <div className="flex gap-2"><Button onClick={() => save(item)} disabled={isSaving}>{isSaving ? <Spinner /> : <Save />} Save handling</Button><Button variant="outline" onClick={cancelHandling} disabled={isSaving}><X /> Cancel</Button></div>
                <div className="border-t pt-4"><label htmlFor={`remove-${item.id}`} className="mb-2 block text-sm font-medium text-destructive">Spam or invalid feedback</label><Textarea id={`remove-${item.id}`} value={removalReason} onChange={(event) => setRemovalReason(event.target.value)} rows={2} minLength={10} maxLength={500} placeholder="Required moderation reason (not visible as a user response)…" /><Button className="mt-3" variant="destructive" size="sm" onClick={() => remove(item)} disabled={isSaving || removalReason.trim().length < 10}><Trash2 /> Remove and audit</Button></div>
              </div>}
            </div>)}</div>
          )}

          <div className="mt-6 flex items-center justify-between border-t pt-4">
            <Button variant="outline" size="sm" disabled={offset === 0 || isLoading} onClick={() => { setOffset(Math.max(0, offset - PAGE_SIZE)); setIsLoading(true); }}><ChevronLeft /> Previous</Button>
            <p className="text-xs text-muted-foreground">{total ? `${offset + 1}–${Math.min(offset + PAGE_SIZE, total)} of ${total}` : '0 records'}</p>
            <Button variant="outline" size="sm" disabled={offset + PAGE_SIZE >= total || isLoading} onClick={() => { setOffset(offset + PAGE_SIZE); setIsLoading(true); }}>Next <ChevronRight /></Button>
          </div>
        </CardContent>
      </Card>
    </section>
  );
}
