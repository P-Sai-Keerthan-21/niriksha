/** The open case: its header, and the page chosen in the menu. */

import { useEffect } from "react";

import { CaseContext, useApp } from "../app/context";
import type { CasePage } from "../app/route";
import { Loaded } from "../components/basics";
import { CaseStatus, SyntheticMark } from "../components/CaseStatus";
import { formatDay } from "../lib/format";
import { useQuery } from "../lib/hooks";
import type { Case, Uuid } from "../../shared/types";
import { Ask } from "./Ask";
import { CaseOverview } from "./CaseOverview";
import { Documents } from "./Documents";
import { EvidenceScreen } from "./Evidence";
import { Leads } from "./Leads";
import { Numbers } from "./Numbers";
import { SearchScreen } from "./Search";
import { TimelineScreen } from "./Timeline";

export function CaseScreen({ caseId, at, onOpened }: {
  caseId: Uuid; at: CasePage; onOpened: (id: Uuid, crimeNumber: string) => void;
}) {
  const query = useQuery<Case>("GET", `/cases/${caseId}`);
  const crimeNumber = query.data?.crime_number;
  useEffect(() => {
    if (crimeNumber) onOpened(caseId, crimeNumber);
  }, [caseId, crimeNumber, onOpened]);
  return (
    <CaseContext value={caseId}>
      <Loaded of={query}>
        {(one) => (
          <div className="flex flex-col">
            <CaseHeader one={one} />
            <Page one={one} at={at} reload={query.reload} />
          </div>
        )}
      </Loaded>
    </CaseContext>
  );
}

function CaseHeader({ one }: { one: Case }) {
  const { t } = useApp();
  return (
    <div className="sticky -top-4 z-10 -mx-1 -mt-4 mb-4 flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line bg-page px-1 pt-3 pb-2.5">
      <p className="font-semibold">
        <span className="sr-only">{t.cases.crimeNumber}: </span>{one.crime_number}
      </p>
      <CaseStatus status={one.status} />
      <SyntheticMark crimeNumber={one.crime_number} />
      <p className="text-sm text-muted">{one.station}, {one.district}, {formatDay(one.incident_date, t)}</p>
    </div>
  );
}

function Page({ one, at, reload }: { one: Case; at: CasePage; reload: () => void }) {
  switch (at.page) {
    case "overview": return <CaseOverview one={one} reload={reload} />;
    case "evidence": return <EvidenceScreen one={one} reload={reload} />;
    case "search": return <SearchScreen key={JSON.stringify(at)} given={at} />;
    case "ask": return <Ask />;
    case "timeline": return <TimelineScreen />;
    case "numbers": return <Numbers key={`${at.number} ${at.links}`} given={at.number} links={at.links} />;
    case "leads": return <Leads />;
    case "documents": return <Documents key={JSON.stringify(at)} given={at} />;
  }
}
