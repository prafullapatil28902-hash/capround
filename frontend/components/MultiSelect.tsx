"use client";
import { useMemo, useRef, useState } from "react";
import { Check, ChevronDown, X } from "lucide-react";

export function MultiSelect({
  options, value, onChange, placeholder = "Select...", aliasMap,
}: {
  options: string[];
  value: string[];
  onChange: (v: string[]) => void;
  placeholder?: string;
  /** canonical option -> alias keywords; lets "PCMC"/"Pimpri" match "Pune". */
  aliasMap?: Record<string, string[]>;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const ref = useRef<HTMLDivElement>(null);

  const filtered = useMemo(() => {
    const query = q.toLowerCase().trim();
    if (!query) return options;
    return options.filter((o) => {
      if (o.toLowerCase().includes(query)) return true;
      const aliases = aliasMap?.[o];
      return aliases?.some((a) => a.toLowerCase().includes(query) || query.includes(a.toLowerCase()));
    });
  }, [options, q, aliasMap]);

  const toggle = (o: string) =>
    onChange(value.includes(o) ? value.filter((v) => v !== o) : [...value, o]);

  return (
    <div className="relative" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="input flex min-h-[40px] flex-wrap items-center gap-1 text-left"
      >
        {value.length === 0 && <span className="text-slate-400">{placeholder}</span>}
        {value.map((v) => (
          <span key={v} className="chip bg-brand-100 text-brand-700 dark:bg-brand-900/40 dark:text-brand-100">
            {v}
            <X
              size={12}
              className="ml-1 cursor-pointer"
              onClick={(e) => { e.stopPropagation(); toggle(v); }}
            />
          </span>
        ))}
        <ChevronDown size={16} className="ml-auto opacity-50" />
      </button>

      {open && (
        <div className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-lg border bg-[var(--card)] p-1 shadow-lg"
             style={{ borderColor: "var(--border)" }}>
          <input
            autoFocus
            className="input mb-1"
            placeholder="Search..."
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          {filtered.map((o) => {
            const sel = value.includes(o);
            return (
              <div
                key={o}
                onClick={() => toggle(o)}
                className="flex cursor-pointer items-center justify-between rounded-md px-2 py-1.5 text-sm hover:bg-brand-50 dark:hover:bg-brand-900/30"
              >
                <span>{o}</span>
                {sel && <Check size={14} className="text-brand-600" />}
              </div>
            );
          })}
          {filtered.length === 0 && <div className="px-2 py-3 text-sm text-slate-400">No matches</div>}
        </div>
      )}
    </div>
  );
}
