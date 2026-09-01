'use client';

import { useEffect, useState, type SyntheticEvent } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  HeartPulse,
  LockKeyhole,
  LogOut,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card';
import {
  Field,
  FieldDescription,
  FieldError,
  FieldGroup,
  FieldLabel,
} from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import { AccountSettings } from '@/app/account-settings';
import { AdminDashboard } from '@/app/admin-dashboard';
import { FavouritesPage } from '@/app/favourites-page';
import { FeedbackCenter } from '@/app/feedback-center';
import { HealthNavigator } from '@/app/health-navigator';
import { MedicineLibrary } from '@/app/medicine-library';
import {
  ApiError,
  getCurrentUser,
  loginUser,
  registerUser,
  type User,
} from '@/lib/api';

const TOKEN_KEY = 'medimatch_access_token';

type AuthMode = 'login' | 'register';

function friendlyError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'An account with this email already exists.';
    if (error.status === 401) return 'The email or password is incorrect.';
    if (error.status === 422) return 'Please check the information you entered.';
    return error.message;
  }
  return 'MediMatch could not reach the server. Please try again.';
}

export default function Home() {
  const [mode, setMode] = useState<AuthMode>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [showNavigator, setShowNavigator] = useState(false);
  const [showMedicineLibrary, setShowMedicineLibrary] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showFavourites, setShowFavourites] = useState(false);
  const [showFeedback, setShowFeedback] = useState(false);

  useEffect(() => {
    const token = sessionStorage.getItem(TOKEN_KEY);
    if (!token) return;

    getCurrentUser(token)
      .then(setUser)
      .catch(() => sessionStorage.removeItem(TOKEN_KEY));
  }, []);

  function changeMode(nextMode: AuthMode) {
    setMode(nextMode);
    setError('');
    setNotice('');
    setPassword('');
    setConfirmPassword('');
  }

  async function handleSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setNotice('');

    if (mode === 'register' && password !== confirmPassword) {
      setError('The passwords do not match.');
      return;
    }

    setIsSubmitting(true);
    try {
      if (mode === 'register') {
        await registerUser({
          email,
          password,
          display_name: displayName.trim() || undefined,
        });
        setMode('login');
        setPassword('');
        setConfirmPassword('');
        setNotice('Account created. Sign in with your new credentials.');
        return;
      }

      const token = await loginUser({ email, password });
      sessionStorage.setItem(TOKEN_KEY, token.access_token);
      const currentUser = await getCurrentUser(token.access_token);
      setUser(currentUser);
      setPassword('');
    } catch (requestError) {
      setError(friendlyError(requestError));
    } finally {
      setIsSubmitting(false);
    }
  }

  function logout() {
    sessionStorage.removeItem(TOKEN_KEY);
    setUser(null);
    setShowNavigator(false);
    setShowMedicineLibrary(false);
    setShowAdmin(false);
    setShowSettings(false);
    setShowFavourites(false);
    setShowFeedback(false);
    setEmail('');
    setPassword('');
    setNotice('You have signed out safely.');
  }

  if (user) {
    const token = sessionStorage.getItem(TOKEN_KEY) || '';
    const sessionExpired = () => {
      logout();
      setNotice('Your session expired. Please sign in again.');
    };
    if (showAdmin && user.role === 'admin') {
      return <AdminDashboard
        token={token}
        currentUser={user}
        onBack={() => setShowAdmin(false)}
        onLogout={logout}
        onSessionExpired={() => {
          logout();
          setNotice('Your session expired or no longer has administrator access.');
        }}
      />;
    }
    if (showMedicineLibrary) {
      return <MedicineLibrary
        token={token}
        onBack={() => setShowMedicineLibrary(false)}
        onLogout={logout}
        onSessionExpired={() => {
          logout();
          setNotice('Your session expired. Please sign in again.');
        }}
      />;
    }
    if (showNavigator) {
      return <HealthNavigator
        token={token}
        onBack={() => setShowNavigator(false)}
        onLogout={logout}
        onSessionExpired={() => {
          logout();
          setNotice('Your session expired. Please sign in again.');
        }}
      />;
    }
    if (showSettings) {
      return <AccountSettings token={token} user={user} onBack={() => setShowSettings(false)} onLogout={logout} onUserUpdated={setUser} onSessionExpired={sessionExpired} />;
    }
    if (showFavourites) {
      return <FavouritesPage token={token} onBack={() => setShowFavourites(false)} onLogout={logout} onSessionExpired={sessionExpired} />;
    }
    if (showFeedback && user.role === 'user') {
      return <FeedbackCenter token={token} onBack={() => setShowFeedback(false)} onLogout={logout} onSessionExpired={sessionExpired} />;
    }
    return <AccountView
      user={user}
      onLogout={logout}
      onOpenNavigator={() => setShowNavigator(true)}
      onOpenMedicineLibrary={() => setShowMedicineLibrary(true)}
      onOpenAdmin={() => setShowAdmin(true)}
      onOpenSettings={() => setShowSettings(true)}
      onOpenFavourites={() => setShowFavourites(true)}
      onOpenFeedback={() => setShowFeedback(true)}
    />;
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <div className="mx-auto grid min-h-screen max-w-7xl lg:grid-cols-[1.08fr_0.92fr]">
        <section className="relative hidden overflow-hidden border-r border-border bg-primary px-12 py-10 text-primary-foreground lg:flex lg:flex-col lg:justify-between">
          <div className="medimatch-grid absolute inset-0 opacity-25" />
          <Brand className="relative" inverse />

          <div className="relative max-w-xl pb-8">
            <Badge className="mb-6 border-white/20 bg-white/10 text-white">
              <ShieldCheck /> Privacy-first healthcare navigation
            </Badge>
            <h1 className="text-5xl font-semibold leading-[1.08] tracking-[-0.04em]">
              Find the right next step for your health.
            </h1>
            <p className="mt-6 max-w-lg text-lg leading-8 text-white/75">
              MediMatch combines structured triage, trusted medicine retrieval,
              and local care navigation for people in New Zealand.
            </p>
          </div>

          <div className="relative grid grid-cols-2 gap-4 text-sm">
            <TrustPoint icon={<LockKeyhole />} label="Medical chats are not stored by default" />
            <TrustPoint icon={<Sparkles />} label="AI guidance with clear safety boundaries" />
          </div>
        </section>

        <section className="flex min-h-screen items-center justify-center px-5 py-10 sm:px-10">
          <div className="w-full max-w-md">
            <Brand className="mb-10 lg:hidden" />

            <div className="mb-8">
              <p className="text-sm font-medium text-primary">
                {mode === 'login' ? 'Welcome back' : 'Create your account'}
              </p>
              <h2 className="mt-2 text-3xl font-semibold tracking-[-0.03em]">
                {mode === 'login' ? 'Sign in to MediMatch' : 'Start with MediMatch'}
              </h2>
              <p className="mt-3 text-sm leading-6 text-muted-foreground">
                {mode === 'login'
                  ? 'Use the email and password you registered with.'
                  : 'Your account stores identity details only—not symptoms or raw medical chats.'}
              </p>
            </div>

            <div className="mb-7 grid grid-cols-2 rounded-xl bg-muted p-1">
              <Button type="button" variant={mode === 'login' ? 'default' : 'ghost'} size="lg" onClick={() => changeMode('login')}>
                Sign in
              </Button>
              <Button type="button" variant={mode === 'register' ? 'default' : 'ghost'} size="lg" onClick={() => changeMode('register')}>
                Create account
              </Button>
            </div>

            {notice && (
              <Alert className="mb-5 border-primary/20 bg-primary/5">
                <CheckCircle2 />
                <AlertTitle>Ready to sign in</AlertTitle>
                <AlertDescription>{notice}</AlertDescription>
              </Alert>
            )}

            {error && (
              <Alert variant="destructive" className="mb-5">
                <AlertTitle>We couldn&apos;t continue</AlertTitle>
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            )}

            <form onSubmit={handleSubmit}>
              <FieldGroup>
                {mode === 'register' && (
                  <Field>
                    <FieldLabel htmlFor="display-name">Display name</FieldLabel>
                    <Input id="display-name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} placeholder="How should we address you?" autoComplete="name" maxLength={100} />
                    <FieldDescription>Optional. You can use your first name.</FieldDescription>
                  </Field>
                )}

                <Field>
                  <FieldLabel htmlFor="email">Email address</FieldLabel>
                  <Input id="email" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" autoComplete="email" required />
                </Field>

                <Field>
                  <FieldLabel htmlFor="password">Password</FieldLabel>
                  <Input id="password" type="password" value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === 'register' ? 'At least 8 characters' : 'Your password'} autoComplete={mode === 'register' ? 'new-password' : 'current-password'} minLength={mode === 'register' ? 8 : 1} maxLength={128} required />
                  {mode === 'register' && <FieldDescription>Use at least 8 characters.</FieldDescription>}
                </Field>

                {mode === 'register' && (
                  <Field>
                    <FieldLabel htmlFor="confirm-password">Confirm password</FieldLabel>
                    <Input id="confirm-password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} autoComplete="new-password" minLength={8} maxLength={128} required aria-invalid={Boolean(error && password !== confirmPassword)} />
                    {error && password !== confirmPassword && <FieldError>{error}</FieldError>}
                  </Field>
                )}

                <Button type="submit" size="lg" className="mt-1 h-11 w-full" disabled={isSubmitting}>
                  {isSubmitting ? <><Spinner /> Please wait…</> : <>{mode === 'login' ? 'Sign in securely' : 'Create account'}<ArrowRight data-icon="inline-end" /></>}
                </Button>
              </FieldGroup>
            </form>

            <p className="mt-8 text-center text-xs leading-5 text-muted-foreground">
              MediMatch is a healthcare navigation prototype, not a diagnostic service.
              Call 111 in a medical emergency in New Zealand.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}

