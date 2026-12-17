import { useEffect, useRef, useState } from "react";
import { searchPlaces } from "../api";
import type { Place } from "../types";

interface Props {
  label: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
}

/** Address autocomplete. A place only counts once the user picks a suggestion. */
export function PlaceInput({ label, value, onChange }: Props) {
  const [text, setText] = useState(value?.label ?? "");
  const [options, setOptions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number>(0);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => { window.clearTimeout(timer.current); abort.current?.abort(); }, []);

  function onType(next: string) {
    setText(next);
    onChange(null);
    setError(null);
    window.clearTimeout(timer.current);
    abort.current?.abort();
    if (next.trim().length < 3) {
      setOptions([]);
      return;
    }
    timer.current = window.setTimeout(async () => {
      const ctrl = new AbortController();
      abort.current = ctrl;
      try {
        setOptions(await searchPlaces(next, ctrl.signal));
        setOpen(true);
      } catch (e) {
        if ((e as Error).name !== "AbortError") setError((e as Error).message);
      }
    }, 300);
  }

  function pick(p: Place) {
    setText(p.label);
    setOptions([]);
    setOpen(false);
    onChange(p);
  }

  return (
    <label className="field">
      <span>{label}</span>
      <div className="combo">
        <input
          value={text}
          onChange={(e) => onType(e.target.value)}
          onFocus={() => options.length && setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 150)}
          placeholder="City or address (US)"
          autoComplete="off"
          aria-invalid={!value && text.length > 0}
        />
        {open && options.length > 0 && (
          <ul className="options" role="listbox">
            {options.map((o) => (
              <li key={`${o.lat},${o.lon}`} role="option" aria-selected={false} onMouseDown={() => pick(o)}>
                {o.label}
              </li>
            ))}
          </ul>
        )}
      </div>
      {error && <small className="error-text">{error}</small>}
    </label>
  );
}
