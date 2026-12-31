// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What households can decide, and the aid that a policy gives for it: who can take part, and each value in words. */

import type { Amount, Decision, GroupColumnsResponse, InvestmentParameter, Numbers, Payer, Policy, PopulationLibraryItem, Template } from "@/api/types";
import { both, say, t, type Written } from "@/language";
import { formatExact, formatRate } from "@/utils/formatters";
import { columnsRead, type Draft, isTaken, takenBefore } from "@/utils/written-decision";

export const PURCHASE_AID = "purchase_aid";
export const PAYERS: readonly Payer[] = ["state", "energy_suppliers"];
export const isAid = ({ policy_type }: Pick<Policy, "policy_type">): boolean => policy_type === PURCHASE_AID;

/** What a policy gives to some values of a decision, by name. */
export type AidChanges = Record<string, Numbers | Amount>;

/** The decision that an aid is for. */
export const decisionOf = ({ parameters }: Pick<Policy, "parameters">): string => String(parameters.decision ?? "");

/** The end of the address that opens the window to write a decision: "#run/write". */
export const WRITE = "write";

const asked = (policies: Policy[], turnedOn: string[]): string[] => [...policies.filter(isAid).map(decisionOf), ...turnedOn];

/** Every decision, those of the policies and those turned on in step 3 first: another one that follows them finds them. */
export function askedFirst(policies: Policy[], turnedOn: string[], decisions: Decision[]): Decision[] {
  const first = asked(policies, turnedOn);
  return [...decisions.filter(({ id }) => first.includes(id)), ...decisions.filter(({ id }) => !first.includes(id))];
}

/** What households decide during a run: the decisions of the policies and those turned on in step 3, each after what it follows. */
export function decidedIn(policies: Policy[], turnedOn: string[], decisions: Decision[]): string[] {
  const all = askedFirst(policies, turnedOn, decisions).map(({ written }) => written);
  return [...new Set(asked(policies, turnedOn).flatMap((id) => {
    const written = all.find((one) => one.id === id);
    return [...(written ? takenBefore(written, all) : []), id];
  }))];
}

/**
 * The decision with this id: of the population chosen, else an example or the user's own, else of another population.
 * Two populations can describe the same one: the one that says what the options cost comes first.
 */
export function findDecision(id: string, decisions: Decision[], populationId: string): Decision | undefined {
  const named = decisions.filter((decision) => decision.id === id);
  return named.find(({ population }) => population === populationId) ?? named.find(({ population }) => population === null)
    ?? named.find((decision) => changeable(decision).length > 0) ?? named[0];
}

/** One decision for each id. */
export const eachDecision = (decisions: Decision[], populationId: string): Decision[] =>
  [...new Set(decisions.map(({ id }) => id))].flatMap((id) => findDecision(id, decisions, populationId) ?? []);

/** Whether it comes after a decision that is gone: the server then only knows the name of the column that it filled. */
export const followsNothing = ({ written, problems }: Decision): boolean =>
  columnsRead(written as Draft).some((column) => isTaken(column) && Object.values(problems).some((problem) => say(problem).includes(column)));

/** Why households of this population cannot take this decision, or null. With the populations that can. */
export function whyNotDecided(decision: Decision, populationId: string, populations: PopulationLibraryItem[]): string | null {
  if (followsNothing(decision)) return t.decisions.followsNothing(say(decision.name));
  if (populationId === "" || decision.populations.includes(populationId)) return null;
  const able = populations.filter(({ id }) => decision.populations.includes(id)).map(({ name }) => say(name));
  const why = populationId in decision.problems ? say(decision.problems[populationId]) : t.decisions.notDescribed;
  return t.decisions.cannot(say(decision.name), why, able.join(t.or));
}

/** What a policy can change in what the options cost: a decision without any cannot be aided. */
export const changeable = ({ parameters }: Decision): InvestmentParameter[] => parameters.filter(({ can_change }) => can_change);

/** Why a policy cannot change these values of a decision, or null. With the populations that describe them, if any does. */
export function whyNotAided(decision: Decision, changes: AidChanges, decisions: Decision[], populations: PopulationLibraryItem[]): string | null {
  const hasThem = (one: Decision) => {
    const names = changeable(one).map(({ name }) => name);
    return names.length > 0 && Object.keys(changes).every((name) => names.includes(name));
  };
  if (hasThem(decision)) return null;
  const able = decisions.filter((one) => one.id === decision.id && hasThem(one)).flatMap((one) => one.populations);
  const names = populations.filter(({ id }) => able.includes(id)).map(({ name }) => say(name));
  return names.length > 0 ? t.decisions.cannot(say(decision.name), t.decisions.otherAmounts, names.join(t.or)) : t.decisions.noCost;
}

/** "Aide : panneaux solaires", from "Panneaux solaires". */
export const uncapital = (name: string): string => (/^\p{Lu}\p{Ll}/u.test(name) ? name.charAt(0).toLowerCase() + name.slice(1) : name);

const aidName = (decision: Written) => both(() => t.decisions.aidFor(uncapital(say(decision))));

