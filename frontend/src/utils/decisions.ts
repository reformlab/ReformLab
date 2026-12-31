// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** What households can decide, and the aid that a policy gives for it: who can take part, and each value in words. */

import type { Amount, Decision, DecisionOption, GroupColumnsResponse, InvestmentParameter, Numbers, Payer, Policy, PopulationLibraryItem, Template } from "@/api/types";
import { both, say, t, type Written } from "@/language";
import { formatExact, formatRate } from "@/utils/formatters";
import { type About, isComputed, isWritten, type RuleNumber, ruleText } from "@/utils/rules";
import { columnsRead, type Condition, type Draft, isTaken, takenBefore } from "@/utils/written-decision";

export const PURCHASE_AID = "purchase_aid";
export const PAYERS: readonly Payer[] = ["state", "energy_suppliers"];
export const isAid = ({ policy_type }: Pick<Policy, "policy_type">): boolean => policy_type === PURCHASE_AID;

/** What a policy gives to some values of a decision, by name, and what it adds to an option: see `ADDED`. */
export type AidChanges = Record<string, Numbers | Amount>;

/** What a policy can add to any option: an aid of the State, or a tax that it receives. "electric.aid" is its name. */
export const ADDED = ["aid", "tax"] as const;
export type AddedKind = (typeof ADDED)[number];

/** How much is added, for those who meet the conditions. */
export interface AddedRule { amount: RuleNumber; who?: Condition }
export interface Added extends AddedRule { name: string; option: DecisionOption; kind: AddedKind }

/** What a policy adds to the options of a decision. A file can give several rules to one option. */
export const addedIn = ({ options }: Decision, changes: AidChanges): Added[] =>
  options.flatMap((option) => ADDED.flatMap((kind) => {
    const name = `${option.key}.${kind}`;
    if (!(name in changes)) return [];
    const given = changes[name] as RuleNumber | AddedRule | AddedRule[];
    const rules = Array.isArray(given) && given.some(isComputed) ? given as AddedRule[] : [given as RuleNumber | AddedRule];
    return rules.map((rule) => ({ name, option, kind, ...(isComputed(rule) && "amount" in rule ? rule as AddedRule : { amount: rule as RuleNumber }) }));
  }));

/** The changes once this is added to an option, or nothing any more. */
export function withAdded(changes: AidChanges, name: string, rule: AddedRule | null): AidChanges {
  const others = Object.fromEntries(Object.entries(changes).filter(([other]) => other !== name));
  return rule === null ? others : { ...others, [name]: (rule.who ? rule : rule.amount) as Numbers };
}

const addedText = ({ option, kind }: Added): string => `${optionText(option)}, ${uncapital(t.decisions.added[kind])}`;

/** What has a number or a condition to fill, for one of these years too. */
export const notFilled = (decision: Decision, changes: AidChanges, years: number[] = []): string[] =>
  addedIn(decision, changes).filter(({ amount, who }) => !isWritten({ amount, who }, years)).map(addedText);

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

/** Why households of this population cannot take this decision, or null. With the populations that can. */
export function whyNotDecided(decision: Decision, populationId: string, populations: PopulationLibraryItem[]): string | null {
  if (populationId === "" || decision.populations.includes(populationId)) return null;
  const able = populations.filter(({ id }) => decision.populations.includes(id)).map(({ name }) => say(name));
  const problem = populationId in decision.problems ? say(decision.problems[populationId]) : t.decisions.notDescribed;
  // The server only knows the name of the column that the other decision filled
  const gone = columnsRead(decision.written as Draft).some((column) => isTaken(column) && problem.includes(column));
  const why = gone ? t.decisions.followsNothing : problem;
  return t.decisions.cannot(say(decision.name), why, able.join(t.or));
}

/** What a policy can change in what the options cost, besides what it can add to each of them. */
export const changeable = ({ parameters }: Decision): InvestmentParameter[] => parameters.filter(({ can_change }) => can_change);

/** Why a policy cannot change these values of a decision, or null. With the populations that describe them, if any does. */
export function whyNotAided(decision: Decision, changes: AidChanges, decisions: Decision[], populations: PopulationLibraryItem[]): string | null {
  const hasThem = (one: Decision) => {
    const names = [...changeable(one).map(({ name }) => name), ...one.options.flatMap(({ key }) => ADDED.map((kind) => `${key}.${kind}`))];
    return Object.keys(changes).every((name) => names.includes(name));
  };
  if (hasThem(decision)) return null;
  const able = decisions.filter((one) => one.id === decision.id && hasThem(one)).flatMap((one) => one.populations);
  const names = populations.filter(({ id }) => able.includes(id)).map(({ name }) => say(name));
  return t.decisions.cannot(say(decision.name), t.decisions.otherAmounts, names.join(t.or));
}

/** "panneaux solaires", from "Panneaux solaires". */
export const uncapital = (name: string): string => (/^\p{Lu}\p{Ll}/u.test(name) ? name.charAt(0).toLowerCase() + name.slice(1) : name);

const aidName = (decision: Written) => both(() => t.decisions.aidFor(uncapital(say(decision))));

