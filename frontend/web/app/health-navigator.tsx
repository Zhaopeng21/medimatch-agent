'use client';

import { useEffect, useRef, useState, type SyntheticEvent } from 'react';
import { ArrowLeft, HeartPulse, LogOut, RotateCcw, Send, ShieldCheck, TriangleAlert } from 'lucide-react';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Message, MessageContent, MessageHeader } from '@/components/ui/message';
import { Spinner } from '@/components/ui/spinner';
import { Textarea } from '@/components/ui/textarea';
import { ApiError, clearChat, sendChatMessage, type ChatResponse } from '@/lib/api';
import { formatMessage } from '@/lib/chat-format';

type ChatMessage = { id: string; role: 'user' | 'assistant'; content: string };
const welcome: ChatMessage = {
  id: 'welcome',
  role: 'assistant',
  content: 'Kia ora! Please describe your symptoms or tell me what medical assistance you need today.',
};
const statuses = {
  INQUIRING: 'Gathering information',
  MINOR: 'Self-care guidance',
  MODERATE: 'GP consultation advised',
  URGENT: 'Urgent medical attention',
};
const routes: Record<string, string> = {
  SYMPTOM_TRIAGE: 'Symptom triage',
  MEDICINE_INFO: 'Medicine information',
  FIND_GP: 'Local GP search',
  FIND_URGENT_CARE: 'Urgent care search',
  GENERAL_MEDICAL: 'General guidance',
};

