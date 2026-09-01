'use client';

import { useEffect, useState, type SyntheticEvent } from 'react';
import { ArrowLeft, ExternalLink, Heart, HeartPulse, LogOut, Search, Trash2 } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { ApiError, deleteFavourite, getFavourites, type Favourite } from '@/lib/api';

export function FavouritesPage({ token, onBack, onLogout, onSessionExpired }: {
  token: string;
  onBack: () => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}) {
  const [query, setQuery] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [items, setItems] = useState<Favourite[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    getFavourites(token, submittedQuery, controller.signal)
      .then((response) => setItems(response.items))
      .catch((requestError) => {
        if (controller.signal.aborted) return;
        if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
          onSessionExpired();
          return;
        }
        setError(requestError instanceof Error ? requestError.message : 'Your favourites could not be loaded.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoading(false);
      });
    return () => controller.abort();
  }, [onSessionExpired, submittedQuery, token]);

  function search(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextQuery = query.trim();
    if (nextQuery === submittedQuery) return;
    setError('');
    setIsLoading(true);
    setSubmittedQuery(nextQuery);
  }

  async function removeFavourite(item: Favourite) {
    setDeletingId(item.id);
    setError('');
    try {
      await deleteFavourite(token, item.id);
      setItems((current) => current.filter((favourite) => favourite.id !== item.id));
    } catch (requestError) {
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        onSessionExpired();
        return;
      }
      setError(requestError instanceof Error ? requestError.message : 'The favourite could not be removed.');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><HeartPulse className="size-5" /></span>
            <div><h1 className="font-semibold">My favourites</h1><p className="text-xs text-muted-foreground">Your saved NZ medicine catalogue records</p></div>
          </div>
          <div className="flex gap-2"><Button variant="ghost" onClick={onBack}><ArrowLeft /> Account</Button><Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button></div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-5 py-8 sm:px-8 sm:py-10">
        <Badge className="mb-4 bg-primary/10 text-primary"><Heart /> Personal collection</Badge>
        <h2 className="text-3xl font-semibold tracking-[-0.03em]">Saved medicine information</h2>
        <p className="mt-3 max-w-3xl leading-7 text-muted-foreground">Favourites are ordinary account data stored in PostgreSQL. Saving a catalogue record does not mean it is suitable for you and does not save symptoms or medical conversations.</p>

        <form onSubmit={search} className="my-7 flex max-w-2xl gap-3">
          <Input aria-label="Search favourites" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search saved ingredients or products…" maxLength={100} />
          <Button type="submit" disabled={isLoading}><Search /> Search</Button>
          {submittedQuery && <Button type="button" variant="outline" onClick={() => { setQuery(''); setSubmittedQuery(''); setIsLoading(true); }}>Clear</Button>}
        </form>

        {error && <Alert variant="destructive" className="mb-6"><AlertTitle>Couldn’t complete that request</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}
        {isLoading && <div className="flex items-center gap-2 py-12 text-sm text-muted-foreground"><Spinner /> Loading favourites…</div>}
        {!isLoading && !error && items.length === 0 && <Card><CardContent className="py-12 text-center text-muted-foreground">{submittedQuery ? `No favourites matched “${submittedQuery}”.` : 'No favourites yet. Open the NZ medicine library and save a record.'}</CardContent></Card>}

        {!isLoading && items.length > 0 && <div className="grid gap-5 md:grid-cols-2">
          {items.map((item) => <Card key={item.id} className="border-primary/10 shadow-sm">
            <CardHeader>
              <div className="flex items-start justify-between gap-3">
                <div><CardTitle className="text-xl">{item.medicine.active_ingredient}</CardTitle><p className="mt-2 text-xs text-muted-foreground">Saved {new Intl.DateTimeFormat('en-NZ', { dateStyle: 'medium' }).format(new Date(item.created_at))}</p></div>
                <Badge variant="outline">{item.medicine.nz_classification}</Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              <div><p className="mb-2 text-xs font-medium uppercase tracking-[0.08em] text-muted-foreground">Product examples</p><p className="leading-6">{item.medicine.product_examples.join(', ') || 'Not recorded in this snapshot.'}</p></div>
              <div className="flex flex-wrap gap-3">
                {item.medicine.source_urls.map((url) => <a key={url} href={url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="inline-flex items-center gap-1 font-medium text-primary underline underline-offset-4">{url.includes('pharmac') ? 'PHARMAC' : 'Medsafe'} <ExternalLink className="size-3" /></a>)}
              </div>
              <Button variant="outline" onClick={() => removeFavourite(item)} disabled={deletingId === item.id}>{deletingId === item.id ? <Spinner /> : <Trash2 />} Remove favourite</Button>
            </CardContent>
          </Card>)}
        </div>}
      </div>
    </main>
  );
}
