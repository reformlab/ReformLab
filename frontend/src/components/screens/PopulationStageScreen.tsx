// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright 2026 Lucas Vivier
/** Step 2: the library of populations, or one of them in detail. */

import { useState } from "react";
import { Layers, Upload } from "lucide-react";

import { deletePopulation } from "@/api/populations";
import { NextStep } from "@/components/layout/NextStep";
import { PopulationMaker } from "@/components/maker/PopulationMaker";
import { PopulationCard } from "@/components/population/PopulationCard";
import { PopulationExplorer, type ExplorerTab } from "@/components/population/PopulationExplorer";
import { PopulationUploadZone } from "@/components/population/PopulationUploadZone";
import { Button } from "@/components/ui/button";
import { useAppState } from "@/contexts/AppContext";
import { say, t } from "@/language";
import { isMaker, MAKER } from "@/types/workspace";
import { toastError } from "@/utils/errors";
import { unitFor } from "@/utils/policies";
import { whyNotThisPopulation } from "@/utils/scenario";

export function PopulationStageScreen() {
  const { populations, decisions, populationsLoading, refetchPopulations, detail, navigateTo, scenario, changeScenario } = useAppState();
  const [uploadOpen, setUploadOpen] = useState(false);
  const [tab, setTab] = useState<ExplorerTab>("table");

  async function remove(id: string) {
    try {
      await deletePopulation(id);
      if (scenario.populationId === id) changeScenario({ populationId: "" });
      void refetchPopulations();
    } catch (error) {
      toastError(error, t.populations.notDeleted);
    }
  }

  // Those that the policies can use come first
  const known = populations.map((population) => ({
    population, whyNot: whyNotThisPopulation(scenario.policies, population.id, populations, decisions),
  }));

  if (detail && isMaker(detail)) {
    const from = populations.find(({ id }) => id === detail.split("/")[1]);
    return (
      <PopulationMaker
        key={`${detail} ${from?.id}`}
        from={from ? { id: from.id, name: say(from.name) } : null}
        names={populations.map(({ name }) => say(name))}
        onBack={() => { navigateTo("population"); }}
        onKept={(populationId) => {
          void refetchPopulations();
          changeScenario({ populationId });
          navigateTo("population");
        }}
      />
    );
  }
  if (detail) {
    return <PopulationExplorer key={detail} populationId={detail} firstTab={tab} onBack={() => { navigateTo("population"); }} />;
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-lg font-semibold text-slate-900">{t.populations.title}</h1>
        <div className="flex flex-wrap justify-end gap-2">
          <Button size="sm" variant="outline" onClick={() => { navigateTo("population", MAKER); }}>
            <Layers className="h-3.5 w-3.5" /> {t.maker.title}
          </Button>
          <Button size="sm" variant="outline" onClick={() => { setUploadOpen(true); }}>
            <Upload className="h-3.5 w-3.5" /> {t.populations.upload}
          </Button>
        </div>
      </div>

      {populations.length === 0 ? (
        <p role="status" className="py-16 text-center text-sm text-slate-600">
          {populationsLoading ? t.populations.loading : t.populations.none}
        </p>
      ) : null}
      <div tabIndex={-1} className="grid gap-3 outline-none sm:grid-cols-2 xl:grid-cols-3">
        {[...known.filter(({ whyNot }) => whyNot === null), ...known.filter(({ whyNot }) => whyNot !== null)].map(({ population, whyNot }) => (
          <PopulationCard
            key={population.id}
            population={population}
            chosen={population.id === scenario.populationId}
            whyNot={whyNot}
            onChoose={() => { changeScenario({ populationId: population.id }); }}
            onOpen={(firstTab) => {
              setTab(firstTab);
              navigateTo("population", population.id);
            }}
            onChange={() => { navigateTo("population", `${MAKER}/${population.id}`); }}
            onDelete={() => void remove(population.id)}
          />
        ))}
      </div>

      <NextStep to="run" missing={scenario.populationId === "" ? t.firstAPopulation : null} />

      {uploadOpen ? (
        <PopulationUploadZone
          unit={unitFor(scenario.policies)}
          onClose={() => { setUploadOpen(false); }}
          onUploaded={() => void refetchPopulations()}
          onSelect={(populationId) => {
            changeScenario({ populationId });
            setUploadOpen(false);
          }}
        />
      ) : null}
    </div>
  );
}
