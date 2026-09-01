'use client';

import { useEffect, useState, type SyntheticEvent } from 'react';
import { ArrowLeft, HeartPulse, LogOut, MessageSquareText, Pencil, Send, ShieldAlert, Trash2, X } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field';
import { Spinner } from '@/components/ui/spinner';
import { Textarea } from '@/components/ui/textarea';
import { ApiError, deleteUserFeedback, getOwnFeedback, submitUserFeedback, updateUserFeedback, type FeedbackCategory, type UserFeedback } from '@/lib/api';

const categoryLabels: Record<FeedbackCategory, string> = {
  general: 'General experience',
  medicine_data: 'Medicine catalogue data',
  ai_response: 'AI response quality',
  map_result: 'Care-location result',
  technical: 'Technical problem',
};

const statusLabels: Record<UserFeedback['status'], string> = {
  pending: 'Pending review',
  in_progress: 'In progress',
  resolved: 'Resolved',
};

export function FeedbackCenter({ token, onBack, onLogout, onSessionExpired }: {
  token: string;
  onBack: () => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}) {
  const [category, setCategory] = useState<FeedbackCategory>('general');
  const [message, setMessage] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [items, setItems] = useState<UserFeedback[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    getOwnFeedback(token, controller.signal)
      .then((response) => setItems(response.items))
      .catch((requestError) => {
        if (controller.signal.aborted) return;
        if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
          onSessionExpired();
          return;
        }
        setError(requestError instanceof Error ? requestError.message : 'Your feedback could not be loaded.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [onSessionExpired, token]);

  function handleError(requestError: unknown, fallback: string) {
    if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
      onSessionExpired();
      return;
    }
    setError(requestError instanceof Error ? requestError.message : fallback);
  }

  async function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusyAction('submit');
    setError('');
    setNotice('');
    try {
      if (editingId) {
        const updated = await updateUserFeedback(token, editingId, category, message.trim());
        setItems((current) => current.map((item) => item.id === updated.id ? updated : item));
        setNotice('Your pending feedback has been updated.');
      } else {
        const created = await submitUserFeedback(token, category, message.trim());
        setItems((current) => [created, ...current]);
        setNotice('Thank you. Your feedback has been submitted for review.');
      }
      setMessage('');
      setCategory('general');
      setEditingId(null);
    } catch (requestError) {
      handleError(requestError, 'Your feedback could not be submitted.');
    } finally {
      setBusyAction(null);
    }
  }

  function startEditing(item: UserFeedback) {
    setEditingId(item.id);
    setCategory(item.category);
    setMessage(item.message);
    setError('');
    setNotice('Editing a pending submission. Save it before an administrator begins review.');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function cancelEditing() {
    setEditingId(null);
    setCategory('general');
    setMessage('');
    setError('');
    setNotice('');
  }

  async function remove(item: UserFeedback) {
    setBusyAction(item.id);
    setError('');
    setNotice('');
    try {
      await deleteUserFeedback(token, item.id);
      setItems((current) => current.filter((feedback) => feedback.id !== item.id));
      setNotice('Feedback removed from your account.');
    } catch (requestError) {
      handleError(requestError, 'The feedback could not be removed.');
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3"><span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><HeartPulse className="size-5" /></span><div><h1 className="font-semibold">Feedback centre</h1><p className="text-xs text-muted-foreground">Submit and track product feedback</p></div></div>
          <div className="flex gap-2"><Button variant="ghost" onClick={onBack}><ArrowLeft /> Account</Button><Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button></div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-5 py-8 sm:px-8 sm:py-10">
        <Badge className="mb-4 bg-primary/10 text-primary"><MessageSquareText /> Feedback CRUD</Badge>
        <h2 className="text-3xl font-semibold tracking-[-0.03em]">Help improve MediMatch</h2>
        <p className="mt-3 max-w-3xl leading-7 text-muted-foreground">You can submit feedback, view its processing status, and remove it from your account.</p>

        <Alert className="mt-6 border-amber-500/25 bg-amber-500/5"><ShieldAlert /><AlertTitle>Keep feedback non-clinical</AlertTitle><AlertDescription>Do not include symptoms, diagnoses, medication histories, raw AI conversations, names, addresses, or other sensitive personal information.</AlertDescription></Alert>
        {notice && <Alert className="mt-5 border-primary/15 bg-primary/5"><AlertTitle>Done</AlertTitle><AlertDescription>{notice}</AlertDescription></Alert>}
        {error && <Alert variant="destructive" className="mt-5"><AlertTitle>Couldn’t complete that request</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}

        <div className="mt-7 grid gap-6 lg:grid-cols-[0.85fr_1.15fr]">
          <Card>
            <CardHeader><CardTitle className="text-lg">{editingId ? 'Edit pending feedback' : 'New feedback'}</CardTitle></CardHeader>
            <CardContent>
              <form onSubmit={submit}>
                <FieldGroup>
                  <Field><FieldLabel htmlFor="feedback-category">Category</FieldLabel><select id="feedback-category" value={category} onChange={(event) => setCategory(event.target.value as FeedbackCategory)} className="h-9 w-full rounded-md border border-input bg-transparent px-3 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50">{Object.entries(categoryLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></Field>
                  <Field><FieldLabel htmlFor="feedback-message">Message</FieldLabel><Textarea id="feedback-message" value={message} onChange={(event) => setMessage(event.target.value)} minLength={10} maxLength={2000} rows={8} placeholder="Describe a product issue or improvement idea without medical details…" required /><FieldDescription>{message.length}/2000 characters. Minimum 10.</FieldDescription></Field>
                  <div className="flex flex-wrap gap-2">
                    <Button type="submit" disabled={message.trim().length < 10 || Boolean(busyAction)}>{busyAction === 'submit' ? <Spinner /> : <Send />} {editingId ? 'Save changes' : 'Submit feedback'}</Button>
                    {editingId && <Button type="button" variant="outline" onClick={cancelEditing} disabled={Boolean(busyAction)}><X /> Cancel</Button>}
                  </div>
                </FieldGroup>
              </form>
            </CardContent>
          </Card>

          <div>
            <h3 className="mb-4 text-lg font-semibold">My submissions</h3>
            {isLoading && <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground"><Spinner /> Loading feedback…</div>}
            {!isLoading && items.length === 0 && <Card><CardContent className="py-12 text-center text-muted-foreground">You haven’t submitted any feedback yet.</CardContent></Card>}
            <div className="space-y-4">{items.map((item) => <Card key={item.id}>
              <CardHeader className="pb-3"><div className="flex items-start justify-between gap-3"><div><CardTitle className="text-base">{categoryLabels[item.category]}</CardTitle><p className="mt-2 text-xs text-muted-foreground">{new Intl.DateTimeFormat('en-NZ', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.created_at))}</p></div><Badge variant={item.status === 'resolved' ? 'default' : 'outline'}>{statusLabels[item.status]}</Badge></div></CardHeader>
              <CardContent><p className="whitespace-pre-wrap text-sm leading-6">{item.message}</p>{item.admin_response && <div className="mt-4 rounded-lg border border-primary/10 bg-primary/5 p-4"><p className="text-xs font-medium uppercase tracking-[0.08em] text-primary">MediMatch response</p><p className="mt-2 whitespace-pre-wrap text-sm leading-6">{item.admin_response}</p>{item.resolved_at && <p className="mt-2 text-xs text-muted-foreground">Resolved {new Intl.DateTimeFormat('en-NZ', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.resolved_at))}</p>}</div>}<div className="mt-4 flex flex-wrap gap-2">{item.status === 'pending' && <Button size="sm" variant="outline" onClick={() => startEditing(item)} disabled={Boolean(busyAction)}><Pencil /> Edit</Button>}<Button size="sm" variant="outline" onClick={() => remove(item)} disabled={busyAction === item.id}>{busyAction === item.id ? <Spinner /> : <Trash2 />} Delete</Button></div></CardContent>
            </Card>)}</div>
          </div>
        </div>
      </div>
    </main>
  );
}
