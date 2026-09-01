'use client';

import { useState, type SyntheticEvent } from 'react';
import { ArrowLeft, HeartPulse, KeyRound, LogOut, Save, ShieldAlert, UserRound } from 'lucide-react';

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Field, FieldDescription, FieldGroup, FieldLabel } from '@/components/ui/field';
import { Input } from '@/components/ui/input';
import { Spinner } from '@/components/ui/spinner';
import {
  ApiError,
  changeUserPassword,
  deactivateUserAccount,
  updateUserProfile,
  type User,
} from '@/lib/api';

export function AccountSettings({ token, user, onBack, onLogout, onUserUpdated, onSessionExpired }: {
  token: string;
  user: User;
  onBack: () => void;
  onLogout: () => void;
  onUserUpdated: (user: User) => void;
  onSessionExpired: () => void;
}) {
  const [displayName, setDisplayName] = useState(user.display_name || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [deactivatePassword, setDeactivatePassword] = useState('');
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  function handleError(requestError: unknown) {
    if (requestError instanceof ApiError && [401, 403].includes(requestError.status)) {
      onSessionExpired();
      return;
    }
    setError(requestError instanceof Error ? requestError.message : 'The account change could not be completed.');
  }

  async function saveProfile(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusyAction('profile');
    setError('');
    setNotice('');
    try {
      const updated = await updateUserProfile(token, displayName.trim() || null);
      onUserUpdated(updated);
      setNotice('Profile updated successfully.');
    } catch (requestError) {
      handleError(requestError);
    } finally {
      setBusyAction(null);
    }
  }

  async function savePassword(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setNotice('');
    if (newPassword !== confirmPassword) {
      setError('The new passwords do not match.');
      return;
    }
    setBusyAction('password');
    try {
      await changeUserPassword(token, currentPassword, newPassword);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      setNotice('Password changed. Use the new password the next time you sign in.');
    } catch (requestError) {
      handleError(requestError);
    } finally {
      setBusyAction(null);
    }
  }

  async function deactivate() {
    setError('');
    setNotice('');
    if (!window.confirm('Deactivate your MediMatch account? You will be signed out immediately.')) return;
    setBusyAction('deactivate');
    try {
      await deactivateUserAccount(token, deactivatePassword);
      onLogout();
    } catch (requestError) {
      handleError(requestError);
    } finally {
      setBusyAction(null);
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-8">
          <div className="flex items-center gap-3">
            <span className="grid size-10 place-items-center rounded-xl bg-primary text-primary-foreground"><HeartPulse className="size-5" /></span>
            <div><h1 className="font-semibold">Account settings</h1><p className="text-xs text-muted-foreground">Manage your ordinary account data</p></div>
          </div>
          <div className="flex gap-2"><Button variant="ghost" onClick={onBack}><ArrowLeft /> Account</Button><Button variant="outline" onClick={onLogout}><LogOut /> Sign out</Button></div>
        </div>
      </header>

      <div className="mx-auto max-w-5xl px-5 py-8 sm:px-8 sm:py-10">
        <Badge className="mb-4 bg-primary/10 text-primary"><UserRound /> Profile CRUD</Badge>
        <h2 className="text-3xl font-semibold tracking-[-0.03em]">Your account</h2>
        <p className="mt-3 text-muted-foreground">These settings affect login and profile data only. Medical conversations are not stored here.</p>

        {notice && <Alert className="mt-6 border-primary/15 bg-primary/5"><AlertTitle>Change saved</AlertTitle><AlertDescription>{notice}</AlertDescription></Alert>}
        {error && <Alert variant="destructive" className="mt-6"><AlertTitle>We couldn’t save that change</AlertTitle><AlertDescription>{error}</AlertDescription></Alert>}

        <div className="mt-7 grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><UserRound className="size-5 text-primary" /> Profile</CardTitle><CardDescription>Your email remains the unique login identity.</CardDescription></CardHeader>
            <CardContent>
              <form onSubmit={saveProfile}>
                <FieldGroup>
                  <Field><FieldLabel>Email address</FieldLabel><Input value={user.email} disabled /></Field>
                  <Field><FieldLabel htmlFor="settings-display-name">Display name</FieldLabel><Input id="settings-display-name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={100} placeholder="Optional display name" /><FieldDescription>Clear the field to remove your display name.</FieldDescription></Field>
                  <Button type="submit" disabled={Boolean(busyAction)}>{busyAction === 'profile' ? <Spinner /> : <Save />} Save profile</Button>
                </FieldGroup>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle className="flex items-center gap-2 text-lg"><KeyRound className="size-5 text-primary" /> Password</CardTitle><CardDescription>Changing the password requires the current password.</CardDescription></CardHeader>
            <CardContent>
              <form onSubmit={savePassword}>
                <FieldGroup>
                  <Field><FieldLabel htmlFor="current-password">Current password</FieldLabel><Input id="current-password" type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} autoComplete="current-password" required /></Field>
                  <Field><FieldLabel htmlFor="new-password">New password</FieldLabel><Input id="new-password" type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} minLength={8} maxLength={128} autoComplete="new-password" required /></Field>
                  <Field><FieldLabel htmlFor="confirm-new-password">Confirm new password</FieldLabel><Input id="confirm-new-password" type="password" value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} minLength={8} maxLength={128} autoComplete="new-password" required /></Field>
                  <Button type="submit" disabled={Boolean(busyAction)}>{busyAction === 'password' ? <Spinner /> : <KeyRound />} Change password</Button>
                </FieldGroup>
              </form>
            </CardContent>
          </Card>

          <Card className="border-destructive/25 lg:col-span-2">
            <CardHeader><CardTitle className="flex items-center gap-2 text-lg text-destructive"><ShieldAlert className="size-5" /> Deactivate account</CardTitle><CardDescription>This is a soft deactivation. Your account can no longer sign in unless an administrator restores it.</CardDescription></CardHeader>
            <CardContent className="flex flex-col gap-4 sm:flex-row sm:items-end">
              <Field className="flex-1"><FieldLabel htmlFor="deactivate-password">Confirm your password</FieldLabel><Input id="deactivate-password" type="password" value={deactivatePassword} onChange={(event) => setDeactivatePassword(event.target.value)} autoComplete="current-password" /></Field>
              <Button variant="destructive" disabled={!deactivatePassword || Boolean(busyAction)} onClick={deactivate}>{busyAction === 'deactivate' ? <Spinner /> : <ShieldAlert />} Deactivate my account</Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </main>
  );
}
