import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { Experiments } from "@/components/analysis/experiments";
export const metadata = { title: "Experiments" };
export default function Page() {
  return (
    <ProtectedWorkspace path="/experiments">
      <PageHeading
        title="Experiments"
        description="Inspect recorded decisions, jobs and execution evidence."
      />
      <Experiments />
    </ProtectedWorkspace>
  );
}