/**
 * The aid or tax of the server, once for each decision: this is what the list of policies shows. The values of an example
 * are kept for the decision that they are about.
 */
export function withAids(templates: Template[], decisions: Decision[], populationId: string): Template[] {
  const start = (id: string) => templates.find(({ type, default_policy }) => type === PURCHASE_AID && default_policy.decision === id);
  return templates.flatMap((template) => {
    if (template.type !== PURCHASE_AID) return [template];
    if (template !== templates.find(({ type }) => type === PURCHASE_AID)) return [];
    return eachDecision(decisions, populationId).map((decision): Template => ({
      ...template,
      id: `aid-${decision.id}`,
      name: aidName(decision.name),
      description: both(() => t.decisions.about(uncapital(say(decision.who)), decision.options.map(optionText).join(" / "))),
      default_policy: { rate_schedule: {}, decision: decision.id, changes: start(decision.id)?.default_policy.changes ?? {} },
      decision,
    }));
  });
}

/** The same aid for a copy of its decision, which can have lost some options. */
export const aidOf = (policy: Policy, { id, name, values, options = [], ways = [] }: Draft): Policy => {
  const keys = [...options.map((option) => option.id), ...ways.flatMap((way) => way.options.map((option) => `${way.id}.${option.id}`))];
  const known = new Set([...values.map((value) => value.name), ...keys.flatMap((key) => ADDED.map((kind) => `${key}.${kind}`))]);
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

/** "1 000 €", "30 % de Prix de 3 kWc" or "10 000 km" for one number. */
function numberText(number: number | null, parameter: InvestmentParameter, percent_of: string | null): string {
  if (number === null) return "?";
  const sign = signOf(parameter, percent_of);
  if (sign === "€") return formatRate(number);
  return sign === "%" ? t.percent(formatExact(number)) : `${formatExact(number)}\u00a0${say(parameter.unit)}`;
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

/** The words for the groups of an amount: those of a column of the populations, or of the decision. */
export const wordsBy = (by: string | undefined, decision: Decision | undefined): Decision["words"] =>
  decision?.columns[by ?? ""] ?? decision?.words ?? {};

/** Whether an amount is given by groups that this population does not have. Those that the decision makes are its own. */
export function hasOtherGroups({ value, by }: Amount, { classes }: Decision, { columns }: GroupColumnsResponse): boolean {
  if (!by || by in classes || value === null || typeof value !== "object") return false;
  const found = columns.find(({ name }) => name === by);
  return !found || found.values.some((one) => !(String(one) in value));
}

export const wordOf = (name: string, words: Decision["words"]): string => (name in words ? say(words[name]) : name);

/** "Aide pour 3 kWc : 1 000 € au lieu de 0 €" for each value that a policy changes, and what it adds to the options. */
export function aidText(policy: Policy, decision: Decision | undefined, about: About = null): string[] {
  const changes = (policy.parameters.changes ?? {}) as AidChanges;
  if (!decision) return [];
  return [
    ...decision.parameters.filter(({ name }) => name in changes).map((parameter) => t.policies.changed(
      say(parameter.label),
      amountText(parameter, amountIn(parameter, changes), decision),
      amountText(parameter, amountIn(parameter, {}), decision),
    )),
    ...addedIn(decision, changes).map((added) => `${addedText(added)}${t.colon}${ruleText(added, about)}`),
  ];
}

/** "1 000 € d'aide", or "4 000 € d'aide et 500 € à 2 000 € de taxe": what this policy gives and takes, when it changes nothing else. */
export function aidGiven(policy: Policy, decision: Decision | undefined): string | null {
  const changes = (policy.parameters.changes ?? {}) as AidChanges;
  if (!decision || Object.keys(changes).length === 0) return null;
  const added = addedIn(decision, changes);
  const behind = {
    aid: new Set(decision.options.flatMap(({ aid }) => Object.values(aid)).filter((name) => amountBehind(name, decision))),
    tax: new Set(decision.options.flatMap(({ values }) => values.tax ?? []).filter((name) => amountBehind(name, decision))),
  };
  if (Object.keys(changes).some((name) => !ADDED.some((kind) => behind[kind].has(name)) && !added.some((one) => one.name === name))) return null;
  const texts = ADDED.map((kind) => {
    const changed = decision.parameters.filter(({ name }) => name in changes && behind[kind].has(name)).map((parameter) => ({ parameter, ...amountIn(parameter, changes) }));
    const amounts = added.filter((one) => one.kind === kind).map(({ amount }) => amount);
    const numbers = [...changed.flatMap(({ value }) => numbersIn(value)), ...amounts];
    const signs = new Set([...changed.map(({ parameter, percent_of }) => signOf(parameter, percent_of)), ...amounts.map(() => "€")]);
    if (numbers.length === 0) return "";
    if (signs.size > 1 || !numbers.every((number) => typeof number === "number")) return null;
    const [low, high] = [Math.min, Math.max].map((end) => (changed.length > 0 ? numberText(end(...numbers), changed[0].parameter, changed[0].percent_of) : formatRate(end(...numbers))));
    return t.decisions.amountOf[kind](low === high ? low : t.to(low, high));
  });
  return texts.includes(null) ? null : texts.filter(Boolean).join(t.and);
}
