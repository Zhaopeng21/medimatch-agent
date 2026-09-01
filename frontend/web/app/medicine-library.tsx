'use client';

import { useEffect, useState, type SyntheticEvent } from 'react';
import { ArrowLeft, ExternalLink, Heart, HeartPulse, Library, LogOut, Search, ShieldCheck } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import {
  addFavourite,
  ApiError,
  deleteFavourite,
  getFavourites,
  getMedicines,
  type Favourite,
  type MedicineCatalogItem,
} from '@/lib/api';

export function MedicineLibrary({ token, onBack, onLogout, onSessionExpired }: {
  token: string;
  onBack: () => void;
  onLogout: () => void;
  onSessionExpired: () => void;
}) {
  const [query, setQuery] = useState('');
  const [submittedQuery, setSubmittedQuery] = useState('');
  const [items, setItems] = useState<MedicineCatalogItem[]>([]);
  const [favourites, setFavourites] = useState<Favourite[]>([]);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [updatingIngredient, setUpdatingIngredient] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      getMedicines(token, submittedQuery, controller.signal),
      getFavourites(token, '', controller.signal),
    ])
      .then(([medicineResponse, favouriteResponse]) => {
        setItems(medicineResponse.items);
        setNotice(medicineResponse.evidence_notice);
        setFavourites(favouriteResponse.items);
      })
      .catch((requestError) => {
        if (controller.signal.aborted) return;
        if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
          onSessionExpired();
          return;
        }
        setError(requestError instanceof Error ? requestError.message : 'The medicine catalogue could not be loaded.');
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

  function clearSearch() {
    setQuery('');
    if (!submittedQuery) return;
    setError('');
    setIsLoading(true);
    setSubmittedQuery('');
  }

  async function toggleFavourite(item: MedicineCatalogItem) {
    const existing = favourites.find((favourite) => favourite.medicine.active_ingredient === item.active_ingredient);
    setUpdatingIngredient(item.active_ingredient);
    setError('');
    try {
      if (existing) {
        await deleteFavourite(token, existing.id);
        setFavourites((current) => current.filter((favourite) => favourite.id !== existing.id));
      } else {
        const created = await addFavourite(token, item.active_ingredient);
        setFavourites((current) => [created, ...current]);
      }
    } catch (requestError) {
      if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
        onSessionExpired();
        return;
      }
      setError(requestError instanceof Error ? requestError.message : 'The favourite could not be updated.');
    } finally {
      setUpdatingIngredient(null);
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><HeartPulse className="size-5" /></span>
            <div><h1 className="font-semibold">NZ medicine library</h1><p className="text-xs text-muted-foreground">Curated classification and funded-product metadata</p></div>
          </div>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onBack}><ArrowLeft /> Account</Button>
            <Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-5 py-8 sm:px-8 sm:py-10">
        <div className="mb-7 max-w-3xl">
          <Badge className="mb-4 bg-primary/10 text-primary"><Library /> Evidence catalogue</Badge>
          <h2 className="text-3xl font-semibold tracking-[-0.03em]">Explore verified NZ catalogue records</h2>
          <p className="mt-3 leading-7 text-muted-foreground">Search by active ingredient, PHARMAC product example, formulation, or classification. Clinical treatment claims from the legacy dataset are deliberately excluded from this page.</p>
        </div>

        <Alert className="mb-6 border-primary/15 bg-primary/5">
          <ShieldCheck />
          <AlertTitle>Know what this evidence means</AlertTitle>
          <AlertDescription>{notice || 'Catalogue records are for medicine information, not diagnosis or prescribing.'}</AlertDescription>
        </Alert>

        <form onSubmit={search} className="mb-7 flex max-w-2xl gap-3">
          <Input aria-label="Search medicine catalogue" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Try paracetamol, Canesten, tablet…" maxLength={100} />
          <Button type="submit" disabled={isLoading}><Search /> Search</Button>
          {submittedQuery && <Button type="button" variant="outline" onClick={clearSearch}>Clear</Button>}
        </form>

        {error && <Alert variant="destructive"><AlertTitle>Catalogue unavailable</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}
        {isLoading && <div className="flex items-center gap-2 py-12 text-sm text-muted-foreground"><Spinner /> Loading catalogue records…</div>}
        {!isLoading && !error && items.length === 0 && <Card><CardContent className="py-12 text-center text-muted-foreground">No curated records matched “{submittedQuery}”.</CardContent></Card>}

        {!isLoading && !error && items.length > 0 && (
          <div className="grid gap-5 md:grid-cols-2">
            {items.map((item) => {
              const isFavourite = favourites.some((favourite) => favourite.medicine.active_ingredient === item.active_ingredient);
              return <MedicineCard key={item.active_ingredient} item={item} isFavourite={isFavourite} isUpdating={updatingIngredient === item.active_ingredient} onToggleFavourite={() => toggleFavourite(item)} />;
            })}
          </div>
        )}
      </div>
    </main>
  );
}

function MedicineCard({ item, isFavourite, isUpdating, onToggleFavourite }: {
  item: MedicineCatalogItem;
  isFavourite: boolean;
  isUpdating: boolean;
  onToggleFavourite: () => void;
}) {
  return (
    <Card className="border-primary/10 shadow-sm">
      <CardHeader className="gap-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <CardTitle className="text-xl">{item.active_ingredient}</CardTitle>
          <div className="flex items-center gap-2">
            <Badge variant="outline">{item.nz_classification}</Badge>
            <Button size="sm" variant={isFavourite ? 'default' : 'outline'} onClick={onToggleFavourite} disabled={isUpdating}>{isUpdating ? <Spinner /> : <Heart className={isFavourite ? 'fill-current' : ''} />} {isFavourite ? 'Saved' : 'Save'}</Button>
          </div>
        </div>
        <p className="text-xs text-muted-foreground">Snapshot verified {item.last_verified || 'date not recorded'}</p>
      </CardHeader>
      <CardContent className="space-y-5 text-sm">
        <FactList label="PHARMAC product examples" values={item.product_examples} />
        <FactList label="Recorded formulations" values={item.formulations} />
        <FactList label="Classification conditions" values={item.classification_conditions} empty="No additional condition text was recorded in this snapshot." />
        <div>
          <p className="mb-2 text-xs font-medium uppercase tracking-[0.08em] text-muted-foreground">Official source records</p>
          <div className="flex flex-wrap gap-3">
            {item.source_urls.map((url) => (
              <a key={url} href={url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer" className="inline-flex items-center gap-1 font-medium text-primary underline underline-offset-4">
                {url.includes('pharmac') ? 'PHARMAC' : 'Medsafe'} <ExternalLink className="size-3" />
              </a>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function FactList({ label, values, empty = 'Not recorded in this snapshot.' }: { label: string; values: string[]; empty?: string }) {
  return (
    <div>
      <p className="mb-2 text-xs font-medium uppercase tracking-[0.08em] text-muted-foreground">{label}</p>
      {values.length ? <ul className="space-y-1.5 leading-6">{values.map((value) => <li key={value}>• {value}</li>)}</ul> : <p className="leading-6 text-muted-foreground">{empty}</p>}
    </div>
  );
}