function AccountView({ user, onLogout, onOpenNavigator, onOpenMedicineLibrary, onOpenAdmin, onOpenSettings, onOpenFavourites, onOpenFeedback }: {
  user: User;
  onLogout: () => void;
  onOpenNavigator: () => void;
  onOpenMedicineLibrary: () => void;
  onOpenAdmin: () => void;
  onOpenSettings: () => void;
  onOpenFavourites: () => void;
  onOpenFeedback: () => void;
}) {
  const joined = new Intl.DateTimeFormat('en-NZ', { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(user.created_at));

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b border-border bg-card/80 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-4 sm:px-8">
          <Brand />
          <Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button>
        </div>
      </header>

      <div className="mx-auto max-w-6xl px-5 py-10 sm:px-8 sm:py-16">
        <div className="mb-10 flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <Badge className="mb-4 bg-primary/10 text-primary"><CheckCircle2 /> Authenticated session</Badge>
            <h1 className="text-4xl font-semibold tracking-[-0.04em]">Welcome, {user.display_name || user.email.split('@')[0]}.</h1>
            <p className="mt-3 text-muted-foreground">Your account and secure access token are working correctly.</p>
          </div>
          <div className="flex flex-wrap gap-3">
            {user.role === 'admin' && <Button size="lg" variant="outline" className="h-11" onClick={onOpenAdmin}>Administration</Button>}
            <Button size="lg" variant="outline" className="h-11" onClick={onOpenSettings}>Account settings</Button>
            <Button size="lg" variant="outline" className="h-11" onClick={onOpenFavourites}>My favourites</Button>
            {user.role === 'user' && <Button size="lg" variant="outline" className="h-11" onClick={onOpenFeedback}>Feedback</Button>}
            <Button size="lg" variant="outline" className="h-11" onClick={onOpenMedicineLibrary}>Browse NZ medicines</Button>
            <Button size="lg" className="h-11" onClick={onOpenNavigator}>Open health navigator<ArrowRight data-icon="inline-end" /></Button>
          </div>
        </div>

        <div className="grid gap-5 lg:grid-cols-[1.1fr_0.9fr]">
          <Card className="border-primary/10 shadow-sm">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg"><UserRound className="text-primary" /> Account details</CardTitle>
              <CardDescription>Returned securely by the protected /users/me endpoint.</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-5 sm:grid-cols-2">
              <Detail label="Display name" value={user.display_name || 'Not provided'} />
              <Detail label="Email" value={user.email} />
              <Detail label="Account status" value={user.is_active ? 'Active' : 'Inactive'} />
              <Detail label="Member since" value={joined} />
            </CardContent>
          </Card>

          <Card className="bg-primary text-primary-foreground shadow-sm">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg"><ShieldCheck /> Your privacy boundary</CardTitle>
              <CardDescription className="text-white/70">Account authentication is separate from medical conversation data.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-sm text-white/80">
              <p>• Passwords are stored as one-way Argon2 hashes.</p>
              <p>• The access token expires automatically.</p>
              <p>• Symptoms and raw medical chats are not saved by default.</p>
            </CardContent>
          </Card>
        </div>
      </div>
    </main>
  );
}

function Brand({ className = '', inverse = false }: { className?: string; inverse?: boolean }) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <span className={`grid size-10 place-items-center rounded-xl ${inverse ? 'bg-white text-primary' : 'bg-primary text-primary-foreground'}`}><HeartPulse className="size-5" /></span>
      <div>
        <p className="text-base font-semibold leading-none tracking-[-0.02em]">MediMatch</p>
        <p className={`mt-1 text-[11px] ${inverse ? 'text-white/60' : 'text-muted-foreground'}`}>NZ healthcare navigation</p>
      </div>
    </div>
  );
}

function TrustPoint({ icon, label }: { icon: React.ReactNode; label: string }) {
  return <div className="flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 p-4 text-white/80"><span className="[&_svg]:size-4">{icon}</span><span>{label}</span></div>;
}

function Detail({ label, value }: { label: string; value: string }) {
  return <div className="rounded-xl bg-muted/60 p-4"><p className="text-xs font-medium uppercase tracking-[0.08em] text-muted-foreground">{label}</p><p className="mt-2 break-words font-medium">{value}</p></div>;
}