export function HealthNavigator({ token, onBack, onLogout, onSessionExpired }: {
  token: string;
  onBack: () => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}) {
  const [messages, setMessages] = useState<ChatMessage[]>([welcome]);
  const [draft, setDraft] = useState('');
  const [result, setResult] = useState<ChatResponse | null>(null);
  const [error, setError] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [isClearing, setIsClearing] = useState(false);
  const [needsNewConversation, setNeedsNewConversation] = useState(false);
  const session = useRef<string | null>(null);
  const activeRequest = useRef<AbortController | null>(null);
  const pendingMessage = useRef<{ id: string; text: string } | null>(null);
  const busy = useRef(false);
  const mounted = useRef(true);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    mounted.current = true;
    const dispose = () => {
      activeRequest.current?.abort();
      const id = session.current;
      session.current = null;
      if (id) void clearChat(token, id).catch(() => {});
    };
    window.addEventListener('pagehide', dispose);
    return () => {
      mounted.current = false;
      window.removeEventListener('pagehide', dispose);
      dispose();
    };
  }, [token]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, isSending]);

  async function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy.current || needsNewConversation) return;
    if (!token) return onSessionExpired();
    busy.current = true;
    setIsSending(true);
    setError('');
    setDraft('');
    const messageId = pendingMessage.current?.text === text
      ? pendingMessage.current.id
      : crypto.randomUUID();
    pendingMessage.current = { id: messageId, text };
    const userMessage: ChatMessage = { id: messageId, role: 'user', content: text };
    setMessages((previous) => [...previous, userMessage]);
    const controller = new AbortController();
    activeRequest.current = controller;
    let timedOut = false;
    const timeout = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 180_000);
    try {
      const response = await sendChatMessage(token, text, session.current, messageId, controller.signal);
      if (!mounted.current || controller.signal.aborted) return;
      session.current = response.session_id;
      pendingMessage.current = null;
      setResult(response);
      setMessages((previous) => [...previous, {
        id: crypto.randomUUID(), role: 'assistant', content: response.assistant_message,
      }]);
    } catch (requestError) {
      if (!mounted.current) return;
      setMessages((previous) => previous.filter((message) => message.id !== userMessage.id));
      setDraft(text);
      if (requestError instanceof ApiError) {
        if (requestError.status === 401 || requestError.status === 403) {
          pendingMessage.current = null;
          onSessionExpired();
          return;
        }
        setError(`${requestError.message}${requestError.requestId ? ` Reference: ${requestError.requestId}` : ''}`);
        if (requestError.status === 404 || (requestError.status === 409 && /cleared|limit/.test(requestError.message))) {
          pendingMessage.current = null;
          setNeedsNewConversation(true);
        }
      } else {
        // A retry reuses messageId, so a server-side completion is not processed twice.
        setError(timedOut
          ? 'The browser stopped waiting. You can retry the same message safely. Do not wait for AI in an emergency.'
          : 'The connection was interrupted. Check that the backend is running, then retry the same message.');
      }
    } finally {
      window.clearTimeout(timeout);
      activeRequest.current = null;
      busy.current = false;
      if (mounted.current) {
        setIsSending(false);
        input.current?.focus();
      }
    }
  }

  async function reset() {
    if (busy.current) return;
    busy.current = true;
    setIsClearing(true);
    setError('');
    try {
      if (session.current) await clearChat(token, session.current);
    } catch (requestError) {
      if (!mounted.current) return;
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        onSessionExpired();
        return;
      }
      if (!(requestError instanceof ApiError && requestError.status === 404)) {
        setError('Cleared on this page. Server deletion could not be confirmed; its temporary copy expires after 30 minutes of inactivity.');
      }
    } finally {
      session.current = null;
      pendingMessage.current = null;
      busy.current = false;
      if (mounted.current) {
        setMessages([welcome]);
        setDraft('');
        setResult(null);
        setNeedsNewConversation(false);
        setIsClearing(false);
        input.current?.focus();
      }
    }
  }

  const context = result?.patient_context;
  const urgent = result?.triage_status === 'URGENT';

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><HeartPulse className="size-5" /></span>
            <div><h1 className="font-semibold">MediMatch health navigator</h1><p className="text-xs text-muted-foreground">The same AI engine, now connected to your account</p></div>
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onBack}><ArrowLeft /> Account</Button>
            <Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-5 py-6 sm:px-8">
        <Alert className="mb-5 border-amber-200 bg-amber-50 text-amber-950">
          <TriangleAlert />
          <AlertTitle>Health guidance, not a diagnosis</AlertTitle>
          <AlertDescription className="text-amber-900">For a medical emergency in New Zealand, call 111. Do not wait for an AI reply.</AlertDescription>
        </Alert>
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_300px]">
          <Card className="min-w-0 gap-0 overflow-hidden py-0">
            <CardHeader className="flex flex-row items-center justify-between gap-3 border-b py-4">
              <CardTitle className="text-base">Your conversation</CardTitle>
              <Button variant="outline" onClick={reset} disabled={isSending || isClearing}>
                <RotateCcw /> {isClearing ? 'Clearing…' : 'New conversation'}
              </Button>
            </CardHeader>
            <CardContent className="p-0">
              <div role="log" aria-label="Health conversation" aria-live="polite" aria-relevant="additions text" aria-busy={isSending} className="h-[46vh] min-h-72 space-y-5 overflow-y-auto overscroll-contain px-4 py-5 sm:h-[50vh] sm:px-6">
                {messages.map((message) => (
                  <Message key={message.id} align={message.role === 'user' ? 'end' : 'start'}>
                    <MessageContent className={message.role === 'user' ? 'max-w-[90%]' : ''}>
                      <MessageHeader>{message.role === 'user' ? 'You' : 'MediMatch AI'}</MessageHeader>
                      <div className={`whitespace-pre-wrap break-words rounded-2xl px-4 py-3 text-sm leading-7 ${message.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-muted/70'}`}>
                        {message.role === 'user' ? message.content : formatMessage(message.content).map((part, index) => (
                          part.kind === 'link'
                            ? <a key={index} href={part.href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="break-all font-medium text-primary underline underline-offset-4">{part.text}</a>
                            : part.kind === 'bold' ? <strong key={index}>{part.text}</strong> : <span key={index}>{part.text}</span>
                        ))}
                      </div>
                    </MessageContent>
                  </Message>
                ))}
                {isSending && <output className="flex items-center gap-2 px-3 text-sm text-muted-foreground"><Spinner /> Reviewing your message… The first reply may take longer.</output>}
                <div ref={bottom} />
              </div>
              <form onSubmit={send} className="space-y-3 border-t p-4 sm:p-5">
                {error && <Alert variant="destructive"><AlertTitle>We couldn’t complete that request</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}
                <label htmlFor="health-message" className="block text-sm font-medium">Your message</label>
                <Textarea ref={input} id="health-message" value={draft} onChange={(event) => setDraft(event.target.value)}
                  placeholder="Describe your symptoms, ask about a medicine, or find a GP…"
                  maxLength={4000} rows={3} disabled={isSending || isClearing || needsNewConversation}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                      event.preventDefault();
                      event.currentTarget.form?.requestSubmit();
                    }
                  }} />
                <div className="flex items-center justify-between gap-3">
                  <p className="text-xs text-muted-foreground">Enter to send · Shift + Enter for a new line<br />{draft.length}/4000 characters</p>
                  <Button type="submit" size="lg" disabled={!draft.trim() || isSending || isClearing || needsNewConversation}>{isSending ? <Spinner /> : <Send />} {isSending ? 'Sending…' : 'Send message'}</Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <aside className="space-y-5">
            <Card>
              <CardHeader><CardTitle className="text-base">Live triage state</CardTitle></CardHeader>
              <CardContent className="space-y-4">
                <Badge className={urgent ? 'bg-destructive text-white' : 'bg-primary/10 text-primary'}>{result?.triage_status ? statuses[result.triage_status] : 'Ready to listen'}</Badge>
                {urgent && <p role="alert" className="text-sm font-semibold text-destructive">Seek urgent medical help. Call 111 if life-threatening.</p>}
                <p className="text-xs text-muted-foreground">AI-generated guidance; this is not a clinical assessment.</p>
                {result?.tool_intent && <p className="text-sm">{routes[result.tool_intent] || result.tool_intent}</p>}
                <dl className="space-y-3 text-sm">
                  {[
                    ['Main symptom', context?.primary_symptom],
                    ['Duration', context?.duration],
                    ['Severity', context?.severity],
                    ['Location', context?.location],
                  ].map(([label, value]) => <div key={label}><dt className="text-xs text-muted-foreground">{label}</dt><dd className="mt-1 break-words">{value || 'Not yet provided'}</dd></div>)}
                  {!!context?.red_flags.length && <div><dt className="text-xs text-destructive">Reported red flags</dt><dd className="mt-1 break-words">{context.red_flags.join(', ')}</dd></div>}
                </dl>
              </CardContent>
            </Card>
            <Card className="border-primary/15 bg-primary/5">
              <CardHeader><CardTitle className="flex items-center gap-2 text-base"><ShieldCheck className="size-4" /> Temporary by design</CardTitle></CardHeader>
              <CardContent className="space-y-3 text-xs leading-5 text-muted-foreground">
                <p>Messages and symptom context stay in this page and temporary Redis/server memory, not our PostgreSQL database or browser storage.</p>
                <p>New conversation clears the current chat. Leaving or refreshing starts fresh; we attempt to clear temporary server state too. Unused sessions expire automatically after 30 minutes.</p>
                <p>Messages are sent to our AI provider (Groq) to generate replies. Location searches use Google Maps. Avoid names, contact details or other identifying information.</p>
                <p>Each conversation supports up to 20 messages from you. Keep this page open for follow-up questions.</p>
              </CardContent>
            </Card>
          </aside>
        </div>
      </div>
    </main>
  );
}
