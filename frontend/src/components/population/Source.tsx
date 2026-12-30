// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** A source in words, with its addresses as links. Its title stays in the language of its author. */
export function Source({ text }: { text: string }) {
  return (
    <cite className="break-words not-italic">
      {text.split(/(https?:\/\/[^\s,)]+)/).map((part, i) => (
        i % 2 === 1
          ? <a key={part} href={part} target="_blank" rel="noreferrer" className="text-blue-700 underline">{new URL(part).hostname}</a>
          : part
      ))}
    </cite>
  );
}
