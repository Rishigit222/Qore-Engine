import { ProtectedWorkspace } from "@/components/protected-workspace";
import { PageHeading } from "@/components/shell";
import { Solvers } from "@/components/analysis/solvers";
export const metadata = { title: "Solvers" };
export default function Page() {
  return (
    <ProtectedWorkspace path="/solvers">
      <PageHeading
        title="Solvers"
        description="Inspect declared capabilities and actual registry availability."
      />
      <Solvers />
    </ProtectedWorkspace>
  );
}
