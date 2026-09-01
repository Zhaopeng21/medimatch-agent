export type MessagePart = { kind: 'text' | 'bold' | 'link'; text: string; href?: string };

// Support the engine's bold labels and HTTP(S) links without rendering raw HTML.
export function formatMessage(text: string): MessagePart[] {
  const pattern = /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>()]+)|\*\*([^*\n]+)\*\*/g;
  const parts: MessagePart[] = [];
  let offset = 0;
  for (const match of text.matchAll(pattern)) {
    const index = match.index!;
    if (index > offset) parts.push({ kind: 'text', text: text.slice(offset, index) });
    const href = match[2] || match[3];
    if (href) {
      try {
        const url = new URL(href);
        if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) throw new Error('Unsafe URL');
        parts.push({ kind: 'link', text: match[1] || href, href: url.href });
      } catch {
        parts.push({ kind: 'text', text: match[0] });
      }
    } else {
      parts.push({ kind: 'bold', text: match[4] });
    }
    offset = index + match[0].length;
  }
  if (offset < text.length) parts.push({ kind: 'text', text: text.slice(offset) });
  return parts;
}
