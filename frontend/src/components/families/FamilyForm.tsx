// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** One family: its adults, the ages of its children, its home. The server says what it cannot compute. */

import { useId, useState } from "react";
import { Trash2 } from "lucide-react";

import type { Adult, Family } from "@/api/families";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { NumberInput } from "@/components/ui/number-input";
import { Select } from "@/components/ui/select";
import { t } from "@/language";
import { cn } from "@/lib/utils";
import { agesIn, newAdult } from "@/utils/families";

interface FamilyFormProps {
  rank: number;
  family: Family;
  onChange: (family: Family) => void;
  /** None for a family alone. */
  onRemove?: () => void;
}

const FIELD = "flex flex-wrap items-center justify-between gap-x-2 gap-y-1";
const CHOICE = "h-7 w-44 px-1 text-xs";
const NUMBERS = ["age", "wage", "pension"] as const;
const HOMES = ["tenant", "owner", "lodged"] as const;
const RENT = 700;

export function FamilyForm({ rank, family, onChange, onRemove }: FamilyFormProps) {
  const id = useId();
  const { adults, children, home, rent, zone } = family;
  // What is being typed, such as "4, ": shown as long as it does not contradict the ages
  const [typed, setTyped] = useState<string | null>(null);
  const isTyped = typed !== null && JSON.stringify(agesIn(typed)) === JSON.stringify(children);
  const changeAdult = (place: number, change: Partial<Adult>) => {
    onChange({ ...family, adults: adults.map((adult, i) => (i === place ? { ...adult, ...change } : adult)) });
  };

  return (
    <fieldset className="space-y-3 rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-700">
      <legend className="sr-only">{t.families.family(rank)}</legend>
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-900">{t.families.family(rank)}</h2>
        {onRemove ? (
          <Button variant="ghost" size="icon" className="-my-1.5" aria-label={t.families.remove(rank)} title={t.families.remove(rank)} onClick={onRemove}>
            <Trash2 className="h-3.5 w-3.5 text-red-600" />
          </Button>
        ) : null}
      </div>

      {adults.map((adult, place) => (
        <fieldset key={place} className="space-y-1.5 border-l-2 border-slate-200 pl-2">
          <legend className="mb-1 font-medium text-slate-900">{t.families.adult(place + 1)}</legend>
          {NUMBERS.map((key) => (
            <div key={key} className={FIELD}>
              <label htmlFor={`${id}-${place}-${key}`}>{t.families[key]}</label>
              <NumberInput
                id={`${id}-${place}-${key}`}
                value={adult[key]}
                unit={key === "age" ? undefined : "€"}
                onChange={(value = null) => { changeAdult(place, { [key]: value }); }}
              />
            </div>
          ))}
          <label className="flex items-center gap-1.5">
            <Checkbox checked={adult.disabled} onChange={() => { changeAdult(place, { disabled: !adult.disabled }); }} />
            {t.families.disabled}
          </label>
        </fieldset>
      ))}
      <Button variant="outline" size="sm" onClick={() => { onChange({ ...family, adults: adults.length > 1 ? adults.slice(0, 1) : [...adults, newAdult()] }); }}>
        {adults.length > 1 ? t.families.onlyOne : t.families.addAdult}
      </Button>

      <div className={FIELD}>
        <label htmlFor={`${id}-children`}>{t.families.children}</label>
        <Input
          id={`${id}-children`}
          className={cn("h-7 w-32 text-right text-xs", children === null && "border-red-400")}
          placeholder={t.families.childrenExample}
          value={isTyped ? typed : children?.join(", ") ?? ""}
          aria-invalid={children === null}
          aria-describedby={children === null ? `${id}-children-problem` : undefined}
          onChange={(event) => { setTyped(event.target.value); onChange({ ...family, children: agesIn(event.target.value) }); }}
        />
        {children === null ? <p id={`${id}-children-problem`} role="alert" className="basis-full text-red-600">{t.families.childrenProblem}</p> : null}
      </div>

      <div className={FIELD}>
        <label htmlFor={`${id}-home`}>{t.families.home}</label>
        <Select
          id={`${id}-home`}
          className={CHOICE}
          value={home}
          onChange={(event) => {
            const next = event.target.value as Family["home"];
            onChange({ ...family, home: next, rent: next === "tenant" ? RENT : 0 });
          }}
        >
          {HOMES.map((one) => <option key={one} value={one}>{t.families.homes[one]}</option>)}
        </Select>
      </div>
      {home === "tenant" ? (
        <>
          <div className={FIELD}>
            <label htmlFor={`${id}-rent`}>{t.families.rent}</label>
            <NumberInput id={`${id}-rent`} value={rent} unit="€" onChange={(value = null) => { onChange({ ...family, rent: value }); }} />
          </div>
          <div className={FIELD}>
            <label htmlFor={`${id}-zone`}>{t.families.zone}</label>
            <Select id={`${id}-zone`} className={CHOICE} value={zone} onChange={(event) => { onChange({ ...family, zone: Number(event.target.value) }); }}>
              {t.families.zones.map((name, i) => <option key={name} value={i + 1}>{name}</option>)}
            </Select>
          </div>
        </>
      ) : null}
    </fieldset>
  );
}