/** Who chooses, and between what. Whoever comes after a decision that is gone cannot be said in words. */
const aboutText = (decision: Decision): string => [
  followsNothing(decision) ? null : t.decisions.who(uncapital(say(decision.who))),
  t.decisions.between(decision.options.map(optionText).join(" / ")),
].filter(Boolean).map((sentence) => `${sentence}.`).join(" ");

/**
 * The aid of the server, once for each decision that has a price or an aid to change: this is what the list of policies
 * shows. The values of its example are kept for the decision that they are about. A decision with several examples shows
 * each one as well, under its own name.
 */
export function withAids(templates: Template[], decisions: Decision[], populationId: string): Template[] {
  return templates.flatMap((template) => {
    if (template.type !== PURCHASE_AID) return [template];
    if (template !== templates.find(({ type }) => type === PURCHASE_AID)) return [];
    return eachDecision(decisions, populationId).flatMap((decision): Template[] => {
      const examples = templates.filter(({ type, default_policy }) => type === PURCHASE_AID && default_policy.decision === decision.id);
      const changes = examples.length === 1 ? examples[0].default_policy.changes : {};
      const aid: Template = {
        ...template,
        id: `aid-${decision.id}`,
        name: aidName(decision.name),
        description: both(() => aboutText(decision)),
        default_policy: { rate_schedule: {}, decision: decision.id, changes },
        decision,
      };
      return [aid, ...(examples.length > 1 ? examples.map((example) => ({ ...example, decision })) : [])];
    });
  });
}

/** The same aid for a copy of its decision, which can have lost some options. */
export const aidOf = (policy: Policy, { id, name, values }: Draft): Policy => {
  const known = new Set(values.map((value) => value.name));
  const changes = Object.fromEntries(Object.entries((policy.parameters.changes ?? {}) as AidChanges).filter(([changed]) => known.has(changed)));
  return { ...policy, name: aidName(name), parameters: { ...policy.parameters, decision: id, changes } };
};

/** "Voiture neuve, électrique", or the name alone when there is one market. */
export const optionText = ({ way, name }: Decision["options"][number]): string => (way ? `${say(way)}, ${say(name)}` : say(name));

const isAmount = (change: Numbers | Amount): change is Amount =>
  change !== null && typeof change === "object" && !Array.isArray(change) && "value" in change;

/** What a value is with these changes, or today when none is about it. */
export function amountIn(parameter: InvestmentParameter, changes: AidChanges): Required<Amount> {
  const { value, by = "", percent_of = null } = parameter;
  const change = changes[parameter.name] as Numbers | Amount | undefined;
  return { value, by, percent_of, ...(change === undefined ? {} : isAmount(change) ? change : { value: change }) };
}

/** The changes once a value is this amount. Nothing is kept of one that is as today. */
export function withAmount(changes: AidChanges, parameter: InvestmentParameter, amount: Required<Amount>): AidChanges {
  const others = Object.fromEntries(Object.entries(changes).filter(([name]) => name !== parameter.name));
  const today = amountIn(parameter, {});
  if (JSON.stringify(amount) === JSON.stringify(today)) return others;
  // A number alone where today's value is a share of a price could be in % or in euros: the server refuses it
  const plain = amount.by === today.by && amount.percent_of === null && today.percent_of === null;
  return { ...others, [parameter.name]: plain ? amount.value : amount };
}

/** The same groups, each with another number. */
export const mapped = (value: Numbers, change: (number: number | null, key: string) => number | null): Numbers => {
  if (value === null || typeof value === "number") return change(value, "");
  if (Array.isArray(value)) return value.map((number, i) => change(number, String(i)));
  return Object.fromEntries(Object.entries(value).map(([key, number]) => [key, change(number, key)]));
};

const isByGroup = (value: Numbers): value is Record<string, number | null> => value !== null && typeof value === "object" && !Array.isArray(value);

const numbersIn = (value: Numbers): (number | null)[] =>
  (value !== null && typeof value === "object" ? Object.values(value) : [value]);

/** Whether each number can be read. */
export const isRead = (value: Numbers): boolean => numbersIn(value).every((number) => number !== null);

/** The sign after a number, or null when the unit is said in words. */
export const signOf = ({ unit }: Pick<InvestmentParameter, "unit">, percent_of: string | null): "€" | "%" | null =>
  (percent_of !== null || unit.en.startsWith("%") ? "%" : /^EUR(,|$)/.test(unit.en) ? "€" : null);

/** The value of a price or an aid that a person can type in euros or in %: not a number of certificates, for example. */
export const amountBehind = (name: string | undefined, decision: Decision): InvestmentParameter | undefined =>
  changeable(decision).find((parameter) => parameter.name === name && signOf(parameter, parameter.percent_of ?? null) !== null);

/** "MWh cumac", from "MWh cumac, par catégorie de revenu": each group is named beside its number. */
export const unitText = ({ unit }: InvestmentParameter): string => say(unit).replace(/, (by|par|selon) [^,]*$/, "");

