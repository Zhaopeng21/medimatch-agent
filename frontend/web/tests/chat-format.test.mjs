import assert from 'node:assert/strict';
import test from 'node:test';
import { formatMessage } from '../lib/chat-format.ts';

test('preserves medical text and line breaks', () => {
  assert.deepEqual(formatMessage('A line\nAnother line'), [
    { kind: 'text', text: 'A line\nAnother line' },
  ]);
});

test('renders engine Markdown labels and map links', () => {
  const parts = formatMessage('**Clinic**\n[View on Google Maps](https://www.google.com/maps/search/?api=1&query=Auckland)');
  assert.equal(parts[0].kind, 'bold');
  assert.equal(parts[0].text, 'Clinic');
  assert.equal(parts[2].kind, 'link');
  assert.equal(parts[2].text, 'View on Google Maps');
  assert.equal(new URL(parts[2].href).hostname, 'www.google.com');
});

test('does not interpret script links or HTML as executable content', () => {
  const text = '<script>alert(1)</script> [unsafe](javascript:alert(1))';
  assert.deepEqual(formatMessage(text), [{ kind: 'text', text }]);
});

test('rejects credentials in URLs and supports plain HTTPS', () => {
  const parts = formatMessage('https://user:secret@example.com https://example.com');
  assert.equal(parts.filter((part) => part.kind === 'link').length, 1);
  assert.equal(parts.at(-1).href, 'https://example.com/');
});
