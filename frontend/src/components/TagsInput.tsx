import { X } from 'lucide-react';
import { KeyboardEvent, useState } from 'react';

interface TagsInputProps {
  value: string[];
  onChange: (tags: string[]) => void;
  placeholder?: string;
  className?: string;
}

/** Enter or comma adds a chip; Backspace removes the last chip. */
export function TagsInput({ value, onChange, placeholder, className = '' }: TagsInputProps) {
  const [draft, setDraft] = useState('');

  const commit = () => {
    const trimmed = draft.trim();
    if (trimmed && !value.includes(trimmed)) {
      onChange([...value, trimmed]);
    }
    setDraft('');
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      commit();
    } else if (e.key === ',' && draft.trim()) {
      e.preventDefault();
      commit();
    } else if (e.key === 'Backspace' && !draft && value.length > 0) {
      onChange(value.slice(0, -1));
    }
  };

  return (
    <div className={`flex min-h-[42px] w-full flex-wrap items-center gap-1.5 rounded-lg border border-tline bg-bg-panel2 px-2 py-1.5 transition-colors focus-within:border-accent/60 focus-within:ring-1 focus-within:ring-accent/40 ${className}`}>
      {value.map((tag) => (
        <span
          key={tag}
          className="inline-flex items-center gap-1 rounded-md border border-accent/30 bg-accent/10 px-2 py-0.5 text-xs text-text-primary"
        >
          {tag}
          <button
            type="button"
            aria-label={`Remove ${tag}`}
            className="text-text-muted transition-colors hover:text-danger"
            onClick={() => onChange(value.filter((t) => t !== tag))}
          >
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}
      <input
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKeyDown}
        onBlur={commit}
        placeholder={value.length === 0 ? placeholder ?? 'Type and press Enter' : ''}
        className="min-w-[120px] flex-1 bg-transparent px-1 py-0.5 text-sm text-text-primary placeholder-text-muted outline-none"
      />
    </div>
  );
}

export default TagsInput;