/** "1 000 €", "30 % de Prix de 3 kWc" or "10 000 km" for one number. */
function numberText(number: number | null, parameter: InvestmentParameter, percent_of: string | null): string {
  if (number === null) return "?";
  const sign = signOf(parameter, percent_of);
  if (sign === "€") return formatRate(number);
  return sign === "%" ? t.percent(formatExact(number)) : `${formatExact(number)}\u00a0${unitText(parameter)}`;
}

/** An amount in words: for all, by tenth, or for each group. */
export function amountText(parameter: InvestmentParameter, { value, by, percent_of = null }: Amount, decision: Decision): string {
  const { parameters } = decision;
  const whole = parameters.find(({ name }) => name === percent_of);
  const text = (number: number | null) => numberText(number, parameter, percent_of);
  const written = Array.isArray(value) ? t.investment.byTenth(value.map(text).join(" · "))
    : value !== null && typeof value === "object"
      ? Object.entries(value).map(([group, number]) => `${wordOf(group, wordsBy(by, decision))}${t.colon}${text(number)}`).join(" · ")
      : text(value);
  return whole ? t.decisions.shareOf(written, say(whole.label)) : written;
}

/** The words for the groups of an amount: those of the column in the populations, then those of the decision, which can fill it with others. */
export const wordsBy = (by: string | undefined, decision: Decision | undefined): Decision["words"] =>
  ({ ...decision?.words, ...decision?.columns[by ?? ""] });

/**
 * Whether these changes give an amount by groups that this population does not have. Those that the decision makes are
 * its own, and those of today's value are for the households that choose: the server has checked them.
 */
export function hasOtherGroups(parameter: InvestmentParameter, changes: AidChanges, { classes }: Decision, { columns }: GroupColumnsResponse): boolean {
  const { value, by } = amountIn(parameter, changes);
  if (!by || by === parameter.by || by in classes || value === null || typeof value !== "object") return false;
  const found = columns.find(({ name }) => name === by);
  return !found || found.values.some((one) => !(String(one) in value));
}

export const wordOf = (name: string, words: Decision["words"]): string => (name in words ? say(words[name]) : name);

/**
 * "Aide pour 3 kWc : 1 000 € au lieu de 0 €", for each value that an aid changes. When today's value has the same groups,
 * only those that change are said, each beside its own change: "revenus modestes : 4 000 € au lieu de 0 €".
 */
export function aidText(policy: Policy, decision: Decision | undefined): string[] {
  const changes = (policy.parameters.changes ?? {}) as AidChanges;
  return (decision?.parameters ?? []).filter(({ name }) => name in changes).map((parameter) => {
    const [given, today] = [amountIn(parameter, changes), amountIn(parameter, {})];
    const changed = (label: string, now: Numbers, before: Numbers) => t.policies.changed(
      label, amountText(parameter, { ...given, value: now }, decision!), amountText(parameter, { ...today, value: before }, decision!),
    );
    const [now, before] = [given.value, today.value];
    if (given.by !== today.by || !isByGroup(now) || !isByGroup(before)) return changed(say(parameter.label), now, before);
    const other = Object.keys(now).filter((group) => now[group] !== before[group] || given.percent_of !== today.percent_of);
    const groups = other.map((group) => changed(wordOf(group, wordsBy(given.by, decision)), now[group], before[group]));
    return `${say(parameter.label)}${t.colon}${groups.join(" · ")}`;
  });
}

/** Whether what an aid changes is too long for a title: more than one number, that no range sums up. */
export const tooLongForATitle = (policy: Policy, decision: Decision | undefined): boolean => {
  const changes = Object.values((policy.parameters.changes ?? {}) as AidChanges);
  return aidGiven(policy, decision) === null && changes.flatMap((change) => numbersIn(isAmount(change) ? change.value : change)).length > 1;
};

/** "1 000 €", or "500 € à 1 000 €": how much this policy gives, when it only changes aid and always in the same unit. */
export function aidGiven(policy: Policy, decision: Decision | undefined): string | null {
  const changes = (policy.parameters.changes ?? {}) as AidChanges;
  const aids = new Set(decision?.options.flatMap(({ aid }) => Object.values(aid)).filter((name) => amountBehind(name, decision)));
  const changed = Object.keys(changes).map((name) => decision?.parameters.find((parameter) => parameter.name === name));
  if (changed.length === 0 || changed.some((parameter) => !parameter || !aids.has(parameter.name))) return null;
  const given = (changed as InvestmentParameter[]).map((parameter) => ({ parameter, ...amountIn(parameter, changes) }));
  const signs = new Set(given.map(({ parameter, percent_of }) => signOf(parameter, percent_of)));
  const numbers = given.flatMap(({ value }) => numbersIn(value));
  if (signs.size > 1 || numbers.includes(null)) return null;
  const [low, high] = [Math.min, Math.max].map((end) => numberText(end(...(numbers as number[])), given[0].parameter, given[0].percent_of));
  return low === high ? low : t.to(low, high);
}
